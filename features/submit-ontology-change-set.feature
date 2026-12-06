# The owner's record, 2026-12-06 (approved: "go ahead, build submit-ontology-change-set"). Built in c11fb82; released
# in staging revision 12 and catalog sha256:329cf3c858cd52e2f96b3aed0b79a0264b6815465214aafdefc4caa593465931.
#
# What this file is: the behavior of submit-ontology-change-set, which applies a change set the ontology maintenance
# screens drafted to the estate through the catalog's declared-change writers, written as Gherkin. It is a host
# capability published to the host's catalog store, written in this repo as an SEJ graph source in the bundle's form
# (sfx-api-host-capability.v1, catalog/ontology/submit-ontology-change-set), never declared into the estate. The sources
# are:
# - the owner's directions of 2026-12-06, quoted below;
# - docs/all-governed-change.md, the owner's record of the same day (uncommitted): every mutating maintenance capability
#   declares "Intent, Scope, Authority, Preconditions, Preview, Transaction, Verification, Recovery, Evidence", and "Any
#   required approvals remain enforceable through the governed capability";
# - sfx-platform docs/request-ontology-maintenance-backends-2026-12-06.md, call 3: "Submit: hands the change set to the
#   estate's governed change. The estate owns every transition after that."; "Prevent recurrence: part of submit.
#   Registers the change set's rule (warn or block) for future declarations at publication"; the screens' action is
#   "Submit for approval";
# - sfx-platform live-circuit/circuit/ontology/contracts/change-set.schema.json: a change's field is one of given, when,
#   then, intent, outcome, promise, provider, role, classification, name or purpose; its subject is the change set's
#   subject unless the change names another declaration; "checks" are "the checks that must hold before it is
#   submitted";
# - the estate's declared-change vocabulary, read through read-harness-authoring-state on 2026-12-06 (93 kinds, authority
#   sha256:81e29300537b4123a2859761dd3b38c7fbfc251d1d881507fcd77616b76a5f39), and the writers' installed bodies, read
#   through read-declared-object-source the same day;
# - governed-estate-change.feature: a declared change commits only in a run of a capability the host declares governed,
#   started by a principal that declaration authorizes; every other run's declared changes roll back.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog or the host's bundle holds it (read from its source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   change set             one proposed repair of the estate's ontology, as change-set.schema.json declares it
#   writer                 the estate's declared-change kind that changes exactly one field of one declaration, and
#                          nothing else of it
#   held                   answered with the reasons it cannot be applied whole; nothing is applied
#   provider binding       the declared provider capability a scenario needs, named by its identity, the result it must
#                          produce there, and the run evidence that proves it did
#   provider tag           @provider:<id> names one required provider capability, case for case, by the identity its
#                          binding declares
#   capability tag         @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                          own tags.

@project:sfx-api
@approved:2026-12-06
Feature: A change set is applied to the estate through the catalog's declared-change writers
  As sfx-platform's ontology maintenance screens, when a person submits a change set
  I want each of its changes applied by the estate's writer for that field, under the host's governed change
  So that the estate changes by declared capabilities only, with the receipts that prove it

  The owner's directions of 2026-12-06:
  "The capability catalogue should provide everything we need to make SQL changes cleanly via the API"
  "make sure we take care of what the frontend needs to get done. I'm not accepting any incomplete work. Everything is
  already approved."
  "go ahead, build submit-ontology-change-set"

  Settled from those directions and the owner's record:
  - Authority: submit-ontology-change-set is a governed capability (read-api-host-configuration, governedChanges), so
    it commits only for the principals the host authorizes; any other principal is refused 422
    GOVERNED_CHANGE_NOT_AUTHORIZED before anything runs. Submitting is the approval the screens ask for.
  - Preview: not built (preview-ontology-change-set.feature): a nested declared change commits on an ordinary worker
    today (governed-estate-change.feature, finding nested-declared-change-commits).
  - Scope and preconditions: a change is applied only by a writer that changes exactly its field of its declaration.
    A change set is applied whole or not at all: if any change has no writer, no decided value or a value its writer
    refuses, or any check has not passed, it is held and nothing is applied.
  - Transaction and verification: each writer runs in its own serializable transaction through apply-declared-change,
    which runs the kind's verification recipe and answers declared-change-receipt.v1; the answer carries every receipt.
  - Recovery: a change set's changes are applied in order. If a later writer does not commit, the answer is INCOMPLETE
    and names each change's receipt, so the committed ones are known.
  - Evidence: the run is the record; its output carries every receipt.

  How it is built (sfx-api, 2026-12-06): catalog/ontology/submit-ontology-change-set/capability.json, an SEJ graph
  source in the bundle's form. prepare tests the change set as keep-ontology-change-set does, names each change's
  declaration, writer and hold, and composes one apply-declared-change request per change, or none when the set is
  held; a for-each runs them in order through generic-capability-invocation, at most 8; answer re-reads the change set
  from the run's input and sets each change's receipt beside it.

  The answer, ontology-change-set-submission.v1: status, code, mode (install), changeSetId, holds (every code that holds
  the set), openChecks (the ids of the checks that have not passed), limit (8), changes (each change's index, field,
  subject, changeKind, current, proposed, code and receipt), and recurrence.

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: A change set whose every change has a writer, and whose checks passed, is applied

    @status:proven
    @capability:submit-ontology-change-set
    @provider:apply-declared-change
    Scenario: Each change is applied by its writer and commits
      Given a change set whose every change has a writer and a decided value, and whose every check passed
      When the host's operator submits it
      Then each change is applied through apply-declared-change by its writer, on the governed queue
      And the answer is ontology-change-set-submission.v1, status SUBMITTED and code null, with each change's
        declared-change-receipt.v1, disposition COMMITTED
      # Staging revision 12, catalog sha256:329cf3c858cd52e2f96b3aed0b79a0264b6815465214aafdefc4caa593465931, run
      # ebf1ac9b-2f04-1524-de34-cdd9d8153e81 (docs/gke-staging-2026-12-06/submit-ontology-change-set-runs.json): queue governed, one nested apply-declared-change, receipt mode
      # install, disposition COMMITTED, writer action already_declared (the role was already the proposed one).

    @status:installed
    @capability:submit-ontology-change-set
    Scenario Outline: A change set that cannot be applied whole is held, and nothing is applied
      Given a change set with <defect>
      When the host's operator submits it
      Then the answer is status HELD, code ONTOLOGY_CHANGE_SET_HELD, naming <reason> in holds
      And no writer runs

      Examples:
        | defect                                                       | reason                                                      |
        | a change to a field no writer changes                        | the change, code ONTOLOGY_CHANGE_UNWRITABLE                 |
        | a change whose proposed value is null                        | the change, code ONTOLOGY_CHANGE_UNDECIDED                  |
        | a role change to a value other than overlay or platform      | the change, code ONTOLOGY_CHANGE_VALUE_INVALID              |
        | a check whose state is not passed                            | the open checks, code ONTOLOGY_CHANGE_SET_CHECKS_OPEN       |
        | more than 8 changes                                          | code ONTOLOGY_CHANGE_SET_TOO_LARGE                          |
      # Run cec8b1a5-b8ae-0d87-f2bd-239eeea3a08f (docs/gke-staging-2026-12-06/submit-ontology-change-set-runs.json) proved two rows together: an intent change and a pending check
      # answered HELD with holds ONTOLOGY_CHANGE_SET_CHECKS_OPEN and ONTOLOGY_CHANGE_UNWRITABLE, and no nested
      # invocation ran. The other rows are the same expression, not run.

    @status:installed
    @capability:submit-ontology-change-set
    Scenario: What is not a change set is refused
      When the host's operator submits something keep-ontology-change-set would refuse
      Then the answer is status REFUSED, code ONTOLOGY_CHANGE_SET_INVALID, and no writer runs

    @status:installed
    @capability:submit-ontology-change-set
    @provider:apply-declared-change
    Scenario: A writer that does not commit leaves the submission incomplete, naming every receipt
      Given a change set whose second change's writer rolls back or answers no receipt
      When the host's operator submits it
      Then the answer is status INCOMPLETE, code ONTOLOGY_CHANGE_SET_INCOMPLETE, with each change's receipt as answered
      # A writer that refuses throws in its transaction: run directly, apply-declared-change then fails its run with the
      # writer's code in the run's events (runs 65e911ad and 4ad8d51c, PROVIDER_ROLE_STALE_DEFINITION). A nested
      # refusal inside a submission has not been run.

  Rule: Only the host's governed principals submit

    @status:installed
    @capability:admit-api-run-live
    @provider:read-api-host-configuration
    Scenario: A principal the host does not authorize is refused before anything runs
      When a signed-in principal the host's governedChanges does not name submits a change set
      Then admission answers 422 GOVERNED_CHANGE_NOT_AUTHORIZED, naming submit-ontology-change-set, and no run is
        admitted

  Rule: Each field is applied only by a writer that changes exactly that field

    @status:proven
    @capability:submit-ontology-change-set
    @provider:apply-declared-change
    Scenario: A provider's role is applied by model-declare-provider-role
      Given a change set whose subject is a provider, or a change that names a provider, with a role change to
        overlay or platform
      When it is submitted
      Then the change is applied as declared change kind model-declare-provider-role with the provider's id and the
        proposed role, on_conflict ERROR where the change's current value is null and REPLACE where it is not
      # model.declare_provider_role (read 2026-12-06) changes only providerRole: it re-mints the provider's definition
      # with that one member changed, carries its implementation rows to the new definition, answers already_declared
      # when the role is already the proposed one, and refuses PROVIDER_ROLE_INVALID for any role but overlay or
      # platform, and PROVIDER_ROLE_CONFLICT when a role is declared and on_conflict is not REPLACE. Run ebf1ac9b applied
      # it as model-declare-provider-role with on_conflict REPLACE. It cannot restore a role whose definition
      # already exists, because the re-mint resolves to that older definition and it refuses
      # PROVIDER_ROLE_STALE_DEFINITION (runs 65e911ad and 4ad8d51c). Its only guard on
      # the declared role is that conflict: with REPLACE it does not compare the declared role with the change's
      # current value. The declaration a role change names must be a provider: the writer answers
      # PROVIDER_ROLE_PROVIDER_NOT_FOUND for any other.

    @status:installed
    @capability:submit-ontology-change-set
    Scenario Outline: A field the estate has no exact writer for is held until it has one
      Given a change set with a <field> change to a <kind>
      When it is submitted
      Then the change is held with code ONTOLOGY_CHANGE_UNWRITABLE

      Examples:
        | field                    | kind       |
        | intent, outcome, promise | capability |
        | name                     | capability |
        | given, when, then        | capability |
        | classification           | capability |
        | provider                 | capability |
        | purpose                  | domain     |
      # Read 2026-12-06. model.author_capability_meaning, the only writer of a capability's intent, outcome and promise,
      # authors a scaffolded capability's meaning: it sets the user story's actor to "caller", sets the promise to the
      # intent, replaces the observable conditions, and clears the capability's CLI mapping and scenario members, so it
      # would change far more than one field of a declared capability. capability-label-change sets a definition's
      # version label (model.set_definition_label), not the authority name the screens show as name.
      # scenario-authoring and transformation-change are refuse-by-default skeletons (HELD ..._NOT_IMPLEMENTED).
      # model-declare-semantic-object mints a definition but repoints no capability or scenario version.
      # scenario-variant-reconciliation and model-bind-provider take a variant or a mechanic the change set does not
      # name. Each row moves to its writer when the estate has one.

  Rule: The change set's recurrence rule is answered with the submission

    @status:proven
    @capability:submit-ontology-change-set
    Scenario: The recurrence rule is answered as not registered
      When a change set is submitted
      Then the answer carries its recurrence rule, scope and on, with registered false and code
        ONTOLOGY_RECURRENCE_UNREGISTERED
      # No estate capability registers a rule that warns or blocks future declarations at publication (searched
      # 2026-12-06: the catalog's 862 capabilities and the 93 declared-change kinds). The rule is registered when one
      # exists. Runs ebf1ac9b and cec8b1a5 answered it so.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:proven
    @capability:submit-ontology-change-set
    @provider:apply-declared-change
    Scenario: Each step of a submission honors its provider binding, proved by the run
      Given a submission depends on these provider bindings:
        | calls                          | provider capability the step needs                                 | result it must produce here                                         | run evidence that proves it                                  |
        | apply each change              | apply-declared-change, through generic-capability-invocation.v1   | declared-change-receipt.v1 for the change's kind, mode install       | the nested invocation and its returned outcome in the run    |
      When a change set is submitted
      Then each call produces the result its binding requires
      # Run ebf1ac9b retained one nested-capability-invocation.v1 of apply-declared-change and its receipt.

  Rule: Acceptance holds only for what the runs prove

    @status:not-built
    @capability:submit-ontology-change-set
    Scenario Outline: Submission fails acceptance when a run does not keep its bound
      When acceptance submits change sets and reads the runs and the estate, and finds <defect>
      Then submission fails acceptance and identifies the run and the defect

      Examples:
        | defect                                                                       |
        | a held change set whose run applied a change                                 |
        | a SUBMITTED answer with a receipt that is not COMMITTED                      |
        | a change applied by a writer that changed more than its field                |
        | a submission by a principal the host does not authorize that was admitted    |
