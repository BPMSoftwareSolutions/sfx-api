# The platform: GCP, GKE and Kubernetes

**Status:** record and strategy, 2026-12-09. Answers questions 4 and 5 of [the strategy](README.md). Google Cloud facts
were read from Google's documentation and price pages on 2026-12-09. Prices are us-east4 list prices. Cluster facts come
from read-only `kubectl` and `gcloud` on 2026-12-09.

## Are we using the platform effectively?

Partly. The platform is the right one, but the workload is not shaped to use it.

Autopilot bills each Pod per second for what it requests. It provisions nodes itself, and on this cluster it already
runs Managed Prometheus and the Filestore and Cloud Storage FUSE drivers. Little of that serves the API today:

| Aspect | Today | Evidence | Consequence |
| --- | --- | --- | --- |
| Replicas | one Pod, strategy `Recreate` | [staging.yaml:19-20](../../deploy/gke/staging.yaml) | every rollout is an outage of about 2 min ([README.md:31](../../deploy/gke/README.md)); 2026-12-06 availability 95.81% |
| Durable volume | a 20 GiB `ReadWriteOnce` regional disk at `/home` | [staging.yaml:7-13](../../deploy/gke/staging.yaml) | it attaches to one node, so a second Pod cannot mount it |
| Zones | endpoint groups in three zones, one endpoint | backend service `k8s1-807533b0-…` | Autopilot's 99.9% Pod SLA covers only Pods spread over two or more zones |
| Autoscaling and disruption | no HPA, PDB, VPA, LimitRange or ResourceQuota in `sfx-api` | `kubectl get` | nothing adds capacity, and nothing protects the one Pod |
| Pod shape | one 4 vCPU / 8 GiB container runs 19 kernel processes of every role | [sfx-api.config.json](../../sfx-api.config.json), [profile.py:49](../../deploy/gke/profile.py) | scaling any role scales all of them |
| Memory bound | requests 8 GiB, **no limit** | the Pod spec | each of the 13 C# kernels sizes its GC against the node ([01](01-load-stress-discovery.md#the-growth-factors)) |
| Process-local state | runs, queues, streams, channel positions, the facts queue and the drawings cursor live in the facade's memory | [host/serve.py](../../host/serve.py): 383-400, 550-606, 702-811, 823-860 | a follow-up request on another replica cannot find its run (direction 13) |
| Ingress | GKE Ingress (classic Application Load Balancer), `timeoutSec` 3600, draining 0, no affinity, CDN off | backend service | GKE Ingress is in maintenance mode, and traffic-based autoscaling needs the Gateway API |
| Version | GKE 1.36.4, Regular channel; 1.37.1 is offered | `gcloud container clusters describe` | native HPA scale-to-zero needs 1.37 |
| Database path | Azure SQL in eastus through Cloud NAT `136.70.73.181` | [README.md](../../README.md) | every request crosses clouds twice ([05](05-database.md)) |

The cost today: the Pod's requests come to **$0.248 an hour, about $181 a month**. On top come the forwarding rule (about
$18 a month), Cloud NAT (a few dollars a month plus $0.045 per GiB processed) and the disk. The cluster fee is covered by
GKE's free tier.

## The target topology

```mermaid
flowchart LR
  C[Browsers, desktop, CLI] --> G[Gateway API: global external ALB<br/>compression, Cloud CDN for digest-addressed content,<br/>Cloud Armor abuse rules]
  G --> R[Request tier<br/>facade + C# request kernels<br/>stateless, 2+ Pods across zones, HPA]
  R --> S[(Shared state<br/>run registry, queues, stream cursors,<br/>channel sequence)]
  R --> O[(Cloud Storage<br/>catalogue, uploads, outputs,<br/>traces, retained runs)]
  S --> W[Worker tiers, one per language<br/>C# floor 1; Node, Python, Java from zero<br/>HPA on queue depth]
  W --> O
  R --> V[(Persistent /home on Filestore<br/>the credential vault, one writer role)]
  W --> V
  S --> B[Singleton roles<br/>publisher, governed lane, drawings,<br/>bookkeeping, facts, channel]
  R --> D[(Azure SQL<br/>estate, identity)]
  W --> D
  B --> D
```

| Tier | Holds | Scales on | Floor |
| --- | --- | --- | --- |
| **Request** | the facade and C# request kernels only | request-kernel in-flight ratio exported to Managed Prometheus, or load balancer requests per second through the Gateway | 2 Pods in different zones |
| **Workers** | one Deployment per language | run-queue depth (an external metric) | C# 1; Node, Python and Java 0 on GKE 1.37 |
| **Singleton roles** | publisher, governed lane, drawings, bookkeeping, facts, the channel sequencer | none: one replica, leader-elected if it must survive a zone | 1 |
| **Shared state** | run registry, queues, stream cursors, channel positions | managed | Memorystore (Valkey) or Firestore; the stage 4 feature decides between them |
| **Objects** | catalogue, uploads, outputs, traces, retained runs | managed | Cloud Storage, already used for the catalogue |
| **Vault** | `/home`, with `vault.json` and its key record | Filestore zonal or regional, mounted read-write by every Pod that releases credentials | 100 GiB |

How each tier behaves:

- **Every Pod declares a memory limit** equal to its request, and its role's GC bound is declared in its kernel-host
  configuration. Heap then follows need, and an overrun fails one Pod, not the node.
- **Rollouts are rolling.** `maxUnavailable: 0`, a PodDisruptionBudget of `minAvailable: 1`, the existing readiness
  check (every kernel admitted the bundle), and connection draining at least as long as the longest declared request
  bound.
- **Streams resume anywhere.** A stream ends when its connection does, and the Application Load Balancer ends
  responses at the backend timeout. A client therefore reconnects with its cursor (`Last-Event-ID` or `after`, as today)
  and resumes on whichever replica answers. That needs the shared registry.
- **Worker rollouts drain.** A worker stops taking runs and finishes the runs it holds, because a begun envelope is
  never delivered again ([host-facade.feature](../../features/host-facade.feature)). GKE-initiated evictions allow up
  to 1 hour for node upgrades and 10 minutes for scale-down. Runs longer than that need
  `cluster-autoscaler.kubernetes.io/safe-to-evict: "false"`, which protects a Pod for up to 7 days.
- **Spot Pods** cost about 70% less. They suit only capabilities that declare themselves restartable, since Spot gives
  15 s of notice and falls outside the SLA.

## Autoscaling to 10K users without paying for idle

Mostly yes. Autopilot bills Pod requests per second, so a Pod that is removed costs nothing.

- **The request tier scales with load.** The HPA recalculates about every 15 s and, by default, adds at most the larger
  of 100% or 4 Pods each period.
- **Queue-driven tiers scale to zero.** On GKE 1.37, HPA `minReplicas: 0` wakes on an External or Object metric, so a
  worker language nobody uses costs nothing.
- **The request tier cannot scale to zero.** GKE's scale-to-zero has no HTTP activator to hold a first request while a
  Pod starts, and a new node takes 80–120 s. The request tier keeps a floor, and the floor is what the availability
  objective costs.

**The floor (estimate, list prices):**

| Item | Size | Per month |
| --- | --- | --- |
| Request tier | 2 Pods × (1 vCPU, 2 GiB); the load test sets the size | about $89 |
| C# worker | 1 Pod × (1 vCPU, 2 GiB) | about $45 |
| Singleton roles | 1 Pod × (1 vCPU, 2 GiB) | about $45 |
| Filestore for `/home` | zonal 100 GiB at 2,000 IOPS (regional: about $137) | about $73 |
| Forwarding rule and NAT | | about $25 plus traffic |
| Cluster fee | covered by GKE's free tier | $0 |
| **Total** | | **about $280–340** |

Today the single Pod alone costs about $181 a month, with no redundancy. The floor buys two zones and rolling deploys.
The databases come on top ([05](05-database.md)).

**At the 10K peak, cost follows the cost of a request** ([03](03-service-level-objectives.md#what-10k-simultaneous-users-means)):

- At today's 1.8 CPU-seconds per request, 1,000 requests a second need about 1,800 vCPU, roughly $90 an hour for CPU
  alone. No autoscaler fixes that.
- At stage 2's target of 20–40 ms of CPU per request, the request tier needs about 30 vCPU (about $2 an hour).
- About 130 concurrent runs at half a vCPU and 1 GiB each need about 65 vCPU (about $4 an hour).
- Between peaks the cost falls back to the floor.

**Headroom.** A burst that outruns the floor waits for nodes, which take 80–120 s on Autopilot. The container-optimized
compute platform often places new Pods without booting a node. For known peaks, scheduled scaling is in preview on
1.37.2. Placeholder Pods are billed on Autopilot, so they are worth it only if the load test shows bursts that the HPA
target alone cannot absorb.

**Committed use discounts** (28% for one year, 46% for three) fit only the always-on floor: they are charged whether used
or not.

**Cloud Run** scales to zero and takes up to 1,000 concurrent requests per instance. It does not suit the request tier
now:

- Kernels admit their bundle at start.
- Cloud NAT adds 30 s or more to cold starts.
- A busy 4 vCPU / 8 GiB instance costs $0.418 an hour, against $0.245 on Autopilot.

Revisit it for stateless endpoints that need no kernel.

## What stays as it is

- **The facade holds connections and buffers and decides nothing.** Every limit above is a declaration in the catalogue.
- **The host's capabilities stay where they are:** the bootstrap bundle in the image and the catalogue in Cloud Storage
  (directions 14–20). Nothing of the host goes into the estate.
- **The vault stays on persistent storage under `/home`.**
  - It is written only when absent at start ([deploy/start.sh:21-28](../../deploy/start.sh)).
  - With a shared `/home`, credential writes go through one writer role. That meets features/README.md Q5's first
    condition: concurrent vault updates preserve both writers.
  - The key record and keyring come from the deployment's secret at each start (start.sh:11-37). Every replica can
    unlock the vault, but replicas must not race to rewrite the shared key record. It is written only when absent.
- **Restarts are announced until stage 4.** A rollout loses in-flight runs today.
- **The estate is reached only through declared capabilities.**

## What this asks of the design

Stage 4 is the shared registry, the vault on shared persistent storage, rolling deploys and the Gateway. Stage 5 is the
elastic tiers and the version upgrade. Direction 13 and Q5 already set the exit criteria: two ready Pods on different
nodes, either of which can serve live and ended runs and their streams, with the vault's writers preserved
([features/README.md](../../features/README.md)). Each stage gets its feature first.
