# The owner's record, 2026-12-06.
#
# What this file is: the behavior of read-ontology-topology, the backend of the ontology maintenance screens'
# estate topology read, written as Gherkin. It is a host capability published to the host's catalog store with its own GET
# operation, written in this repo as an SEJ graph source in the bundle's form (sfx-api-host-capability.v1), never declared
# into the estate. The sources are:
# - the owner's directions of 2026-12-05 and 2026-12-06, quoted below;
# - catalog/ontology/read-ontology-topology/capability.json and operation.json, the graph source and its operation;
# - sfx-platform live-circuit/circuit/ontology-review.js (uncommitted there), which reads the estate topology and
#   lays the review out itself;
# - sej/serve-api-request.sej.json, operation read-estate-topology, whose answer this backend answers unchanged;
# - the catalog's operations, which the host serves beside its bootstrap operations (catalog_declarations.py, the
#   frontdoor's catalog join), as it serves read-api-estate-scopes on GET /sfx/v1/estate-execution/scopes.
#
# Status tags:
#   @status:probed         ran on staging through the API; the comment cites what ran and names what it did not show
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   topology               the estate's capability identities and admitted capability-to-capability relationships as
#                          read-estate-execution-topology answers them (estate-topology-result.v1)
#   provider binding       the declared provider capability a scenario needs, named by its identity, the result it must
#                          produce there, and the run evidence that proves it did
#   provider tag           @provider:<id> names one required provider capability, case for case, by the identity its
#                          binding declares
#   capability tag         @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                          own tags.

@project:sfx-api
@approved:2026-12-06
Feature: The ontology maintenance screens read the estate topology through their own backend
  As sfx-platform's ontology maintenance screens
  I want GET /sfx/v1/ontology/topology to answer the estate topology
  So that the screens' topology is the host's published backend, which evolves through the catalog without a host change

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

  Rule: The screens' topology is the estate's, answered by the host's backend

    @status:probed
    @capability:read-ontology-topology
    @provider:generic-capability-invocation.v1
    Scenario: The topology is read through the backend's GET operation
      Given the active catalog holds read-ontology-topology and its operation
      When GET /sfx/v1/ontology/topology is read with a signed-in caller
      Then it answers 200 with estate-topology-result.v1, the topology read-estate-execution-topology answers within 500
        capabilities and 2000 relationships
      And no run is admitted for the read
      # The bounds are GET /sfx/v1/estate-execution/topology's (serve-api-request, read-estate-topology).
      # Read 2026-12-06T14:36:38Z on revision 9 with a signed-in user session: 200, 105,702 bytes, sha256:81b0118e...,
      # byte for byte GET /sfx/v1/estate-execution/topology read 2 s later; 1.8 s. A diagnostic read, not acceptance
      # (deploy/gke/README.md). Whether a run was admitted was not checked.
    @status:probed
    @capability:read-ontology-topology
    Scenario: The backend is published and activated without a host change
      When read-ontology-topology and its operation are published and activated through publish-host-capabilities
      Then the running host serves the operation without a restart, and rolling the catalog back withdraws it

  Rule: Every provider-dependent step names its provider binding and proves it
      # Published and activated on GKE staging revision 9 on 2026-12-06 (deploy/gke/README.md): catalog
      # sha256:6181114b..., generation 13 (publish run 65dd0ce1-603e-ee14-8bd7-b4f6746546e3, activation
      # cd9fb5d1-1d87-db24-4622-c70c4e04f490), then sha256:f936db1e..., generation 14, with read-ontology-declaration
      # corrected (publish 6c11a83d-748e-6c55-b42a-d24594eedcb1, activation 583d536b-3762-bd8e-7203-3b591694f266). Pod
      # sfx-api-7d7664fb56-792jx served it with no restart. Rolling this capability back was not exercised;
      # verify-capability-evolution run e59dd518-9547-9598-d968-b47de671d689 proved publish, revise, roll back and
      # retire on the same host revision for preview-ontology-concept-rename.

    @status:installed
    @capability:read-ontology-topology
    @provider:sda-authority-transformation-port.v1
    @provider:generic-capability-invocation.v1
    Scenario: The backend honors its provider bindings, proved by the run
      Given the backend depends on these provider bindings:
        | calls                          | provider capability the step needs     | result it must produce here                                      | run evidence that proves it                         |
        | name the estate read           | sda-authority-transformation-port.v1   | executionTarget read-estate-execution-topology, request {capabilityLimit 500, relationshipLimit 2000}| the prepare invocation and its outcome in the delivery |
        | read the topology              | generic-capability-invocation.v1       | read-estate-execution-topology's outcome at result, from the estate (DATABASE) | the nested invocation and its outcome in the delivery |
        | answer the topology            | sda-authority-transformation-port.v1   | result, unchanged                                                | the answer invocation and its outcome in the delivery  |
      When read-ontology-topology answers
      Then each call produces the result its binding requires

  Rule: Acceptance holds only for what the reads prove
      # The bindings are the published graph's ports (catalog/ontology/read-ontology-topology/capability.json). The operation answers
      # synchronously, without a retained delivery, so no run carries their invocations: the answer read equal to the
      # estate read it wraps (above) is the only evidence, and it is not the delivery this scenario requires.

    @status:not-built
    @capability:read-ontology-topology
    Scenario Outline: The backend fails acceptance when its topology is not the estate's
      When acceptance reads GET /sfx/v1/ontology/topology and GET /sfx/v1/estate-execution/topology and finds <defect>
      Then the backend fails acceptance and identifies the defect

      Examples:
        | defect                                                         |
        | a status other than 200                                        |
        | a capability or relationship the estate topology does not hold |
        | limits other than 500 capabilities and 2000 relationships      |
        | a run admitted for the read                                    |
