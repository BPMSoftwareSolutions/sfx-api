# Reliable at scale: the sfx-api implementation strategy

**Status:** strategy record, effective 2026-12-09. **Owner:** sfx-api.

It sets the order of the scaling work and the exit criterion of each stage. It grants no behaviour. Each stage is built
from its own feature, written first ([features/README.md](../../features/README.md)). New targets stay **proposed**
until the declared load test measures them ([docs/sla](../sla/README.md)).

## Why this exists

On 2026-12-09 a load-stress probe sent revision 13 one unauthenticated request of 9,843,303 bytes. The API gave the right
answer, `401 CALLER_REQUIRED`, after 188.5 s, and its request kernel rose to 5.3 GB resident. Nothing was wrong with the
bytes. The probe showed how the host treats every request:

- It carries the whole request, body included, through about 146 testified cells before it learns the caller is absent.
- It sends the request to the identity database and back.
- It serves one request per kernel, with four request kernels in one Pod.

The owner ruled out hiding that behind a transport limit, the same day:

> "We don't want these limits on our requests. We will be handling large requests. We need the capability catalogue
> declarations to determine limits so that limits are configurable without redeploy."
>
> "The beautiful thing is for us not to try to mask the design issue with patching for limitations. The product needs to
> be reliable at scale."

These records answer the owner's seven questions from the evidence gathered that day, and set the strategy that follows
from them.

## The answers

| # | Question | Answer | Record |
| --- | --- | --- | --- |
| 1 | Do we need to push all that data through at once for the best experience? | **No.** Users wait for a first answer, visible progress and resumable work. Each needs bytes sent by reference and by delta, not in bulk. Today a publication re-sends the whole catalogue (399 KB at generation 27, where about 66 KB was new), lists answer everything (893 KB a load), and nothing is compressed (gzip would shrink answers 8–14×) or cacheable. | [02](02-data-in-motion.md) |
| 2 | What grew a kernel to 5.3 GB? | About 0.5 GB of work and about 4.8 GB of garbage not yet collected. The Pod sets no memory limit, so each of its 13 C# kernels sizes its collector against the node. The work comes from carrying the body as a value through the graph, where each carrying cell serializes, hashes and clones it, and from the identity round trip. The same design makes a 250-byte request cost about 1.5 s and 1.8 CPU-seconds. | [01](01-load-stress-discovery.md) |
| 3 | What should the SLOs be at 10K users, across features and capabilities? | Nine classes, not one objective per capability: availability 99.9%, cached reads p95 ≤ 100 ms, interactive reads ≤ 500 ms, commands ≤ 1 s, run completion by declared class, streams, publication, capacity and explicit failure. Each operation declares its class and budgets in the catalogue, so more capabilities add declarations, not objectives. At today's cost per request, 10K users (about 1,000 requests a second at peak) is out of reach; that cost must fall 30–50×. | [03](03-service-level-objectives.md) |
| 4 | Are we using GCP, GKE and Kubernetes effectively? | **The platform, yes. The workload, no.** Autopilot, per-Pod billing, Managed Prometheus and the Filestore and Cloud Storage drivers are in place. But the API runs one Pod with `Recreate`, a single-writer volume, run state in process memory, no HPA, PDB or memory limit, a classic Ingress, and 19 kernels of every role in one container. | [04](04-platform.md) |
| 5 | Can it autoscale to 10K users without paying until needed? | **Yes, above a small floor.** Autopilot bills Pod requests per second, the HPA adds and removes request Pods, and worker tiers scale to zero on GKE 1.37. Two small request Pods in two zones stay on, about $280–340 a month with shared state; that is the price of 99.9% and of no 80–120 s cold start. Peak cost follows request cost: today's 1.8 CPU-seconds would need about 1,800 vCPU at 1,000 requests a second, and stage 2's target needs about 30. | [04](04-platform.md) |
| 6 | What is the database strategy? | **Fix the access pattern before buying capacity.** Send only the session digest, cache sessions, stop writing on every request, keep transactions short, move recordings and outputs out of identity (16.7 of 32 GB) into object storage, apply the four advisor indexes through governed changes, partition for retention only, and move the estate from DTU to vCore and raise identity's one-vCore ceiling. | [05](05-database.md) |
| 7 | Why not Spanner? | **Not now.** 816 T-SQL objects (procedures, triggers, application locks, impersonation, JSON functions) would all be rewritten, for scale the workload does not need. Cost is not the issue: Spanner's minimum is about $80 a month. If the databases move to Google Cloud, Cloud SQL for SQL Server is the move. Spanner is reopened on named triggers. | [06](06-database-engine-decision.md) |

## Principles

- **S1. A design issue is fixed where the stress shows it, never hidden behind a limit.** Limits are declarations: each
  operation declares its budgets in the capability catalogue, and a publication changes them, never a redeploy.
- **S2. Admit before evaluating.** The operation and the caller come from the request line and headers. No body is read,
  parsed, sent or digested until the operation is resolved, the caller admitted and the body's declared length within
  the operation's budget.
- **S3. Bulk bytes move once, by reference.** Content goes to object storage directly, and the API carries digests. The
  facade holds bytes and decides nothing; request kernels evaluate meaning, not payload.
- **S4. A request costs milliseconds.** The ingress stays declared, and evaluating it is cheap:
  - fewer cells on the hot path;
  - each value digested once;
  - sessions cached for their recheck interval;
  - every runtime bounded by a declared memory limit.
- **S5. Send only what changed, and only what was asked:** delta publication, pages, compression, and caching of
  immutable content by digest.
- **S6. Every tier scales by replicas, and no replica holds state another needs.** This is direction 13 and
  [features/README.md](../../features/README.md) Q5.
- **S7. Capacity follows load.** A floor is sized by the availability objective. Signals add and remove the rest, and
  queue-driven tiers scale to zero.
- **S8. The database does transactional work.** No per-request writes, short transactions, no bulk documents in
  transactional tables. The engine changes only on evidence.
- **S9. A scale claim stands on the declared load test and a ledger observation.** A replay is a diagnostic
  ([host-sla.md §1](../sla/host-sla.md)).

## The roadmap

Stages run in this order where they depend on each other. Stages 1, 2 and 3 can overlap.

| Stage | Work | Repositories | Exit criterion |
| --- | --- | --- | --- |
| **0. Measure** | The declared load test (`@slo:pod-resources`), GC and kernel counters exported, the SLO catalogue moved to the GKE origin with the classes of [03](03-service-level-objectives.md) | sfx-api | A ledger observation of every class at today's busiest hour and at ten times it. Staging's 10× CPU gap over the replay explained ([01](01-load-stress-discovery.md#the-growth-factors)) |
| **1. Admit before evaluating** | Per-operation budgets declared in the catalogue. The ingress resolves operation and caller from the head. The facade holds the body and gives the ingress its length and digest. Identify sends only the session digest. `prepare` parses no body it does not need | sfx-api, sfx-dal | An unauthenticated 10 MB request answered `401` in under 50 ms, reading no body. An over-budget request answered `413`, naming its operation's declared bound, before its body is read |
| **2. A request costs milliseconds** | Each value digested once and cloned on write. Request-path testimony sampled, and kept whole when sampled. Sessions cached. A memory limit for every Pod and a declared GC bound for every role | SDA, sfx-api | A cached read at p50 ≤ 50 ms server time and ≤ 40 ms CPU, under load test. Every role within its memory bound |
| **3. Bytes by reference** | Delta publication. Uploads to Cloud Storage by signed resumable URL. Run outputs and recordings in Cloud Storage. Lists paged, with `ETag` and compression | sfx-api, sfx-platform, sfx-dal | A publication's size follows its change. No answer over 1 MiB without a cursor or a reference |
| **4. Stateless replicas** | A shared run registry, queues and stream cursors, a shared channel sequence, the vault on shared persistent `/home` with one writer, rolling deploys, PDB, draining, the Gateway API | sfx-api | Q5's conditions and direction 13: two ready Pods on different nodes, either serving any run and its stream. A rollout with no failed request |
| **5. Elastic tiers** | Request, worker and singleton tiers. HPA on kernel in-flight and run-queue depth. Scale to zero on GKE 1.37 | sfx-api | The modelled 10K mix meets the objectives under load test. Idle cost equals the floor |
| **6. Database** | The per-request write ended, transactions short, advisor indexes applied as governed changes, the estate on vCore, identity's ceiling and retention set | sfx-dal, SDA, sfx-api | No lock time-out under load test. Identity's growth bounded by declared retention |

**Features owed.** Each is written before its stage is built, and each is built in the repository that owns the behaviour:

- **Stage 0:** the load test (already owed by `@slo:pod-resources`).
- **Stage 1:**
  - operation service declarations: class, budgets, timeout, concurrency;
  - admission from the request head;
  - identify by digest (sfx-dal).
- **Stage 2:** digest once and sampled request testimony (SDA); the session cache; memory bound per role.
- **Stage 3:** delta publication (with sfx-platform's catalogue page); uploads by reference; outputs and recordings
  by reference; paged and cacheable reads.
- **Stage 4:** shared run registry and streams; vault on shared persistent storage; rolling deploys and the Gateway.
- **Stage 5:** elastic tiers.
- **Stage 6:** session activity without per-request writes; governed index and retention changes, with the governed
  lane extended to identity.

The not-built scenario "A request of many megabytes is answered within the kernel's timeout and the Pod's memory"
([host-facade.feature](../../features/host-facade.feature)) gives way to stage 1's exit criterion: a large request is
refused or admitted from its head.

## What does not change

- `host/serve.py` stays a facade. It holds connections and bytes and does what the declared capabilities answer. Every
  budget, class and refusal above is declared.
- The host's capabilities stay in the image's bootstrap bundle and the Cloud Storage catalogue. Nothing of the host goes
  into the estate (directions 3, 14–20).
- Estate SQL changes only through the catalogue's declared, governed writers.
- The credential vault stays on persistent storage under `/home` and is written at start only when absent. Restarts are
  announced, because in-flight runs are lost until stage 4.

## The records

- [01 — What the load stress found](01-load-stress-discovery.md): question 2
- [02 — Data in motion](02-data-in-motion.md): question 1
- [03 — Service level objectives at 10K simultaneous users](03-service-level-objectives.md): question 3
- [04 — The platform: GCP, GKE and Kubernetes](04-platform.md): questions 4 and 5
- [05 — The databases](05-database.md): question 6
- [06 — Why not Spanner](06-database-engine-decision.md): question 7
- [evidence/](evidence/): the measurements and reads behind them, as data
