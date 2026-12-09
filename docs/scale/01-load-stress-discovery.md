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
| Load balancer log, 16:26:47.51Z | status 401, latency 188.5 s, request 9,843,527 bytes, response 268 bytes |
| Container CPU of `api`, cores per minute | 16:26 0.45 · 16:27 0.27 · 16:28 1.34 · 16:29 1.07 · 16:30 1.07 · 16:31 0.37 |
| Pod spec | requests 4 vCPU and 8 GiB, and sets **no memory limit**. Its node had about 28 GiB |

The load balancer's latency includes the upload. CPU stayed near idle until about 16:27, and then the container worked at
about one core more than idle for some three minutes. So the kernel spent about 150 CPU-seconds on the request.
Evidence: [staging-traffic](evidence/staging-traffic-2026-12-05-to-09.json),
[ingress-replay](evidence/ingress-replay-2026-12-09.json) (`staging`).

## The replay

The same request, and parts of it, were replayed through the revision 13 image offline. One resident C# kernel served
`serve-http-request` envelopes as the facade builds them, and every run answered what staging answered. This is a
diagnostic, not governed evidence ([host-sla.md §1](../sla/host-sla.md)). Method and every run:
[ingress-replay-2026-12-09.json](evidence/ingress-replay-2026-12-09.json).

| Request | Setting | Time | Kernel CPU | RSS before → peak |
| --- | --- | --- | --- | --- |
| a 250-byte request, warm (63 requests) | — | p50 1.48 s | p50 1.84 s | — |
| the staging body without its pad (406,123 bytes) | — | 1.35 s | 1.78 s | 235 → 306 MiB |
| the staging body, pad cut to 4 MiB | — | 5.53 s | 7.13 s | 252 → 505 MiB |
| **the exact staging body (9,843,303 bytes)** | 4 CPUs | **11.00 s** | 12.50 s | 251 → **1,329 MiB** |
| the exact staging body | 1 CPU | 15.55 s | 15.48 s | 243 → 1,188 MiB |
| the exact staging body | heap capped at 1 GiB | 12.69 s | 14.25 s | 254 → 875 MiB |
| the exact staging body | heap capped at 512 MiB | 15.77 s | 17.00 s | 249 → **412 MiB** |
| the exact staging body | `GCConserveMemory=7` | 11.12 s | 13.63 s | 222 → 590 MiB |
| the exact staging body | server GC | 10.23 s | 12.51 s | 294 → 900 MiB |
| the exact staging body | after 20 publication-sized requests | 10.44 s | 10.76 s | 319 → 1,397 MiB |

A second attempt under the 512 MiB cap ended its envelope after 1.34 s with no HTTP answer, and the kernel then served
the next requests. The request therefore needs about half a gibibyte of live heap, roughly 50 bytes per body byte.

## Where the work goes

The body is carried as a value through a graph of testified cells. Kernel source below is SDA `87fb0734`, the deployed
kernels, under `languages/csharp/src`.

1. **Every request runs about 146 cells.** A 250-byte request's answer holds 146 cell testimonies (265,521 bytes) and
   145 edge testimonies (186,407 bytes), 455,286 bytes in all. A 1 MiB request's answer is the same size, because
   testimony carries digests, not values ([request-answer-testimony](evidence/request-answer-testimony-2026-12-09.json)).
   The facade reads only `outcome.result.outcome` from it ([host/serve.py:960](../../host/serve.py)).
2. **Every digest re-serializes the whole value.** Each cell testifies an `inputDigest` and an `outcomeDigest`, and each
   edge a `sourceOutcomeDigest`. `CanonicalJsonDigest.Sha256` writes the whole value as canonical JSON into a growing
   buffer and hashes it, and caches nothing per value (`ScenarioKernel.Adapters/Graph/CanonicalJsonDigest.cs:19-54`;
   the scheduler calls it at `SemanticExecutionGraphScheduler.cs:445,450,515,1417,1890`).
3. **Every hand-off deep-clones.** The scheduler clones a cell's input and outcome where it enters, passes and admits
   them (`SemanticExecutionGraphScheduler.cs:294,391,410,413,428,473,500,1491,1500,1507-1508,1525,1538`), and serializes
   observed payloads to strings to size them (`:1298,1329`).
4. **The body rides most of the graph.** It is in `read`, `ingress`, `prepare`, `frontdoor` and `shape` of
   serve-http-request, and in `identify-prepare`, `identify`, `identify-lift`, `carry` and `resolve` of the nested
   serve-api-request. Each of these has scenario, operation, provider and physical cells that repeat the value. Estimate
   (inference): 40–75 of the 146 cells, and as many edges.
5. **Every string body is parsed, sign-in or not.** The `prepare` expression's `let` binds
   `parsed = try-parse-json(body)`. `EvaluateLet` evaluates every binding eagerly
   (`SemanticTransformationEngine.cs:314-320`; [declarations/07-serve-http-request.dsl](../../declarations/07-serve-http-request.dsl),
   `serve-http-request-prepare`), so it parses every string body, though only sign-in uses the result.
6. **The body goes to the identity database and back.** `serve-identify-prepare` sends `{request, caller}` to
   `EXEC [identity].resolve_api_session @input = @input` on every request
   ([sej/serve-api-request.sej.json:5-52](../../sej/serve-api-request.sej.json)). The procedure reads only
   `$.caller.sessionDigest`, and returns `JSON_QUERY(@input,'$.request')` whole (sfx-dal
   `identity/sql/migrations/010-api-session-digest-base64.commit.sql:24,41-45`). `serve-identify-lift` parses what
   comes back.
7. **The caller is refused last.** `CALLER_REQUIRED` is decided in `serve-resolve-request`, after identify and carry
   ([sej/serve-api-request.sej.json:2051](../../sej/serve-api-request.sej.json)).

No step grows faster than the body. The cost is linear and multiplied: the body's bytes, times the cells that carry it,
times a serialization, a hash and a clone at each. No limit refuses the 9.8 MB string either. The transformation limits
(`stringLength` 262144) belong to `SemanticTransformationProgram` (`SemanticTransformationProgram.cs:13,115-143`), which
this path does not use (`ProjectedConsumerPlatform.cs:462-467`).

## The growth factors

5.3 GB was about 0.5 GB of work and about 4.8 GB of garbage the collector had not yet returned.

| Factor | What it contributes | Evidence |
| --- | --- | --- |
| **The garbage collector sized against the node.** The Pod sets no memory limit, so each of its 13 C# kernels sizes its GC against the node's memory, not against a bound of its own. | RSS shows the collector's budget, not the need. A 512 MiB cap held the same request at a 412 MiB peak; `GCConserveMemory=7` held it at 590 MiB. | Pod spec; replay |
| **Fan-out of the value.** The body is serialized, hashed and cloned once per carrying cell and edge, about 40–75 of each. | Live heap of about 50 bytes per body byte; about 110 bytes of peak RSS per body byte under the replay's 6 GiB limit. | code 1–4; replay |
| **Representation.** One JSON line is parsed into nodes. A string read becomes UTF-16 (2 bytes a character). `prepare` and `identify-lift` each parse the body again. | Copies in several forms at once. | code 5–6 |
| **The round trip through SQL.** The whole request goes to Azure SQL as `nvarchar(max)` and comes back. | Body-sized cross-cloud traffic, twice per request, and SQL JSON work. | code 6 |
| **A fixed cost per request.** 146 cells and about 455 KB of testimony per answer. | About 1.5 s and 1.8 CPU-seconds for a 250-byte request; staging answers `GET /sfx/v1/session` at a p50 of 1.21 s. | replay; staging traffic |
| **Staging's environment.** Staging spent about 150 CPU-seconds where the replay spent 12–16. | About 10× the CPU and 4× the RSS. One CPU, heap age, GC mode and a heap cap did not reproduce it. Candidates (inference): node-sized heap growth paging in about 5 GB of fresh memory, contention with the Pod's 18 other runtimes, and the node's CPU class. | replay; CPU per minute |

The last factor stays open until the declared load test measures it with GC counters
([README.md, stage 0](README.md#the-roadmap)).

## What it shows about the design

None of this is a fault in the bytes. A limit in the transport would hide all of it, so the owner ruled one out
([README.md](README.md#why-this-exists)).

- **D1. The ingress evaluates before it admits.** An unauthenticated 9.8 MB request runs ingress, a parse, a database
  round trip, carry and resolve before its 401. Nothing can refuse it from its head. (S2)
- **D2. Bulk bytes are semantic values.** The graph carries and testifies payload that no cell needs to understand.
  (S3)
- **D3. The identity database receives every request.** It needs only the session digest. (S8)
- **D4. Request kernels are serial and few.** Each serves one envelope at a time, and the Pod has four
  ([deploy/gke/profile.py:49](../../deploy/gke/profile.py)). One three-minute request holds a quarter of the API. At
  half a request per second, overlapped requests already wait: `GET /sfx/v1/session` p99 goes from 3.06 s alone to
  12.05 s overlapped. (S4, S6)
- **D5. Memory is bounded by nothing.** No container limit and no per-role bound, so 13 runtimes each grow towards the
  node. (S4)
- **D6. A trivial request costs seconds.** 146 testified cells per request are affordable at today's traffic and at no
  traffic the product is aiming for. (S4)

The not-built scenario "A request of many megabytes is answered within the kernel's timeout and the Pod's memory"
asked where the time and memory go; this record answers it. Its goal becomes stage 1's exit criterion: a large request
is admitted or refused from its head, and only an admitted body is read, within its operation's declared budget.
