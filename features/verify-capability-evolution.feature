# Review copy for the owner, 2026-12-05.
#
# What this file is: the behavior of the proposed capability verify-capability-evolution, written as Gherkin. It proves,
# from the runs themselves, that a host capability published, revised, rolled back and retired through the host's
# catalog store executes on the serving host with no change to the host: every run of the attempt names one host
# instance, and each invocation executes the catalog generation its step activated. The sources are:
# - the owner's directions of 2026-12-05, quoted below (features/README.md, directions 14 to 22);
# - publish-host-capabilities.feature and sfx-api-host-catalog-read.feature, which make a step;
# - host/serve.py:509-513, :618 and :1120 and deploy/gke/staging.yaml:31 at 2ef8dbf, the commit of the v6 release on
#   GKE staging (image sha256:8725e126...);
# - hosted-execution-profile.feature:565-578, the evaluator this capability follows.
#
# Status tags:
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   evolving capability  the published host capability the attempt changes; the first is preview-ontology-concept-rename
#                        (preview-ontology-concept-rename.feature)
#   attempt              one ordered exercise against one evolving capability, cited by run ids
#   step                 an activation by publish-host-capabilities, then a run of the evolving capability admitted after
#                        the activation completed and the declared refresh interval passed
#   activation run       the run of publish-host-capabilities that activated the step's catalog; its output is the receipt
#   invocation run       a run of the evolving capability that a step admits
#   host instance        the facade instance, the id the facade mints once when it starts (host/serve.py:618, 1120), with
#                        the image digest the deployer recorded (SFX_API_IMAGE_DIGEST). A new Pod, a container restart
#                        or a rollout names a new facade instance; a new image names a new digest
#   warm worker          a run worker that executed invocation runs of two catalog generations under one pid and one host
#                        instance
#   provider binding     the declared provider capability a scenario needs, named by its identity, the result it must
#                        produce there, and the run evidence that proves it did
#   provider tag         @provider:<id> names one required provider capability, case for case, by the identity its
#                        binding declares
#   capability tag       @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                        own tags.

@project:sfx-api
@status:proposed-for-review
Feature: A host capability changes on the serving host with no change to the host
  As the operator of the API host
  I want the runs of a host capability I publish, revise, roll back and retire to prove that the host never changed
  So that changing the host's stable surface is a publication and never a rebuild or a redeploy

  The owner's directions of 2026-12-05 (features/README.md):
  "The addition, modification, activation, retirement or replacement of any capability expressible through the
  admitted execution substrate shall require no modification, rebuild or redeployment of the API host." (14)
  "I would make this a formal acceptance exercise within your existing hosted execution verification framework." (17)
  "Reactivate the first declaration and verify that the original behavior returns through the same running host."
  "We should also establish that resident workers recognize new authority generations without restarting and that an
  already admitted run retains its resolved capability revision throughout execution." (18)

  The operator makes each step through the installed client: publish-host-capabilities to activate, then a run of the
  evolving capability. This capability takes the framework's evaluator form (hosted-execution-profile.feature:565-578):
  it reads the runs the operator cites, verifies them, and answers a typed receipt. The release that brings the catalog
  store, its providers, the publisher and this capability is the last host change the proof allows. Every run of an
  attempt names the host instance of that release or a later one, and all of them name the same one.

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: A published capability added, revised, rolled back and retired executes on the serving host unchanged

    @status:not-built
    @capability:verify-capability-evolution
    @provider:read-run-output
    @provider:read-run-state
    @provider:read-run-trace-chunks
    Scenario: A capability published after the host started executes on that host
      Given an attempt whose first activation run activated a catalog that adds the evolving capability
      And an invocation run of it admitted after that activation
      When verify-capability-evolution verifies the attempt
      Then the invocation run's admission names the activated catalog generation, and its outcome is the step's expected
      And the activation run and the invocation run name the same host instance

    @status:not-built
    @capability:verify-capability-evolution
    @provider:read-run-output
    @provider:read-run-state
    @provider:read-run-trace-chunks
    Scenario: A revised capability changes the next run's outcome on the same host instance
      Given a later step whose activation run activated a catalog with a changed document for the evolving capability
      And an invocation run with the input of the step before it
      When verify-capability-evolution verifies the attempt
      Then the invocation run's admission names the new catalog generation, and its outcome is the step's expected
      And its outcome differs from the step before it
      And every run of the attempt so far names the same host instance

    @status:not-built
    @capability:verify-capability-evolution
    @provider:read-run-output
    @provider:read-run-state
    @provider:read-run-trace-chunks
    Scenario: Rolling back restores the earlier outcome on the same host instance
      Given a later step whose activation run rolled back to the first step's catalog
      When verify-capability-evolution verifies the attempt
      Then that step's invocation run names the first step's catalog generation
      And it answers the first step's outcome for the same input
      And every run of the attempt names the same host instance
      # The design's "Reactivate the first declaration" is exact here: a rollback names the same catalog digest, whose
      # documents are immutable (publish-host-capabilities.feature).

    @status:not-built
    @capability:verify-capability-evolution
    @provider:read-run-state
    @provider:read-run-trace-chunks
    Scenario: A resident worker executes a new catalog generation without restarting
      Given two invocation runs of an attempt that name different catalog generations
      And both name one worker pid, one kernel language and one host instance in their run.started
      When verify-capability-evolution verifies the attempt
      Then the receipt names that worker as a warm worker
      # Needs SDA D11 amended, so a kernel's cache follows the catalog generation without a restart (features/README.md,
      # "What waits on SDA"). Today D11 says "a host that changes what its provider serves restarts the kernels it serves".

    @status:not-built
    @capability:verify-capability-evolution
    @provider:read-run-state
    @provider:read-run-trace-chunks
    Scenario: An attempt in which no worker executed two generations is incomplete, not held
      Given an attempt whose invocation runs of different catalog generations each ran on a different worker
      When verify-capability-evolution verifies the attempt
      Then its disposition is INCOMPLETE, naming the warm worker as unobserved
      And the operator may add a step to the same attempt
      # The C# workers share one queue (host-facade.feature), so which worker takes a run is not the operator's to choose.
      # A missing observation is not invented (hosted-execution-profile.feature:580-598).

    @status:not-built
    @capability:verify-capability-evolution
    @provider:read-run-output
    @provider:read-run-trace-chunks
    @provider:sfx-api-host-catalog-read-port.v1
    @provider:sfx-api-contained-host-invocation.v1
    Scenario: A retired capability is refused at admission on the same host instance
      Given a step whose activation run activated a catalog that no longer names the evolving capability
      When verify-capability-evolution verifies the attempt
      Then the catalog that step activated, read from the catalog store, does not name the evolving capability
      And the verifier's own admission selection of it, under that catalog's revision on the same host, is refused with
        CAPABILITY_NOT_DECLARED naming that revision, so no run of it can be registered
      And the activation run names the same host instance as every earlier run of the attempt
      # Replaces the operator's admission refusal reference, which named no revision and was local to one host. The
      # selection is select-api-run-language, the step every admission takes before registration (admit-api-run-live),
      # run through run-host-catalog-fixture under the retired step's revision. Without that refusal the step fails
      # RETIREMENT_UNPROVEN.

  Rule: The receipt is the evidence, and it holds only what the runs prove

    @status:not-built
    @capability:verify-capability-evolution
    Scenario: The receipt names the host instance, every step and each property the attempt proved
      When verify-capability-evolution answers
      Then its outcome is capability-evolution-receipt.v1
      And it names the evolving capability, the host instance, and the host files digest and bootstrap pin it read itself
      And, for each step, the activation run with the catalog it activated and the one before, and the invocation run with
        the catalog generation its admission named, its worker, its output digest and whether the output is the expected
      And the properties ADDED, REVISED, ROLLED_BACK, RETIRED, SAME_HOST and WARM_WORKER, each held, not held or unobserved
      And the disposition HELD only when every property held, FAILED when one did not, and INCOMPLETE otherwise
      # As the hosted receipt does (hosted-execution-profile.feature:577-578), it names the image digest as the deployer
      # recorded it, which the host cannot attest about itself, beside the host files digest it reads itself.

    @status:not-built
    @capability:verify-capability-evolution
    Scenario: The verifier runs as a run of the operator, and reads only the operator's runs
      When the operator admits verify-capability-evolution through POST /sfx/v1/runs with the attempt
      Then it executes as a run of that operator, so its receipt is retained as the run's output
      And every run it cites must be a run of that operator
      # Reads only. The attempt's input (capability-evolution-attempt.v1) is the evolving capability and, for each step,
      # the activation run id, the invocation run id or refused admission, the input and the expected outcome. The
      # expected outcomes are the evolving capability's own Examples. A bootstrap capability, so a failed publication
      # cannot take away the proof of it.

  Rule: An activation is served by every run admitted after the refresh interval

    @status:not-built
    @capability:verify-capability-evolution
    @slo:definition-visibility
    Scenario: No run admitted after an activation and its refresh interval executes the generation it replaced
      Given the service level:
        | SLI                                                                                                   | SLO target                      | baseline                 |
        | time from an activation run's end to the first admission that names its catalog generation             | at most the refresh interval (proposed 10 s) | none: no attempt has run |
        | invocation runs admitted later than that which name an earlier catalog generation                      | 0 (proposed)                    | none                     |
        | host restarts, rollouts or image changes between an attempt's first and last runs                      | 0                               | none                     |
      When verify-capability-evolution verifies an attempt
      Then every step meets every target
      # The interval is read-api-host-configuration's. The catalogue entry (docs/sla/slo-catalogue.json) is added when this
      # feature is approved.

  Rule: The verifier's judgment is its declared graph, and its providers decide nothing

    @status:not-built
    @capability:verify-capability-evolution
    Scenario: Every check and property of the receipt is decided by the verifier's declared graph
      When verify-capability-evolution verifies an attempt
      Then the attempt's form, the evidence of each run, the host instance, each step's catalog and outcome, retirement,
        the six properties and the disposition are decided by its graph source
      And its providers only read runs, decode their trace chunks, read the catalog store, report facts about the host and
        run a declared host invocation
      # Direction 23. Generated from tools/catalog_declarations.py into the bootstrap bundle. The trace decode is
      # providers/hosted/RunTrace.cs: Brotli and the chunk records are code, the cursor chain and event identity checks
      # are the graph's.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:not-built
    @capability:verify-capability-evolution
    @provider:read-run-output
    @provider:read-run-state
    @provider:read-run-trace-chunks
    @provider:sfx-api-run-trace-port.v1
    @provider:sfx-api-host-catalog-read-port.v1
    @provider:sfx-api-delivery-facts-port.v1
    @provider:sfx-api-contained-host-invocation.v1
    Scenario: Each step of the verification honors its provider binding, proved by the run
      Given the verification depends on these provider bindings:
        | calls                                   | provider capability the step needs                              | result it must produce here                                                              | run evidence that proves it                                     |
        | read the host it runs on                | sfx-api-delivery-facts-port.v1                                  | its invocation chain, the image digest recorded, the host files digest and the bootstrap pin | the invocation and outcome in the verifier's run             |
        | read each activation receipt            | read-run-output, through generic-capability-invocation.v1       | host-catalog-receipt.v1: the catalog activated, the one before, the operator             | the read's invocation and returned outcome in the verifier's run |
        | read each run's state and timing        | read-run-state, through generic-capability-invocation.v1        | the run's state, admittedAt and endedAt, so an invocation is shown to follow its activation | the same                                                      |
        | read each run's trace chunks            | read-run-trace-chunks, through generic-capability-invocation.v1 | every chunk of the run's retained trace, with its cursors and digest                     | the same                                                        |
        | decode the chunks                       | sfx-api-run-trace-port.v1                                       | each chunk's cursor and event identity in order; run.admitted with the catalog generation; run.started with pid, language, kernel install digest, image digest and facade instance; run.exited | the same |
        | read each activated catalog             | sfx-api-host-catalog-read-port.v1                               | the catalog under its digest, verified                                                   | the same                                                        |
        | select a retired capability             | sfx-api-contained-host-invocation.v1, running select-api-run-language under the step's revision | CAPABILITY_NOT_DECLARED naming that revision                 | the same                                                        |
        | read each invocation's output           | read-run-output, through generic-capability-invocation.v1       | the evolving capability's outcome, to compare with the step's expected outcome           | the same                                                        |
      When verify-capability-evolution verifies an attempt
      Then each call produces the result its binding requires
      # read-run-trace-chunks is the estate capability the interface already resolves for GET /runs/{runId}/events
      # (sej/serve-api-request.sej.json).

  Rule: Acceptance holds only for what the runs prove

    @status:not-built
    @capability:verify-capability-evolution
    Scenario Outline: The attempt fails when the evidence cannot prove the capability changed with no change to the host
      Given an attempt of four steps that adds, revises, rolls back and retires the evolving capability
      When verify-capability-evolution checks an attempt with <defect>
      Then the disposition is FAILED and the receipt identifies the missing or conflicting evidence

      Examples:
        | defect                                                                                       |
        | a run whose run.started names another facade instance than the attempt's first run          |
        | a run whose run.started names another image digest than the attempt's first run             |
        | a run whose run.started names no facade instance or no image digest                         |
        | an invocation run admitted before its step's activation run ended                           |
        | an invocation run whose admission names another catalog generation than its step activated  |
        | an invocation outcome that differs from the step's expected outcome                         |
        | a rolled-back step whose outcome differs from the first step's for the same input           |
        | an activation receipt that refused, or names a catalog other than the step's                |
        | a cited run of another operator                                                             |
        | a warm worker claimed from two runs with one pid but different facade instances             |
        | a host files digest or bootstrap pin the verifier reads that is not the deployed release's  |
