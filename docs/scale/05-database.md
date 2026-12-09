# The databases

**Status:** record and strategy, 2026-12-09. Answers question 6 of [the strategy](README.md): partitioning, indexing,
elasticity, and how the API uses the databases.

The evidence is read only:

- Azure resource metadata, Azure Monitor metrics at hourly grain from 2026-11-09 to 2026-12-09, the databases' own
  advisor recommendations, and the Azure Retail Prices API
  ([azure-sql evidence](evidence/azure-sql-2026-11-09-to-12-09.json));
- the declared SQL in this repository and in sfx-dal.

Nothing connected to either database.

## Today

| | Estate (`sidefx`) | Identity (`sfx-identity`) |
| --- | --- | --- |
| Tier | Standard S3, 100 DTU | General Purpose serverless Gen5, 0.5–1 vCore, auto-pause after 60 min |
| Used | 3.8 GiB of 100 GiB | **15.6 GiB of 32 GiB (49%)**; +0.67 GiB in the six days to 2026-12-09 |
| Objects | 936 in 8 schemas: 522 procedures, 112 functions, 201 tables, 86 views, 15 triggers | 139 in 7 schemas: 77 procedures, 4 functions, 58 tables |
| Load | daily mean DTU 4–34%, but **92 of 738 hours peaked at 99% or more**; memory 85% or more in 361 hours; log write averaged 20% or more in 44 hours | CPU peaked at 99% (2026-11-09); log write at 100% for hours on 2026-11-09 and 10 |
| Cost | $4.84 a day, about $147 a month | 499 vCore-hours billed in 30 days, about $260 a month: it seldom pauses |
| Path | GKE us-east4 → Cloud NAT → server `bpmsoftwaresolutions`, eastus | the same |

The databases' advisors hold four active index recommendations:

- estate: `model.semantic_object (declared_id, object_kind) INCLUDE (namespace_pk)`;
- estate: `model.semantic_object_definition (object_kind) INCLUDE (canonical_content_pk, semantic_object_pk)`;
- estate: `model.identity_namespace (namespace_id)`;
- identity: `evidence.run (principal_id) INCLUDE (admitted_at, capability_id, namespace_id)`.

## What will not scale

1. **Every request goes to the identity database, carrying the whole request.** `serve-identify-prepare` sends
   `{request, caller}` to `identity.resolve_api_session`, and the procedure returns the request
   ([01](01-load-stress-discovery.md#where-the-work-goes), item 6). It needs only the session digest.
2. **Every signed-in request writes.** The procedure updates the session's `last_seen_at` `WITH (UPDLOCK)`, joining
   principal and credential `WITH (HOLDLOCK)`. It does so in a transaction of its own when the caller holds none (sfx-dal
   `identity/sql/migrations/010-api-session-digest-base64.commit.sql:20-40`). Concurrent requests of one session
   serialize on its row. At 1,000 requests a second that is about 1,000 writes a second on a one-vCore database.
3. **Nothing caches a session.** Neither the facade nor the frontdoor caches `resolve_api_session`
   ([host/serve.py](../../host/serve.py); [sej/serve-api-request.sej.json](../../sej/serve-api-request.sej.json),
   whose only caches are the 30 s read caches of circuit and capability reads).
4. **A transaction lasts an envelope, and a run is one envelope.** Where the C# kernel reads through a resident
   session (SDA `87fb0734`, `languages/csharp/src/ScenarioKernel/bootstrap`):
   - it opens a transaction per envelope, at the driver's default isolation;
   - it takes a shared application lock and pins the current model `WITH (HOLDLOCK)`;
   - it rolls back at the envelope's end (`SqlResidentSessionGround.cs:64,201-212`;
     `DatabaseReadSession.cs:19-35,436-480`).

   A run's locks therefore last the whole run. "Lock request time out period exceeded" is on record
   ([docs/consumer-preflight-evidence-2026-11-04.md:20-22](../consumer-preflight-evidence-2026-11-04.md);
   [coding-agent-conversations.feature:124](../../features/coding-agent-conversations.feature)).
5. **No connection pool, and a long command timeout.**
   - The connect boundary sets `Pooling=false` (`DatabaseConnectBoundary.cs:38-48`). Resident sessions keep their
     connections; a one-shot call opens a new one across clouds.
   - Commands time out after 600 s by default. No `LOCK_TIMEOUT` is set, except the pin's 30 s lock
     (`DatabaseReadSession.cs:19-27,165-168`).
   - With 13 C# kernels per Pod, connections grow with replicas × roles × sessions.
6. **Bulk documents live in the transactional database.** Identity keeps flight recordings and staged run outputs as
   `nvarchar(max)` JSON (sfx-dal `006-flight-recording.commit.sql`, `007-run-output-stage.commit.sql`). `nvarchar`
   stores UTF-16, twice the bytes of ASCII text. Identity is at 49% of its cap, and nothing records which tables hold
   that space: the engineering inventory reports no table sizes
   ([engineering-sql-reads.feature](../../features/engineering-sql-reads.feature)).
7. **The estate saturates in bursts.** At 100 DTU, the DTU model does not say whether CPU, reads or log filled up.

## The strategy

Fix how the API uses the databases before buying more database.

1. **Read less.**
   - The frontdoor sends only the session digest to identity, never the request.
   - The host caches each resolved session for its recheck interval. The `session-recheck` objective already checks
     once per interval for streams.
   - `last_seen_at` is written at most once an interval, not on every request.

   Together these take identity from one write per request to about one resolution per session a minute.
2. **Short transactions.**
   - Read envelopes stay read-only and rolled back, but hold no lock past the statement that needs it.
   - A write commits with its declared write.
   - No `HOLDLOCK` or application lock spans a run. The objective loop state's `UPDLOCK, HOLDLOCK` becomes
     session-scoped state.
   - Statements declare a lock timeout shorter than the command timeout.
   - Readers rely on read-committed snapshot, which Azure SQL turns on by default.
3. **Indexes through governed changes.** The four advisor recommendations are reviewed and applied as declared changes.
   Automatic tuning stays recommend-only: applying on its own would change the estate outside the catalogue. Query
   Store's top consumers are reviewed with each load test.
4. **Partition for retention, not speed.**
   - At 3.8 GiB and 15.6 GiB, partitioning buys no speed. A point lookup is no faster for it, and key choice matters
     more: a sequential clustered key, with a hash as a unique non-clustered index.
   - Once bulk documents leave the transactional tables (step 5), the append-only tables get monthly partitions with
     sliding-window retention: run evidence, records and facts. They get them when a table reaches tens of gigabytes or
     a retention period is declared.
   - First, a declared read of table sizes shows where identity's space is.
5. **Move bulk documents to object storage.** Recordings, run outputs and large inputs go to Cloud Storage under their
   digests, and the database keeps references ([02](02-data-in-motion.md)). How much room that gives identity is
   unknown until the table-size read; it also ends the `nvarchar` doubling.
6. **Elasticity where the evidence asks for it.**
   - The estate moves from DTU S3 to vCore: General Purpose provisioned, or serverless with auto-pause off. That
     reports CPU, reads and log separately and scales in finer steps.
   - Identity's one-vCore ceiling caps sign-in throughput, so its maximum rises. Auto-pause goes off in production: the
     first connection after a pause waits for the database to resume, and the pause saves little today.
   - Read scale-out needs Business Critical, Premium or Hyperscale. Hyperscale serverless, at $0.378 per vCore-hour, is
     the step when reads outgrow one primary.
   - An elastic pool fits when more databases join.
7. **A connection budget.**
   - Pooled connections per process, with a declared maximum.
   - Only the roles that read SQL connect; with sessions cached, the request tier rarely does.
   - Replicas × connected roles × sessions per role stays inside the tier's worker and session limits.
8. **Measure it.** Query Store on, per-capability SQL time in testimony, and the load test recording DTU or vCore use,
   log write and waits.

**How each change is made.** Never by an ad hoc script.

- **Estate SQL** goes through the catalogue's governed writers: `apply-declared-change` and the `model-*` writers on the
  governed lane. That covers indexes, partition schemes, retention, Query Store settings and the loop-state change.
- **Identity SQL** needs the same lane extended to the identity database. That feature comes before the first identity
  change, which is stage 1's digest-only identify.
- **Tier changes** (DTU to vCore, identity's maximum vCores, auto-pause) are infrastructure changes. They are recorded
  like a deploy, with a ledger record of before and after.
- **SDA's resident session** (item 2's transaction scope, item 7's pool) changes in SDA.

**Where each item falls in [the roadmap](README.md#the-roadmap):**

| Stage | Items |
| --- | --- |
| 0 | item 8, measurement, and the table-size read |
| 1 | item 1's digest-only identify |
| 2 | item 1's session cache and `last_seen_at` interval |
| 3 | item 5 |
| 5 | items 2, 3, 4, 6 and 7, before the elastic tiers of stage 6 |
