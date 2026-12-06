# The owner's record, 2026-12-06 (approved: "approved, raise the limit and build the batch read next").
#
# What this file is: the behavior of read-ontology-change-set, the backend that opens one change set on the ontology
# maintenance screens, written as Gherkin. It is a host capability published to the host's catalog store with its own GET
# operation, written in this repo as an SEJ graph source in the bundle's form (sfx-api-host-capability.v1), never declared
# into the estate. The sources are:
# - the owner's directions and three change surfaces, quoted in keep-ontology-change-set.feature;
# - sfx-platform docs/request-ontology-maintenance-backends-2026-12-06.md, call 3: "Read a change set: when one is opened
#   (a read): one change set, in the shape ontology/contracts/change-set.schema.json declares";
# - read-run-output.feature, the host's run view it reads through;
# - catalog/ontology/read-ontology-change-set/capability.json and operation.json, the graph source and its operation.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   kept change set        a completed run of keep-ontology-change-set that answered KEPT (keep-ontology-change-set.feature)
#   provider binding       the declared provider capability a scenario needs, named by its identity, the result it must
#                          produce there, and the run evidence that proves it did
#   provider tag           @provider:<id> names one required provider capability, case for case, by the identity its
#                          binding declares
#   capability tag         @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                          own tags.

@project:sfx-api
@approved:2026-12-06
Feature: A kept change set is opened in one read
  As sfx-platform's ontology maintenance screens, when a person opens a change set from the list
  I want GET /sfx/v1/ontology/change-sets/{runId} to answer the change set that keep kept
  So that the screen draws it whole without starting a run

  Settled from the owner's directions and the platform's request: opening a change set is a published read, so it admits
  no run. The list names each change set by the run that kept it; this read answers that run's change set, as kept. A
  run that is not the caller's, is not a keep of a change set, or kept nothing answers NOT_FOUND, which the route answers
  404.

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: A kept change set is read through the backend's GET operation

    @status:proven
    @capability:read-ontology-change-set
    @provider:read-run-output
    Scenario: A kept change set is read as it was kept
      Given the caller kept a change set with keep-ontology-change-set
      When GET /sfx/v1/ontology/change-sets/{runId} is read with that run's runId
      Then it answers 200 with ontology-change-set.v1, status READ and the change set as sent
      And no run is admitted for the read
      # Catalog generation 18, 2026-12-06T15:58:35Z, a signed-in user session: GET
      # /sfx/v1/ontology/change-sets/ff27b82a-d524-c0d8-e850-ac11ac8c579c answered 200 in 1.5 s, status READ, with the
      # change set equal to the one kept. list-retained-runs narrowed to read-ontology-change-set then answered no runs
      # (run 31acd181-ef02-1333-6979-dd1d6ec57f6c).

    @status:proven
    @capability:read-ontology-change-set
    @provider:read-run-output
    Scenario Outline: A run that kept no change set is not found
      When GET /sfx/v1/ontology/change-sets/{runId} is read with <run>
      Then it answers 404 with status NOT_FOUND, code ONTOLOGY_CHANGE_SET_NOT_FOUND and no change set
      # Catalog generation 18, 2026-12-06T15:58:37Z to 15:58:43Z: the refused keep 90dd7f20-6973-4bb6-0299-53f75555793b,
      # the keep-ontology-review run 11e81064-57f0-9d40-4e2e-49d2889db67a and 00000000-0000-0000-0000-000000000000 each
      # answered 404, status NOT_FOUND, code ONTOLOGY_CHANGE_SET_NOT_FOUND and no change set.

      Examples:
        | run                                                   |
        | a keep that was refused                               |
        | a run of another capability, as keep-ontology-review  |
        | a runId no run has                                    |

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:installed
    @capability:read-ontology-change-set
    @provider:sda-authority-transformation-port.v1
    @provider:read-run-output
    Scenario: The backend honors its provider bindings
      Given the backend depends on these provider bindings:
        | calls                  | provider capability the step needs     | result it must produce here                              | evidence that proves it         |
        | read the kept run      | read-run-output                        | status READ and the run's stored output, for the caller   | the answer's change set         |
        | answer the change set  | sda-authority-transformation-port.v1   | ontology-change-set.v1 from the output, or NOT_FOUND      | the answer                      |
      When read-ontology-change-set answers
      Then each call produces the result its binding requires
      # Catalog generation 18 holds these bindings. A GET operation retains no run, so no invocation of them is read
      # here; the answers above agree with them.

  Rule: Acceptance holds only for what the reads prove

    @status:not-built
    @capability:read-ontology-change-set
    Scenario Outline: The read fails acceptance when it is not the kept change set
      When acceptance keeps a change set and reads GET /sfx/v1/ontology/change-sets/{runId}, and finds <defect>
      Then the read fails acceptance and identifies the defect

      Examples:
        | defect                                                  |
        | a status other than 200 for a kept change set           |
        | a change set that differs from the one kept             |
        | a status other than 404 for a run that kept none        |
        | a run admitted for the read                             |
