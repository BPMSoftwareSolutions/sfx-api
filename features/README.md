# Canonical features of sfx-api

Proposed for the owner's review, 2026-11-02. Seventeen files replaced the twelve feature files that were here at
`a57ebba`. On 2026-11-03 the declared-read provider's feature became a provider capability's,
answer-host-declared-read.feature. Five more were added for the host's other provider capabilities, eleven for the
capabilities the ingress and the frontdoor invoke that had none, and one for the bundle-read provider. Those eighteen follow the owner's example
(`.tmp/tmp_data.txt`): each file carries its own status tags and terms, and each scenario names the entry capability and
every provider it invokes.

What this is: the behaviour of the sfx-api host as Gherkin, with one canonical feature per capability the host
declares or needs, its provider capabilities included. The facade (`host/serve.py` with `deploy/`) and the container's
vault each get one too. Each behaviour is stated once. Where the host does something different today, the scenario
states what it must do. Its status says whether that is built, and a finding tag says how today's host departs from it.

The features live in this repo, not in the estate. The host's own behaviour is not part of the estate it serves.

## The owner's direction

Given on 2026-11-02 in the session that wrote these files. It is not yet retained anywhere else.

1. "If you take a look at the history of this serve.py, you'll noticed that the intention was for it to be a facade,
   while everything else is declared up to the profile schema boundary via SEJ."
2. "The problem I have is that not all the behavior is clearly canonicalized in .feature files. That means we most
   likely have hidden authority, fallbacks, and misaligned scenarios. We need all the behavior accounted for in
   .feature files."
3. "I think the smart thing to do is to not make the serve.py apart of the estate. We don't circular hosting. The
   estate is for the consumer so that means the consumer can own the host in its estate. However, we do have the
   ability to declare the capabilities in SEJ (semantic executable JSON), and keep them in this repo. The SEJ can be
   resolved by the kernel without being apart of the estate."
4. "The features need to be canonicalized and written up like this."

Given on 2026-11-03:

5. "providers are declared capabilities as well."
6. "You'll need to create feature files for the capability providers because they are capabilities as well with
   scenarios"
7. "Nothing ... dictates C# in the kernel. You decide by declaring up to the profile schema boundary."
8. "that's why I gave you this ... example to follow accurately."
9. "our canonical features need to call out the SLO targets (SLA, SLI, etc.) so we don't lose our ... performance
   strategies"

Given on 2026-11-30, endorsing a design with "Let's do this":

10. "I'd start with one sfx-api application container per Pod, with three resident SDA kernels inside it. Each ready
    Pod would have a Node/TypeScript kernel, a C# kernel, and a Python kernel. Use a shared Linux worker-node pool."
11. "Have the host supervise at least one warm execution slot per language. Keep role and language as separate
    configuration choices. For example, the existing C# publisher can stay on C# while capability workers gain Node and
    Python slots. Add a readiness check that reflects whether all three have initialized with the expected release and
    can answer a lightweight declared invocation."
12. "The host should read the admitted provider bindings for an invocation and select a kernel that can satisfy them. A
    Python-only provider goes to the Python kernel. If one graph requires both a Node-only provider and a Python-only
    provider, choosing a language once at the start cannot satisfy the whole graph. That case needs an explicit
    host-owned bridge at the declared invocation boundary, preserving the run identity, result, and failure across the
    handoff. This keeps the consumer's declaration intact."
13. "I'd verify the design with four acceptance cases through the normal API: one capability with a Node-only binding,
    one C#-only, one Python-only, and one that crosses languages. Each should report which kernel and provider actually
    executed. For availability during a node failure, run at least two ready Pods on different nodes. Before enabling
    that second replica, address the host's process-local run registry and pending queue so a follow-up request reaching
    another Pod can still find its run."

The design's bold markup is dropped in these quotes. Read against direction 1 and the approved line below, "the host
should read the admitted provider bindings ... and select a kernel" is a declared capability, select-api-run-language,
and the facade only routes to the language it answers.

Given on 2026-12-05, endorsing [docs/stable-evolvable-execution-surface.md](../docs/stable-evolvable-execution-surface.md)
and its example `docs/Ontology-Command.zip` with "Let's do this":

14. "The addition, modification, activation, retirement or replacement of any capability expressible through the
    admitted execution substrate shall require no modification, rebuild or redeployment of the API host."
15. "The API should have no ontology-specific controller, maintenance-specific service, or capability-specific routing
    logic."
16. "Publishing a declaration to cloud storage must not automatically grant execution authority."
17. "I would make this a formal acceptance exercise within your existing hosted execution verification framework."
18. "Reactivate the first declaration and verify that the original behavior returns through the same running host."
    "We should also establish that resident workers recognize new authority generations without restarting and that an
    already admitted run retains its resolved capability revision throughout execution."
19. "Given what is already in your repository, I would preserve the existing declared-read boundary and introduce cloud
    storage as a selectable authority source."

Given the same day, after the first features of 2026-12-05 had put cloud storage aside:

20. "there is a reason why I am specifying "cloud storage" for the API host. Because the estate database is a high change
    surface (which is risky for API host configurations) and the capability surface for the ontology. The API host
    needs to own capabilities stored as semantic executable JSON in cloud storage as the stable surface and isolated
    specifically for the API host."
21. "We're building out the frontend designs now, so BFF (backends for frontends) will be seemless."
22. "Keep in mind that the sfx-platform will be where the maintenance screens get implemented."

Given the same day, after the catalog was deployed to staging:

23. "Let's address the remaining limitations, especially moving publication policy out of C# and into declared
    capabilities, then rerun acceptance testing."

Given on 2026-12-09, after a 406,100-byte publication hung, and a 9,843,303-byte request took 188.7 s at the client and
5.3 GB:

24. "We don't want these limits on our requests. We will be handling large requests."
25. "We need the capability catalogue declarations to determine limits so that limits are configurable without
    redeploy."
26. "The beautiful thing is for us not to try to mask the design issue with patching for limitations. The product needs
    to be reliable at scale."

Directions 24 and 25 are in host-facade.feature. Direction 26 is carried out in [docs/scale/](../docs/scale/README.md):
what the load stress found, and the staged strategy that makes the product reliable at scale.

Direction 20 places cloud storage: it holds the host's own capabilities, isolated from the estate, which stays the
consumer's and the ontology's. That keeps direction 3, because nothing of the host goes into the estate. It replaces the
2026-11-03 settlement that the host's declarations ship inside the image, except for the bootstrap bundle that reads,
publishes and rolls back the catalog (publish-host-capabilities.feature). The backends for sfx-platform's maintenance
screens are host capabilities, published there (directions 21 and 22).

Approved on 2026-11-01 (estate-live-observation-declared.feature): "The hosting facade holds connections and the
channel's buffer and does what the declared capabilities answer; it decides nothing itself."

Approved to build on 2026-11-03: the owner committed these features in `4826b9f` and, given the plan to build on them,
said "Let's proceed and get this work done." The same day, the host's declarations were settled as never declared into
the estate: "The host's declarations shouldn't go into the estate at all. They ship inside the new image, from this
repo, in the one deploy", answered "Okay, that's better." The provider's feature, now answer-host-declared-read.feature,
was corrected to that.

## Tags

Status, one per scenario:

| Tag | Meaning |
| --- | --- |
| `@status:proven` | ran on sfx-api-test or against the estate, and the run is cited |
| `@status:probed` | ran on its own against the estate or sfx-api-test; README.md, Verified, records it without a run id |
| `@status:installed` | the host or its declarations do this today. Read from `host/serve.py`, `deploy/` or `declarations/` at `a57ebba`, or from SDA at `93a7a56`, not from a run |
| `@status:unchecked` | showing it needs a run, and this repo cites none |
| `@status:not-built` | the owner's direction or an approved scenario requires it, and nothing implements it yet |

Approval:

| Tag | Meaning |
| --- | --- |
| `@approved:2026-11-01` | the owner approved the scenario on that date. Its comment names the feature it came from, and its steps keep their exact words |
| `@paused:2026-11-01` | the owner paused it. Nothing in it is built or accepted until the owner resumes it |
| no approval tag | proposed for the owner's review in this canonicalization |

`@deferred` and `@phase-2` keep the meaning they had in estate-live-observation.feature. The `@decided` scenarios of
estate-live-observation-declared.feature carry `@approved:2026-11-01`, and their comments say they were decided.

Findings, where today's host departs from the scenario:

| Tag | Meaning |
| --- | --- |
| `@finding:hidden-authority` | the host decides it in code, in host data the code interprets, or by its platform's default |
| `@finding:fallback` | the host recovers silently, retries, or puts a default in place of an answer |
| `@finding:misaligned` | an approved scenario or the owner's direction says otherwise, or it was built against a feature that is not approved |

Dependencies:

| Tag | Meaning |
| --- | --- |
| `@capability:<id>` | the entry capability under test. On a Feature it applies to every scenario |
| `@component:<id>` | the part of the host under test, where that part is not a capability |
| `@provider:<id>` | one required provider capability, case for case, by the identity its binding declares: a capability a step invokes through `generic-capability-invocation.v1`, a platform capability a port binds (such as `sfx-api-ingress-resolve-port.v1`), or a capability a directive has the facade invoke |
| `@binding:<id>` | a provider module the capability's declaration binds to a port, by its `providerId` (2026-11-02 features only) |
| `@issue:<n>` | the sfx-api issue the feature answers |
| `@slo:<id>` | the service level the scenario states, by its id in "Service levels" below |

In the six provider features of 2026-11-03, as in the owner's example, `@capability` and `@provider` are on each
scenario. Each provider's ids were read from the estate's compiled declarations (run `4d1c2e4f`). In the features of
2026-11-02 they are still on the Feature, as `declarations/` names them, and were not narrowed to the scenarios whose
runs invoke them.

## Service levels

Each feature calls out the service levels of what it covers, as scenarios tagged `@slo:<id>`, so that a later change
cannot lose a performance strategy without failing one.

| Term | Meaning |
| --- | --- |
| SLI | service level indicator: what is measured, where, and how |
| SLO | service level objective: the target an SLI must meet |
| SLA | service level agreement: a bound the API commits to its callers. Here, the bound App Service puts on every request and the answer the API gives at it |
| baseline | the measurement a target was set from |

Every target is set from the record. Each holds what a measurement showed after a performance change, and its baseline
is cited. A target with no measurement behind it is marked proposed and is the owner's to confirm.

The performance strategies the targets keep:

| Strategy | What it bought | Evidence | Kept by |
| --- | --- | --- | --- |
| Resident kernels, started before the facade listens and serving one envelope per line | warm server time p50 from 4.74 s to 0.88 s, p95 from 7.00 s to 3.35 s | docs/azure-test-2026-10-31.md (image `dbe0814f`, a kernel per request, then `f32450fa`) | host-facade |
| The declaration cache per declared generation (SDA `3296bc1`, the estate's `declaration_generation`) | a warm envelope resolves its 15 definitions with no read: 0.3 to 20 ms, where it took 2.8 to 3.0 s | README.md, Verified (WSL, kernel `39881693`) | serve-api-request, answer-host-declared-read |
| The host's graph runner, carried in each kernel's provider authority (SDA D13) | a delivery's catalog revision lookup reads nothing of the estate, where it read `run-declared-graph` again on each delivery | answer-host-declared-read.feature (the image's language check) | answer-host-declared-read |
| Run workers apart from the request kernel | a request is answered while a run executes | README.md, Verified (the facade against a stand-in kernel, 22 checks) | host-facade, admit-api-run-live |
| Shared session rechecks | one recheck per interval serves every stream of a session: 3 rechecks, not 6 | README.md, Verified (stand-in) | check-api-session |
| Bounded channel batches and retention | a publish carries at most 200 events or 1 MiB; replay holds at most 20000 frames or 32 MiB | declarations/25 (today's values in sfx-api.config.json) | publish-, subscribe-estate-live-observation |
| The trace in bounded chunks | a run's trace is retained in chunks of at most 2000 events or 524288 bytes | run `f8a01553`: 4 chunks to cursor 43 (README.md, Verified) | append-api-run-trace, sfx-api-run-trace-encode |

The objectives, their targets, baselines and the scenarios that state them are in
[docs/sla/slo-catalogue.json](../docs/sla/slo-catalogue.json), under the host's service level agreement
([docs/sla/host-sla.md](../docs/sla/host-sla.md)). What the retained record supports for each is in
[host-sla.md §3.3](../docs/sla/host-sla.md#33-what-the-record-shows-today). A scenario's `@status:proven` is not attainment:
only qualified observations in [docs/sla/ledger/](../docs/sla/ledger/) are.

Performance debt the record names, with no target yet (README.md, Next 5): the frontdoor's two SQL reads each open the
vault and a connection; each kernel's second request refreshes once more than it needs to; the declared read cache is
not served.

## Terms

| Term | Meaning |
| --- | --- |
| facade | `host/serve.py` with `deploy/start.sh`. It holds connections, starts and supervises kernels, writes what they answer and fans in what they write |
| kernel | a resident `KernelEntry` process the facade starts. It takes `sfx-command-delivery.v1` envelopes |
| envelope | one delivery to a kernel: a request subject, its input and, for a sampled run, its observation member |
| directive | an answer of content type `application/vnd.sfx.host-directive+json` that tells the facade what to do: execute-run, stream-run, stream-estate or respond |
| run | an execution admitted by admit-api-run-live and executed by a run worker |
| run event | one entry of a run's events. A run stream sends it, the trace retains it and the channel publishes it |
| channel | the estate live observation channel at `GET /events` and `GET /sfx/v1/estate-execution/stream` |
| frame | one server-sent event the facade writes unchanged |
| position | a frame's seq on the channel, counting from 1 in each channel instance |
| run window | the positions of one run on the channel, as publish-estate-live-observation answers them |
| bookkeeping | the capabilities the facade executes around runs and streams: session rechecks, trace retention, completion, fact capture, and the channel's own publish, select and subscribe |
| host's own authority | the declarations of this repo's capabilities and the API interface |
| provider capability | a declared capability that a step of another capability binds; it is declared up to the profile schema boundary, its program in a DEPENDENCY, one per runtime language |
| pinned bundle | the host's own declarations in SEJ, kept in this repo and pinned by the digest of their manifest |
| estate | the consumer's database of declarations and data. The host reaches it for the consumer's data and the consumer's capabilities |

## The features

| Feature | Under test | Scenarios | Approved | Paused | Proven | Probed | Installed | Not built | Unchecked |
| --- | --- | --: | --: | --: | --: | --: | --: | --: | --: |
| [host-facade](host-facade.feature) | the facade | 61 | 5 | | 2 | 2 | 33 | 19 | |
| [read-api-host-configuration](read-api-host-configuration.feature) | proposed capability | 7 | 1 | | | | 1 | 6 | |
| [answer-host-declared-read](answer-host-declared-read.feature) | proposed provider capability | 29 | | | 1 | 3 | 3 | 22 | |
| [sfx-api-host-catalog-read](sfx-api-host-catalog-read.feature) | proposed provider capability | 9 | | | | | | 9 | |
| [sfx-api-host-catalog-write](sfx-api-host-catalog-write.feature) | proposed provider capability | 6 | | | | | | 6 | |
| [publish-host-capabilities](publish-host-capabilities.feature) | proposed capability | 11 | | | | | | 11 | |
| [sfx-api-host-bundle-read](sfx-api-host-bundle-read.feature) | proposed provider capability | 9 | | | | | | 9 | |
| [select-api-run-language](select-api-run-language.feature) | proposed capability | 11 | | | 1 | | | 10 | |
| [host-language-crossing](host-language-crossing.feature) | the crossing between kernel languages | 8 | | | | | | 8 | |
| [verify-capability-evolution](verify-capability-evolution.feature) | proposed capability | 11 | | | | | | 11 | |
| [preview-ontology-concept-rename](preview-ontology-concept-rename.feature) | proposed capability, published to the catalog store | 7 | | | | | | 7 | |
| [read-capability-details](read-capability-details.feature) | the estate capability the maintenance screens read a declaration through | 4 | | | 1 | | 1 | 2 | |
| [list-ontology-declarations](list-ontology-declarations.feature) | published host capability, the maintenance screens' catalogue | 4 | | | | 2 | 1 | 1 | |
| [read-ontology-declaration](read-ontology-declaration.feature) | published host capability, a declaration in full for the maintenance screens | 4 | | | | 2 | 1 | 1 | |
| [read-ontology-topology](read-ontology-topology.feature) | published host capability, the maintenance screens' topology | 4 | | | | 2 | 1 | 1 | |
| [read-ontology-declaration-set](read-ontology-declaration-set.feature) | published host capability, Run checks' page of up to 8 declarations, a run | 6 | | | 5 |  |  | 1 | |
| [keep-ontology-review](keep-ontology-review.feature) | published host capability, keeps a review as a run's output | 3 | | | 2 |  |  | 1 | |
| [list-ontology-reviews](list-ontology-reviews.feature) | published host capability, Quality trends' history | 4 | | | 2 |  | 1 | 1 | |
| [keep-ontology-change-set](keep-ontology-change-set.feature) | published host capability, keeps a change set draft as a run's output | 3 | | | 2 |  |  | 1 | |
| [list-ontology-change-sets](list-ontology-change-sets.feature) | published host capability, the Change sets list | 4 | | | 2 |  | 1 | 1 | |
| [read-ontology-change-set](read-ontology-change-set.feature) | published host capability, one kept change set | 4 | | | 2 |  | 1 | 1 | |
| [submit-ontology-change-set](submit-ontology-change-set.feature) | published host capability, governed: a change set applied through the estate's declared-change writers | 10 | | | 4 |  | 5 | 1 | |
| [preview-ontology-change-set](preview-ontology-change-set.feature) | proposed capability, a change set's writers run and rolled back | 6 | | | | | | 6 | |
| [coding-agent-conversations](coding-agent-conversations.feature) | published host capabilities, the coding agent's commands: conversations kept as the caller's own runs in the identity database | 11 | | | 6 | | 3 | 2 | |
| [engineering-sql-reads](engineering-sql-reads.feature) | published host capabilities, the API catalogue's Estate SQL and Identity SQL reads: each database as installed, one object whole, the record, a retained source | 7 | | | | | | | 7 |
| [apply-estate-sql-change](apply-estate-sql-change.feature) | proposed capability, an estate SQL change through the API's catalog | 3 | | |  |  |  | 3 | |
| [governed-estate-change](governed-estate-change.feature) | host behavior, a declared change committed only by a governed capability | 6 | | | 1 |  | 4 | 1 | |
| [sfx-api-ingress-resolve](sfx-api-ingress-resolve.feature) | provider capability | 18 | | | 1 | 8 | 5 | 4 | |
| [sfx-api-ingress-compose](sfx-api-ingress-compose.feature) | provider capability | 9 | | | 1 | 1 | 4 | 3 | |
| [sfx-api-run-trace-encode](sfx-api-run-trace-encode.feature) | provider capability | 8 | | | 2 | 1 | 1 | 4 | |
| [sfx-identity-login-open](sfx-identity-login-open.feature) | provider capability | 14 | | | | 2 | 8 | 4 | |
| [sfx-identity-login-derive](sfx-identity-login-derive.feature) | provider capability | 7 | | | 1 | | 3 | 3 | |
| [serve-http-request](serve-http-request.feature) | serve-http-request | 6 | | | 2 | 2 | 1 | 1 | |
| [resolve-http-request](resolve-http-request.feature) | resolve-http-request | 3 | | | | 1 | 1 | 1 | |
| [serve-api-request](serve-api-request.feature) | serve-api-request | 5 | 1 | | 1 | 1 | 1 | 2 | |
| [answer-api-response](answer-api-response.feature) | answer-api-response | 3 | | | | 1 | 2 | | |
| [open-api-session](open-api-session.feature) | open-api-session | 6 | | | | 1 | 3 | 2 | |
| [verify-password-derivation](verify-password-derivation.feature) | verify-password-derivation | 4 | | | 1 | | 2 | 1 | |
| [read-api-session](read-api-session.feature) | read-api-session | 3 | | | | 1 | 1 | 1 | |
| [revoke-api-session](revoke-api-session.feature) | revoke-api-session | 6 | | | | 1 | 3 | 2 | |
| [read-api-estate-scopes](read-api-estate-scopes.feature) | read-api-estate-scopes | 3 | | | | | 2 | 1 | |
| [read-run-state](read-run-state.feature) | read-run-state | 5 | | | | 1 | 2 | 2 | |
| [list-retained-runs](list-retained-runs.feature) | list-retained-runs | 9 | | | 5 | | 2 | 2 | |
| [read-run-output](read-run-output.feature) | read-run-output | 5 | | | 1 | | 2 | 2 | |
| [read-run-graphs](read-run-graphs.feature) | read-run-graphs | 5 | | | | | 3 | 2 | |
| [admit-api-run-live](admit-api-run-live.feature) | admit-api-run-live | 12 | 1 | | | | 5 | 7 | |
| [project-api-run-events](project-api-run-events.feature) | proposed capability | 13 | 5 | | 1 | | 4 | 7 | 1 |
| [open-api-run-stream](open-api-run-stream.feature) | open-api-run-stream | 7 | | | | 1 | 1 | 5 | |
| [check-api-session](check-api-session.feature) | check-api-session | 4 | | | | 1 | 2 | 1 | |
| [complete-api-run](complete-api-run.feature) | complete-api-run | 7 | 2 | | | | 2 | 5 | |
| [append-api-run-trace](append-api-run-trace.feature) | append-api-run-trace | 3 | | | 1 | | 2 | | |
| [publish-estate-live-observation](publish-estate-live-observation.feature) | publish-estate-live-observation | 23 | 14 | 5 | | | 8 | 10 | 5 |
| [select-estate-live-observation](select-estate-live-observation.feature) | select-estate-live-observation | 4 | 2 | | | | 2 | 2 | |
| [subscribe-estate-live-observation](subscribe-estate-live-observation.feature) | subscribe-estate-live-observation | 25 | 14 | | | | 18 | 3 | 4 |
| [capture-estate-live-observation-facts](capture-estate-live-observation-facts.feature) | capture-estate-live-observation-facts | 3 | 2 | | 3 | | | | |
| [read-estate-drawing-changes](read-estate-drawing-changes.feature) | read-estate-drawing-changes | 14 | | | | | 7 | 2 | 5 |
| [capture-estate-live-observation](capture-estate-live-observation.feature) | capture-estate-live-observation | 13 | 2 | | | | 1 | 3 | 9 |
| [durable-credential-vault](durable-credential-vault.feature) | the container's vault | 10 | 9 | | | | 2 | 6 | 2 |
| **Total** | | **491** | **58** | **5** | **45** | **34** | **153** | **228** | **26** |

Findings: 26 hidden authority, 15 fallbacks and 32 misaligned.

The facade and vault rows include the 2026-11-30 staging decisions. The total covers the indexed features.
The hosted execution profile and content features have no row in this table.

On 2026-12-06 the rows of host-facade, capture-estate-live-observation-facts and read-capability-details were recounted
from each scenario's own tags, as every row whose feature changed on 2026-12-05 was that day. host-facade's five GKE
staging scenarios carry no status tag, so its status columns sum to 55 of 60. The other rows were not recounted.

Proposed capabilities these features name:
- `read-api-host-configuration`: the facade's declared settings, read once at start (declarations/25);
- `project-api-run-events`: the run event shape (declarations/26);
- `answer-host-declared-read`: the host's declared-read provider, declared in SEJ in the host's bundle and bound to
  `sda-kernel-declared-read-port.v1` (answer-host-declared-read.feature). Not declared yet.
- `sfx-api-host-bundle-read`: the provider that reads a bundle document only under the digest the manifest names
  (sfx-api-host-bundle-read.feature). Not declared yet.
- `select-api-run-language`: the language a run executes in, and each nested capability that crosses to another
  (select-api-run-language.feature). Proposed 2026-11-30.
- The crossing between kernel languages (host-language-crossing.feature). Proposed on 2026-11-30 as a host provider,
  then built into SDA the same day as resident delivery R5 and R6: the run envelope declares its crossings, and SDA's
  request-named invocation sends a crossed capability to the built-in `sda-kernel-host-invocation.v1`. The host's part
  is the selection and the facade carrying the lines.
- `probe-hosted-execution-csharp`, `-node`, `-python` and `-crossing`, with the providers `sfx-api-acceptance-csharp-only`
  and `sfx-api-acceptance-node-only`: the four language acceptance cases (hosted-execution-profile.feature). Proposed
  2026-11-30. `sfx-api-acceptance-python-only` exists today.
- `publish-host-capabilities`: stores, verifies, activates and rolls back the host's capabilities in its catalog store
  in cloud storage (publish-host-capabilities.feature). It is a bootstrap capability, kept in the image. Proposed
  2026-12-05.
- `sfx-api-host-catalog-read` and `sfx-api-host-catalog-write`: the providers that read the catalog store with the Pod's
  identity and write it with the publisher's credential (their features). Proposed 2026-12-05.
- `verify-capability-evolution`: proves, from the runs an operator cites, that a host capability published, revised,
  rolled back and retired executed on one host instance (verify-capability-evolution.feature). Proposed 2026-12-05.
- `preview-ontology-concept-rename`: the first published host capability and the proof's first subject
  (preview-ontology-concept-rename.feature). Proposed 2026-12-05.

The five provider capabilities of 2026-11-03 are declared today: their programs are this repo's `providers/`, and the
estate holds each as a PROVIDER on its DEPENDENCY definition.

## The declarations

Authored on 2026-11-02 to align with these features. They are files in this repo only:
- none is declared into the estate, now or later: each goes into the host's bundle as its graph source, in SEJ
  (answer-host-declared-read.feature), and none has been run;
- each `config` line was checked only to parse as JSON;
- the facade does not follow them yet, so every scenario they serve keeps its status;
- they go out with the facade change, the provider, the bundle and the pin, in one deploy (answer-host-declared-read.feature).

| Declaration | Feature | What it now declares |
| --- | --- | --- |
| [25-read-api-host-configuration](../declarations/25-read-api-host-configuration.dsl) (new) | read-api-host-configuration | every setting of the outline, with today's values; a 2 s request wait; 64 waiting runs (a proposed number); the busy, queue-full and delivery-failure responses in full; the kernel's queue bounds as null, so its defaults hold |
| [26-project-api-run-events](../declarations/26-project-api-run-events.dsl) (new) | project-api-run-events | each run event and its run stream frame; the lifecycle events; the run's outcome on run.exited; the malformed and cut observations; maxEvents; the run stream's end frame |
| [11-admit-api-run-live](../declarations/11-admit-api-run-live.dsl) | admit-api-run-live | the run's whole plan: envelope, events, trace, completion and facts, each with whether it is published; the 202 in full |
| [12-open-api-run-stream](../declarations/12-open-api-run-stream.dsl) | open-api-run-stream, check-api-session | the starting cursor from after or Last-Event-ID; the head, opening, keep-alive, session-end and end frames; the shared recheck |
| [13-complete-api-run](../declarations/13-complete-api-run.dsl) | complete-api-run | what the run store keeps, composed from run.exited and the delivery's answer |
| [19-publish-estate-live-observation](../declarations/19-publish-estate-live-observation.dsl) | publish-, select-estate-live-observation, read-estate-drawing-changes | the window each frame belongs to; a drawing change's recordedAt from its receipt |
| [21-subscribe-estate-live-observation](../declarations/21-subscribe-estate-live-observation.dsl) | subscribe-estate-live-observation, check-api-session | the head with {instance}; the cursor from since, the selection or Last-Event-ID; a cursor beyond the latest position; the shared recheck |
| [23-read-estate-drawing-changes](../declarations/23-read-estate-drawing-changes.dsl) | read-estate-drawing-changes | each change as the channel event the facade appends |
| [27-serve-api-request](../declarations/27-serve-api-request.dsl) (new) and [sej/serve-api-request.sej.json](../sej/serve-api-request.sej.json) | serve-api-request | the interface carried in the frontdoor's own declaration (serve-carry-interface), with the Last-Event-ID bindings; no interface read |
| [providers/sfx-api-ingress.dependency.json](../providers/sfx-api-ingress.dependency.json) | open-api-run-stream, subscribe-estate-live-observation | resolve-request returns headers.last-event-id, as it returns idempotency-key |
| declarations/17 and 18 (removed) | subscribe-estate-live-observation | the superseded open-api-estate-stream and project-api-estate-events are out of the host's declarations; their estate rows remain |

Every directive is `sfx-api-host-directive.v1`, so the facade can refuse any other. What the facade does with each:

| Directive | From | It carries out |
| --- | --- | --- |
| execute-run | admit-api-run-live | write `respond.raw` and close the connection; queue `run`; execute `run.envelope`; hand what it observes to `run.events`; retain the trace through `run.trace`; complete through `run.completion`; capture through `run.facts`; publish only what is marked published |
| respond | admit-api-run-live | write `respond.raw` and close the connection |
| stream-run | open-api-run-stream | write `stream.head` and `stream.open`; start after `after`; write each event's frame from the projection; write `stream.keepalive` while quiet; write the projection's end frame, or `stream.end` for a run it does not hold; write `stream.sessionEnded`, with the last cursor in place of `{cursor}`, when the session ends |
| stream-estate | subscribe-estate-live-observation | write `head` with the channel instance in place of `{instance}`; replay after `after`, or every retained frame when `after` is beyond the latest position; write `frames` as declared; follow `select`; end at `bound` or at the session's end |

Not declared, and why:
- **Which requests are published, per operation.** Requests stay unpublished (`channel.requests.published` false). Publishing them per operation waits on switching requests back on (publish-estate-live-observation.feature).
- **An ended run's replay from the run store.** The trace is brotli-compressed, and the DEPENDENCY `sfx-api-run-trace` has only `encode-chunk`. A decode program must be declared first. Until then the facade keeps 64 ended runs, as declared.
- **A run the host lost, completed at start.** Waits on sfx-dal (below).
- **A scalar output stored.** Waits on sfx-dal (below).

The frontdoor's live DSL, with its identify stage, was declared without being committed. declarations/27 is rebuilt from declarations/03 and README.md's stage list. It is compared with the live declaration before its graph source goes into the bundle.

## Three kernel languages and the cluster: what is declared and what the facade carries

Proposed 2026-11-30 with the scenarios it splits. Nothing here is built, declared or deployed until the owner approves
the scenarios and this split.

| Scenario | Declared, resolved by a kernel | The facade, or the platform |
| --- | --- | --- |
| Each kind of kernel runs in the languages its configuration names (host-facade) | nothing | the facade's configuration: each language's install root and command, and each kind's languages and instances |
| Each language's kernel boots with the host's provider authority for its language (host-facade) | the provider authority's program per language for every provider the host binds, the bundle read first (sfx-api-host-bundle-read) | starting the kernel with that language's kernel configuration |
| The execute-run directive names the language the run executes in (admit-api-run-live) | the language, answered by select-api-run-language, in the directive | nothing |
| A run executes on a worker of the language its directive names (host-facade) | the language, and each language's waiting bound (read-api-host-configuration) | one queue per language, and the delivery |
| A directive naming a language the host does not run is refused (host-facade) | the failure response and the run's delivery answer | refusing it and logging the directive |
| A run's start names the kernel that executes it (host-facade) | run.started's shape (project-api-run-events) | handing over the language and install digest from its configuration, with the pid |
| Every kernel of every language admits the host's bundle before the facade listens (host-facade) | read-api-host-configuration and the bundle's pin | starting every kernel, waiting for each answer, stopping if one fails |
| A Pod receives requests only once every kernel has admitted the host's bundle (host-facade) | nothing new | the Pod's TCP readiness probe on the facade's port |
| Every selection scenario (select-api-run-language) | all of it | nothing |
| The facade delivers the crossing it is handed and returns the delivery unchanged (host-language-crossing) | which capability crosses, to which language (select-api-run-language); the nested envelope and both lines (SDA R5, R6) | carrying the invocation line to a bridge kernel of its language and that kernel's delivery back as the answer line |
| Crossings execute on bridge kernels, apart from the run workers (host-language-crossing) | how many crossings may wait (read-api-host-configuration) | the bridge kernels, from its configuration |
| GKE staging starts with one serving Pod (host-facade) | nothing | Linux amd64, ingress, readiness and Pod resources; distinct nodes when the second replica qualifies |
| A request about a run is answered the same on any Pod (host-facade) | read-run-state, read-run-output and open-api-run-stream reading the run store | nothing it holds per run; its own feature is owed |
| The first Pod keeps /home across replacement; two Pods share one encrypted vault (durable-credential-vault) | credential storage and resolution through the vault provider | persistent volume for the first Pod, then conditional shared writes and a local keyring per Pod |

## Capabilities that change with no change to the host: what is declared and what the facade carries

Proposed 2026-12-05 with the scenarios it splits (directions 14 to 22). Nothing here is built, uploaded, published or
deployed until the owner approves the scenarios and this split.

The design:
- **The catalog store.** The host's own capabilities are SEJ graph sources in a cloud storage bucket the host alone
  owns, apart from the estate:
  - every document is kept under its SHA-256 digest and never rewritten;
  - a catalog names a generation's capabilities, their document digests and its published interface operations;
  - one pointer names the active catalog.
- **What stays in the image.** The bootstrap bundle: the capabilities that read, publish, activate and roll back the
  catalog, and the frontdoor's routes to them, so no publication can take away the way back. The provider programs stay
  too, because they are code.
- **Publication.** Publishing stores a candidate and grants nothing. The bound operator activates a candidate only
  after it is verified whole, by moving the pointer on the condition that nothing moved it since. A rollback activates an
  earlier catalog, and a retirement activates one without the capability.
- **How runs and kernels follow it.** A run executes the catalog generation its admission resolved. A kernel follows a
  new activation within the declared refresh interval, with no restart.
- **The estate.** It stays the consumer's and the ontology's. Its capabilities still change by governed change, as they
  do today.

| Scenario | Declared, resolved by a kernel | The facade, or the platform |
| --- | --- | --- |
| Every publish-host-capabilities scenario | all of it, in the bootstrap bundle | nothing |
| Every sfx-api-host-catalog-read and -write scenario | the provider capabilities, declared up to the profile schema boundary | nothing |
| A capability is owned by the bootstrap bundle or by the active catalog (answer-host-declared-read) | which source answers, and the catalog generation as the pin | nothing |
| The interface is the bootstrap's operations with the active catalog's added (serve-api-request) | the composition and the refusal of a shadowing catalog | nothing |
| The settings declare the host's catalog store and who may change it (read-api-host-configuration) | the bucket, the pointer, the interval, the bound, the operator and the credential reference | nothing |
| A run executes under the catalog generation its admission resolved (admit-api-run-live) | run.admitted and the run's envelope, from the admission's delivery | nothing |
| A capability nothing declares is refused (select-api-run-language) | the refusal, from the closure read | nothing |
| A run's start names the host instance that executes it (host-facade) | run.started's shape (project-api-run-events) | handing over its facade instance and the image digest the deployment recorded, with the pid |
| The Pod reads the catalog store with its own identity (host-facade) | nothing | the bucket, and a workload identity that may read it and write nothing |
| Every verify-capability-evolution and preview-ontology-concept-rename scenario | all of it: the first in the bootstrap bundle, the second published | nothing |
| The operator's steps: publish, activate, run, verify | nothing new: the installed `sfx-api capability observe` | nothing |

One release brings the catalog store and its providers, the publisher, the bootstrap split, the run's generation and
host instance, and the verifier. It also brings the platform's bucket and identity and the amended kernels ("What waits
on SDA"). After it, a host capability changes by publication, and verify-capability-evolution proves that no other
release was needed.

Where the design departs from the record, checked on 2026-12-05:
- **"resolving capabilities from multiple sources through `sda-kernel-declared-read-port.v1`".** Today the host's
  provider has two sources: the bundle for owned capabilities and builtInRead for every other read (D9). The catalog
  store becomes its third. ADR-0020, decision 3 makes the choice of source the provider's, not the kernel's. "One
  delivery, two sources" (SDA `60aefbb`, D10 and D11) settled coherence across sources. It is not a registry of them.
- **SDA D11.** "A host that changes what its provider serves restarts the kernels it serves." The rule needs amending
  before a kernel can follow an activation without restarting ("What waits on SDA").
- **"an already admitted run retains its resolved capability revision".** Nothing carries what a run read from
  admission to execution:
  - admission registers only the capability id and namespace (admit-api-run-live.json, its register statement);
  - the selection reads the closure on a request kernel (providers/hosted/RunLanguage.cs:26-29);
  - the worker reads it again.

  A delivery already executing keeps its pin. A published capability can keep its admission's generation, because its
  documents are immutable (admit-api-run-live.feature). An estate capability cannot, because the estate serves only its
  current definitions.
- **The admission response.** It also carries `admittedAt` and `capability` (admit-api-run-live.json, its answer).
- **The design's six semantic checks.** They ran on "an independent expression model" outside the estate, so they are
  not evidence here. Their vectors are now preview-ontology-concept-rename.feature's Examples and its release fixtures.
  The digests of the two DSL sources match the design's.
- **The DSL and the operator's script in the example.** The host never compiles DSL, so the two releases are published
  as SEJ graph sources. The script is not a declared tool. Publishing is publish-host-capabilities, run through the
  installed client.
- **Discovery, section 4.** `GET /circuits` already lists the estate's capabilities (list-capabilities), and
  `/circuits/{id}/details` and `/capabilities/{id}/graph` read one of them. "Which operations the current user may
  invoke" has nothing to read from. Admission authorizes no capability per caller: any signed-in principal may admit
  any capability except accept-hosted-execution-profile (the register statement). These features do not cover
  discovery.
- **The maintenance screens.** Their designs are sfx-website's (`designs/ontology-maintenance`). sfx-platform implements
  them (direction 22). The screens read the estate through the API (`/circuits`, `/circuits/{id}/details`). Their
  backends are published host capabilities, each with its own feature once sfx-platform's screens name their calls.
  On 2026-12-06 the screens (sfx-platform `live-circuit/circuit/ontology-review.js`, uncommitted) name three, all
  GET reads of the estate's own capabilities today: the catalogue (`/circuits`, list-capabilities), a declaration in
  full (`/circuits/{id}/details`, read-capability-details) and the estate topology (`/estate-execution/topology`,
  read-estate-execution-topology). Settled 2026-12-06 from the owner's direction: each has a published backend that
  answers the estate's read as it comes, with its own GET operation in the catalog: `/ontology/declarations`
  (list-ontology-declarations), `/ontology/declarations/{id}` (read-ontology-declaration) and `/ontology/topology`
  (read-ontology-topology). All three are active on staging since catalog generation 14 and answered 200 on revision
  9 (deploy/gke/README.md). sfx-platform has moved the screens to them in its working tree (its
  `docs/ontology-maintenance/integration-status.md`). The details read refuses every declaration whose reading has no
  execution operation. Its repair is written and retained but not applied. The owner's direction of 2026-12-06 puts it,
  and every estate SQL change, through the API: "The capability catalogue should provide everything we need to make
  SQL changes cleanly via the API." That capability is not built yet (read-capability-details.feature).
  sfx-platform's request of 2026-12-06 (`docs/request-ontology-maintenance-backends-2026-12-06.md`) names three more,
  built the same day from the owner's direction ("approved, raise the limit and build the batch read next") and the
  owner's three change surfaces (docs/stable-evolvable-execution-surface.md):
  - call 1, a batched declarations read: read-ontology-declaration-set, a run the person starts, up to 16 declarations a
    run, with named sets;
  - call 2, a review history: keep-ontology-review keeps a review as a run's output, and list-ontology-reviews answers
    `GET /ontology/reviews`, the caller's six newest;
  - call 3, change sets: the API keeps a draft, not the estate. keep-ontology-change-set keeps it as a run's output,
    list-ontology-change-sets answers `GET /ontology/change-sets` and read-ontology-change-set answers
    `GET /ontology/change-sets/{runId}`. submit-ontology-change-set, a governed capability (staging revision 12),
    applies a change set whole through the estate's declared-change writers, or holds it; a provider's role is the
    only field with an exact writer, and the recurrence rule is answered as not registered
    (submit-ontology-change-set.feature). A preview is not built: a nested declared change committed on an ordinary
    worker (preview-ontology-change-set.feature; governed-estate-change.feature, nested-declared-change-commits).
  The hosted kernel passes a refuse inside a transformation through as the cell's input instead of failing the run, so
  each of these answers a refusal as a value (read-ontology-declaration-set.feature).

## Where the earlier features went

| Earlier file at `a57ebba` | It was | Now in |
| --- | --- | --- |
| estate-live-observation.feature | approved 2026-11-01 | publish-, subscribe-estate-live-observation, complete-api-run, capture-estate-live-observation-facts |
| estate-live-observation-declared.feature | approved 2026-11-01 | publish-, select-, subscribe-estate-live-observation, complete-api-run, capture-estate-live-observation-facts, serve-api-request, capture-estate-live-observation |
| estate-live-observation-kernel-sampling.feature | approved 2026-11-01 | host-facade, admit-api-run-live, project-api-run-events, read-api-host-configuration |
| durable-credential-vault.feature | approved 2026-11-01 | durable-credential-vault |
| estate-live-observation-failures.feature | paused 2026-11-01 | publish-estate-live-observation |
| estate-live-observation-acceptance.feature | draft | capture-estate-live-observation |
| estate-live-observation-bounded-subscription.feature | draft | subscribe-estate-live-observation |
| estate-drawing-change.feature | draft | read-estate-drawing-changes |
| hosting-facade.feature | record, uncommitted | host-facade, read-api-host-configuration |
| api-runs-hosted.feature | record, uncommitted | admit-api-run-live, project-api-run-events, open-api-run-stream, check-api-session, complete-api-run, append-api-run-trace, host-facade |
| estate-live-observation-hosted.feature | record, uncommitted | publish-, select-, subscribe-estate-live-observation, capture-estate-live-observation-facts, read-estate-drawing-changes |
| host-declared-read-provider.feature | draft, uncommitted | answer-host-declared-read |

Every approved, paused and draft scenario is in exactly one canonical feature. The three records described what the host
did. Their scenarios now say what it must do, and the code they cited is in the comments.

## Not yet accounted for

These are declared in this repo, or have their SEJ here, but no canonical feature states their behaviour yet:
- serve-api-request's stages (declarations/27 and sej/serve-api-request.sej.json), apart from its interface, the legacy
  output path and its service levels;
- admit-api-run-live's idempotency (11);
- the SEJ-pure overlay bindings (01).

These three are declared but nothing the host serves invokes them: no operation of the interface resolves to them and
no live capability names them (the estate's compiled declarations, run `4d1c2e4f`). They need either a feature or a
declared retirement:
- resolve-api-request and compose-api-response (02);
- admit-api-run (05, 06), the synchronous admission that admit-run resolved to before admit-api-run-live (definition
  `253230`, its rollback).

One more gap:
- **The retired capabilities.** open-api-estate-stream (17) and project-api-estate-events (18) were removed from declarations/ on 2026-11-02. Their estate rows are retired by a declared change (subscribe-estate-live-observation.feature).

## What waits on SDA

- **One delivery, two sources.** Answered by SDA `60aefbb` (2026-11-03, D10 and D11): coherence is per capability, a
  delivery reports `outcome.evidence.authorities`, and the declaration cache serves a provider's answers by generation
  and pin ([request](../docs/request-sda-one-delivery-two-sources.md); answer-host-declared-read.feature).
- **A declared capability bound to the declared-read port.** Answered by SDA `1bd400e` (2026-11-03, D12 to D14): the
  binding's configuration carries the capability's graph source, the configured generic invocation runs it on the
  delivery's session, and `sda-kernel-built-in-read.v1` is the built-in read step. The kernel checks no digest; the
  bundle's pin and its check are the host's ([request](../docs/request-sda-declared-provider-at-the-port.md);
  answer-host-declared-read.feature, sfx-api-host-bundle-read.feature).
- **The configured provider's runner and the host's own bindings.** Answered by SDA `05ff751` (2026-11-03, D13 to
  D15):
  - D13 runs the bound capability through `run-declared-graph`.
  - D14's step is realized from SDA's registry.
  - D15 lets the host declare its own overlay rules and providers, and every place a delivery realizes an overlay uses
    them.

  On the kernel built from `05ff751` (artifact `eb800401`), the new facade ran all six kernels on WSL against the
  estate. It answered every request as the host now serving answers it: 404 `OPERATION_NOT_DECLARED`, 401
  `CALLER_REQUIRED`, and 400 `LOGIN_INPUT_INVALID`. Every bundle capability was read under the pin.

  The host declares the bundle reader and its five providers under `.v2` identities
  (`providers/host-provider-authority.json`). The estate's `.v1` copies serve the host now running until the new image
  replaces it, then a declared change retires them ([request](../docs/request-sda-host-provider-bindings.md)).
- **Compiling each declared graph once.** Answered by SDA `9926177` (2026-11-03, rules P1 to P5, CI green). A resident
  kernel holds each compiled plan by the SHA-256 of its declared sources, within 32 MiB, for estate and bundle
  capabilities alike, and the C# compiler is faster.
  - Compiling and realizing the two frontdoor graphs fell from about 500 ms to about 45 ms per warm envelope.
  - The facade's warm p50 on WSL fell from 1.60 s to 1.22 s.
  - The six kernels' memory after use was 1283 MiB, against 1135 MiB before; on `29355da` it was 1172 MiB.
  - Lighter testimony waits on this measurement: executing the cells, testimony included, is now about 145 ms per warm
    envelope (README.md, Verified).
- **Warm envelopes with a provider at the port.** Answered by SDA `29355da` (2026-11-03, rule D16, CI green).
  - The command vocabulary is now read through the declaration cache.
  - The port provider's own reads are cached too, under a `built-in` scope, so a port answer is never served from them.
  - On its kernel (`244e0129`), a warm envelope makes 1 database query, bound or unbound: the session's generation read.
    It made 6 bound and 2 unbound before.
  - The facade's warm p50 on WSL is 0.78 s and its p95 1.08 s
    ([request](../docs/request-sda-warm-envelope-round-trips.md)).
- **The kernel's estate session behind a host-bound port.** This is SDA's next KV-001 step. Until it ships, every delivery needs the estate. SDA bcbdbec (rule D9) closed the other half: the provider now passes a read through `builtInRead`, in the delivery's own session, pin and impersonation, and needs no estate reader or credential of its own (answer-host-declared-read.feature).
- **A capability's bound providers, read before it executes.** Built on 2026-11-30 in SDA's working tree on `797bd83`,
  uncommitted: rule Q1, the built-in port `sda-kernel-provider-requirements.v1`
  ([request](../docs/request-sda-closure-provider-languages.md)).
- **A nested invocation executed by a kernel of another language.** Built on 2026-11-30 in SDA's working tree on
  `797bd83`, uncommitted: rules R5 (the built-in port `sda-kernel-host-invocation.v1`, its lines, and the resident loop
  reading answers while a delivery waits) and R6 (declared crossings in the request-named invocation)
  ([request](../docs/request-sda-cross-language-invocation.md)). The CLI invocation contract admits the request member
  `crossings`. Every deployed kernel reads that contract from the estate's retained copy, so the deploy that brings these
  kernels also updates the retained copy; until then the serving host reads the old one unchanged.
- **A kernel that follows the host's catalog without restarting.** SDA D11 keys the declaration cache by "the estate's
  declared generation and the envelope's pin", and says "a host that changes what its provider serves restarts the
  kernels it serves" (kernel/semantic-authority/execution/declared-read-port.semantic-authority.json, `0c422b54`).
  The catalog store needs it amended, in every language (sfx-api-host-catalog-read.feature,
  answer-host-declared-read.feature). My proposal for the amendment:
  - the bound provider answers a generation of its own once per delivery, as the estate answers its generation;
  - the cache keys the provider's answers by that generation too;
  - an envelope may name it, and the provider then answers under it.
  It is made in SDA, with SDA's conformance, once these features are approved.
- **Java kernels in the host.** SDA `5d48c96` made Java an obligation language. The owner's direction of 2026-12-01:
  "We need parity with C#, and I don't want to see anything less than that", delivered by host providers (SDA
  docs/request-java-host-provider-parity.md). The host now runs a Java worker and a Java bridge (README.md, Deploying).
  - SDA answered the host's [Java port request](../docs/request-sda-java-at-the-port.md) in `c7e5ccf`. The local
    image uses four clean Linux x64 installs from `db87163`, including Java's null-outcome fix.
  - Verified locally on 2026-12-02 with a Java kernel from SDA's working tree, laid out as the image holds it:
    - a resident Java worker answered `read-api-host-configuration` with settings the facade carries;
    - it ran `probe-hosted-execution-java` through its Java-only provider;
    - its estate reads reached the estate-read step within one delivery lifetime.
  - Local image acceptance passed on 2026-12-02. Each of the four language-specific probes reported its provider and
    installed kernel digest. The Node-to-Python probe recorded both ends of its crossing. Invalid sessions and
    incompatible providers were refused. The build and packaged evaluator produced the same host-files digest.
    [Local acceptance procedure](../README.md#run-local-language-acceptance)
  - The Java authority also binds the trusted channel (H2) and a declared-change runner (H3), both host Java code, as
    C# does them in its own code.
  - Java programs for the ingress parser and compose, the child-process probe, run-trace encode and identity-login
    open and derive, and Java ports of the ten C# host-module providers, are declared in the Java authority. They were
    checked against C# on 2026-12-02 (uncommitted):
    - **Byte-identical outputs:** the ingress parser (4,000 raw requests), compose and the probe, through SDA's C# and
      Java interpreters; run-trace encode, on macOS and Linux. The parser's .NET `System.Uri` rules are a Java port
      (`DotNetUri`) that matched .NET on about 1.17 million fuzzed inputs.
    - **The content and publication ports:** they match the C# code on about 48,000 generated cases.
    - **The acceptance port:** its 74 tests pass, including C#'s own checks.
  - The host's remaining parity work:
    - comparing the identity programs' Argon2id tags with C#'s, which needs BouncyCastle run against Konscious;
    - running the same delivery through a C# kernel and a Java kernel against the live estate.
- **A byte input.** Whether the kernel takes a byte input, so a request's bytes reach the ingress unchanged, has not been checked (host-facade.feature).
- **Declared containment of a failed operation.** Found on 2026-12-05 while moving publication into declarations
  (direction 23). A failed operation cell selects only `failure` edges or a matching variant. It never reaches its
  scenario's failure transition, which leaves the scenario cell (SDA `29a2e01c`, SemanticExecutionGraphScheduler). A
  for-each body that throws fails the fold. So a declaration cannot judge a fixture's failure. Until SDA declares
  containment, the host's `sfx-api-contained-host-invocation.v1` (providers/hosted/ContainedInvocation.cs) runs SDA's
  `sda-kernel-host-invocation.v1` and answers a failed delivery's code and message as a value
  (publish-host-capabilities.feature, verify-capability-evolution.feature). Each fixture run is still its own delivery.

## What sfx-platform owes

- **Version 2 of the hosted execution contracts.** sfx-api wrote the profile, receipt, read-result and delivery-proof
  v2 contracts on 2026-11-30. The client verifies the receipt and read-result against the profile discovered on its
  authenticated origin. Version 6 publication is pending. On 2026-12-02 the v2 contracts and client gained Java
  worker, kernel digest and probe evidence, with coverage for three-language receipts. The client reads v2 beside v1
  in the worktree `C:\lab\worktrees\sfx-platform-hosted-profile-v2` on branch `hosted-execution-profile-v2`.
  [Client contract request](../docs/request-sfx-platform-hosted-profile-v2.md)

## What waits on sfx-dal

- **A scalar output.** `evidence.stage_run_output` stages only an object or an array: it reads `JSON_QUERY(@input, '$.output')`, which is NULL for a scalar (identity migration 007). Until it stages any JSON value, complete-api-run keeps only objects and arrays (complete-api-run.feature).
- **The runs this host admitted and never completed.** The runtime role has no SELECT on `evidence`, and `evidence.list_runs` lists one principal's runs (identity migration 002). Completing lost runs at start needs a procedure that lists a writer's unfinished runs (complete-api-run.feature).

## Open questions

Each is a place where the record is unclear or pulls two ways.

**Q1.** Settled 2026-11-03 from the approved scenarios. When complete-api-run fails, the run's run-end is not published,
its streams end when their session does, and the host log names the run and the answer (complete-api-run.feature). The
approved "A run's end is published only after its output is stored" and "A run's output is readable when its run-end
arrives" leave no other answer. Today the facade publishes it anyway (host/serve.py:555-558).

**Q2.** A client that gives up still holds its request kernel until the kernel answers: 30 abandoned requests queued the
next request 68 s (abandoned-request-release). Freeing the kernel at once means stopping it in the middle of an
envelope. That costs a kernel start (no-kernel-start-on-request), and the envelope is not retried, because an envelope
a kernel may have begun is never delivered again (host-facade.feature). Which holds when the two service levels meet?

## Staging on GKE since 2026-12-05

**Q3. Cluster.** One Pod serves in namespace `sfx-api` on GKE Autopilot cluster `sfx-api-staging` in
`sidefx-514513`, `us-east4`. Its API container runs the facade and resident kernels. A health sidecar checks
the facade socket. The deployed v6 release runs C#, Node, Python and Java workers and
bridges. All four resolved the same estate document and passed hosted execution. [Host facade](host-facade.feature) · [Local acceptance](../README.md#run-local-language-acceptance)

**Q4. Endpoint.** Staging uses `https://api-staging.sidefx.io/sfx/v1`. The previous Azure API is available for
rollback. V2 evidence uses the authenticated discovery origin. [GKE release](../deploy/gke/README.md)

**Q5. Vault.** The regional `home` claim persists the sealed vault across Pod replacement. Keep one replica until
concurrent vault updates preserve both writers, a replacement can resolve the stored credentials, and either
Pod can serve live and ended runs and their streams. [Durable credential vault](durable-credential-vault.feature)

## Capabilities that change with no change to the host, since 2026-12-05

**Q6. Answered by the owner on 2026-12-05 (direction 20).** Cloud storage holds the host's own capabilities, isolated
from the estate, which stays the consumer's and the ontology's.

**Q7. Settled with Q6.** A run of a published capability executes the catalog generation its admission resolved, because
its documents are immutable (admit-api-run-live.feature). A run of an estate capability reads the estate as it is
when its worker starts, as today.

No question remains open for these features.
