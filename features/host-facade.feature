# Canonical feature of the hosting facade, proposed for the owner's review, 2026-11-02. Re-derived on 2026-11-03 from the
# facade deployed at 5eb18bf.
# Tags, terms and the owner's direction are in features/README.md. The facade is not a capability, so it names no
# @capability; a scenario that depends on a declared capability names it as @provider.
# Sources:
# - host/serve.py, deploy/start.sh, deploy/Dockerfile and sfx-api.config.json at 5eb18bf, read from the code;
# - the facade's runs on WSL against the estate, where a scenario says so (README.md, Verified);
# - the record hosting-facade.feature it replaces, and the approved features named in the comments.

@project:sfx-api
@component:host-facade
@status:proposed-for-review
Feature: The host is a facade
  As the owner
  I want host/serve.py to be only the frontdoor: hand each request to the kernel and write back what it answers
  So that every meaning and every mechanic the host acts on is declared, and none is written in the host

  "If you take a look at the history of this serve.py, you'll noticed that the intention was for it to be a facade,
  while everything else is declared up to the profile schema boundary via SEJ." (the owner, 2026-11-02)

  "move everything in serve.py to declaration and only include a frontdoor facade (no mechanics) in serve.py." (the
  owner, 2026-11-03)

  Approved 2026-11-01 in estate-live-observation-declared.feature: "The hosting facade holds connections and the
  channel's buffer and does what the declared capabilities answer; it decides nothing itself."

  How it turned:
  - b12a7e5 cut host/serve.py to 33 lines that handed each request to the declared ingress and wrote back its answer.
  - 64f3a28 took it to 289 lines, with a run model, event shape, lifecycle, outcome, completion input, responses and
    stream framing of its own.
  - At a57ebba it was 803 lines.
  - At 5eb18bf it is 927 lines, 716 of them code. Every response, frame and setting it writes is declared, but about 500
    of those lines are a runtime that outlives an envelope: a run executor, a stream server, the live observation
    channel, session rechecks and the drawing poll. The first rule below holds the owner's direction for that runtime;
    the others describe the facade as it is.

  Rule: The facade is the frontdoor and nothing else

    @status:not-built
    @finding:hidden-authority
    Scenario: The facade holds no runtime of its own
      Then host/serve.py starts the kernel, listens, hands each request's bytes to it and writes back each part it answers
      And it holds no run, stream, channel, session recheck or poll of its own
      # At 5eb18bf it holds a run executor (host/serve.py:214-421), a stream server (:439-495, 778-893), the live
      # observation channel (:510-616) and the drawing poll (:619-654). They move into declarations once the kernel can
      # serve concurrent envelopes, answer in parts, keep work after its envelope and keep a provider's state for the
      # life of its process (docs/request-sda-frontdoor-only-host.md).

  Rule: The container starts the host as its runtime user

    @status:installed
    Scenario: The container prepares the runtime user's home on the persistent mount, then drops to that user
      When the container starts as root
      Then start.sh creates /home/sjones on the mounted /home, owned by sjones with mode 700
      And it runs the host as sjones with HOME /home/sjones
      # deploy/start.sh:9-16; deploy/Dockerfile:12 creates sjones with uid 1000.

    @status:installed
    Scenario: The container does not start without its three vault settings
      When SFX_CREDENTIAL_VAULT_B64, SFX_CREDENTIAL_VAULT_KEY_RECORD_B64 or SFX_CREDENTIAL_VAULT_KEY is unset
      Then start.sh exits before the host starts
      # deploy/start.sh:17-19.

    @status:installed
    Scenario: The vault's key record and key come from the settings at every start
      Then start.sh writes the key record from SFX_CREDENTIAL_VAULT_KEY_RECORD_B64 at every start
      And it stores SFX_CREDENTIAL_VAULT_KEY in the keyring at every start
      # deploy/start.sh:5-6 states the rule; :25 and :34 carry it out. The vault itself is seeded only when /home has
      # none: durable-credential-vault.feature.

    @status:installed
    Scenario: No kernel inherits the vault settings
      Then start.sh removes the three settings from the environment before the host starts
      And every kernel runs with the environment the host then has
      # deploy/start.sh:35; host/serve.py:148.

  Rule: Each Kubernetes Pod runs one API application container

    Scenario: Staging runs on GKE Autopilot
      Given cluster sfx-api-staging in us-east4 in project sidefx-514513
      When staging serves requests in namespace sfx-api
      Then one Pod runs one linux-x64 API container on a Linux amd64 node
      And a health sidecar checks the facade socket for the load balancer
      And the Deployment replaces the Pod with the Recreate strategy
      And the Pod requests 4 vCPU and 8 GiB and runs four C# request kernels until the load test sets them
      # deploy/gke/staging.yaml and deploy/gke/profile.py. The owner's direction, 2026-12-06, approving "Raise the pod's
      # CPU request from 2 to 4 and add a fourth request kernel (the acceptance run holds one of three for about
      # 2.5 min)": "approved, do all four in that order". On revision 5 a quiet acceptance used 116 s of request-kernel
      # CPU in 185 s, and the Pod requested 2 vCPU on a 4 vCPU node.

    @status:not-built
    Scenario: The Pod reads the host's catalog store with its own identity, and writes none of it
      Given a bucket that holds only the host's published SEJ, apart from the estate
      When the Pod runs
      Then its Kubernetes service account is bound to a Google identity that may read that bucket and write nothing
      And no key for that identity is in the image, the manifest, a Secret or the vault
      # Proposed 2026-12-05 (sfx-api-host-catalog-read.feature). At 2ef8dbf the Pod mounts no service account token
      # (deploy/gke/staging.yaml:22) and no workload identity is bound. Writing is the publisher credential's alone
      # (sfx-api-host-catalog-write.feature). Platform work for the release that brings the catalog store.

    Scenario: The four-language image runs resident kernels in the API container
      Given the image holds C#, Node, Python and Java SDA installs from the same revision under their digest-named roots
      And it holds each runtime and its declared providers without credential material
      When the facade starts
      Then it starts local workers and bridges for every language
      And C# serves requests, publishes events and reads drawings
      And the worker language is selected for each run from its declared providers

    Scenario: A Pod receives requests only once every kernel has admitted the host's bundle
      Given the Pod's readiness probe opens a TCP connection to port 8787
      When the host starts
      Then every configured kernel must answer read-api-host-configuration with the same supported settings
      And only then does the facade listen
      And the load balancer checks that listener through the health sidecar on port 8081

    @slo:request-answer-bound
    Scenario: The facade bounds each request within the GKE backend timeout
      Given the GKE backend timeout is 3600 seconds
      When the facade delivers a request
      Then its request kernel has a 195 second delivery bound and a 198 second answer bound

    @status:not-built
    @slo:pod-resources
    Scenario: A Pod's CPU and memory requests are set from a load test
      Given the service level:
        | SLI                                                          | SLO target                                            | baseline |
        | a Pod's CPU and memory under the load test, every kernel warm | its requests and limits cover the load test's p95 (proposed) | none: on WSL six C# kernels held 1283 MiB after use (features/README.md, SDA 9926177) |
      When the load test runs a representative mix of capabilities in every language, with every kernel warm
      Then the Pod's CPU and memory requests and limits are set from its measurements
      And a Pod's memory stays within its limit under the load test
      # The owner's direction: "Size each Pod's CPU and memory requests from a load test with all three kernels warm and
      # a representative mix of capabilities running." The load test is a declared capability, not a script
      # (docs/sla/host-sla.md section 4 rule 10, "Measurement is declared"). Its feature is owed before it runs.

    @approved:2026-11-30
    @status:installed
    Scenario: The staging origin stays stable across the four-language release
      Given clients use https://api-staging.sidefx.io/sfx/v1 on GKE
      When a four-language image is qualified
      Then discovery and receipt readback use that authenticated origin
      And acceptance covers C#, Node, Python, Java and a nested language crossing
      And the client verifies the retained receipt bytes and the earlier v5 receipt

    Scenario Outline: Each released kernel executes and resolves against the estate
      Given the deployed profile advertises the <language> kernel and its artifact digest
      When its exclusive probe runs through the authenticated staging endpoint
      Then the completed run names the <language> kernel, its advertised digest and its exclusive provider
      And the estate retains admission and return facts under that run ID
      And the same kernel resolves the installed count-declared-capabilities document
      And the normalized result matches the other three kernels and the qualified local image
      # T8 covers hosted execution. tools/tests/verify-resident-resolution.py checks the document.
      # T9 separately exercises the Node to Python crossing under one run ID.

      Examples:
        | language |
        | csharp   |
        | node     |
        | python   |
        | java     |

  Rule: A second Pod serves once both Pods can answer for every run and use the same vault

    @status:installed
    Scenario: The cluster runs one ready Pod while runs live in one facade
      Given the facade holds its runs, their waiting queue and their streams in its own process
      Then the cluster runs one ready Pod
      # The owner's direction: "Before enabling that second replica, address the host's process-local run registry and
      # pending queue so a follow-up request reaching another Pod can still find its run." host/serve.py:385-436 holds
      # them. The channel's positions also count from 1 in each channel instance (features/README.md, Terms).

    @status:not-built
    @provider:read-run-state
    @provider:read-run-output
    @provider:open-api-run-stream
    Scenario: A request about a run is answered the same on any Pod
      Given a run admitted through one Pod
      When a request for its state, its output or its stream reaches another Pod
      Then that Pod answers it as the admitting Pod would, while the run executes and after it ends
      # Waits on an ended run's replay from the run store, which waits on a trace decode program (features/README.md,
      # "Not declared, and why"), and on a live run's events reaching other Pods. Its own feature is owed before it is
      # built.

    @approved:2026-11-30
    @status:not-built
    Scenario: Two ready Pods run on different nodes
      Given any Pod can answer for any run
      And the two-Pod credential and replacement scenarios in durable-credential-vault.feature have passed
      When the host is deployed with two replicas
      Then the two Pods are placed on different nodes, and neither is placed where the other already runs
      And when one node fails, the other Pod keeps serving every request
      # The owner's direction: "For availability during a node failure, run at least two ready Pods on different nodes."

  Rule: A kernel and the host change that needs it go out together

    @approved:2026-11-01
    @status:installed
    Scenario: The kernel and the host change go live together
      Then the kernel is pinned to SDA aa32214 in the same deploy as this feature's host change, never before it
      # Word for word from estate-live-observation-kernel-sampling.feature, where "this feature" is the closing-frame
      # change (project-api-run-events.feature). Deployed with sfx-api 1ac2d0f. At 5eb18bf the kernel is SDA 29355da's,
      # deployed with the facade and the bundle it needs.

  Rule: The facade's own configuration says only how to listen and how to start and supervise kernels

    @status:installed
    Scenario: The facade reads its configuration from the path it is given
      When the host starts
      Then it reads its configuration from its first argument, with no default path
      # host/serve.py:56; deploy/start.sh:36 passes /opt/sfx/sfx-api.config.json.

    @status:not-built
    Scenario: The configuration holds the listener and the kernels, and nothing else
      Then the facade's configuration holds http.host and http.port; for each kernel language, its install root and its entry command; and for each kind of kernel, its languages, its number of instances of each and its answer bound
      And every other setting the facade acts on is declared and read at start (read-api-host-configuration.feature)
      # Proposed 2026-11-30 for the owner's direction: "Keep role and language as separate configuration choices." At
      # 19145ad the configuration holds one kernel install root and, for each kind of kernel, its command, its number of
      # instances and its answer bound (sfx-api.config.json). The facade carries out read-api-host-configuration's answer
      # as its settings (host/serve.py:921-937).

    @status:not-built
    Scenario: The configuration names each language's kernel once
      Then each kernel language the facade runs is named only by its install root, which carries the digest of the SDA kernel installed there
      # At 19145ad one root names the C# kernel, 244e0129 from SDA 29355da (sfx-api.config.json kernel.root). SDA's C#,
      # Node and Python installs each publish into a digest-named, immutable root (KernelInstallCommand.cs,
      # kernel-install.mjs, kernel_install.py at SDA 797bd83).

  Rule: Every request reaches the declared ingress as the client sent it

    @status:installed
    Scenario: The facade holds each connection on a thread of its own
      Then the facade serves each connection on a thread of its own, as HTTP/1.1, on its configured http.host and http.port
      # host/serve.py:729, 943; sfx-api.config.json 0.0.0.0:8787; deploy/Dockerfile exposes 8787.

    @status:installed
    @provider:serve-http-request
    Scenario: Every method reaches the ingress
      When a client sends a request with any method
      Then the facade hands it to serve-http-request, and the client receives what the ingress answers
      # host/serve.py:731-735 answers every do_<method> with the same handler.

    @status:probed
    @provider:serve-http-request
    Scenario: A request is answered whatever its length and its characters
      When a client sends a request whose envelope line holds characters of more than one UTF-8 byte
      Then its kernel reads the line to its end, at any length, and the client receives what the ingress answers
      # The owner, 2026-12-09: "We don't want these limits on our requests. We will be handling large requests."
      # On revision 12 a C# kernel never answered such a line when its length modulo 65536 fell between D+1 and 4095
      # bytes, D being its multi-byte characters' extra bytes. SDA ResidentDelivery.cs (c919dab7) read Console.In 65536
      # characters at a time. Under it, the StreamReader decoded past the caller's buffer, kept the rest with its LF and
      # read standard input again, and the host writes nothing more until the kernel answers. The kernel's own 195 s
      # timer never started. At 198 s the host logged KERNEL_TIMEOUT and the client received 502 KERNEL_DELIVERY_FAILED.
      # On 2026-12-09 a 406,100-byte publish-host-capabilities submission of generation 26's documents hung at 15:39:57
      # and 15:44:31 UTC, signed in and not; one of 400,100 bytes was answered. The kernel holding it had read 461,382
      # bytes and used no CPU afterwards (/proc/<pid>/io and stat). It was not a size limit: a band of about 4 KB recurs
      # every 64 KiB, so a short request can fall in one, and every C# kernel (request kernels, workers, bridges and the
      # publisher) read its input this way. Java's, Python's and Node's readers return what the input holds, so they do not hang.
      # SDA 87fb0734 (resident delivery R8) reads the kernel's own standard input as bytes and splits on LF. Its
      # conformance replays lines in the band against a pipe that fails any read past the written line.
      # On revision 13 (image sha256:56f3b033..., kernels from SDA 87fb0734, deploy/gke/README.md) the same 406,100-byte
      # body, sent without a session at 16:26:42 UTC on 2026-12-09, was answered 401 CALLER_REQUIRED in 2.9 s.

    @status:probed
    @provider:serve-http-request
    Scenario: The transport bounds no request; the capability catalogue's declarations do
      Given every kernel's boot configuration declares resident.maximumEnvelopeLineBytes null
      When a request's envelope line is longer than 8 MiB
      Then its kernel reads it whole, and the client receives what the ingress answers
      And a request is refused for its size only where a capability declares a bound in the catalogue, which a
        publication changes without a redeploy
      # The owner, 2026-12-09: "We need the capability catalogue declarations to determine limits so that limits are
      # configurable without redeploy." deploy/kernel-host*.json. Under SDA R8, a kernel whose host declares no bound keeps
      # 8 MiB, and null bounds no line. Before SDA 87fb0734, every kernel refused a line over 8 MiB with INPUT_TOO_LARGE,
      # a bound written in its code. A catalogue bound: keep-agent-attachment refuses a file over 524288 bytes with
      # AGENT_ATTACHMENT_TOO_LARGE (tools/build-agent-catalog.py ATTACHMENT_BYTES).
      # This replaces the not-built "A body is read up to the declared byte cap", which took serve-api-request's
      # limits.requestByteCap 16777216. That cap is in the image's bootstrap bundle, not the catalogue, so only a
      # redeploy changes it. Nothing reads it.
      # The facade still reads the whole body into memory before a kernel sees it (host/serve.py), so the Pod's 8 GiB
      # holds the largest request that no declaration bounds. A chunked body is still taken as the next request on the
      # connection.
      # On revision 13 a 9,843,303-byte body of multi-byte characters, sent without a session at 16:26:45 UTC on
      # 2026-12-09, was read whole and answered 401 CALLER_REQUIRED. Before SDA 87fb0734 its kernel refused it with
      # INPUT_TOO_LARGE. It took 188.7 s, though: the next scenario.

    @status:not-built
    @provider:serve-http-request
    Scenario: A request of many megabytes is answered within the kernel's timeout and the Pod's memory
      When a client sends a request of 10 MB
      Then the client receives what the ingress answers before its kernel's 195 s timeout
      And the request kernels can each hold such a request at once within the Pod's memory
      # The owner, 2026-12-09: "We will be handling large requests." On revision 13 the 9,843,303-byte request above
      # was answered after 188.7 s, 6.3 s inside the request kernel's 195 s timer, and refused only for its missing
      # caller. While serve-http-request evaluated it, its C# request kernel rose to 5.3 GB resident, about 500 times
      # the body, then fell back to 1.3 GB. The Pod requests 8 GiB, with no memory limit, for four request kernels and
      # 15 other kernel processes. A
      # somewhat larger request times out, and two at once can exhaust the Pod. A 406,100-byte request took 2.9 s.
      # Where the time and memory go is traced in docs/scale/01-load-stress-discovery.md (2026-12-09). About 0.5 GB
      # was work. The rest was, by inference, the collector's slack: the Pod sets no memory limit. docs/scale/README.md
      # carries this scenario's aim in stages 1 and 3. A large request is admitted or refused from its head, and an
      # admitted large body is carried by reference within its declared timeout and memory.

    @status:not-built
    @finding:fallback
    @provider:serve-http-request
    Scenario: No byte of a request is changed before the ingress reads it
      When a request's line, headers or body hold bytes that are not UTF-8
      Then the ingress receives those bytes unchanged
      # host/serve.py:738-739 decodes the request as UTF-8 and replaces each invalid byte with U+FFFD. The request
      # envelope's inputType text cannot carry such bytes; whether the kernel takes a byte input was not checked.

    @status:installed
    Scenario: A request waits for a free request kernel within a declared bound
      Given every request kernel is busy
      When a request arrives
      Then it waits at most the declared wait (read-api-host-configuration.feature)
      And past it the client receives the declared busy refusal, and no kernel takes the request
      # host/serve.py:740-743 waits request.waitMilliseconds, declared as 30000, then writes request.busy. A client that
      # gives up still holds its kernel until the kernel answers: "A request kernel is released when its client goes".

  Rule: The facade writes exactly what the kernel answers

    @status:probed
    @provider:serve-http-request
    Scenario: A response that is not a directive is written unchanged
      When the ingress answers a response that is not application/vnd.sfx.host-directive+json
      Then the facade writes its bytes to the connection unchanged
      # host/serve.py:751-757. On WSL against the estate the facade answered 404 OPERATION_NOT_DECLARED, 401
      # CALLER_REQUIRED and 400 LOGIN_INPUT_INVALID as the kernel answered them (README.md, Verified).

    @status:installed
    @provider:serve-http-request
    Scenario: A directive's response is written as declared
      When a directive answers execute-run or respond
      Then the response the client receives, its status line, headers and body, is the one its declaration composed
      # host/serve.py:769-777 writes respond.raw unchanged. declarations/11 composes execute-run's and respond's response
      # in full.

    @status:installed
    Scenario: A delivery that answers no response is answered with the declared failure response
      When the request kernel's delivery carries no response
      Then the client receives the failure response the host declares (read-api-host-configuration.feature)
      # host/serve.py:751-752 writes request.failure, which declarations/25 declares in full.

    @status:installed
    Scenario Outline: A directive the facade cannot carry out is refused
      When the kernel answers <directive>
      Then the client receives the declared failure response
      And the host log names the directive

      Examples:
        | directive                                                                 | where host/serve.py refuses it |
        | a directive other than execute-run, stream-run, stream-estate or respond | :756-757                       |
        | a directive whose body is not JSON, or names another contract             | :744-750                       |
        | a directive with no respond                                               | :755-757                       |
        | a run, stream or subscription the facade cannot carry out                 | :751-760                       |
      # host/serve.py:786-790 logs the directive's contract and kind, and writes request.failure.

    @status:installed
    Scenario: A response that says Connection close closes the connection
      When the facade has written a response that is not a stream and says Connection close
      Then it closes the connection
      # host/serve.py:779-784.

    @status:installed
    Scenario: A client that disconnects ends its stream quietly
      When a client disconnects from a run stream or the channel
      Then the facade stops writing to it and logs nothing
      # host/serve.py:827, 906.

  Rule: The facade starts, feeds and supervises kernels, and the kernels decide what they answer

    @status:not-built
    Scenario: Each kind of kernel runs in the languages its configuration names
      Then the facade runs these kernels:
        | kind              | languages and instances                          |
        | request kernel    | 2 csharp                                         |
        | run worker        | 2 csharp, 1 node, 1 python                       |
        | channel publisher | 1 csharp                                         |
        | drawing reader    | 1 csharp                                         |
        | bookkeeping       | 2 csharp                                         |
        | facts capture     | 1 csharp                                         |
        | bridge kernel     | 1 csharp, 1 node, 1 python, once the bridge is deployed |
      And each runs in its language's configured install root with its kind's command
      # Proposed 2026-11-30. The owner's direction: "the existing C# publisher can stay on C# while capability workers
      # gain Node and Python slots." The counts are proposed and are set from the Pod's load test (@slo:pod-resources).
      # Bridge kernels: host-language-crossing.feature. At 19145ad six C# kernels run in one root: two request
      # kernels, two run workers, one channel publisher and one drawing reader (host/serve.py:148, 921-922). The owner
      # chose that set on 2026-11-03: two request kernels, so that the Explorer's concurrent reads are not refused
      # REQUEST_KERNEL_BUSY behind one; workers that start on their first run; and the host's bookkeeping on the drawing
      # reader's kernel.

    @status:not-built
    Scenario: Each language's kernel boots with the host's provider authority for its language
      When the facade starts a kernel of a language
      Then the kernel boots from that language's kernel configuration, which names that language's provider authority
      And the authority declares a program in that language for every provider that language's kernels bind for the host, the bundle read behind sda-kernel-declared-read-port.v1 first
      And it declares each provider profile once, so a provider with no program in that language keeps one entry in another language, which the kernel refuses PROVIDER_LANGUAGE_UNAVAILABLE when a plan requires it
      # Written 2026-11-30, not yet started by the facade: deploy/kernel-host.node.json and kernel-host.python.json name
      # providers/host-provider-authority.node.json and .python.json, which tools/derive-language-authorities.py derives
      # from the C# authority after every bundle build (tools/prepare-hosted-image.ps1). Each kernel refuses a profile
      # declared twice, whatever the two entries' languages (SDA MechanicRegistry.cs:61-90 and its Python and Node
      # equivalents, PROVIDER_AUTHORITY_DUPLICATE), so the three languages cannot share one authority. Through SDA's own
      # registry and resolver at 797bd83 on Windows (a diagnostic, not evidence), the Node and Python authorities merged,
      # resolved the declared-read port to their language's module and the bundle read to their language's program, and
      # refused a provider declared only in another language.
      # At 19145ad every provider the host binds is declared for csharp only, except sfx-api-acceptance-python-only, and
      # the declared-read port is bound through SDA's C# RequestNamedCapabilityInvocationProvider.cs
      # (providers/host-provider-authority.json). SDA has the same provider in Node and Python
      # (request-named-capability-invocation-provider.mjs and .py, SDA 797bd83). A run's envelope names the admitted
      # capability, which may be a capability of the host's bundle, such as probe-hosted-execution, so a Node or Python
      # worker reads the bundle under the pin as a C# one does (sfx-api-host-bundle-read.feature).

    @status:not-built
    @provider:admit-api-run-live
    Scenario: A run executes on a worker of the language its directive names
      When the kernel answers execute-run naming a kernel language
      Then the facade queues the run for that language's workers, and a worker of that language executes it
      And runs of one language never wait behind runs of another
      And the declared waiting bound holds for each language's queue (read-api-host-configuration.feature)
      # The language is select-api-run-language's answer. At 19145ad one queue feeds every worker (host/serve.py:385-436).

    @status:not-built
    @provider:admit-api-run-live
    Scenario: A directive naming a language the host does not run is refused
      When execute-run names a kernel language the facade runs no worker for
      Then the client receives the declared failure response
      And the run ends failed with the declared delivery answer, so the run store does not keep it admitted
      And the host log names the directive and the language
      # As a run the declared queue has no room for ends (admit-api-run-live.feature). The facade refuses what it cannot
      # carry out and decides nothing else.

    @status:not-built
    @provider:project-api-run-events
    Scenario: A run's start names the kernel that executes it
      When a worker starts a run
      Then the facade hands the projection the kernel's language and the digest of its install root, with its pid
      And project-api-run-events answers run.started with them
      # The language and digest are the facade's own configuration, as the pid is the facade's own fact. Acceptance reads
      # them to prove where a run executed (select-api-run-language.feature).

    @status:not-built
    @provider:project-api-run-events
    Scenario: A run's start names the host instance that executes it
      When a worker starts a run
      Then the facade also hands the projection its facade instance and the image digest the deployer recorded
      And project-api-run-events answers run.started with them
      And a deployment that recorded no image digest has run.started name none, not a value of the facade's choosing
      # Proposed 2026-12-05 for verify-capability-evolution.feature, which proves a capability changed with no change to
      # the host from these values. The facade instance is the id the facade mints once when it starts (host/serve.py:618,
      # constructed once at :1120, today the channel's instance), so a new Pod, a container restart or a rollout names a
      # new one. The image digest is the deployment's SFX_API_IMAGE_DIGEST (deploy/gke/staging.yaml:31), as hosted
      # acceptance reads it (providers/host-acceptance.py:104-106). Both are facts the facade holds, as the pid is. At
      # 2ef8dbf run.started carries the pid, language and kernel install digest only (host/serve.py:512-513).

    @status:not-built
    Scenario: Every kernel of every language admits the host's bundle before the facade listens
      When the host starts
      Then it starts every kernel of every kind and language, run workers included, before it binds its port
      And each answers read-api-host-configuration, which admits the host's bundle under its pin
      And a kernel that does not answer, or refuses the host's bundle, stops the host (answer-host-declared-read.feature)
      # Proposed 2026-11-30. The owner's direction: "Have the host supervise at least one warm execution slot per language.
      # ... Add a readiness check that reflects whether all three have initialized with the expected release and can
      # answer a lightweight declared invocation." The declared invocation is read-api-host-configuration, as today. At
      # 19145ad the request kernels, the publisher and the drawing reader admit the bundle before the facade binds its
      # port, and a run worker starts on its first run (host/serve.py:921-949, 420-427). Image 5eb18bf started all six
      # kernels before listening. Its first, cold start on sfx-api-test stopped before listening: a kernel ran past its
      # 58 s bound admitting the bundle while six kernels started on one vCPU. The next start admitted all six within
      # 19 s (docs/azure-test-2026-11-03.md). "A cold start admits every kernel within its answer bound" holds this.

    @status:not-built
    Scenario: A cold start admits every kernel within its answer bound
      When the host starts from a newly pulled image on its plan's one vCPU
      Then every kernel admits the host's bundle within its answer bound, and the host listens on its first start
      # On 2026-11-03 the first start after the swap failed this way and cost about 50 s of 503s
      # (docs/azure-test-2026-11-03.md). Four kernels now admit at start instead of six.

    @status:installed
    Scenario: Each kind of kernel has its answer bound
      Then the facade waits 198 s for a request kernel bounded at 195 s, 3605 s for a worker bounded at 3600 s, and 58 s for the publisher and the drawing reader, each bounded at 55 s
      # sfx-api.config.json answerTimeoutMs, and --timeout in each command.

    @status:installed
    @finding:fallback
    Scenario: An envelope a kernel never read is written to a new kernel, once
      When writing an envelope to a kernel fails because the kernel has ended
      Then the facade starts a new kernel and writes the envelope to it, once
      # host/serve.py:106-122. A write fails only before the whole line reached the kernel, so it cannot have begun the
      # envelope. A kernel that answered before it ended is not written to again (the next scenario).

    @status:installed
    Scenario: An envelope a kernel may have begun is never delivered again
      When a kernel answers a failure that is not a timeout, and exits
      Then the delivery fails with that failure
      And the envelope is not delivered to another kernel
      # host/serve.py:106-140 writes an envelope again only when writing it failed and the kernel answered nothing. A
      # kernel that ends after reading it answers KERNEL_EXITED. Until 2026-11-04 a kernel that refused a line before
      # reading all of it was written to again, and its refusal was lost: the drawing reader's kernel answered
      # INPUT_TOO_LARGE to the T4 payload runs' ends, the facade wrote each end to a new kernel, which refused it too,
      # and the host log said KERNEL_EXITED (runs 4f13d52c and 0d55a327, docs/azure-test-2026-11-04.md).

    @status:installed
    Scenario: An envelope reaches its kernel as one line of UTF-8
      When the facade delivers an envelope
      Then it writes the envelope as one line of compact JSON in UTF-8, escaping no character UTF-8 can carry
      And the end of a run whose result is the profile's maximumResultBytes stays within the kernel's 8 MiB line
      # host/serve.py:98-103; SDA ResidentDelivery.cs:55 MaximumEnvelopeLineBytes: a longer line is refused
      # INPUT_TOO_LARGE and the kernel exits 2. Escaped, the T4 payload, 6291456 UTF-8 bytes, filled a 12190331-byte
      # line; unescaped it fills 6292091. A scratch replay on WSL against kernel 244e0129 (2026-11-04, a diagnostic, not
      # evidence) saw the escaped line refused INPUT_TOO_LARGE with exit 2 and the UTF-8 line answered. T4 through the
      # deployed run API is the check. A lone surrogate has no UTF-8 form, so an envelope holding one is written escaped,
      # as every envelope was before.
      # Once the kernels declare no line bound ("The transport bounds no request"), no kernel refuses such a line. The
      # facade's LINE remains the size of the run.events calls in the next scenario.

    @status:installed
    @provider:project-api-run-events
    Scenario: A run's waiting observations reach run.events in calls that each fit the kernel's line
      Given more of a run's observations wait than one project-api-run-events envelope carries within the kernel's
        8 MiB line
      When the facade hands them to run.events
      Then it hands them in the order observed, in as many calls as that takes, each envelope within the line
      And it keeps each call's answers before it makes the next call
      # Approved 2026-12-06 ("approved, build the batching fix and rerun the verifier"). host/serve.py LINE, envelope_line,
      # command, fitting and Run.project: each call carries the observations, from the first waiting, that its envelope
      # holds within LINE bytes as envelope_line writes it (the envelope with no observations, each observation's JSON
      # and a comma between, escaped when one holds a lone surrogate); the rest go back to the front of the waiting
      # observations, and held is read again after the call's answers are kept. On GKE staging since revision 8 (image
      # sha256:2a669906..., deploy/gke/README.md). Before revision 8 it handed everything waiting in one envelope: on
      # revision 7, verify-capability-evolution run 8d63cb96-c72e-a306-c8c1-a6d9f96862e7 was refused INPUT_TOO_LARGE
      # ("Envelope line exceeds 8 MiB") and its events stopped. Diagnostics, not evidence: a scratch check of fitting()
      # against envelope_line() over 13,693 calls (6,000-byte line, escaped envelopes and lone oversized observations
      # among them) found every call within the line and none that one more observation would have kept within it; in
      # the built image a C# bookkeeping kernel answered one call of 5,911 observation lines (8,387,761 bytes) in 6.5 s.
      # Not proven by a run: the host log records no split, so no run is cited for one.
      # On revision 8, verify-capability-evolution run 770a5138-2a4f-06de-329b-dcc65081f8e5 still stopped: at
      # 13:26:50.49 on 2026-12-06 the host log has the refusal INPUT_TOO_LARGE, "answered null" and "its events stopped
      # before its end" within the same millisecond. The refused item was not an observation: every kernel's observation
      # channel refuses a record over its queue's bytes (1 MiB by default, which the host does not change), so no
      # observation line reaches the facade over 1 MiB. It was the run's end, which carries the worker's delivery as it
      # came, and a delivery carries its result's cell and edge testimony and its outcome's display, overlay and story:
      # for a graph that retains nested executions, more than one line holds. The next scenario settles it.

    @approved:2026-12-06
    @status:proven
    @provider:project-api-run-events
    @provider:complete-api-run
    Scenario: A run whose delivery would not fit a kernel's line still ends
      Given a run's kernel answers a delivery whose execution record alone is larger than half a kernel's 8 MiB line
      When the facade hands the run's end to run.events and its completion to complete-api-run
      Then the delivery it hands is the one the kernel wrote: without its execution record, with truncated true and the
        byteLength of the answer it would have written, its disposition, errors and result's outcome whole
      And run.exited carries the state the projection decides from it, and the run completes with its output stored
      # Approved 2026-12-06 ("approved, go with the SDA option ... stop coming back for approval"), the option that SDA's
      # kernels shorten what another kernel could not carry, keeping what the projection keeps; it is applied where the
      # line is exceeded. SDA resident delivery R7 (kernel/semantic-authority/execution/resident-delivery.semantic-
      # authority.json, corpus conformance/corpus/resident-delivery/carried-line-fit.v1.json, all four languages): an
      # answer over 4 MiB is written without outcome.result.cellTestimony and edgeTestimony and outcome.executions,
      # observations, display, overlay and story; an observation record over 4 MiB as its observationType,
      # testimonyType, graphId, rootExecutionId, cellId, phase and status, the members project-api-run-events keeps of
      # a large observation. Half the line leaves room for the envelope the facade carries it in, even escaped. What the
      # projection reads of a delivery (disposition, error, outcome.error, outcome.result's disposition and failure) and
      # what complete-api-run stores (outcome.result.outcome) are kept whole; the facade itself changes nothing.
      # On GKE staging since revision 9 (image sha256:1ee305cd..., kernels from SDA c919dab7, deploy/gke/README.md). The
      # verifier that stopped on revisions 7 and 8 was run again on revision 9 over a fresh attempt:
      # verify-capability-evolution run e59dd518-9547-9598-d968-b47de671d689, 14:28:38 to 14:29:21 on 2026-12-06, ended
      # completed with exit code 0, its output stored (disposition HELD) and 3,011 events with no gap; its run.exited
      # carries state completed. The host log names no refusal for it. Its event 9, execution-graph-captured.v1, is kept
      # as {observationType, graphId, rootExecutionId, truncated: true, byteLength: 5914664}. The host does not keep the
      # delivery the kernel wrote, so the first Then is not read from this run: R7's conformance suites in all four
      # kernels (corpus carried-line-fit.v1.json) prove that a kernel writes an answer over 4 MiB that way.

    @status:installed
    Scenario Outline: A kernel that does not answer fails its delivery
      When a kernel <does>
      Then the delivery answers <code>
      And the next envelope starts a new kernel

      Examples:
        | does                              | code           |
        | overruns its answer bound         | KERNEL_TIMEOUT |
        | ends its output without an answer | KERNEL_EXITED  |
      # host/serve.py:123-140; a kernel that does not answer is stopped.

    @status:installed
    Scenario: A kernel whose answer is not JSON is stopped
      When a kernel writes an answer line that is not JSON
      Then the delivery answers KERNEL_ANSWER_INVALID
      And that kernel is stopped, so no later line it writes is read as another envelope's answer
      # host/serve.py:128-137.

  Rule: A run's post-run work never holds a worker, and bookkeeping callers are served in turn

    # The owner's direction, 2026-12-06, approving "Split post-run work: a small FIFO pool for user-visible bookkeeping,
    # facts capture on its own kernel off that path, and free the worker before post-run work": "approved, do all four
    # in that order". Until then (5a2bf19, revision 6) session rechecks, run selections, a run's events, trace,
    # completion and facts, and the drawing poll all took the drawing reader's one kernel from one queue
    # (host/serve.py:304-310, 1121-1122), and a run worker held its run through all of that run's bookkeeping
    # (host/serve.py:508-524). On revision 5 the facts capture of each of three 1,000-event publisher runs held that
    # kernel for its 55 s bound and answered KERNEL_TIMEOUT, and every recheck, selection and projection waited behind
    # it (deploy/gke/README.md). The counts are proposed and are set from the Pod's load test (@slo:pod-resources).

    @status:installed
    Scenario: Bookkeeping never borrows a request kernel, a worker or the drawing reader
      Then session rechecks, run selections, and a run's events, trace and completion run on the bookkeeping kernels
      And the drawing reader's kernel reads drawing changes only, and the facts capture kernel captures facts only
      And no request waits behind any of them, and none of them waits behind a request
      And the host does not listen unless its configuration names at least one bookkeeping kernel and exactly one facts
        capture kernel
      # Replaces "Bookkeeping never borrows a request kernel", installed at 5a2bf19 with all of them on the drawing
      # reader's kernel. Without a kind the facade does not fall back to another kernel; it stops, as it does without a
      # publisher or a drawing reader. host/serve.py main(), bookkeep() and Drawings.watch(); sfx-api.config.json
      # bookkeeping (2 csharp) and facts (1 csharp). Revision 7 on GKE staging runs 18 kernel processes
      # (deploy/gke/README.md).

    @status:installed
    Scenario: A freed bookkeeping kernel goes to the caller that has waited longest
      Given every bookkeeping kernel is delivering
      And callers are waiting for one
      When a bookkeeping kernel answers
      Then it is handed to the caller that has waited longest
      And a caller that asks again as soon as it is answered waits behind the callers already waiting
      # A run's event projection asks again as soon as it is answered. On revision 5 Python's queue let it take the
      # kernel back ahead of a recheck or a trace chunk that was already waiting. host/serve.py Turns hands a freed
      # kernel to the first waiter itself, so the caller that gave it back cannot take it again first.

    @status:installed
    Scenario: A run worker takes its next run as soon as its kernel has answered
      When a run worker's kernel answers a run's delivery and the worker has captured its closing lines
      Then the facade notes the run's end at that instant and the worker takes its next run
      And the run's end to run.events, its trace, its completion, its end to its streams and its facts capture follow off
        the worker, in that order
      And run.exited carries the instant the kernel answered, not the instant the bookkeeping reached it
      # On revision 6 the acceptance's third run started only once the second's trace and completion were stored, so the
      # run's bookkeeping counted against T7's budget (accept-hosted-execution-profile, maxConcurrent 2). host/serve.py
      # Runs.work() notes the instant and hands finish() to a thread. On revision 7, acceptance attempt
      # 4c2253c8-aab1-4bba-ab4d-ab901112769b's T7 began 104 s into its 170 s budget and ended at 119 s (revision 6: 124 s
      # and 150 s); its third run started at the second its first run ended.

    @status:installed
    @provider:capture-estate-live-observation-facts
    Scenario: A run's facts are captured on their own kernel, off the user-visible path
      When a run's completion answers COMPLETED and its end is written to its streams
      Then the facade queues the run for the facts capture kernel
      And that kernel captures queued runs one at a time, in the order their completions were stored, chunk by chunk
        (capture-estate-live-observation-facts.feature)
      And no session recheck, run selection, or run's events, trace or completion waits behind a facts capture
      And a chunk not answered CAPTURED is written to the host log with the run and its cursors, and the run stays
        completed
      # A run's facts were captured last, after its end reached its streams, before this too; only the kernel and the
      # wait change. host/serve.py Facts. On revision 7 the publisher's 1,066-event catalog read was captured
      # (capture-estate-live-observation-facts.feature).

  Rule: The facade fans in what kernels write, as they wrote it

    @status:installed
    Scenario: A kernel's diagnostics reach the host log unchanged
      When a kernel writes a diagnostic line that is not an observation
      Then the host log carries that line
      # host/serve.py:179-186.

    @status:installed
    Scenario: A delivery without an outcome is logged whole
      When a delivery carries no outcome
      Then the host log names its subject and carries its whole error
      # host/serve.py:142-144.

    @status:installed
    Scenario: An observation belongs to the execution its delivery's declared ref names
      When a kernel writes an observation line
      Then it belongs to the execution named by its delivery's declared observation ref
      And a line that no declared ref names is not published
      # host/serve.py:179-206 gives a line to the run expecting the ref that its stream's opening frame names. The ref is
      # declared: admit-api-run-live.feature.

    @approved:2026-11-01
    @status:installed
    Scenario: The host's own deliveries are not sampled
      Then worker kernels run without SIDEFX_OBSERVE, so a delivery without the member is not sampled
      And the trace and completion the host invokes around a run write no observations
      # Word for word from estate-live-observation-kernel-sampling.feature; built in 1ac2d0f. At 5eb18bf the host's own
      # deliveries carry no observation member (host/serve.py:211-215).

    @status:installed
    Scenario: The host log carries no request
      Then the facade writes no log line for a request it answers
      # The platform's access log line is written only by send_response, which host/serve.py never calls. A request's
      # execution is observed on the channel: publish-estate-live-observation.feature.

  Rule: The facade keeps the host's service levels

    @status:installed
    @slo:request-answer-bound
    Scenario: No request outlives App Service's 230 s bound
      Given the service level:
        | SLI                                          | SLA                                  | baseline                                                   |
        | time from a request's receipt to its answer  | every request answered within 230 s  | each kernel's answer bound: 198000 ms for a request kernel |
      When the facade receives a request
      Then it writes the request's answer within 230 s of receiving it: its kernel's answer, the declared busy response or the declared failure response
      # A request waits at most the declared 30000 ms for a free kernel, and its kernel answers within 198 s or its delivery
      # fails ("A request waits for a free request kernel within a declared bound", "Each kind of kernel has its answer
      # bound").

    @status:proven
    @slo:no-kernel-start-on-request
    Scenario: No request pays a kernel start once the host listens
      Given the service level:
        | SLI                                                  | SLO target | baseline                                                                       |
        | kernel starts a request pays after the host listens  | none       | the first request after the f32450fa swap took 13.8 s, the kernel's start included |
      When the host has started listening
      Then no request waits for a kernel to start
      # The facade starts its request kernels before it listens ("The request kernels, the publisher and the drawing
      # reader admit the host's bundle before the facade listens"). A run's first execution pays its worker's start; the
      # request that admitted it does not. On sfx-api-test on 2026-11-03, after the site started, no request paid a
      # kernel start (docs/azure-test-2026-11-03.md). docs/azure-test-2026-10-31.md: on the 64f3a28 site, App Service's
      # warm-up probe paid the kernel start.

    @status:not-built
    @slo:abandoned-request-release
    Scenario: A request kernel is released when its client goes
      Given the service level:
        | SLI                                                     | SLO target                            | baseline                                                  |
        | time a request kernel stays held after its client goes  | free when the client goes (proposed)  | 30 abandoned requests queued the next request 68 s (WSL)  |
      When a client gives up on a request its kernel is still answering
      Then that kernel is free for the next request at once
      # README.md, Verified and Next 5: "a client that gives up still holds a kernel until it answers". Freeing a kernel
      # mid-envelope means stopping it, which costs a kernel start: features/README.md, Q2.

    @status:not-built
    @slo:frontdoor-tail-explained
    Scenario: Every slow warm request names where its time went
      Given the service level:
        | SLI                                                                | SLO target            | baseline                               |
        | warm requests over 1.05 s whose delivery evidence names the cause  | every one (proposed)  | 5 of 30 took 1.2 to 4.0 s, cause open  |
      When a warm request takes longer than 1.05 s
      Then the delivery's evidence names the phase its time went to
      # docs/azure-test-2026-10-31.md: "The facade does not record the kernel's evidence, so their cause is open."

    @status:probed
    @slo:plan-memory
    Scenario: The host keeps the plan's memory within its objective
      Given the service level:
        | SLI                                                 | SLO target              | baseline                                         |
        | memory of the App Service plan while the host runs  | at most 64% (proposed)  | 59% with one resident kernel, 64% during a swap  |
      When the host runs its kernels on the shared plan
      Then the plan's memory stays within the target
      # docs/azure-test-2026-10-31.md. Each run worker adds about 350 MB (README.md, Next 2). On 2026-11-03, with
      # a57ebba's host, the plan's hourly average memory was 65 to 82% over a day, peaking at 90%. At 5eb18bf the six
      # kernels measured 1068 MiB at start and 1172 MiB after use on WSL (README.md, Verified). On sfx-api-test the plan
      # ran at 77 to 78% before the 5eb18bf swap, peaked at 92% during it, and held 60% afterwards
      # (docs/azure-test-2026-11-03.md). That is before any run has grown a worker.
