# The owner's record, 2026-12-06 (approved: "approved, raise the limit and build the batch read next").
#
# What this file is: the behavior of read-ontology-declaration-set, the backend of the ontology maintenance screens' Run
# checks, written as Gherkin. It reads many estate declarations in one run the person starts. It is a host capability
# published to the host's catalog store, written in this repo as an SEJ graph source in the bundle's form
# (sfx-api-host-capability.v1), never declared into the estate. The sources are:
# - the owner's directions of 2026-12-05 and 2026-12-06, quoted below;
# - sfx-platform docs/request-ontology-maintenance-backends-2026-12-06.md, call 1 ("The declarations a review reads, in one
#   call"), and docs/ontology-maintenance/integration-status.md, which records the run form as agreed;
# - catalog/ontology/read-ontology-declaration-set/capability.json, the graph source;
# - the for-each fold as the C# kernel runs it at SDA c919dab7 (SemanticExecutionGraphScheduler.ExecuteFoldAsync: the
#   elements in order, one at a time, each element's outcome kept whatever its disposition) and the transformation
#   program's ceiling of 16 MiB on the document an expression reads (SemanticTransformationProgram, documentBytes);
# - the kept reads of 2026-12-05 (sfx-platform docs/ontology-maintenance/evidence/2026-12-05/details.json.gz, 62 READ):
#   a whole answer is 207,709 bytes at the median and 1,994,768 at most; cut to the 13 sets the screens' review reads, it
#   is 34,228 bytes at the median, 67,345 at the 90th percentile and 190,626 at most.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:probed         ran on staging through the API; the comment cites what ran and names what it did not show
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   page                   the declarations one run reads: at most 8, named by the caller
#   named sets             the result sets the caller asks each declaration's answer to keep; the screens name the 13 their
#                          review reads (capability_intent, capability_semantic_levels, capability_summary, contracts,
#                          execution_operations, ports, provider_conformance, providers, request_named_dispatch,
#                          scenario_events, scenario_inputs, scenario_outputs, scenarios)
#   refusal                a declaration whose details read did not answer READ
#   provider binding       the declared provider capability a scenario needs, named by its identity, the result it must
#                          produce there, and the run evidence that proves it did
#   provider tag           @provider:<id> names one required provider capability, case for case, by the identity its
#                          binding declares
#   capability tag         @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                          own tags.

@project:sfx-api
@approved:2026-12-06
Feature: The ontology maintenance screens read a page of declarations in one run
  As sfx-platform's ontology maintenance screens, running the checks on a person's action
  I want one run to read up to 8 declarations and answer each as the estate does
  So that Run checks reads the catalogue in pages, without a request per declaration and without holding the request kernels

  The owner's directions of 2026-12-05 (features/README.md, 20 to 22):
  "We're building out the frontend designs now, so BFF (backends for frontends) will be seemless."
  "Keep in mind that the sfx-platform will be where the maintenance screens get implemented."

  The owner's directions of 2026-12-06:
  "stop coming back for approval. We need to serve the frontend and we already have the direction."
  "approved, raise the limit and build the batch read next"

  Settled from those directions and the platform's request:
  - It is a run the person starts. Run checks is an explicit action, which the product contract's read purity lets admit
    a run through POST /sfx/v1/runs (the client's capability observe), and a run executes on a run worker, not a request
    kernel. The catalog declares no route for it, so opening a screen cannot start it.
  - It answers the estate's answers, passed through, the request's first form: each declaration as capability-details.v1,
    each refusal with its status and code, so the screens need no change beyond the call. The review stays the screens'.
  - A run reads at most 8 declarations. The whole catalogue cannot be one run: its answers, even cut to the review's
    sets, are about 30 MB against an answer that must fit one kernel line, and its reads, about 5 s each one after
    another, take longer than a run worker's hour. The bound is what the host can follow, read on staging on revision 9:
    every nested read carries its whole declaration into the run's events, because the estate's details request names no
    sets, and the host's bookkeeping kernel projects those events within a 58 s answer bound. A page of 16 overran it
    (run 0378af1e-2584-4c26-c7f9-dcd0b67769cf: project-api-run-events KERNEL_TIMEOUT at 15:37:09 UTC, 4 min 11 s in;
    the host stopped following the run and it never completed). Pages of 4 and 8 from the same declarations completed
    (runs ca1d40d0-a8d1-6e3d-5933-9932b7538e91 in 58 s and 73ef39b8-5fe4-5bd2-a2cd-1179e3c65450 in 110 s). The 862
    declarations are 108 runs.
  - The caller may name the sets each answer keeps. Named sets come back keyed by name, in name order.
  - A page outside the bound reads nothing and is answered as a refusal: the run completes with status REFUSED and code
    ONTOLOGY_DECLARATION_SET_INVALID. The backend checks the page itself, for two reasons read on staging and in SDA:
    the run's admission does not apply the request contract's minItems or minLength (a page of none answered no entries,
    and a capabilityId of "" was read, at generation 15), and the kernel passes a refuse inside a transformation through
    instead of failing the run (SDA c919dab7, SemanticExecutionGraphMechanicProvider.cs lines 39 to 43: an exception in a
    cell answers the cell's input), so a refusal can only be an answer. A page that is read answers status READ and
    code null.

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: A page of declarations is read in one run, in the order asked

    @status:proven
    @capability:read-ontology-declaration-set
    @provider:generic-capability-invocation.v1
    Scenario: Up to 8 declarations are read in one run
      Given the active catalog holds read-ontology-declaration-set
      And up to 8 capabilities the catalogue lists
      When a signed-in caller starts read-ontology-declaration-set with their capabilityIds
      Then the run completes with ontology-declaration-set.v1, status READ, one entry per capabilityId in the order asked
      And each entry the estate read carries status READ and the details GET /sfx/v1/ontology/declarations/{capabilityId}
        answers for it, in every member but readAt
      # Run 73ef39b8-5fe4-5bd2-a2cd-1179e3c65450, 2026-12-06T16:00:35Z to 16:02:25Z, catalog generation 18, a signed-in user
      # session: eight declarations with the 13 sets, answered READ in the order asked (294,104 bytes); each entry equal to
      # GET /sfx/v1/ontology/declarations/{capabilityId}?refresh=1, read after it one at a time, in every member but readAt
      # and in its named sets. Generation 19 changes only the bound.

    @status:proven
    @capability:read-ontology-declaration-set
    @provider:generic-capability-invocation.v1
    Scenario: Named sets are the only sets kept
      When a signed-in caller starts read-ontology-declaration-set with capabilityIds and sets
      Then each READ entry's details carry only the named sets the estate answered, and every other member unchanged
      # Run 4b9cfdcf-78ac-059b-cfdc-26810be2f446, 2026-12-06T15:31:48Z to 15:32:20Z, catalog generation 17, a signed-in
      # user session: read-capability-meaning, sfx-sqlserver-read-port.v1 and list-capabilities with the 13 sets the
      # screens' review reads. Both READ entries carried exactly the 13 sets; the answer was 56,056 bytes.

    @status:proven
    @capability:read-ontology-declaration-set
    @provider:generic-capability-invocation.v1
    Scenario: A refused declaration keeps its status and code, and the page goes on
      Given a page that names a declaration whose details read is refused, and one after it that is read
      When the run reads the page
      Then the refused declaration's entry carries the refusal's status and code and no details
      And the declaration after it is read
      # Until the estate's @narr repair is installed, every provider port's details read is refused
      # (read-capability-details.feature).
      # Run 4b9cfdcf-78ac-059b-cfdc-26810be2f446, the same page: sfx-sqlserver-read-port.v1, second of three, answered
      # status FAILED, code CELL_EXECUTION_FAILED and no details (GET /sfx/v1/ontology/declarations/{id} answers it 422
      # with the same code), and list-capabilities after it was READ.

    @status:proven
    @capability:read-ontology-declaration-set
    Scenario Outline: A page outside the bound is refused before anything is read
      When a signed-in caller starts read-ontology-declaration-set with <page>
      Then the run completes with ontology-declaration-set.v1, status REFUSED, code ONTOLOGY_DECLARATION_SET_INVALID and no
        declarations
      And no declaration is read
      # Catalog generation 17, 2026-12-06T15:29Z: 17 capabilityIds, run 45e97a2b-2b6b-5ea9-3079-26cb9f3a031a; none, run
      # fa96c55f-dff0-c62e-734c-3edc6729eb8d; a capabilityId of "", run 97fcb648-83fe-9fee-aa0f-58b5dbb1d72a. Each
      # completed with status REFUSED, code ONTOLOGY_DECLARATION_SET_INVALID and no declarations. 45e97a2b's events show
      # the prepare answering no reads, the fold folding none and no read-capability-details invocation. At generation
      # 16, which refused with a refuse inside the prepare, the same three pages failed (af90ba4c FOR_EACH_COLLECTION_
      # REJECTED at /reads, 6103c25a, 225dd6b4): the kernel had passed the refuse through as the request.
      # With the bound at 8, catalog generation 19: 9 capabilityIds, run 076a0419-308a-20cd-4b81-ca65f8d00734, completed
      # REFUSED with code ONTOLOGY_DECLARATION_SET_INVALID and no declarations.

      Examples:
        | page                  |
        | no capabilityIds      |
        | 9 capabilityIds       |
        | a capabilityId of ""  |

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:proven
    @capability:read-ontology-declaration-set
    @provider:sda-authority-transformation-port.v1
    @provider:generic-capability-invocation.v1
    Scenario: The backend honors its provider bindings, proved by the run
      Given the backend depends on these provider bindings:
        | calls                       | provider capability the step needs   | result it must produce here                                                                                   | run evidence that proves it                              |
        | name the estate reads       | sda-authority-transformation-port.v1 | one read per capabilityId: executionTarget read-capability-details in sidefx:capabilities, request capability-details-request.v1; none for a page outside the bound | the prepare invocation and its outcome in the run         |
        | read each declaration       | generic-capability-invocation.v1     | read-capability-details' outcome at result, from the estate (DATABASE), once per capabilityId, in order       | each nested invocation and its outcome in the run         |
        | answer the page             | sda-authority-transformation-port.v1 | ontology-declaration-set.v1 from the reads, in order, with the named sets; REFUSED for a page outside the bound | the answer invocation and its outcome in the run          |
      When read-ontology-declaration-set answers
      Then each call produces the result its binding requires
      # Run 4b9cfdcf-78ac-059b-cfdc-26810be2f446's events: the prepare answered three reads in the asked order, each
      # read-capability-details in sidefx:capabilities with capability-details-request.v1; the fold invoked
      # read-capability-details three times, one after another; the answer completed READ with
      # ontology-declaration-set.v1. Run 45e97a2b's events show the refused page's prepare answering none.

  Rule: Acceptance holds only for what the runs prove

    @status:not-built
    @capability:read-ontology-declaration-set
    Scenario Outline: The backend fails acceptance when a page is not the estate's
      When acceptance starts read-ontology-declaration-set for a page and reads each of its declarations through
        GET /sfx/v1/ontology/declarations/{capabilityId}, and finds <defect>
      Then the backend fails acceptance and identifies the page and the defect

      Examples:
        | defect                                                                  |
        | an entry missing for a capabilityId, or entries out of the order asked  |
        | a READ entry whose details differ from the GET's but for readAt         |
        | a refusal whose status or code differs from the GET's                   |
        | a named set missing that the estate answered, or a set that was not named |
        | a run that ended other than completed                                   |
        | a page outside the bound answered other than REFUSED, or with a read    |
