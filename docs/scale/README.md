# Reliable at scale: the sfx-api implementation strategy

**Status:** strategy record, effective 2026-12-09. **Owner:** sfx-api.

It sets the order of the scaling work and the exit criterion of each stage. It grants no behaviour: each stage is built
from its own feature, written first ([features/README.md](../../features/README.md)). New targets stay **proposed**
until the declared load test measures them ([docs/sla](../sla/README.md)).

## Why this exists

On 2026-12-09 a load-stress probe sent revision 13 one unauthenticated request of 9,843,303 bytes. The API gave the right
answer, `401 CALLER_REQUIRED`, after 188.5 s at the load balancer, and its request kernel rose to 5.3 GB resident.
Nothing was wrong with the bytes. The probe showed how the host treats every request:

- it carries the whole request, body included, through about 146 testified cells before it learns the caller is absent;
- it sends the request to the identity database and back;
- it serves one request per kernel, with four request kernels in one Pod.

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
| 1 | Do we need to push all that data through at once for the best experience? | **No.** Users wait for a first answer, visible progress and resumable work, and each of those needs bytes sent by reference and by delta, not in bulk. Today a publication re-sends the whole catalogue: generation 27 was 399,094 bytes where its new documents and candidate came to 41,994. Lists answer everything (893 KB a load), and nothing is compressed or cacheable. Gzip would shrink the largest answer shapes 8.6–13.5×. | [02](02-data-in-motion.md) |
| 2 | What grew a kernel to 5.3 GB? | By the replay's measure, about 0.5 GB was work. The rest was, by inference, garbage not yet collected: the Pod sets no memory limit, so each of its 13 C# kernels sizes its collector against the node. The work comes from carrying the body as a value through the graph, where each carrying cell serializes, hashes and clones it (an estimated 40–75 cells), and from the identity round trip. A 250-byte request costs about 1.5 s and 1.8 CPU-seconds; the cells' share of that is not yet measured. | [01](01-load-stress-discovery.md) |
| 3 | What should the SLOs be at 10K users, across features and capabilities? | Nine classes, not one objective per capability: availability 99.9%, cached reads p95 ≤ 100 ms, interactive reads ≤ 500 ms, commands ≤ 1 s, run completion by declared class, streams, publication, capacity and explicit failure. Each operation declares its class and budgets in the host's catalogue, so more capabilities add declarations, not objectives. 10K users means about 1,000 requests a second at peak. That needs about 30× less server time per request and 45–90× less CPU. | [03](03-service-level-objectives.md) |
| 4 | Are we using GCP, GKE and Kubernetes effectively? | **Partly.** The platform is the right one; the workload is not shaped to use it. Autopilot bills per Pod, and Managed Prometheus and the Filestore and Cloud Storage drivers are installed, but the API uses none of the three. It runs one Pod with `Recreate`, a single-writer volume, run state in process memory, no HPA, PDB or memory limit, a classic Ingress, and 19 kernels of every role in one container. | [04](04-platform.md) |
| 5 | Can it autoscale to 10K users without paying until needed? | **Yes, above a small floor.** Autopilot bills Pod requests per second, the HPA adds and removes request Pods, and worker tiers scale to zero on GKE 1.37. A floor of about $280–340 a month in compute and storage stays on: two request Pods in two zones, plus shared state. That buys 99.9% and avoids 80–120 s node cold starts. The databases add about $410 a month today. Peak cost follows request cost: today's 1.8 CPU-seconds would need about 1,800 vCPU at 1,000 requests a second (about $110 an hour), and stage 2's target needs 20–40. | [04](04-platform.md) |
| 6 | What is the database strategy? | **Fix the access pattern before buying capacity.** Send only the session digest, cache sessions, stop writing on every request, and keep transactions short. Move recordings and outputs out of identity (15.6 of 32 GiB) into object storage. Apply the four advisor indexes as governed changes, partition for retention only, move the estate from DTU to vCore, and raise identity's one-vCore ceiling. | [05](05-database.md) |
| 7 | Why not Spanner? | **Not now.** The databases hold 816 programmable T-SQL objects. Of the 617 whose definitions repositories hold, hundreds use impersonation, application locks, JSON functions and triggers, which Spanner does not run, so all 816 would be rewritten, for scale the workload does not need. Cost is not the issue: the smallest Spanner instance is about $80 a month. If the databases move to Google Cloud, Cloud SQL for SQL Server is the move. Spanner is reopened on named triggers. | [06](06-database-engine-decision.md) |

## Principles

- **S1. A design issue is fixed where the stress shows it, never hidden behind a limit.** Limits are declarations: an
  operation declares its budgets in the host's catalogue, and a publication changes them, never a redeploy. An operation
  that declares no bound has none.
- **S2. Admit before evaluating.** A declared admission step resolves the operation and the caller from the request line
  and headers, and checks the declared length against the operation's budget. No body is parsed, sent, digested or
  evaluated before that. For a refused request the facade reads none of the body.
- **S3. Bulk bytes move once, by reference.** For an admitted request, the facade streams the body to storage as it
  arrives and gives the ingress its reference. Larger content goes to object storage directly, by a signed resumable
  upload. Request kernels evaluate meaning, not payload.
- **S4. A request costs milliseconds.** The ingress stays declared, and evaluating it is cheap:
  - fewer cells on the hot path;
  - each value digested once;
  - sessions cached for their recheck interval;
  - every runtime held to a declared memory bound.
- **S5. Send only what changed, and only what was asked:** delta publication, pages, compression, and caching of
  immutable content by digest.
- **S6. Every tier scales by replicas, and no replica holds state another needs.** This is direction 13 and
  [features/README.md](../../features/README.md) Q5.
- **S7. Capacity follows load.** A floor is sized by the availability objective, signals add and remove the rest, and
  queue-driven tiers scale to zero.
- **S8. The database does transactional work.** No per-request writes, short transactions, and no bulk documents in
  transactional tables. The engine changes only on evidence.
- **S9. A scale claim stands on the declared load test and a ledger observation.** A replay is a diagnostic
  ([host-sla.md §1](../sla/host-sla.md)).

**Who decides what.** The facade stays a facade:

| Decision | Declared | Carried by |
| --- | --- | --- |
| refuse for size (`413`) | the operation's `maxRequestBytes`, compared with `Content-Length` by the declared admission step | the facade, which writes the answer and reads no body |
| refuse for the caller (`401`) | the declared admission step | the facade |
| compress | the answer marks what is compressible | the facade or the edge |
| queue by class | the operation's declared class | the facade's queues |
| scale | the classes' objectives and the metrics they name | the HPA, in deployment configuration |
| drain | the longest declared request bound | the backend policy, in deployment configuration |

## The roadmap

Each stage depends on the ones before it, except that stages 1, 2 and 3 can run side by side.

| Stage | Work | Repositories | Exit criterion |
| --- | --- | --- | --- |
| **0. Measure** | The declared load test, extending `@slo:pod-resources`. GC, kernel and per-cell counters. A declared read of table sizes. The SLO catalogue moved to the GKE origin with the classes of [03](03-service-level-objectives.md) | sfx-api | A ledger observation of classes L1–L3, R, C and E at three loads: today's busiest hour, ten times it, and the modelled 10K mix per Pod. The 9.8 MB request's CPU and RSS on staging attributed to cells, digests, GC and the rest, for at least 80% of each |
| **1. Admit before evaluating** | Per-operation service declarations in the host's catalogue. The declared admission step from the request's head. The facade reading no body for a refusal and streaming an admitted one to storage. The governed lane extended to identity, then identify sending only the session digest. `prepare` parsing no body it does not need | sfx-api, sfx-dal | An unauthenticated 10 MB request refused `401` having read none of its body, in no more time than a request without one. An over-budget request answered `413`, naming its operation's bound, having read none of its body |
| **2. A request costs milliseconds** | Fewer cells on the hot path. Each value digested once and cloned on write. Request-path testimony sampled, and kept whole when sampled. Sessions cached, with `last_seen_at` written once an interval. A memory limit for every Pod and a declared GC bound for every role | SDA, sfx-api, sfx-dal | Under the load test: a cached read at p50 ≤ 50 ms server time and ≤ 40 ms CPU, one identity resolution per session per interval, and every role within its memory bound |
| **3. Bytes by reference** | Delta publication. Uploads to Cloud Storage by signed resumable URL. Run outputs and recordings in Cloud Storage. Paged lists with `ETag`, compression, and the trace route passing its cursor | sfx-api, sfx-platform, sfx-dal | A publication adding one capability carries only its new documents and the candidate: about 42 KB at generation 27's size, not 399 KB. No answer larger than its operation's declared `maxAnswerBytes`; streams page by cursor. An admitted 10 MB upload completes within its declared timeout, every kernel within its memory bound |
| **4. Stateless replicas** | A shared run registry, queues and stream cursors, and a shared channel sequence. The vault on shared persistent `/home`, copied across, with its key record written only when absent and one writer role. Rolling deploys, PDB and draining. The Gateway API | sfx-api | Q5 and direction 13: two ready Pods on different nodes, either serving any run and its stream, with both writers' vault updates preserved. A rollout under load with no failed request. Classes A and S observed |
| **5. Database** | Short transactions and no lock spanning a run. The advisor indexes as governed changes. The estate on vCore. Identity's ceiling raised, auto-pause off and retention declared. A connection budget | sfx-dal, SDA, sfx-api | Under the load test's 10K mix: no lock time-out, and database CPU and log write under 70% at p95. Identity under 80% of its cap with a declared retention |
| **6. Elastic tiers** | Request, worker and singleton tiers. HPA on kernel in-flight and run-queue depth. Scale to zero on GKE 1.37 | sfx-api | The modelled 10K mix meets every class under the load test. After an hour with no traffic, the cluster runs only the floor: about $280–340 a month of compute and storage at list prices |

**Features owed.** Each is written before its stage is built, in the repository that owns the behaviour:

- **Stage 0:** the load test (already owed by `@slo:pod-resources`); the table-size read.
- **Stage 1:**
  - operation service declarations: class, budgets, timeout, concurrency;
  - head admission;
  - the governed lane for identity;
  - identify by digest (sfx-dal).
- **Stage 2:** the hot path's cells, digest-once and sampled request testimony (SDA); the session cache and
  session-activity interval; memory bounds per role.
- **Stage 3:** delta publication (with sfx-platform's catalogue page); uploads, outputs and recordings by reference;
  paged and cacheable reads.
- **Stage 4:** the shared run registry and streams; the vault on shared persistent storage; rolling deploys and the
  Gateway.
- **Stage 5:** governed index, retention and transaction-scope changes; tier changes recorded as deploys.
- **Stage 6:** the elastic tiers.

The not-built scenario "A request of many megabytes is answered within the kernel's timeout and the Pod's memory"
([host-facade.feature](../../features/host-facade.feature)) is carried by stage 1 and stage 3. Stage 1 refuses or admits
a large request from its head. Stage 3 completes an admitted large body within its timeout and memory.

## What does not change

- `host/serve.py` stays a facade. It holds connections and bytes and does what the declared capabilities answer.
- The host's capabilities stay in the image's bootstrap bundle and the Cloud Storage catalogue. Nothing of the host goes
  into the estate (directions 3 and 14–20).
- SQL changes go only through the catalogue's declared, governed writers. Identity joins that lane before its first
  change.
- The credential vault stays on persistent storage under `/home`. `vault.json` is written at start only when absent.
- Restarts are announced, because in-flight runs are lost until stage 4.

## The records

- [01 — What the load stress found](01-load-stress-discovery.md): question 2
- [02 — Data in motion](02-data-in-motion.md): question 1
- [03 — Service level objectives at 10K simultaneous users](03-service-level-objectives.md): question 3
- [04 — The platform: GCP, GKE and Kubernetes](04-platform.md): questions 4 and 5
- [05 — The databases](05-database.md): question 6
- [06 — Why not Spanner](06-database-engine-decision.md): question 7
- [evidence/](evidence/): the measurements and reads behind them, as data
