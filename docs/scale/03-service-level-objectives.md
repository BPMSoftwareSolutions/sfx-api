# Service level objectives at 10K simultaneous users

**Status:** strategy, 2026-12-09. Answers question 3 of [the strategy](README.md). Every new target here is
**proposed**: no measurement stands behind it yet, so it is the owner's to confirm
([features/README.md, Service levels](../../features/README.md#service-levels)). The declared load test sets the final
values (stage 0). The governing catalogue, [slo-catalogue.json](../sla/slo-catalogue.json), changes with that test's
feature: version bump, snapshot and scenarios together.

## Where we are

Staging over 96 hours, 2026-12-05 to 2026-12-09, 35,210 requests. Latency is measured at the load balancer and includes
transfer ([staging-traffic](evidence/staging-traffic-2026-12-05-to-09.json)).

| Class | Share | p50 | p95 | p99 |
| --- | --- | --- | --- | --- |
| Session read (`GET /sfx/v1/session`) | 55.5% | 1.21 s | 3.22 s | 6.67 s |
| Run read-back (output, graph, events, state) | 25.5% | 1.71 s | 4.79 s | 10.19 s |
| Interactive reads (circuits, details, catalogue, ontology) | 7.8% | 3.76 s | 18.24 s | 30.02 s |
| Run admission (`POST /sfx/v1/runs`) | 2.4% | 1.99 s | 6.53 s | 198.13 s* |
| Run stream (open to close) | 1.8% | 5.91 s | 91.30 s | 200.79 s |
| Sign-in (`POST /sfx/v1/session`) | 0.1% | about 1.5 s | | |

\* The 198 s tail is revision 12's line-reader hang, fixed in revision 13
([host-facade.feature](../../features/host-facade.feature)).

- **Volume.** A mean of 366 requests an hour; the busiest hour had 1,913, about half a request per second.
- **Availability.** 32,887 of the 33,296 non-scanner requests that got a status (three got none) were answered without
  a host-attributed failure: **98.77%**.
  On 2026-12-06 it was 95.81%, mostly `failed_to_pick_backend` 502s while the Recreate strategy swapped the only Pod.
  The cluster holds 11 ReplicaSets from those four days.
- **Contention.** Requests that overlapped another were slower: session reads p50 1.17 s alone against 1.69 s
  overlapped, p99 3.06 s against 12.05 s; interactive reads p50 1.75 s against 4.49 s. At half a request per second,
  requests already queue for the Pod's four serial request kernels.
- **Governance lags the platform.** The catalogue still governs the App Service origin
  (`governedEnvironment.apiOrigin` is `https://sfx-api-test.azurewebsites.net`). The GKE origin
  `https://api-staging.sidefx.io` is not yet the governed one.

## What 10K simultaneous users means

A simultaneous user is a signed-in session with a screen open. The model below is an estimate, and the load test
replaces its assumptions with a measured mix.

| Assumption (proposed) | Value |
| --- | --- |
| Interactive requests per active user | 3 a minute: reads and commands |
| Peak to mean | 2 |
| Builders | 1 user in 5, each running a capability every 5 minutes |
| Mean run time | about 20 s (staging run streams: p50 5.9 s, p95 91 s) |

| Derived | Arithmetic | Result |
| --- | --- | --- |
| Requests per second | 10,000 × 3 / 60, peak × 2 | 500 mean, **1,000 peak** |
| Runs admitted | 2,000 builders / 5 min | 400 a minute, about 6.7 a second |
| Runs executing at once | 6.7/s × 20 s (Little's law) | about **130** |
| Open run streams | one per executing run | about 130, plus channel subscribers |

**At today's cost per request it cannot work.** A 250-byte request costs about 1.5 s and 1.8 CPU-seconds
([01](01-load-stress-discovery.md#the-replay)).

- 1,000 requests a second × 1.5 s is 1,500 requests in flight. That is 375 Pods of four serial request kernels.
- 1,000 × 1.8 CPU-seconds is about 1,800 vCPU. At Autopilot's us-east4 price, with 2 GiB per vCPU, that is roughly
  $110 an hour, $90 of it for CPU ([04](04-platform.md)).
- Each signed-in request also writes its session row in the identity database
  ([05](05-database.md#what-will-not-scale)). That makes 1,000 writes a second on a database capped at one vCore.

**The design target follows from the model.** A cached read should cost at most 50 ms of server time and 20–40 ms of
CPU. That is about 30 times less server time and 45–90 times less CPU than today. How much of today's cost lies in the
cells, and how much elsewhere, is measured first (stage 0; [01](01-load-stress-discovery.md#the-replay)). The target
gives:

- about 20–40 vCPU at peak for the request tier;
- about 50 requests in flight;
- session resolution cached in the host, so the identity database sees about one resolution per session a minute
  rather than one per request.

## The objectives: classes, not capabilities

A small fixed set of classes carries the objectives. Each capability declares which class it belongs to, so adding
features and capabilities adds declarations, not objectives.

| Class | SLI and where it is measured | Objective (proposed) | Window |
| --- | --- | --- | --- |
| **A. Availability** | non-scanner requests answered without a host-attributed failure, at the load balancer | 99.9%. It needs two or more Pods across zones and rolling deploys (Autopilot's Pod SLA covers only multi-zone Pods) | 30 days; budget 43 min |
| **L1. Session and cached reads** | server time | p95 ≤ 100 ms, p99 ≤ 300 ms | 30 days |
| **L2. Interactive reads** (first page of a list, details, run read-back) | server time | p95 ≤ 500 ms, p99 ≤ 1.5 s | 30 days |
| **L3. Commands and run admission** | server time to `202`/`200` | p95 ≤ 1 s | 30 days |
| **R. Run completion** | admission to output, by the capability's declared run class | interactive p95 ≤ 10 s; standard p95 ≤ 2 min; batch within its declared timeout | 30 days |
| **S. Streams** | first event after admission; event lag; resume | first event p95 ≤ 1 s; lag p95 ≤ 2 s; a reconnect on any replica resumes from its cursor with no gap | 30 days |
| **P. Publication and activation** | candidate stored and verified; activation seen by every replica | verified p95 ≤ 60 s for a delta; seen within the declared refresh (10 s) and stale bound (60 s) | 90 days |
| **C. Capacity**, internal; it drives autoscaling | request-kernel wait, run-queue wait, memory per role, refusals | kernel wait p95 ≤ 50 ms; zero `REQUEST_KERNEL_BUSY` under the load model; run-queue wait p95 ≤ 5 s; each role within its declared memory bound | continuous |
| **E. Explicit failure** | as today | every refusal names its cause | 30 days |

**Error budget policy (proposed).** When a class has burned half its 30-day budget within 7 days, changes that touch that
class wait until the cause is recorded in the ledger ([change-admission.md](../sla/change-admission.md)).

## How a capability joins a class

Each operation in the host's catalogue declares its service: its class, its budgets and its bounds. The host's catalogue
is the image's bootstrap bundle plus the active catalogue in Cloud Storage, with the interface that routes to them.
Operations that read the estate, such as `GET /sfx/v1/circuits`, are host operations, so their declarations live there
too. Nothing is declared into the estate (directions 3 and 20).

The declared ingress enforces the declaration, and the facade writes what the ingress answers. A publication changes the
declaration without a redeploy, as the owner directed for limits. This is the illustrative shape, with example values;
its feature decides the real one:

```json
"service": {
  "class": "interactive-read",
  "maxRequestBytes": 65536,
  "maxAnswerBytes": 1048576,
  "page": { "limit": 100 },
  "timeoutSeconds": 10,
  "concurrency": { "perCaller": 4 },
  "cacheSeconds": 30,
  "runClass": null
}
```

The declaration is used in four ways:

- **Budgets.** The ingress checks `maxRequestBytes` against `Content-Length` from the request's head and answers `413`,
  naming the operation and its bound. The facade writes that answer and reads no body. An operation that declares no
  bound has none: the transport bounds nothing (directions 24 and 25).
- **Answers.** An answer larger than `maxAnswerBytes` must page or go by reference.
- **Queues and metrics.** The class is declared, and the facade carries the queues and metrics it names, labelled with
  the capability.
- **Publication.** A publication of the host's catalogue refuses a capability that declares no class, so a capability
  without one fails closed.

The existing per-operation `cache.ttlMilliseconds` blocks ([sej/serve-api-request.sej.json](../../sej/serve-api-request.sej.json))
are the precedent: a declared operation already states its own read cache.

## What changes in the catalogue, entry by entry

| Entry | Today | Change (proposed, with the load test's feature) |
| --- | --- | --- |
| `governedEnvironment` | App Service origin | `https://api-staging.sidefx.io` on GKE |
| `api-availability` | derived 99.5%, by probe | keep the probe; add class A at the load balancer, 99.9% once two Pods serve |
| `explicit-failure` | derived | keep, as class E |
| `release-integrity` | derived | keep; add "no failed request during a rollout" once rollouts are rolling |
| `frontdoor-warm-latency` | stated on App Service | restate on GKE as class L1 |
| `frontdoor-tail-explained` | proposed | keep; testimony explains a tail where it is sampled |
| `warm-definitions` | stated | keep |
| `request-answer-bound` | 230 s, App Service's bound | replace with each operation's declared `timeoutSeconds`; the request kernel's 195 s and 198 s bounds are host configuration today (`answerTimeoutMs`, [sfx-api.config.json](../../sfx-api.config.json)) and move into those declarations |
| `no-kernel-start-on-request` | stated | keep |
| `abandoned-request-release` | proposed; open as features/README.md Q2 | mostly settled by stage 1, because refusals cost no evaluation; it stays open for long admitted requests |
| `session-setup` | 0.34 s until SDA KV-001 | fold into L1: no per-envelope session setup on the hot path |
| `dispatched-request-latency` | unset | becomes L2 and L3, per class |
| `sign-in-refused-latency` | stated | keep |
| `sign-in-latency` | unset | set from the load test, in L3 |
| `run-event-delivery`, `session-recheck`, `channel-batch`, `trace-chunk`, `drawing-poll` | stated limits | keep |
| `channel-retention` | 20,000 frames or 32 MiB per replica | a declared retention shared by every replica; replay bounded by the subscriber's cursor |
| `run-events-bound` | stated | keep; events retained as chunks in object storage |
| `run-capacity` | 2 executing and 64 waiting per Pod | per worker tier, scaled by queue depth; the bound is declared capacity, not one Pod |
| `plan-memory` | App Service plan at most 64% | retire; replace with a declared memory bound per role and class C headroom |

## The load test that proves them

The load test starts from the not-built `@slo:pod-resources` scenario of
[host-facade.feature](../../features/host-facade.feature). That scenario sets a Pod's CPU and memory from a
representative mix with every kernel warm. It is a declared capability, not a script
([host-sla.md §4](../sla/host-sla.md), "Measurement is declared"), and its feature is owed.

That feature would extend the scenario. These are proposed additions:

- it runs at three loads: today's busiest hour, ten times it, and the modelled 10K mix per Pod;
- it records each class's SLI that one deployment can show, kernel-pool and run-queue wait, and per role the GC heap,
  RSS, CPU and per-cell time;
- from these it sets each role's Pod requests and limits and the autoscaling targets.

Classes A and S need two Pods and shared state (stage 4), and class P needs its 90-day window, so they are observed once
those exist. Each run is one ledger observation. Until the test has run, every number above stays proposed.
