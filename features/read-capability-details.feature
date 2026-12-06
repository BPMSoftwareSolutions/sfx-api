# The owner's record, 2026-12-06 (approved: "go with ... the details repair").
#
# What this file is: the behavior of read-capability-details, the estate capability the API host's interface resolves for
# GET /sfx/v1/circuits/{capabilityId}/details, written as Gherkin. It answers one declared capability's complete details
# reading as one document. sfx-platform's ontology maintenance screens read every declaration they open through it
# (live-circuit/circuit/ontology-review.js, through clients/api/workspace.mjs as /workspace/circuits/{id}/details). The
# sources are:
# - the owner's directions of 2026-12-05 and 2026-12-06, quoted below;
# - sej/serve-api-request.sej.json, operation read-circuit-details, at 14cdac7;
# - the estate's declaration of the capability, and the installed generation of analysis.read_capability_details
#   (its repair of 2026-10-10, repair-capability-details-incomplete-count);
# - the ontology review's reads of 2026-12-05 through the API on staging, kept in sfx-platform
#   docs/ontology-maintenance/evidence/2026-12-05/reads.json (untracked there).
#
# Status tags:
#   @status:proven         ran against the estate through the API on staging, and the reads are cited
#   @status:installed      the estate does this today (read from the installed generation's source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   details reading       the result sets analysis.read_capability_details emits for one capability, in emission order,
#                         keyed by result_set, each row with a row_state
#   EMPTY row             the one row a result set carries when the capability has nothing for it (row_state EMPTY), so
#                         that every set is present in every reading; the screens count no EMPTY row (rows() in
#                         ontology-review.js)
#   operation sets        the details reading's sets about the capability's execution operations: operation
#                         architecture, operator census and execution narrative among them
#   provider binding      the declared provider capability a scenario needs, named by its identity, the result it must
#                         produce there, and the run evidence that proves it did
#   provider tag          @provider:<id> names one required provider capability, case for case, by the identity its
#                         binding declares
#   capability tag        @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                         own tags.

@project:sfx-api
@approved:2026-12-06
Feature: Every declared capability's details are read in full
  As sfx-platform's ontology maintenance screens, reading the estate through the SideFX API
  I want GET /sfx/v1/circuits/{capabilityId}/details to answer every capability the catalogue lists
  So that a declaration opened on a screen is drawn, never refused for what it does not declare

  The owner's directions of 2026-12-05 (features/README.md, 21 and 22):
  "We're building out the frontend designs now, so BFF (backends for frontends) will be seemless."
  "Keep in mind that the sfx-platform will be where the maintenance screens get implemented."

  The owner's direction of 2026-12-06:
  "and this is straightup BFF (backend-for-frontend). The frontend integration has begun and it will be critical that
  the backend API is ready."

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: A declared capability is read in full, whatever it declares

    @status:proven
    @capability:read-capability-details
    @provider:sda-embodiment-plan-port.v1
    Scenario: A capability with execution operations is read in full
      Given a capability the catalogue lists, whose reading has execution operations
      When GET /sfx/v1/circuits/{capabilityId}/details is read with a signed-in caller
      Then it answers 200 with capability-details.v1, status READ, and every result set of the details reading
      # The review of 2026-12-05 (reads.json, readAt 2026-12-05T18:32:42Z): 62 declarations READ, one read in flight,
      # median 5.1 s, 90th percentile 6.2 s, slowest 19.9 s, the largest answer 1,994,768 bytes. The route's bound is 90 s
      # and its cache 30 s (serve-api-request, read-circuit-details).

    @status:not-built
    @capability:read-capability-details
    @provider:sda-embodiment-plan-port.v1
    Scenario: A capability with no execution operation is read in full, its operation sets empty
      Given a capability the catalogue lists, whose reading has no execution operation
      When GET /sfx/v1/circuits/{capabilityId}/details is read with a signed-in caller
      Then it answers 200 with capability-details.v1 and status READ
      And each operation set holds its one EMPTY row, as every set the capability has nothing for does
      # Today the read is refused 422 CELL_EXECUTION_FAILED: "Cannot insert the value NULL into column
      # 'execution_operation_pk', table '@narr'; column does not allow nulls. INSERT fails." The review of 2026-12-05
      # was refused this for 8 of the 70 declarations it read, all of them provider ports, whose readings have no
      # execution operation:
      # sfx-sqlserver-read-port.v1, sda-embodiment-plan-port.v1, generic-capability-invocation.v1,
      # sda-governed-http-exchange-port.v1, sda-scenario-semantic-carrier-extraction-port.v1, sfx-brotli-decode-port.v1,
      # sfx-identity-evidence-read-run-port.v1 and sfx-vault-file-read-port.v1. On revision 8 on 2026-12-06 the same
      # capability, admitted as a run for sfx-sqlserver-read-port.v1 (run 9ed25510-c1b6-c00d-2e65-ca309d957ff8), failed
      # with the same message, and for read-capability-meaning (run e4ed9f3c-2dc5-82cc-9822-7891d3ee2bf3) answered READ.
      # The cause is in analysis.read_capability_details (repair-capability-details-incomplete-count.sql:1733 and
      # 1801-1804): the execution narrative's table @narr keys execution_operation_pk as its PRIMARY KEY, and its EMPTY
      # row, inserted when the capability has no operation, holds NULL there. Of the 24 EMPTY rows the procedure inserts,
      # only @narr's puts NULL in a key or a NOT NULL column (read from the source, not run past line 1801 for a port).
      # The pattern has been in every generation of the
      # procedure since sql/migrations/execution-narrative.sql (2026-10-04). The repair keeps the EMPTY row and lets the
      # key admit it (execution_operation_pk bigint NULL UNIQUE), as a preflight and commit migration pair copied from the
      # installed generation's source of record, as repair-capability-details-incomplete-count.sql was.
      # Written and not applied, 2026-12-06, as repair-capability-details-empty-narration-key. Its procedure section is
      # retained as engineering candidate sha256:8a9358b4... (draft-object-revision run 02bf1d80-bbc7-63a9-fec3-ce1ab032ce57,
      # retention runs 80115740-7d09-0d50-aac7-12b40e2190dc and 1348491a-374b-1303-831a-4aa9bf7560e0). The governed route
      # refused it: apply-engineering-change preflight, run 7e1f054c-0c74-eb81-54c1-a50845a2a25c, answered
      # ENGINEERING_CHANGE_SOURCE_OVERSIZED, because analysis.engineering_change_apply refuses a source over 131,072
      # characters and this procedure's is 286,292. Raising that bound changes the estate's own governance, so it waits
      # on the owner. Read back after the refusal (run f8d5fd56-bd0d-c063-016a-936b7fc2d4e8): the installed generation is
      # unchanged.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:installed
    @capability:read-capability-details
    @provider:sda-embodiment-plan-port.v1
    Scenario: The details read honors its provider binding, proved by the run
      Given the read depends on this provider binding:
        | calls                      | provider capability the step needs                                         | result it must produce here                                                      | run evidence that proves it                                  |
        | read the details reading   | sda-embodiment-plan-port.v1, providerId sda-declared-read-graph-provider.v1 | the value of EXEC analysis.read_capability_details_document under the pinned estate generation | the invocation and its outcome in the request's delivery |
      When read-capability-details answers
      Then the call produces the result its binding requires
      # Operation read-capability-details.read, port read-capability-details-port
      # (declare-capability-details-reading.sql:4196).

  Rule: Acceptance holds only for what the reads prove

    @status:not-built
    @capability:read-capability-details
    Scenario Outline: The details read fails acceptance when a listed capability is not read in full
      Given the catalogue GET /sfx/v1/circuits lists the capability
      When acceptance reads its details and finds <defect>
      Then the read fails acceptance and identifies the capability and the defect

      Examples:
        | defect                                                                       |
        | a refusal whose message is a database error                                  |
        | a status other than READ for a capability the catalogue lists                |
        | a result set of the details reading missing from the answer                  |
        | an operation set with neither rows nor its EMPTY row                         |
        | an answer of another estate generation than the catalogue's                  |

  # Settled 2026-12-06 by the owner ("approved, go with the SDA option and the details repair / stop coming back for
  # approval. We need to serve the frontend and we already have the direction."):
  #
  # 1. The repair is applied to the staging estate through the estate's own governed engineering-change route
  #    (draft-object-revision, apply-engineering-change preflight then commit, read back). On 2026-12-06 that route
  #    refused it: its installer bounds a source at 131,072 characters and cannot change itself. The owner's direction
  #    of the same day replaces the route: "The whole point of having the declarative API capability catalog is so that
  #    we no longer need to build adhoc SQL CRUD operations." and "The capability catalogue should provide everything we
  #    need to make SQL changes cleanly via the API." The repair is made through such a catalog capability, which is not
  #    built yet.
  # 2. The screens' backends are published host capabilities, one feature each, answering what each screen reads today,
  #    the estate's answer as it comes, because the screens lay the review out themselves: list-ontology-declarations,
  #    read-ontology-declaration (over this capability) and read-ontology-topology, each with its own GET operation in
  #    the catalog.
