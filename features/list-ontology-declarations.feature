# The owner's record, 2026-12-06.
#
# What this file is: the behavior of list-ontology-declarations, the backend of the ontology maintenance screens'
# catalogue read, written as Gherkin. It is a host capability published to the host's catalog store with its own GET
# operation, written in this repo as an SEJ graph source in the bundle's form (sfx-api-host-capability.v1), never declared
# into the estate. The sources are:
# - the owner's directions of 2026-12-05 and 2026-12-06, quoted below;
# - catalog/ontology/list-ontology-declarations/capability.json and operation.json, the graph source and its operation;
# - sfx-platform live-circuit/circuit/ontology-review.js (uncommitted there), which reads the catalogue and lays the
#   review out itself;
# - sej/serve-api-request.sej.json, operation read-circuit-catalog, whose answer this backend answers unchanged;
# - the catalog's operations, which the host serves beside its bootstrap operations (catalog_declarations.py, the
#   frontdoor's catalog join), as it serves read-api-estate-scopes on GET /sfx/v1/estate-execution/scopes.
#
# Status tags:
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   catalogue              the estate's declared capabilities as list-capabilities answers them, one entry each
#   provider binding       the declared provider capability a scenario needs, named by its identity, the result it must
#                          produce there, and the run evidence that proves it did
#   provider tag           @provider:<id> names one required provider capability, case for case, by the identity its
#                          binding declares
#   capability tag         @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                          own tags.

@project:sfx-api
@approved:2026-12-06
Feature: The ontology maintenance screens read the estate's declarations through their own backend
  As sfx-platform's ontology maintenance screens
  I want GET /sfx/v1/ontology/declarations to answer the estate's declarations
  So that the screens' catalogue is the host's published backend, which evolves through the catalog without a host change

  The owner's directions of 2026-12-05 (features/README.md, 20 to 22):
  "The API host needs to own capabilities stored as semantic executable JSON in cloud storage as the stable surface and
  isolated specifically for the API host."
  "We're building out the frontend designs now, so BFF (backends for frontends) will be seemless."
  "Keep in mind that the sfx-platform will be where the maintenance screens get implemented."

  The owner's directions of 2026-12-06:
  "and this is straightup BFF (backend-for-frontend). The frontend integration has begun and it will be critical that
  the backend API is ready."
  "stop coming back for approval. We need to serve the frontend and we already have the direction."

  Settled from those directions: the screens' backends are published host capabilities, one feature each
  (features/README.md), and each answers what its screen reads today, the estate's answer as it comes, because the
  screens lay the review out themselves. A projection a screen needs later is a new release of this capability, published
  and activated through the catalog.

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: The screens' catalogue is the estate's, answered by the host's backend

    @status:not-built
    @capability:list-ontology-declarations
    @provider:generic-capability-invocation.v1
    Scenario: The declarations are read through the backend's GET operation
      Given the active catalog holds list-ontology-declarations and its operation
      When GET /sfx/v1/ontology/declarations is read with a signed-in caller
      Then it answers 200 with the estate catalogue list-capabilities answers, entry for entry
      And no run is admitted for the read
      # The operation is the catalog's, cached 30 s and refreshed by ?refresh as GET /sfx/v1/circuits is.

    @status:not-built
    @capability:list-ontology-declarations
    Scenario: The backend is published and activated without a host change
      When list-ontology-declarations and its operation are published and activated through publish-host-capabilities
      Then the running host serves the operation without a restart, and rolling the catalog back withdraws it
      # verify-capability-evolution.feature proves the same of preview-ontology-concept-rename.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:not-built
    @capability:list-ontology-declarations
    @provider:sda-authority-transformation-port.v1
    @provider:generic-capability-invocation.v1
    Scenario: The backend honors its provider bindings, proved by the run
      Given the backend depends on these provider bindings:
        | calls                          | provider capability the step needs     | result it must produce here                                      | run evidence that proves it                         |
        | name the estate read           | sda-authority-transformation-port.v1   | executionTarget list-capabilities in sidefx:capabilities, request {} | the prepare invocation and its outcome in the delivery |
        | read the catalogue             | generic-capability-invocation.v1       | list-capabilities' outcome at result, from the estate (DATABASE)  | the nested invocation and its outcome in the delivery |
        | answer the catalogue           | sda-authority-transformation-port.v1   | result, unchanged                                                | the answer invocation and its outcome in the delivery  |
      When list-ontology-declarations answers
      Then each call produces the result its binding requires

  Rule: Acceptance holds only for what the reads prove

    @status:not-built
    @capability:list-ontology-declarations
    Scenario Outline: The backend fails acceptance when its catalogue is not the estate's
      When acceptance reads GET /sfx/v1/ontology/declarations and GET /sfx/v1/circuits within one cache window and finds
        <defect>
      Then the backend fails acceptance and identifies the defect

      Examples:
        | defect                                                         |
        | a status other than 200                                        |
        | an entry the estate catalogue does not hold, or one it lacks   |
        | an entry whose definitionDigest differs from the catalogue's   |
        | a run admitted for the read                                    |
