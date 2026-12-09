# Data in motion

**Status:** record and strategy, 2026-12-09. Answers question 1 of [the strategy](README.md): do we need to push all
that data through the system at one time to give users the best experience?

## The answer

No. Users wait for the first useful answer, for progress they can see, and for work that resumes after a break. Sending
everything in one request delays all three:

- the one answer arrives last;
- one of the Pod's four request kernels is held while it evaluates the body, which the facade has first read whole;
- a failure loses all of it.

It also repeats work: the catalogue store already holds most of what a publication re-sends.

## What moves today

Staging, 2026-12-05 17:16 to 2026-12-09 17:29 UTC, 35,521 requests
([staging-traffic](evidence/staging-traffic-2026-12-05-to-09.json), `routes`). The API sent 1.81 GB and received
44.7 MB. It mostly moves answers.

| Route | Requests | Bytes | Answer p95 | Largest | What it carries |
| --- | --- | --- | --- | --- | --- |
| `GET /sfx/v1/runs/{runId}/events/stream` | 647 | 357 MB | 2.5 MB | 5.9 MB | every event after the cursor, then live |
| `GET /sfx/v1/runs/{runId}/output` | 5,893 | 325 MB | 42 KB | 12.2 MB | the whole output in one answer |
| `GET /sfx/v1/circuits` | 319 | 273 MB | 893 KB | 893 KB | every capability, every time |
| `GET /sfx/v1/runs/{runId}/graph` | 249 | 191 MB | 792 KB | 792 KB | every graph of the run |
| `GET /sfx/v1/circuits/{capabilityId}/details` | 632 | 181 MB | 715 KB | 2.0 MB | one capability whole |
| `GET /events` (estate channel) | 191 | 159 MB | 3.7 MB | 40.6 MB | replay of up to 20,000 frames or 32 MiB, then live |
| `GET /sfx/v1/circuits/{capabilityId}/scenario` | 699 | 132 MB | 393 KB | 426 KB | one scenario circuit |
| `GET /sfx/v1/runs/{runId}/events` | 595 | 93 MB | 266 KB | 266 KB | one retained trace chunk |
| `GET /sfx/v1/host-catalog/active` | 81 | 25 MB | 418 KB | 418 KB | the manifest and every document |
| `POST /sfx/v1/runs` | 811 | in: 34 MB | in: 313 KB | in: 9.8 MB | publications carry the whole catalogue |

What the routes do, from their declarations and their callers, read 2026-12-09:

- **Nothing is compressed or cacheable.**
  - Every non-stream answer goes out with `Cache-Control: no-store` and `Content-Length`, and with no `ETag` and no
    `Content-Encoding` ([providers/sfx-api-ingress.dependency.json](../../providers/sfx-api-ingress.dependency.json),
    its response writer; [sfx-api-ingress-compose.feature](../../features/sfx-api-ingress-compose.feature)).
  - The backend service has Cloud CDN off.
  - Gzip shrank the two answer shapes that carry most of these bytes 8.6 times (scenario circuits) and 13.5 times
    (capability details). A sample of 35 saved answers went from 6.72 MB to 0.75 MB, 8.9 times; small answers gain far
    less, about 1.5 times.
- **Lists are not paged.**
  - `GET /sfx/v1/circuits` and the ontology declarations answer everything
    ([sej/serve-api-request.sej.json](../../sej/serve-api-request.sej.json), `list-capabilities`). The host keeps a
    30-second in-memory read cache of at most 24 entries or 32 MiB for the circuit and declaration reads; a miss pays the
    whole answer again.
  - A run's trace is read a retained chunk at a time, and sfx-platform loops while `hasMore`
    (`live-circuit/circuit/observe-panel.js:283-291`). But the declared route passes `read-run-trace-chunks` only
    `{principalId, runId}`, so the client's `after` never reaches it (inference from the route's declared input).
- **A publication carries the whole catalogue.**
  - The API catalogue page copies every active document into each publish command, changed or not (sfx-platform
    `live-circuit/circuit/api-catalogue/js/publication.js:52-61,128,150-169`).
  - The store keeps each document under its digest, so most of each request is already stored
    ([publish-host-capabilities.feature](../../features/publish-host-capabilities.feature), "each document is stored
    under its digest, never over another"). The store holds 95 objects, 1.28 MiB in all.
  - [catalogue-publication-shapes](evidence/catalogue-publication-shapes-2026-12-09.json) compares each generation sent
    whole with a request that carries only its new documents and the candidate. Generation 4: 109,750 bytes whole
    against 18,788. Generation 27: 399,094 bytes against 41,994.
  - The whole grows with every capability. A delta grows only with the new documents and the candidate's manifest and
    operations, which grow slowly.
- **Run outputs and recordings sit in a transactional database.** The identity database keeps flight recordings and
  staged run outputs as `nvarchar(max)` JSON (sfx-dal `identity/sql/migrations/006-flight-recording.commit.sql`,
  `007-run-output-stage.commit.sql`). It holds 15.6 GiB of its 32 GiB. Which tables hold that is not on record
  ([05](05-database.md)).
- **The body travels on.** Every request goes to the identity database and back
  ([01](01-load-stress-discovery.md#where-the-work-goes), item 6).

## The scalable shape of each flow

| Flow | Today | Shape | What the user gets |
| --- | --- | --- | --- |
| Catalogue publication | the whole catalogue in one command | The publisher names the candidate's digests. The store answers which it lacks, only those are uploaded, and then the small candidate | publish in proportion to the edit |
| Large inputs: code files, attachments, data | in the request body | A resumable upload straight to Cloud Storage, under a URL a declared capability signs. The command carries `{digest, bytes, contentType}`, and a provider reads the object within the operation's declared budget | upload progress, resume after a drop, an instant command |
| Lists | everything, every load | Summaries a page at a time with a cursor and an `ETag`; details by id | first page fast, `304` when nothing changed |
| Immutable content: catalogue documents, published content, retained outputs | `no-store` | `ETag` = digest, `Cache-Control: immutable`, Cloud CDN for public content | served from the edge |
| Run output | whole, up to 12.2 MB | Stored in Cloud Storage under its digest. The answer is a summary and a reference; the download is ranged | the summary at once, the rest on demand |
| Run trace | a chunk per read, with no cursor passed (above) | The declared route passes `after` and `limit` through. The stream resumes from a cursor, as today | live progress, no re-download |
| Estate channel | replay of up to 32 MiB on connect | Replay from the subscriber's own cursor, within the declared retention | a live view without a burst |
| Any answer | uncompressed | The declared answer marks what is compressible. The facade or the edge compresses it, as transport, by `Accept-Encoding` | 1.5–13.5× fewer bytes, by shape |
| Request size | bounded by no transport limit, by the owner's direction | An operation may declare `maxRequestBytes` in the host's catalogue (below). An operation that declares none has none | a clear refusal at once, never a three-minute 401 |

The refusal for size works like this:

- The declared ingress compares a declared bound with `Content-Length` from the request's head and answers `413`,
  naming the operation and its bound.
- The facade writes that answer and reads no body.
- A publication changes the bound; a redeploy never does.

Two flows still carry bulk bytes through the API: a small command's own body, and streams. Neither needs a request
kernel to hold payload that no cell interprets. Everything larger moves to object storage once and travels by reference.

## What this asks of the design

- **S3. Bulk bytes move once, by reference.** The facade carries bytes and decides nothing.
  - For a refused request it reads no body; it writes the answer and closes the connection.
  - For an admitted one it streams the body to storage as it arrives, and gives the ingress the reference.
  - A provider reads the bytes only for an operation that needs them. Testimony then digests a reference, not a
    payload.
- **S5. Send only what changed, and only what was asked:** delta publication, pages, compression and digest-addressed
  caching.
- **Budgets are declarations.** Each bound above is a field of an operation in the host's catalogue: the image's
  bootstrap bundle and the active catalogue in Cloud Storage. Nothing is declared into the estate (directions 3 and 20).
  The transport bounds nothing, as the owner directed.

The work is stage 3 of [the roadmap](README.md#the-roadmap). Its features come first. Those that change sfx-platform's
pages or the publisher's command are built in sfx-platform.
