# Google Cloud staging

The staging API runs on GKE Autopilot in project `sidefx-514513`, region
`us-east4`, cluster `sfx-api-staging`, namespace `sfx-api`. Its base URL is
`https://api-staging.sidefx.io/sfx/v1`. The browser gateway remains on Azure.

## Host catalog

### Staging publisher delivery, December 15, 2026

Kubernetes revision 20 pins image
`sha256:9889095106f2e77b78c31527f27f04f5a9c0e3b36109012458d90dbc4777dab0`.
The owner approved a single staging delivery of the reviewed
`publish-host-capabilities` declaration and its integrity pins. The image keeps
the exact revision 17 base, configuration, binaries and kernels. The added layer
`sha256:9c5ac8b07aa6322b2534776e838178b6313c4bd98f4b1044a23f32e52304e564`
contains the declaration, the host bundle manifest and the four provider
authorities with only the manifest pin replaced. Regeneration used revision 17's
bootstrap capability and operation lists and its public operation list. Applying
these lists to the old template reproduced the previous declaration before the
new graph was substituted. The delivered publisher pin is
`mSukiB9bZbdKa5kJcQGe7NJBA6vHuyHnw25m6YbEkIU=` and the bundle pin is
`h+tA8nhvRb/fswwU7fDPJrGrtNX9iS2g12nkmeISmA0=`.

The Deployment changed both image references and `SFX_API_IMAGE_DIGEST`
together, conditional on the observed revision and previous values. To reverse
the delivery, restore all three references to revision 19's digest together.
The catalogue controls verification separately. A generation without the
reviewed pair declaration uses individual deliveries. The operator check and
conditional pointer write remain in the publisher.

On December 15 the previous pod was evicted under memory pressure at 18:24:50 UTC
after generation 78 finished. The original release recovered before this rollout.
At 18:29:03 the newest 200 retained runs contained no live work. The two
uncompleted parser registrations predated the 17:41 eviction. The parser queue
was paused. The deployment started at 18:29:10. The new Pod
`sfx-api-665898659-bdtdv` was ready by 18:31:05 with no restarts, and the
origin returned the expected 401 and 404 by 18:31:30. Hosted acceptance
`fa1de21b-0a0b-4852-abd5-154728e07573` returned `ACCEPTED` and
`FULFILLED` with verified readback, the new image and all four unchanged
kernel digests. The catalogue read `f7c50fdd-62c8-e699-5cc4-c7a3f7b7825c`
advertised `host-catalog-change.v1` on generation 78 without a pointer write.

Publication `5acd06a0-afee-19b7-6ea6-5384f68bc034` wrote only the helper
and the new manifest. Activation `e8718364-bb5a-ad97-a88e-969ba726f46c`
verified 77 selections and 86 fixtures and moved the pointer to
`79@sha256:540ef185dd53e5079b68b1d1014084350063eb0cfbcf177dc60cc84ffdc8fdcb`.
The original and replacement Pods on revision 20 were evicted under node
memory pressure at 18:37:05 and 18:47:48 UTC during readbacks. The latter
reported 9,513,604 KiB of API memory. Both writes had finished before their
respective disruptions. The recovered active read matched the new pointer
version `1797360302152675`, document and ordered observations. Resource
settings were unchanged. This record does not establish availability under load.

### Previous staging release

Deployment revision 17 (Kubernetes revision 19) uses image
`sha256:32e2b4a52da24a905c1c88e53256c9affe84e470e75af194cea1573d55336122`,
built from `6b50398`. It is revision 16's host with the same four kernels.
Only the provider authorities changed: the C#, Node and Python ones now carry
the host's own graph runner at the declared-read port, as the Java one did
(`runnerGraphSource`, SDA D13). A kernel resolves the catalog revision at the
start of each delivery, before the delivery has a declaration cache. Without
a carried runner, that lookup read the estate's `run-declared-graph` again
every time (`features/answer-host-declared-read.feature`, "The catalog
revision a delivery runs under is resolved with no read of the estate"). The
owner approved this host image release on 2026-12-14. Each measurement takes
30 warm requests alternating `/sfx/v1/nope` and `/sfx/v1/session`, plus one
run that reads the estate's own statement counters. Revision 16 made 87 and
95 reuse checks with 66 and 66 reads of a capability's graph, and answered
at p50 1.21 s and p95 1.47 and 1.54 s. Revision 17 made 82 and 79 reuse
checks with 3 and 0 graph reads, and answered at p50 0.83 and 0.76 s and p95
0.93 and 0.84 s (`docs/gke-staging-2026-12-14/graph-reads-*.json`). Its
deployed host files digest is
`sha256:2e2b35d350ad1df812b767a5276e34794e8ac97548a856040ccdaafc369872ad`.
Its bootstrap pin and hosted profile are revision 16's. Its release record is
`docs/sla/ledger/2026-12-14-release-integrity-32e2b4a5.json`. Staging was
down for about 2 min (applied 11:29:33 UTC on 2026-12-14, Pod ready at
11:31:20, origin answering by 11:31:33). No run was open. Attempt
`b3512162-f1a2-436c-b047-7659f25fc8f0` is `ACCEPTED`, with T1 through T9
`PASSED` and its delivery proof `FULFILLED` (`docs/gke-staging-2026-12-14`).

Deployment revision 16 (Kubernetes revision 18) used image
`sha256:09e50a8f0d5f879bc6564e664cbec4485a6217211145559363718e9d2b8c036a`,
built from `db0a39e`. It is revision 15's host with four kernels from SDA
`ed44001e` (branch `fix/resident-line-reader-release`). A transformation
step whose expression decomposes into mechanic cells is re-entered, once
they return, on the input it entered with. When that input was null, the
C#, Java and Node schedulers, and Python's graph-v2 coordinator,
re-entered the step on its decomposition's result instead. So a step that
tests for a null input, the shape of a not-found read, answered as if it
had found something (SDA
`conformance/execution-graph/fixtures/graph-execution-null-entering-input.sources.json`).
The image's language check now runs that look-up on every worker.
Revision 15's image answers an absent note `{found: true, ...}` on its C#,
Node and Java kernels; this image answers `{found: false}` on all four.
Of this repository's catalog documents and host bundle, only
`serve-api-request` can hand a null to a later step (identify-lift to
carry), and carry reads only members its own answer lacks, so its answer
is the same either way. The estate's capabilities and the platform
session's catalog additions were not read for this. Kernels, read from
the running Pod's processes: C# `c1ea6494`, Python `0abfb4d9`, Java
`ffca50cf`, Node `5424f22a`. Staging was down for about 2 min (applied
11:33:43 UTC on 2026-12-10, Pod ready by 11:35:49; requests answered 502
from 11:33:55 to 11:36:05). No run had started in the 6 hours before.
Acceptance waited for the operator's API session, and ran on 2026-12-14.
Its deployed host files digest is
`sha256:c1707faf02e6500051090c264dc30f3d230f35fc36c4f3c83c3ecaf1a20eeeb1`,
its bootstrap pin is
`sha256-base64:fAp6m/Zb8CVUQpHe7kMOv4Wudm6EOUrTs/dGztUWMXM=` and its hosted
profile is
`sha256:20bbedc0221cb9489fef260011feb1083ec8705df6fb2c8965e8971ed1cf09d0`.
Its release record is
`docs/sla/ledger/2026-12-10-release-integrity-09e50a8f.json`. Attempt
`6e45f57a-2d1b-4d97-8cf4-47cafb42f1b6` is `ACCEPTED`, with T1 through T9
`PASSED` and its delivery proof `FULFILLED` (`docs/gke-staging-2026-12-14`).
The attempt before it, `db6c96f2-e6c9-46d5-8133-ce399130b574`, is `REJECTED`:
its session was signed out while it ran.

Deployment revision 15 (Kubernetes revision 17) used image
`sha256:dab71d7eb73fb634c8eb097f32570fec94b25ab618c203c4beb5318c4a18def9`,
built from `137fc3a`. It is revision 14 with four kernels from SDA `41205b51`, and a run's failure
now says why. A declared `refuse` that a port's whole expression reaches now
fails that port's cell, with the refusal's code as its message. Every kernel
used to answer the cell's input instead, so a check step passed a request it
refused, and the run failed later for another reason. A mechanic cell of the
expression's decomposition still answers its input. That cell evaluates one
node apart from its enclosing bindings and branches, and a host read graph's
own else-refuse is reached that way (SDA
`conformance/execution-graph/value-graph-cell-outcomes.v1.json`).
`project-api-run-events` now carries a failed graph's code and message to
`run.exited`. Before, a failed run read only `RUN_FAILED` "failed"
(`features/project-api-run-events.feature`, "A run whose graph failed
carries its failed cell's code and message"). Kernels: C# `64607c1e`,
Python `ded76685`, Java `b8d958f2`, Node `43ab513d`. Its deployed host
files digest is
`sha256:844926d45d54fc9cb23547018a198e81aedd9f9994d0d4e19a67acc4e49f0601`,
its bootstrap pin is
`sha256-base64:+lnLD4vCbINpT89aDZCe+1A9H1EuqSOincp87dHHcFc=` and its hosted
profile is
`sha256:ff5f455b010420b55c1539888eb71a69121646cc651041fc2d71d2d58f1f2a1f`.
Its release record is
`docs/sla/ledger/2026-12-10-release-integrity-dab71d7e.json`. Staging was
down for about 2 min (applied 00:30:39 UTC on 2026-12-10, Pod ready by
00:32:34). Attempt `7d4ae633-98b7-480e-a84b-7616ca5be8b6` is `ACCEPTED`,
with T1 through T9 `PASSED` and its delivery proof `FULFILLED`.
`describe-numbers` with `[3]`, run `f1bf336f-a543-26df-71ba-28aa47a708a4`,
failed with `CELL_EXECUTION_FAILED` / `TWO_OR_MORE_NUMBERS_REQUIRED`, and
its `describe` step never ran. With eight numbers, run
`df636a9a-9f32-2c19-4652-223450b6072b` completed.

Deployment revision 14 (Kubernetes revision 16) used image
`sha256:c29d07683e88a042c120da50cdf2e809f267a6b343231838e09876ef6b1dce5d`,
built from `721e72b`, whose image files are `5c6a122`'s. It is revision 13's
host with four kernels installed from SDA `5ce17387` (branch
`fix/resident-line-reader-release`, on `87fb0734`). Only the Python kernel's
code changed (`70073d23`). Its resident session kept an estate connection the
network had dropped while it idled, so every later run on the Python worker
and bridge failed with `08S01` until the processes were replaced. A connection
the driver reports lost, or one that cannot roll back, is now closed and never
served again. An envelope whose idle connection was dropped begins on a fresh
one (SDA `docs/request-resident-kernel-delivery.md`, "Lost connection"). The
other three kernels were reinstalled from the same commit because staging takes
one SDA revision for all four. Java and Node keep their artifact digests, and
C#'s (`18703c67`) changes only by the commit its build embeds. Its deployed
host files digest is
`sha256:2a765e678b04731a266e81858217c29b40bc6fb22ef17cba38ac5188054e3a74`,
its bootstrap pin is
`sha256-base64:BrYeRYNH6CRzwflCwNIT8oShedtqLE/Qfa7FBbftEN0=` and its hosted
profile is
`sha256:e12efb777a9b171e6c9e632af8acc07c2dc5566a77dc4c2f8f86d0f7f59bdc21`.
Its release record is
`docs/sla/ledger/2026-12-09-release-integrity-c29d0768.json`. Staging was
down for about 2 min while the Recreate strategy swapped the Pod (applied
23:53:28 UTC, Pod ready by 23:55:22). Attempt
`e32ae784-cad0-4b1f-803c-2914a3933b03` is `ACCEPTED`, with T1 through T9
`PASSED` and its delivery proof `FULFILLED` (`docs/gke-staging-2026-12-09`).
An earlier attempt, `8e8fe921-043f-44d5-8839-1a4cd3dedfe1`, started 66 s
after the Pod was ready. It answered `ACCEPTANCE_CLIENT_FAILED` 503 and reads
back `FAILED`. The fix's live proof is the first Python run after an idle gap,
which has not happened yet.

Deployment revision 13 (Kubernetes revision 15) used image
`sha256:56f3b033070c251828237b683f905e036568d74491401d6ea19204d4cac4127c`,
built from `5c6a122`. It is revision 12's host with four kernels built from
SDA `87fb0734` (branch `fix/resident-line-reader-release`, on `c919dab7`),
and every kernel's boot configuration declares
`resident.maximumEnvelopeLineBytes` null (`deploy/kernel-host*.json`). A C#
kernel used to read its envelope line through a `StreamReader` that could
read past the line's end and then wait for input the host never sent. This
hit lines with multi-byte characters whose length falls in a 4 KB band every
64 KiB. The kernel never answered, and the client received 502
`KERNEL_DELIVERY_FAILED` after 198 s. The kernel now reads its standard input
as bytes, and no kernel bounds a line, so a request is bounded only where a
capability declares a bound in the catalogue (`features/host-facade.feature`,
"A request is answered whatever its length and its characters" and "The
transport bounds no request"). Its deployed host files digest is
`sha256:3cd5595855476eb50e55f639585f187b15df751e34e1a76aa4a55be7f8c8c360`,
its bootstrap pin is
`sha256-base64:8gB0rSnm0jJPxLcqtyU5M5+NVpNF2tHhqQMWQE+k1nY=` and its hosted
profile is
`sha256:c37aec06bdf8f765b2dbd54aadf7e90526a56fd6b768505bf893f91a0b17cc81`.
Its release record is
`docs/sla/ledger/2026-12-09-release-integrity-56f3b033.json`. Staging was
down for about 2 min while the Recreate strategy swapped the Pod (applied
16:22:20 UTC, Pod ready by 16:24:25). Attempt
`fde9071d-2ad3-444f-bccc-c93b65fc5c2b` is `ACCEPTED`, with T1 through T9
`PASSED` and its delivery proof `FULFILLED`
(`docs/gke-staging-2026-12-09`). The 406,100-byte request that hung on
revision 12 was answered 401 `CALLER_REQUIRED` in 2.9 s. A 9,843,303-byte
request was read whole and answered 401 after 188.7 s, while its request
kernel rose to 5.3 GB. The ingress's own cost bounds a large request now
(host-facade.feature, "A request of many megabytes is answered within the
kernel's timeout and the Pod's memory", not built).

Deployment revision 12 used image
`sha256:072aceb0adeb248fc57e5ee8c46ca2392b86735fe8aa7f5e1d605582f867c2ab`,
built from `c11fb82`. It is revision 11's host with one capability added to
the bundle's `governedChanges`: `submit-ontology-change-set`
(`features/submit-ontology-change-set.feature`), a catalog host capability
that applies a change set through the estate's declared-change writers. Its
kernels and hosted profile are revision 9's. Its deployed host files digest
is `sha256:d7f45331390701a7c1f144f7f02d129cdf79dace36cec5f684d5eed6b10a05ad`
and its bootstrap pin is
`sha256-base64:hXKL65Uc4JmIHAWh8+HHvxzqKYPhfscKruHvVslZQ5g=`. Its release
record is `docs/sla/ledger/2026-12-06-release-integrity-072aceb0.json`.
Staging was down for at most 109 s while the Recreate strategy swapped the
Pod. Attempt `d6683054-6e5b-48a1-a1b1-834fa891a3fa` is `ACCEPTED`, with T1
through T9 `PASSED`. The active catalog was then
`sha256:329cf3c858cd52e2f96b3aed0b79a0264b6815465214aafdefc4caa593465931`,
generation 20: generation 19's capabilities and `submit-ontology-change-set`. The operator's
submission `ebf1ac9b-2f04-1524-de34-cdd9d8153e81` ran on the governed queue
and answered `SUBMITTED`, its writer's receipt `COMMITTED`
(`docs/gke-staging-2026-12-06/submit-ontology-change-set-runs.json`).
An earlier catalog, `sha256:52624341…`, also held
`preview-ontology-change-set`. Its run `6e1c8d72` ran on an ordinary worker,
but its nested writers committed instead of rolling back, and set
`sql-database-reader`'s provider role to `platform`. That catalog was rolled
back to generation 19 two minutes later and the preview withdrawn. The role
stays `platform`, because no declared writer restores it
(`features/governed-estate-change.feature`, finding
`nested-declared-change-commits`).

On 2026-12-08 and 09 the platform session published the coding agent's
commands (`features/coding-agent-conversations.feature`,
`tools/build-agent-catalog.py`) to the catalog, on this revision, with no image
change. Each generation is the previous one's complete catalog with the agent's
documents as the tool wrote them; every activation's fixtures held:

| Generation | Catalog | Publish run | Activation run | What changed |
|---|---|---|---|---|
| 21 | `sha256:b48c6b12…` | `7aa226f7-64f7-9f38-5540-58a73f425cd3` | `453ee188-6bd3-f0d9-b1dc-cb4c83821947` | the eight agent capabilities and their two read operations |
| 22 | `sha256:7a3fde74…` | `af1aa411-8a5c-4d85-d1f9-4b62b0b2c3a9` | `abdaba90-353a-dbaf-bd84-870740efd51d` | a turn says its pursuit's result as its members |
| 23 | `sha256:7aed7fc6…` | `7690f346-2f3a-1f2f-63be-863312213d87` | `225f702f-0976-54b3-c3ca-fa4fecf22b47` | the reads send their statements instead of `EXEC` of procedures the identity database does not hold |
| 24 | `sha256:8c0f8a1cd3118615eddc8064dfc78ea9ab76ad1fd93ce5f804e97a42100dad03` | `3b97aa3a-b47c-c4c8-5928-9d434424e8af` | `2b9263fc-38f8-4d58-6724-da188e44d634` | a pursuit that fails ends its turn saying why |

Generation 24 is active. Around 2026-12-09T00:58Z, while generation 22 was
active, five catalog operations in a row (`/conversations`, `/ontology/reviews`,
`/content/sites`, `/estate-execution/scopes` and one conversation) answered 404
`OPERATION_NOT_DECLARED`. Two minutes later the same routes answered from the
catalog again. The pointer had not moved, and `catalog_snapshot.py`, run in the Pod
under its own identity, read generation 22 whole. The readers fall back to
bootstrap when a refresh finds the catalog invalid, or when no refresh has
succeeded for `staleSeconds`. Which happened was not established.

Deployment revision 11 used image
`sha256:be27e6d0e62b0aaba6ffbc0b27f80eb3ae83127c47a475b60830a89a531b0144`,
built from `1e8167a`. It is revision 10's host with one change to the bundle's
settings: `governedChanges` declares the catalog's declared-change writers,
`apply-declared-change` and the 43 `model-*` capabilities that each apply one
declared change of their own kind, for the host operator, in place of
`open-capability-change` and `seal-capability-change`. Its kernels and hosted
profile are revision 9's. Its deployed host files digest is
`sha256:1e867f152f9fb17b3cfe13a91c24881740ecb7cb2b7a644b50864733aa649e7d`
and its bootstrap pin is
`sha256-base64:jcKkShti31A7epuwvgI6LMqVv6LPqJHkXtnvK1r9gmk=`. Its release
record is `docs/sla/ledger/2026-12-06-release-integrity-be27e6d0.json`.
Staging was down for about 106 s while the Recreate strategy swapped the
Pod. Attempt `6eb8269b-3741-4f66-806b-d14945cfa03c` is `ACCEPTED`, with T1
through T9 `PASSED`. On this revision the first governed change committed
through the API: run `9e8fe850-8ec8-60c1-7447-ba8e6f5e77d3`, the operator's
`apply-declared-change` of one `project-tracking` change, started on the
governed queue and answered `declared-change-receipt.v1` with mode `install`
and disposition `COMMITTED`. `read-project-tracker` read the task back
(`docs/gke-staging-2026-12-06/governed-commit-9e8fe850.json`).

Deployment revision 10 used image
`sha256:717e346bfeda1d9a4dc6b85b0b5d2f95aa00d49b705eaca0d61a134a5aa3a5df`,
built from `efc7d85`. Its kernels and hosted profile are revision 9's. It
adds the host's governed lane (`features/governed-estate-change.feature`):
`read-api-host-configuration` declares `governedChanges`,
`admit-api-run-live` refuses a governed capability that a principal it
does not authorize starts, or that no governed kernel can carry whole,
and names the queue `governed` in the run's plan, and the facade hands that
run to a C# kernel booted with `declaredChangeMode` `install`
(`deploy/kernel-host.governed.json`). It also stops placing a language on a
slot the scheduler composes itself (`features/select-api-run-language.feature`).
Its deployed host files digest is
`sha256:d138a215b59cbe10b0db078162fdb11d33d401a4d446289cecfb589a3ec66048`
and its bootstrap pin is
`sha256-base64:pAvwUFKqjsf/DblykRPPM8yrS4eQLkhlxiPlJhmnpds=`. Its release
record is `docs/sla/ledger/2026-12-06-release-integrity-717e346b.json`.
Staging was down for about 107 s while the Recreate strategy swapped the
Pod. Attempt `efac3594-7051-442f-8bf9-356229fc8734` is `ACCEPTED`, with T1
through T9 `PASSED`. On this revision `open-capability-change` is admitted
(revision 9 answered 422 `PROVIDER_BINDING_DIVERGENCE`), and its run
`ba0091a2-b241-1e50-2d8e-59dc7ef192cf` started on the governed queue. It
then failed at its only effect, `apply-capability-change-authoring-boundary-port`,
whose projected binding the estate retired on 2026-09-18. That is why the change
lifecycle cannot be the governed change (`docs/gke-staging-2026-12-06/governed-run-ba0091a2.json`).

Deployment revision 9 used image
`sha256:1ee305cddab14ccbeb939abea7d1af4b91e1103a2b551fb656bca6ab38014843`.
It is revision 8's host with four kernels built from SDA `c919dab7`. That
commit adds resident delivery rule R7: a kernel shortens an answer or an
observation record whose compact JSON is over 4 MiB, half its 8 MiB line.
A shortened answer drops its execution record. A shortened observation
keeps only its identifying members. Both keep what the facade and
`run.events` read, and add `truncated` and `byteLength`
(`features/host-facade.feature`, "A run whose delivery would not fit a
kernel's line still ends"). Its hosted profile is
`sha256:421b9fb977b34c67bc214a2deb05e981300678dff248ade1c2112c208f70539e`,
which names the new kernel digests. Its deployed host files digest is
`sha256:ef9bc0055aebe86d78ed6948f3227baf67e0afd9fb12006e0a31dc78b53f7d7c`
and its bootstrap pin is
`sha256-base64:lPIWgsrjckqU3WvhGvLQRW/Ka06nBO0LqgiVbmWD2V0=`. Its release
record is `docs/sla/ledger/2026-12-06-release-integrity-1ee305cd.json`.
Staging was down for about 126 s while the Recreate strategy swapped the
Pod. Attempt `bdfcaa3c-eae4-4079-bd4c-c75c688eb5a6` is `ACCEPTED`, with T1
through T9 `PASSED`. On this revision `verify-capability-evolution`
completes for the first time.

Deployment revision 8 used image
`sha256:2a669906c824b898a01b339badfdda5fb47072e6b14f1d466e52780a23c6bea6`.
It is revision 7's build with one change to `host/serve.py`. The facade now
hands a run's waiting observations to `run.events` in calls that each fit
the kernel's 8 MiB line (`features/host-facade.feature`, "A run's waiting
observations reach run.events in calls that each fit the kernel's line").
Its kernels and hosted profile were revision 7's. Its deployed host files
digest was
`sha256:a3fc1f97296d7a8f90864bd92a8c371e8960fb6c9a21d3164d28a59421823288`,
and its bootstrap pin was unchanged. Its release record is
`docs/sla/ledger/2026-12-06-release-integrity-2a669906.json`. Staging was
down for about 115 s while the Recreate strategy swapped the Pod. Attempt
`bccc2dfb-6a81-47b1-bb26-9ea1a9e92c14` is `ACCEPTED`, with T1 through T9
`PASSED`.

Deployment revision 7 used image
`sha256:814aa3ac92f7e8d32647628f4b5210b28503e4e3c067921c8621fd8425e04b1e`.
Its four kernels are built from SDA `032fb666`, which evaluates a collection
operation once per graph run. The facade no longer holds a run worker
through the run's bookkeeping. Two bookkeeping kernels serve callers in
the order they asked. Facts capture runs on its own kernel, one capture
per trace chunk. The drawing reader has its kernel to itself
(`features/host-facade.feature`, "A run's post-run work never holds a
worker"; `features/capture-estate-live-observation-facts.feature`). The
Pod runs 18 kernel processes. Its hosted profile is
`sha256:7426eb7d2def9832613c8865cddbd4da06732be5b5eb4edbf091892b58edb843`,
its deployed host files digest is
`sha256:ef33c2e05095bbd43a9237378fa3a2c321b973713dfba2b231f241fd4bf1d6b7`,
and its bootstrap pin is
`sha256-base64:EaY2z7jBp7NtgBPE3HJpANh6+vpZq6oKbzwPTgdRTP0=`.
Its release record is
`docs/sla/ledger/2026-12-06-release-integrity-814aa3ac.json`. Attempt
`4c2253c8-aab1-4bba-ab4d-ab901112769b` is `ACCEPTED`, with T1 through T9
`PASSED`. T7 began 104 s into the 170 s budget, and its last run ended at
119 s. The publisher's catalog read, run
`a4c9e5f4-d215-0c2f-dc0b-01b0a7cbdda6` with 1,066 events, was captured
into the estate's facts.

The first revision 7 image,
`sha256:7cac15a525f9f0435657a42d8e959d72e4abf5868fa58045a3821c9e251ce390`,
did not start. Its Python kernel was installed on Windows with Windows
builds of `pyodbc` and `cffi`, so the facade could not release the Java
estate reference from the Pod vault. Staging was down from 05:30:51 to
05:44:15 UTC on 2026-12-06, until revision 6's image was applied again
(`docs/sla/ledger/2026-12-06-release-integrity-7cac15a5.json`). Install
the Python kernel with the Linux dependency set on its path, as for the
v6 kernels. Run the vault release imports and local language acceptance
in the built image before applying it.

Deployment revision 6 used image
`sha256:c9c1a214f660799df624aec6eaf6e893cedbbcd4ecf324f246a12c3ee4532fe6`.
It is revision 5's base with four C# request kernels, and the Pod requests
4 vCPU. Its hosted profile is
`sha256:2cf5a7fd234b8a7e9dd7e01158df27935446714c98db2894f8ed8ad95c997ecf`,
its deployed host files digest is
`sha256:962cdbdf2dee66d4abeca3392e6191a9e53938474e66aa551533a6ba891e9aa2`,
and its bootstrap pin is
`sha256-base64:h/0QqNQ356wDyT6dSJfWshufx0Ehwp4/zd3IZ148mfE=`.
Its release record is
`docs/sla/ledger/2026-12-06-release-integrity-c9c1a214.json`. Attempt
`85b33e2d-0c55-4fe0-950c-7c406775e049` is `ACCEPTED`, with T1 through T9
`PASSED`. T7 began 124 s into the 170 s budget, and its last run ended at
149 s.

Deployment revision 5 used image
`sha256:67b2d25a1c2fc9492baaa5cc4fe572604a658301a09286e8de16750fd4c724c0`,
built from 5a2bf19, with hosted profile
`sha256:16d6e6338e496001bae7fd7a0a7526055408ec55abc5c617a7e5dad1802fca15`.
The deployed host files digest is
`sha256:155c53bcea8fd5c61a00244cba696c614584088eed84ef11f68cf60e42a21bac`.
The bootstrap manifest pin is
`sha256-base64:5lm93ZF4suIuTsL0WMMGRAQwYfTb9A0rmV8eEzuygtw=`.
Its release record is
`docs/sla/ledger/2026-12-06-release-integrity-67b2d25a.json`.
Revision 5 moved publication policy and the evolution proof into declared
graphs. The declared publisher then published catalog
`sha256:574932688a5267b0500825b898fb08abdd92c7de97f4d4b2e6d28a916852e79b`,
generation 6, through read `2c66dfdd-b765-5c14-5a69-5630e26e0491`,
publish `174dda82-b1f3-968e-a7c2-72667f048f3d` and activation
`e579bae2-7342-1570-7a60-af132b1579c5`.
The pointer moved from object generation `1796525025004528` to
`1796530920140471`. The facts capture of each of those three runs reached
its 55 s bound (`KERNEL_TIMEOUT`), so their facts are not in the estate.

Deployment revision 4 used image
`sha256:a07f66a0eb35b90f3aa05dafd6bbbd0ee4ef2dbc7b0a9a2df73ac580a9cb8990`,
host files `sha256:a824789488951cd64024dc8fa53afa0da9502a3b9e39df5684506a67533d89de`
and bootstrap pin `sha256-base64:PIunGh0mGrMIEM5TuBsmfSkndim226LzCdnHqRMa/w8=`.
Deployment revision 3 is the preceding image described under v6 below.

Build all four kernels from the same commit on SDA's `codex/catalog-release`
branch. It extends the estate reader deployed in v6. The image contains the
request, session, run, recovery and hosted acceptance machinery. The image
builder writes the initial content and estate-scope publication beside the
build directory as `<destination>-catalog.json`. Keep that input with the
release. An empty catalog cannot serve those 18 routes.

Each resident kernel reads `active.json` in
`gs://sidefx-514513-sfx-api-staging-catalog` through the `catalog-reader`
Kubernetes service account. Documents live under
`documents/sha256/<hex>.json`. The revision on an admitted run combines
the catalog generation and manifest digest. A queued run can resolve that
immutable revision after a later activation. Retain old documents.

The per-kernel refresh interval is 10 seconds and the transient failure
limit is 60 seconds. Both are provisional. Thirty successful authenticated
pointer reads from a staging check Pod had median 42 ms, p95 86 ms and
maximum 89 ms. These measurements cover one object read. A cold selection
also verifies the catalog and its documents.

Only the configured operator can use `publish-host-capabilities` and
`verify-capability-evolution`. Admission refuses anyone else with 422
`HOST_CATALOG_OPERATOR_REQUIRED`, and both declarations check again. Every
rule of publication and of the evolution proof is in their declared graphs
(`tools/catalog_declarations.py`). Their C# providers only read and write
the store, report facts, decode traces and run a contained host invocation.
The
writer opens `sfx-api-staging-catalog-publisher` in the separate
`host-catalog-vault` on the home claim. Its bucket permissions cover
creating and reading immutable documents and conditionally replacing the
pointer. Keep the claim, vault key record and login keyring together.

Use the signed-in source client with a JSON file for each operation.

```powershell
$client = 'C:/lab/repos/sfx-platform/clients/api/sfx-api.mjs'
$origin = 'https://api-staging.sidefx.io'
node $client capability observe publish-host-capabilities --input '@command.json' --input-type json --auth user --endpoint $origin
```

1. Send `{"operation":"read"}` and record the current digest and pointer generation.
2. Publish a complete catalog with `operation` set to `publish`, the observed
   `previousCatalogDigest`, all retained `capabilities` and all retained
   `operations`. Each capability supplies a SEJ `document` and a `fixtures`
   array of input and expected outcome pairs. The generated initial catalog
   is a starting point for first setup. Preserve subsequent publications.
3. Send `{"operation":"activate","candidateDigest":"sha256:…"}` with the
   returned digest. Check for `ACTIVATED` and a changed pointer generation.
   A completed operator run can carry a refusal. Read its failures before
   retrying. Reconcile concurrent changes against the current catalog.
4. To roll back, send `rollback` with the earlier digest. To retire a
   capability, publish and activate a complete catalog omitting that
   capability and its routes.

The preview documents and expected outcomes are in `catalog/preview`.
For a same-instance proof, retain each activation and invocation run ID.
Run `verify-capability-evolution` before replacing the Pod. Its input names
`capabilityId`, `hostFilesDigest`, `bootstrapPin` and ordered `steps`.
Each step supplies `activationRunId` and `catalogDigest`. An invocation
step also supplies `invocationRunId`, `input` and `expected`. A retirement
step has no invocation. The verifier reads the catalog the step activated
and runs the capability's admission selection under that revision itself,
which must answer `CAPABILITY_NOT_DECLARED`. Include another invocation if
the first two ran on different workers.

### Release checks

On revision 9, attempt `bdfcaa3c-eae4-4079-bd4c-c75c688eb5a6` is
`ACCEPTED`: T1 through T9 `PASSED` and its delivery proof `FULFILLED`, run
`50e645e4-5974-98e6-ea2c-99516d7e75a8` (`docs/gke-staging-2026-12-06`). T7
began 105.4 s into the 170 s budget and its last run ended at 119.6 s.
Before the image was applied, the vault release imports and
`tools/test-hosted-languages.sh` (csharp, node, python, java, the crossing
and the language refusal) passed in the built image.

The evolution attempt was made again on revision 9. Every step ran on Pod
`sfx-api-7d7664fb56-792jx`, with no restart between the first step and the
verifier. Release 1 was published over `sha256:18923cd3…`, revision 8's
retirement catalog, at pointer `1796563491470556`.

| Step | Operator run | Catalog | Invocation |
| --- | --- | --- | --- |
| publish release 1 | `e0ff5f3e-41f0-97db-b679-88a53d6ffb4f` | `sha256:4e4bb653455ebf19dea62c139e27372721f101ec59c12c000543709d15ce4b35`, generation 11 | |
| activate release 1 | `e0fb04ce-dacf-7616-5fe0-f07f843a4a26` | pointer `1796566699872724` | `40386d68-fc59-67aa-a5d4-c7a1e0a94152`: release 1's expected outcome |
| publish release 2 | `258eb2ba-4f5c-82fe-8817-e62b6f3285e9` | `sha256:ce726c7506e40208c57211badc7ea3387025826c7c75547af830eb25a4675431`, generation 12 | |
| activate release 2 | `cc83d8b6-8733-3d06-9ac0-25b51ee8edc9` | pointer `1796566923514663` | `5ecfd216-f561-4a1d-b6c0-53da15df94aa`: release 2's, with `wouldChange` |
| roll back to release 1 | `78f5cee1-d00d-d906-0154-5f01aae89caf` | pointer `1796567052426035` | `112179ae-c6b7-659e-9c55-7b53a60286ad`: release 1's again |
| publish without it | `526a3d9a-81a1-4be3-90f4-cc589ac115b9` | `sha256:64f1eac1506478304597dfde4beca9cef90771213f5d2b84f21b076927adfc2f`, generation 12 | |
| activate the retirement | `9e9e72a8-6232-1317-e320-57bd5f6c7827` | pointer `1796567197779217` | admission refused `CAPABILITY_NOT_DECLARED` |

The verifier, run `e59dd518-9547-9598-d968-b47de671d689`, cited these four
steps and completed in 43 s. Its receipt `capability-evolution-receipt.v1`
answers disposition `HELD`, with `ADDED`, `REVISED`, `ROLLED_BACK`,
`RETIRED`, `SAME_HOST` and `WARM_WORKER` each `HELD` and no failures. The
run kept 3,011 events with no gap. One event, an `execution-graph-captured.v1`
record of 5,914,664 bytes, is kept cut as its identifying members with
`truncated` and `byteLength`. The host log names no refusal for the run.

The maintenance screens' three backends were then published over the
retirement catalog and activated on the same Pod. Generation 13
(`sha256:6181114bf181a7f0459c87d56644c6818fb48501f04b33e689c49fdff976cb42`,
publish `65dd0ce1-603e-ee14-8bd7-b4f6746546e3`, activation
`cd9fb5d1-1d87-db24-4622-c70c4e04f490`) answered the catalogue and the
topology, but `read-ontology-declaration` sent the estate a bare request
and was answered `NOT_FOUND`, a 404. Generation 14
(`sha256:f936db1e87432088bbf89d9e72e42c967435a97c7a36778e529b09fc226278e3`,
publish `6c11a83d-748e-6c55-b42a-d24594eedcb1`, activation
`583d536b-3762-bd8e-7203-3b591694f266`, pointer `1796567733882143`) sends
`capability-details-request.v1` and is the active catalog. It holds the
retirement catalog's 18 capabilities and routes and the three backends.
Read with a signed-in session at 14:36 UTC, each answered 200:

| Route | Bytes | Time | Same as |
| --- | --: | --: | --- |
| `GET /sfx/v1/ontology/declarations` | 892,512 | 2.9 s | `GET /sfx/v1/circuits`, byte for byte (862 entries) |
| `GET /sfx/v1/ontology/declarations/read-capability-meaning` | 183,531 | 6.7 s | `GET /sfx/v1/circuits/read-capability-meaning/details`, all but `readAt` |
| `GET /sfx/v1/ontology/topology` | 105,702 | 1.8 s | `GET /sfx/v1/estate-execution/topology`, byte for byte |

These reads are diagnostics made with the client's session, not a
declared acceptance. Whether a read admitted a run was not checked.

The screens' other backends followed on the same Pod, each generation
published over the one before it:

| Generation | Catalog | Publish | Activation | What changed |
| --- | --- | --- | --- | --- |
| 15 | `sha256:0d9f8ee3a6650434429f17b97a12cf90fecf2486a98dd5dc81945ef7e6111114` | `ff44eb8b-0584-8f1a-d277-82f0169d8a28` | `d0c74c82-a43c-08d5-e2a6-7dbe7e79a856` | `read-ontology-declaration-set`, the batched read |
| 16 | `sha256:2826ffb42538af6cb80801f2f5865d21da1f2aff1938470b9acacfc1e5d22269` | `630f4322-5418-a2e4-92e9-99a4851c93ad` | `92614fd8-b38d-0c2b-5b6e-18edbad66f5f` | the page checked by a refuse in the graph; it failed every invalid page |
| 17 | `sha256:6a3e9bfac6f55e304171b961297db09223e80af7c058a9eb9c8598d8e42b85d4` | `2e0bcef8-b08a-62cb-1b82-ceae504182a3` | `f6647424-5dae-a2ef-dfee-e62d2dac2102` | refusals answered as values; `keep-ontology-review`, `list-ontology-reviews` (`GET /ontology/reviews`) |
| 18 | `sha256:59c470b940e0e3fbdafea5d196cef7bd06feed2e6350498c4935e772fd9d9e4b` | `ece379cd-e831-52ec-3666-52415944372f` | `665e3a9a-a9eb-9939-6def-c8d57ca84399` | `keep-ontology-change-set`, `list-ontology-change-sets` (`GET /ontology/change-sets`), `read-ontology-change-set` (`GET /ontology/change-sets/{runId}`) |
| 19 | `sha256:9cdca80224acdff52ea4f5db8bd39d2640351373202951e7b601b7bebb9ee484` | `43ce72b3-abe8-438a-07e1-0734ac2028b8` | `705f8e74-372a-5ea5-3c00-f2e61a3104da`, pointer `1796573102711619` | the batched read's page bound, 8 |

Generation 19 is the active catalog: 27 capabilities and 24 routes. The
runs and reads that prove each backend are cited in its feature. Two
findings bear on the host:

- A `refuse` inside a transformation never fails a run. The kernel's
  mechanic provider catches it and answers the cell's input (SDA
  `c919dab7`, `SemanticExecutionGraphMechanicProvider.cs` lines 39 to 43),
  so generation 16's invalid pages reached the fold as requests and failed
  `FOR_EACH_COLLECTION_REJECTED`. The backends answer refusals as values.
- A page of 16 whole declarations stopped its run's events: at
  15:37:09 UTC, 4 min 11 s into run `0378af1e-2584-4c26-c7f9-dcd0b67769cf`,
  the bookkeeping kernel overran its 58 s answer bound projecting them
  (`project-api-run-events {"code": "KERNEL_TIMEOUT"}`), and the host
  stopped following the run. The estate's details request names no sets,
  so each nested read carries the whole declaration (178,640 to 749,844
  bytes among those measured) and every one is in the run's events.
  Pages of 4 and 8 of the same declarations completed (runs
  `ca1d40d0-a8d1-6e3d-5933-9932b7538e91` in 58 s and
  `73ef39b8-5fe4-5bd2-a2cd-1179e3c65450` in 110 s), so generation 19 bounds
  a page at 8. The orphaned run's worker was not read.

On revision 8, attempt `bccc2dfb-6a81-47b1-bb26-9ea1a9e92c14` is
`ACCEPTED`: T1 through T9 `PASSED` and its delivery proof `FULFILLED`
(`docs/gke-staging-2026-12-06`). T7 began 101.5 s into the 170 s budget
and its last run ended at 117.1 s.

A change to the facade is a change to the host, so the evolution attempt
was made again on revision 8, after its only host change. Every step ran on
Pod `sfx-api-bf5d54b8c-7tsh6`, with no restart between the first step and
the verifier:

| Step | Operator run | Catalog | Invocation |
| --- | --- | --- | --- |
| read | `ea5aa059-05b7-0bc4-54de-f6d6fd603412` | `sha256:51b3c11c…`, pointer `1796537630370268` | |
| publish release 1 | `cd4716d0-e404-cf17-7048-2771a1f0873b` | `sha256:bc16c5fede21d38a5c247ad49caeff6148b8fe5cd52e9496ff76de21098b7012`, generation 9 | |
| activate release 1 | `69dee5a5-56e7-cf7d-3aa7-4f47cb8ee57a` | pointer `1796563069191392` | `4501b66a-731c-bb19-7aa7-699e44ad0c72`: release 1's expected outcome |
| publish release 2 | `f235931c-957b-836e-5f7a-36fb0cefadd6` | `sha256:fbfc945d850a8c09fbe6bcdf6e46f928c9e4755fee4f09c5c455f2752c9f1088`, generation 10 | |
| activate release 2 | `5495a308-161e-5ff5-7d10-900be4705534` | pointer `1796563223569299` | `6c266801-120b-f7f7-e2a5-f7915ee14823`: release 2's, with `wouldChange` |
| roll back to release 1 | `c89fbeef-6a16-a566-0a74-0ea0ec4d0b18` | pointer `1796563341470729` | `422888c8-6544-6692-9a6a-d7afcccc251c`: release 1's again |
| publish without it | `3b6d1578-d664-35ab-09a4-3a6f7a82ef2c` | `sha256:18923cd3dbb3c1f63025a6b433ce5e96d97443e35c2533fb4ca7b9e07a0551cd`, generation 10 | |
| activate the retirement | `bf3fee80-245e-fdc1-18aa-72c08deb4e38` | pointer `1796563491470556` | admission refused `CAPABILITY_NOT_DECLARED` |

The active catalog is `sha256:18923cd3…`. It holds generation 6's
capabilities and operations and descends from revision 8's release 1. The
verifier, run `770a5138-2a4f-06de-329b-dcc65081f8e5`, cited these four
steps and did not complete. The bookkeeping kernel again refused one of
its projections `INPUT_TOO_LARGE`, and the run's events stopped. The
refused item was the run's end, not an observation: the run's end carries
the worker's delivery as it came, and this verifier's delivery held its
execution record, larger than one line (`features/host-facade.feature`).
Revision 9's kernels shorten such a delivery.

On revision 7, attempt `4c2253c8-aab1-4bba-ab4d-ab901112769b` is
`ACCEPTED`: T1 through T9 `PASSED` and its delivery proof `FULFILLED`
(`docs/gke-staging-2026-12-06`). T7 began 104 s into the 170 s budget and
its last run ended at 119 s. Every acceptance run is in the estate's
activity (`read-estate-execution-activity`, run
`b5046f38-a984-00de-ada8-e70e039a28fc`).

On revision 7, `preview-ontology-concept-rename` was published, revised,
rolled back and retired through the declared publisher, with
`catalog/preview` and the input of its first fixture. Every step ran on
the same Pod:

| Step | Operator run | Catalog | Invocation |
| --- | --- | --- | --- |
| read | `a4c9e5f4-d215-0c2f-dc0b-01b0a7cbdda6` | `sha256:574932688a…`, pointer `1796530920140471` | |
| publish release 1 | `18a743be-2614-236e-d499-5b72c5b3ce1c` | `sha256:3095f66d32e97f5f8b6b5ab2d8cabafba97e62c02278c0cb9d2b356e7ea784b2`, generation 7 | |
| activate release 1 | `cb0f0f98-c0b2-0642-3e39-2dcc0036ae85` | pointer `1796537186131720` | `a94063bc-2c45-6b50-57bb-0df9ad3d33e4`: release 1's expected outcome |
| publish release 2 | `ab44fcb6-bd2c-2305-d1bd-52bb364e1937` | `sha256:d5a4c1692ac4c9e97540472334dc882877016eeb622394c136a2e5607a2adbe9`, generation 8 | |
| activate release 2 | `202b9fa3-ee02-1669-81f1-25e0b11da4df` | pointer `1796537351948409` | `2084c66e-b8f6-730c-93bd-87e9ee1538c7`: release 2's, with `wouldChange` |
| roll back to release 1 | `af34d592-8d51-2f55-a4ce-6d6b558348f1` | pointer `1796537473190961` | `6ab74377-e432-b89c-c698-f1d7976ecb9e`: release 1's again |
| publish without it | `bf350d62-2985-b284-59fc-b9afe20fd432` | `sha256:51b3c11c9962748de8676c5b8749513c6f46e8ddb96157290a2916cbf077fc75`, generation 8 | |
| activate the retirement | `7f53f989-81d3-acb6-17d6-3528a4b29ff5` | pointer `1796537630370268` | admission refused `CAPABILITY_NOT_DECLARED` |

After this attempt the active catalog was `sha256:51b3c11c…`. It held
generation 6's capabilities and operations and descended from release 1.
The run `verify-capability-evolution`,
`8d63cb96-c72e-a306-c8c1-a6d9f96862e7`, cited these four steps and did not
complete. Its kernel wrote more observations between two event
projections than one 8 MiB envelope holds. The bookkeeping kernel refused
the projection `INPUT_TOO_LARGE`, and the run's events stopped. The
verifier's verdict was not stored. Revision 8 splits such projections.

On revision 5, attempt `ded057f4-e71f-4760-acc5-30ab2a5a4d78` is
`ACCEPTED`: T1 through T9 `PASSED` and its delivery proof `FULFILLED`
(`docs/gke-staging-2026-12-06`). Two earlier attempts on revision 5 ran
while the Pod was still busy with the three operator runs. Attempt
`e8ac00bb-164c-4a5f-b92d-0a1614184b2a` returned `REJECTED`, with T7
`ACCEPTANCE_BUDGET_EXHAUSTED`, and attempt
`0de6c8d9-8586-4c4f-bfcf-9bb0f740a85a` returned
`ACCEPTANCE_CLIENT_FAILED` 503. Even on a quiet Pod, T7 began 138 s into
the 170 s budget and its last run ended at 163 s. Run completion, traces,
facts capture and session rechecks all waited on the one drawing reader's
kernel until revision 7.

On revision 4, the public hosted execution acceptance receipt for attempt
`9a128163-8f3c-4c4f-8d29-7e8f2cd9901d` is `ACCEPTED`. T1 through T9
each returned `PASSED`. The client verified delivery for run
`91bf1913-91e3-2586-a464-0b52af9dc3ca`. This retry followed an earlier
`ACCEPTANCE_CLIENT_FAILED` during the catalog exercise. Read the receipt
with an authenticated GET to
`/sfx/v1/hosted-execution/acceptance/9a128163-8f3c-4c4f-8d29-7e8f2cd9901d`.

The release uses SDA `29a2e01c36a2289e4b5e52cfa3c56f37b2708d07`.
The isolated GKE checks ran the first preview revision, the second and
the first again in one process per language. C#, Node, Python and Java
each returned all three expected outputs and execution pins. To repeat
that check, run `tools/tests/verify-catalog-kernels.py` in the installed
host environment with the unlocked vault and the fixture array on stdin.

The initial catalog carries the 17 content operations and the estate-scope
operation. Its declarations compile at activation. Their generated fixture
arrays are empty. Check the authenticated content API and a published
website asset after activation. During the isolated check, activating the
catalog made the content sites route available on the same Pod. The public
asset matched the v6 response byte for byte. A deliberately incorrect
preview fixture produced `HOST_CATALOG_FIXTURE_FAILED` and the pointer
stayed at object generation `1796523317114858`.

On a cold start the facade admits two kernels at a time. Two attempts to
start all of them concurrently against the populated catalog produced SQL
connection failures. The deployment uses Recreate and needs time for the
home volume to attach, every kernel to answer and the load balancer to
mark the backend healthy.

### Staging evolution proof on 2026-12-05

Verifier run `fd225889-d204-0dee-1b9b-ae00aca87054` returned `HELD` for
all six properties on facade instance `fe22481f-c886-41a3-ac90-ee8192caf162`.
Use the operator session to read the retained receipt.

```powershell
node $client run fd225889-d204-0dee-1b9b-ae00aca87054 --events --auth user --endpoint $origin
```

| Step | Activation run | Invocation or refusal |
| --- | --- | --- |
| Add preview | `dc6dc2f3-8a23-6dd4-00cc-e506dff14487` | `cb74e814-12aa-c17a-479e-975f981f3fa7` |
| Revise | `c8508fb1-eb1c-44b5-0e4a-1b9ed2437858` | `4746ec45-8c37-1cae-bc7a-d5a87098cd6c`, then `a9802c43-bee7-9d92-e5c5-35fc136cc69f` |
| Roll back | `27b212b7-450f-7df1-2449-50ff02a8d30c` | `b80bc648-b00a-a01c-df94-7c3e636953e7` |
| Retire | `ca23e9a8-db2e-6b79-afdc-20110dd63d8d` | HTTP 422, `CAPABILITY_NOT_DECLARED` |

Worker 189 returned the original result, then the revision with
`wouldChange: true`, then the original result again. Separate resident
processes in the staging Pod followed both live pointer changes in each of
the four languages and successfully executed the explicit revision 2 pin
after rollback. This exercised delayed delivery by supplying its pin
directly. The public verifier checked the admission and terminal execution
authorities of the cited runs.

The verifier completed and retained its trace, but the subsequent estate
activity capture exceeded the normal 55-second kernel deadline. For this
run we checked the four retained chunk hashes and cursor sequence, then
replayed the 1,422 events preceding `run.exited` through
`capture-estate-live-observation-facts` in an isolated kernel with a
longer deadline. It inserted 92 facts with zero conflicts or duplicates.
The authenticated provenance reader returned four entries for the run.
Large traces can still exceed the deployed capture deadline.

The final catalog digest was
`sha256:1c498f8f74ee3eb12db88373ac5627bc411ba4bf0a0df2358eb86ac2d91dbea0`
at pointer object generation `1796525025004528`. Its 18 document digests
and operations matched the initial publication. Use the full revision
when comparing runs. Two branches after a rollback can have the same
numeric generation.

## Verified v6 release

On 2026-12-05 the single staging Pod switched to SDA
`f610728a1ddfb80e9f16f9f58bd9c3d82382cff0` in image
`sha256:8725e1266df93525753f15c3b1df4382f4a03f981ca1cae246b27c9cea45f5da`.
The authenticated profile digest is
`sha256:8186d74d53b4fb91b78aed146ad9274cb1f7b9d297c4f4599e4edd16c61f2012`.

T1 through T9 passed locally and at the public origin. Staging attempt
`e8ff9f47-cb21-4314-be84-e61b173667a1` returned an ACCEPTED v2 receipt.
The client compared its bytes with retained readback and produced a FULFILLED proof.
Use the matching source client below with `read-hosted-execution-acceptance` and
`{"attemptId":"e8ff9f47-cb21-4314-be84-e61b173667a1"}` to retrieve the record.
The v5 record also verified after replacement.

| Hosted execution | Staging run ID |
| --- | --- |
| C# | `d7a2d8d4-b045-fd5d-bdc2-22c5889ddcf1` |
| Node | `55d49f02-be35-6cb9-149b-a4a6ffd61e05` |
| Python | `96205609-82fc-fd52-f09e-614c500bc777` |
| Java | `6539448a-3f1d-35e8-c9aa-308078c2fede` |
| Node calling Python | `6372accb-da68-bc8f-22cc-e937d471ceec` |

The estate retained admission and return facts for every row, including both sides of the crossing.
In a separate check, fresh processes using the installed worker commands inside the local container
and staging Pod all resolved `count-declared-capabilities` with document digest
`sha256:6dace374fafb7655879fb0298948268c76c344bce87e6a87c47feb281087cb16`.
All eight normalized results matched. These checks do not establish capacity under sustained load.

For rollback, verify the desired revision in deployment history before undoing the rollout.
Revision 2 at cutover used v5 image
`sha256:8e995d84df37b95246b60f76300a525e0035ff366f7e154dd5671b8ab49e85f2`.
Restore both image references, the image digest setting and the matching environment together.
Recreate interrupts service while the Pod restarts. Keep the home claim.

## Apply and check

Use an isolated kubeconfig for this cluster. The manifest assumes the namespace,
the `vault` Secret, the reserved global address `sfx-api-staging-ingress`,
and the private network with Cloud NAT already exist.

```sh
gcloud container clusters get-credentials sfx-api-staging --region us-east4 --project sidefx-514513
kubectl apply -f deploy/gke/staging.yaml
kubectl -n sfx-api rollout status deployment/sfx-api
kubectl -n sfx-api get pvc,ingress,managedcertificate
curl -i https://api-staging.sidefx.io/sfx/v1/session
curl -i https://api-staging.sidefx.io/sfx/v1/nope
```

Expect a trusted certificate, then 401 `CALLER_REQUIRED` and 404
`OPERATION_NOT_DECLARED`, respectively. The load balancer probes a separate
listener on port 8081 that checks the API socket. These checks do not establish
authenticated acceptance. DNS points to `34.111.46.109`. Azure SQL allows
the NAT address `136.70.73.181`.

The initial Azure image digest was
`sha256:b5ac4438fc0e22dbaf75fd247baee0d3c32cd45927d1cd4e493082170949e04f`.
The registry copy changed the manifest digest. Both images have config digest
`sha256:ef8eb167effe2a3339d632fb0baa1f98cc4d083a843de2e4e14aa454b9d34c1f`.
The original GKE build derived a separate image from that copy. It bound the v5
profile, probe plan, receipt schemas, discovery text and bundle pins to GCP.
Build from this directory. After pushing, update both image references and
`SFX_API_IMAGE_DIGEST` in the manifest to the new registry digest.

## Authenticated acceptance

Use the matching sfx-platform checkout's `clients/api/sfx-api.mjs` with the existing operator login.
The client verifies discovery bytes against the authenticated origin, compares every advertised
kernel digest and checks the returned receipt against an independent readback. It also recognizes
the pinned historical GKE v5 receipt for attempt `0b5e483b-9e32-4b69-bb38-6b60a908134e`.

```powershell
$origin = 'https://api-staging.sidefx.io'
$client = 'C:/lab/repos/sfx-platform/clients/api/sfx-api.mjs'
node $client capability observe accept-hosted-execution-profile --input '{}' --input-type json --json --auth user --endpoint $origin
```

Require an ACCEPTED receipt and FULFILLED delivery proof. Compare the image digest with the running
Pod and keep discovery, receipt, readback and proof together. A failed or uncertain attempt has its
own identity. Read it back before starting another.

## Building and verifying the four-language image

Pass `BASE` explicitly. The Dockerfile default is the historical C# base.
Build the [full Linux image](../../README.md#build-the-four-kernel-image-locally) first. From this directory,
use that image as the base to test the GKE origin and the common bundle pin in all four provider authorities.

```sh
docker build --build-arg BASE=sfx-api:four-kernel-local -t sfx-api:gke-four-candidate .
```

Run [local language acceptance](../../README.md#run-local-language-acceptance) with the candidate tag.
It covers the four language-specific providers and the Node-to-Python crossing using fixture estate rows.
Also check startup with real estate access. All 18 processes must agree on the host settings before port
8787 opens. There are four C# request kernels, five workers, four bridges, one publisher, one drawing reader,
two bookkeeping kernels and one facts capture kernel. The Pod requests 4 vCPU and 8 GiB.

The API container reads the `vault` Secret through `envFrom`. With
`SFX_JAVA_ESTATE_FROM_VAULT=1`, the facade uses the installed Python credential resolver after
the keyring opens. It passes the released estate connection only to Java workers and bridges.
Leave `SFX_ESTATE_CONNECTION_STRING` unset in this mode. The health sidecar needs no credentials.

The GKE build derives v6 discovery from the four install manifests and declared queue limits.
T3 checks refusal at admission, T8 checks each exclusive provider and T9 checks the paired
Node-to-Python events. The historical v5 readback stays available. This release keeps the serving
three-step run-state read. The experimental timing projection assumes a nested call preserves
the caller's fields, which this SDA revision does not do.

For the separate estate resolution check run `tools/tests/verify-resident-resolution.py` inside the
image as the runtime user with the unlocked session bus and the same Java source setting. It requires
completed provider testimony in every language and matching results for the estate document
`count-declared-capabilities`. The fixture check alone cannot establish those results.

Match the four T8 run IDs and the T9 run ID to admission and return rows in
`model.execution_fact`. The crossing must retain both the outer and nested executions.
Compare each T8 artifact digest to the resolution output. Check the registry manifest
against the Pod image ID and the manifest config digest against the tested local image ID.
Read the historical attempt again after replacement to verify persistence on the home claim.

## Vault and cutover

Keep one replica. The regional disk holds the writable vault under
`/home/sjones/.local/share/sfx/vault/vault.json`. The initial disk has reclaim
policy `Retain`. Check that policy again if replacing the volume. Back up the
latest sealed file before any migration.

The pod reads a Kubernetes Secret. Secret Manager holds copies of the three
original Key Vault values under their Azure names. Rotation is manual. The
Kubernetes values are `SFX_CREDENTIAL_VAULT_KEY`,
`SFX_CREDENTIAL_VAULT_KEY_RECORD_B64` and `SFX_CREDENTIAL_VAULT_B64`. The
last value seeds an empty disk from the current sealed App Service file.
Changing it does not overwrite an existing vault. Keep secret values out of
manifests, logs and shell history.

Before switching consumers, run authenticated hosted acceptance, pause vault
writes, compare both sealed files again and reconcile any changes. Verify the
result on disk and refresh the recovery copy. Record the origin and effective
time in the SLA when consumers move. Keep Azure available for rollback and
reconcile any later GKE vault writes before reverting.
