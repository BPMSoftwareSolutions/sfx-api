# What the load stress found

**Status:** record, 2026-12-09. Answers question 2 of [the strategy](README.md): what grew one request kernel to 5.3 GB.

## What happened on staging

On 2026-12-09 at 16:26:45 UTC, revision 13 (image `sha256:56f3b033…`, [deploy/gke/README.md](../../deploy/gke/README.md))
received one unauthenticated `POST /sfx/v1/runs` of 9,843,303 bytes. Its body was 42 capability documents and a
3,774,872-character string of `é—`. The API answered `401 CALLER_REQUIRED`, which is correct. While it worked, the
request kernel holding it rose to 5.3 GB resident, then fell back to 1.3 GB
([host-facade.feature](../../features/host-facade.feature), "A request of many megabytes…").

| Source | What it shows |
| --- | --- |
| Load balancer log, 16:26:47.51Z | status 401, latency 188.5 s (188.7 s at the client), request 9,843,527 bytes, response 268 bytes |
| Container CPU of `api`, cores per minute | 16:25 1.61 · 16:26 0.45 · 16:27 0.27 · 16:28 1.34 · 16:29 1.07 · 16:30 1.07 · 16:31 0.37 |
| Pod spec | requests 4 vCPU and 8 GiB, and sets **no memory limit**. Its node had about 28 GiB |

The load balancer's latency includes the upload. A 406,100-byte probe went just before, at 16:26:42, and the 1.61 cores
at 16:25 came before either probe. From 16:26 the container ran near its idle level of about 0.3–0.45 cores while the
body arrived. Then, for about three minutes, it ran about one core above idle. That is some 150 CPU-seconds of container
CPU above idle, and by inference most of it was the request kernel's.

Evidence: [staging-traffic](evidence/staging-traffic-2026-12-05-to-09.json) and
[ingress-replay](evidence/ingress-replay-2026-12-09.json) (`staging`).

## The replay

The same request, and parts of it, were replayed offline through the revision 13 image. One resident C# kernel served
`serve-http-request` envelopes as the facade builds them, and every run answered what staging answered. The container
had a 6 GiB memory limit. This is a diagnostic, not governed evidence ([host-sla.md §1](../sla/host-sla.md)). The method
and every run are in [ingress-replay-2026-12-09.json](evidence/ingress-replay-2026-12-09.json).

| Request | Setting | Time | Kernel CPU | RSS before → peak |
| --- | --- | --- | --- | --- |
| a 250-byte request, warm (63 requests) | — | p50 1.48 s (p10 0.78 s) | p50 1.84 s | — |
| the staging body without its pad (406,123 bytes) | — | 1.35 s | 1.78 s | 235 → 306 MiB |
| the staging body, pad cut to 4 MiB | — | 5.53 s | 7.13 s | 252 → 505 MiB |
| **the exact staging body (9,843,303 bytes)** | 4 CPUs | **11.00 s** | 12.50 s | 251 → **1,329 MiB** |
| the exact staging body | 1 CPU | 15.55 s | 15.48 s | 243 → 1,188 MiB |
| the exact staging body | heap capped at 1 GiB | 12.69 s | 14.25 s | 254 → 875 MiB |
| the exact staging body | heap capped at 512 MiB | 15.77 s | 17.00 s | 249 → **412 MiB** |
| the exact staging body | `GCConserveMemory=7` | 11.12 s | 13.63 s | 222 → 590 MiB |
| the exact staging body | server GC | 10.23 s | 12.51 s | 294 → 900 MiB |
| the exact staging body | after 20 publication-sized requests | 10.44 s | 10.76 s | 319 → 1,397 MiB |

An earlier run under the 512 MiB cap ended its envelope after 1.34 s with no HTTP answer, and the kernel then served the
next requests. The request therefore needs about half a gibibyte of live heap, roughly 50 bytes per body byte.

The 250-byte request's 1.48 s is the whole envelope on this path, not the cells alone. On 2026-11-03 the record put cell
execution, testimony included, at about 145 ms per warm envelope, and the facade's warm p50 on WSL at 0.78 s
([features/README.md](../../features/README.md), SDA `9926177`). Since then the ingress has gained cells: identify
through the SQL reader, carry, and the catalogue. How today's 1.5 s divides between cells, testimony and the rest is not
yet measured; stage 0 measures it.

## Where the work goes

The body is carried as a value through a graph of testified cells. Kernel source below is SDA `87fb0734`, the deployed
kernels, under `languages/csharp/src`.

1. **Every request runs about 146 cells.** A 250-byte request's answer holds 146 cell testimonies (265,521 bytes) and
   145 edge testimonies (186,407 bytes); the whole answer is 455,286 bytes. A 1 MiB request's answer is the same size,
   because testimony carries digests, not values
   ([request-answer-testimony](evidence/request-answer-testimony-2026-12-09.json)). The facade reads only
   `outcome.result.outcome` from it ([host/serve.py:960](../../host/serve.py)).
2. **Every digest re-serializes the whole value.** Each cell testifies an `inputDigest` and an `outcomeDigest`, and each
   edge a `sourceOutcomeDigest`. `CanonicalJsonDigest.Sha256` writes the whole value as canonical JSON into a growing
   buffer and hashes it, and it caches nothing per value (`ScenarioKernel.Adapters/Graph/CanonicalJsonDigest.cs:19-54`).
   The scheduler calls it at `SemanticExecutionGraphScheduler.cs:445,450,515,1417`, through the wrapper at `:1890`.
3. **Every hand-off deep-clones.** The scheduler clones a cell's input and outcome where it enters, passes and admits
   them (`SemanticExecutionGraphScheduler.cs:294,391,410,413,428,473,500,1491,1500,1507-1508,1525,1538`). It also
   serializes payloads to strings to size them: settlement outcomes at `:1289-1298`, observed shapes at `:1322-1329`.
4. **The body rides most of the graph.**
   - In serve-http-request it is in `read`, `ingress`, `prepare`, `frontdoor` and `shape`.
   - In the nested serve-api-request it is in `identify-prepare`, `identify`, `identify-lift`, `carry` and `resolve`.

   Each of these has scenario, operation, provider and physical cells that repeat the value. Estimate (inference): 40–75
   of the 146 cells, and as many edges.
5. **Every string body is parsed, sign-in or not.** The `prepare` expression's `let` binds
   `parsed = try-parse-json(body)`. `EvaluateLet` evaluates every binding eagerly
   (`SemanticTransformationEngine.cs:314-320`; [declarations/07-serve-http-request.dsl](../../declarations/07-serve-http-request.dsl),
   `serve-http-request-prepare`). So every string body is parsed, though only sign-in uses the result.
6. **The body goes to the identity database and back.** `serve-identify-prepare` sends `{request, caller}` to
   `EXEC [identity].resolve_api_session @input = @input` on every request
   ([sej/serve-api-request.sej.json:5-52](../../sej/serve-api-request.sej.json)). The procedure reads only
   `$.caller.sessionDigest`, and it returns `JSON_QUERY(@input,'$.request')` whole (sfx-dal
   `identity/sql/migrations/010-api-session-digest-base64.commit.sql:24,41-45`). `serve-identify-lift` parses what
   comes back.
7. **The caller is refused last.** `CALLER_REQUIRED` is decided in `serve-resolve-request`, after identify and carry
   ([sej/serve-api-request.sej.json:2051](../../sej/serve-api-request.sej.json)).

No step grows faster than the body. The cost is linear and multiplied: the body's bytes, times the cells that carry it,
times a serialization, a hash and a clone at each. No limit refuses the 9.8 MB string either. The transformation limits
(`stringLength` 262144) belong to `SemanticTransformationProgram` (`SemanticTransformationProgram.cs:13,115-143`), which
this path does not use (`ProjectedConsumerPlatform.cs:462-467`).

## The growth factors

By the replay's measure, the work in 5.3 GB was about half a gibibyte. The rest, about 4.8 GB, was by inference garbage
the collector had not yet returned. That part is not measured on staging: the replay always ran under a memory limit,
and staging's gap to it stays open until stage 0.

| Factor | What it contributes | Evidence |
| --- | --- | --- |
| **The garbage collector sized against the node** (inference for staging). The Pod sets no memory limit, so each of its 13 C# kernels sizes its GC against the node's memory, not against a bound of its own. | RSS shows the collector's budget, not the need. In the replay, a 512 MiB cap held the same request at a 412 MiB peak, and `GCConserveMemory=7` at 590 MiB. | Pod spec; replay |
| **Fan-out of the value.** The body is serialized, hashed and cloned once per carrying cell and edge, about 40–75 of each. | A live heap of about 50 bytes per body byte. Peak RSS about 140 bytes per body byte (115 over the starting RSS) under the replay's 6 GiB limit. | code 1–4; replay |
| **Representation.** One JSON line is parsed into nodes. A string read becomes UTF-16 (2 bytes a character). `prepare` and `identify-lift` each parse the body again. | Copies in several forms at once. | code 5–6 |
| **The round trip through SQL.** The whole request goes to Azure SQL as `nvarchar(max)` and comes back. | Body-sized cross-cloud traffic, twice per request, and SQL JSON work. | code 6 |
| **A fixed cost per request.** About 146 cells and about 455 KB of testimony per answer. | About 1.5 s and 1.8 CPU-seconds for a 250-byte request in the replay. Staging answers `GET /sfx/v1/session` at p50 1.21 s. The cells' share is not yet measured (above). | replay; staging traffic |
| **Staging's environment.** Staging spent about 150 CPU-seconds where the replay spent 12–16. | About 10× the CPU and 4× the RSS. Neither one CPU, nor heap age, nor GC mode, nor a heap cap reproduced it. Candidates (inference): node-sized heap growth paging in about 5 GB of fresh memory, contention with the Pod's 18 other kernel processes, and the node's CPU class. | replay; CPU per minute |

## What it shows about the design

None of this is a fault in the bytes. A limit in the transport would hide all of it, and the owner ruled one out
([README.md](README.md#why-this-exists)).

- **D1. The ingress evaluates before it admits.** An unauthenticated 9.8 MB request runs ingress, a parse, a database
  round trip, carry and resolve before its 401. Nothing can refuse it from its head. (S2)
- **D2. Bulk bytes are semantic values.** The graph carries and testifies payload that no cell needs to understand.
  (S3)
- **D3. The identity database receives every request,** where it needs only the session digest. (S8)
- **D4. Request kernels are serial and few.** Each serves one envelope at a time, and the Pod has four
  ([deploy/gke/profile.py:49](../../deploy/gke/profile.py)). One three-minute request holds a quarter of the API. At
  half a request per second, overlapped requests already wait: `GET /sfx/v1/session` p99 goes from 3.06 s alone to
  12.05 s overlapped. (S4, S6)
- **D5. Memory is bounded by nothing.** No container limit and no per-role bound, so 13 runtimes each grow towards the
  node. (S4)
- **D6. A trivial request costs seconds.** That is affordable at today's traffic. It is not affordable at the traffic
  the product is aiming for. (S4)

The not-built scenario "A request of many megabytes is answered within the kernel's timeout and the Pod's memory" asked
where the time and memory go; this record answers it. Its aim moves to the roadmap: stage 1 admits or refuses a large
request from its head, and stage 3 carries an admitted large body by reference, within its declared timeout and memory.
