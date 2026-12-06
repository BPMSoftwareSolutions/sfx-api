# The owner's record, 2026-12-06 (approved: "go ahead, build submit-ontology-change-set").
#
# What this file is: the behavior of preview-ontology-change-set, which shows what submitting a change set would change
# by running each change's writer and rolling it back, written as Gherkin. It is a host capability published to the
# host's catalog store, written in this repo as an SEJ graph source in the bundle's form (sfx-api-host-capability.v1,
# catalog/ontology/preview-ontology-change-set), never declared into the estate. The sources are:
# - the owner's directions of 2026-12-06, quoted in submit-ontology-change-set.feature;
# - docs/all-governed-change.md, the owner's record of the same day (uncommitted): every mutating maintenance capability
#   declares a "Preview: What is expected to change?";
# - governed-estate-change.feature: a run of a capability the host does not declare governed executes on a worker booted
#   with declaredChangeMode "preflight", where the kernel's declared-change runner runs each change in full and rolls it
#   back, answering disposition ROLLED_BACK with the before-state and the installer's result sets;
# - submit-ontology-change-set.feature, whose composition this capability would share.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   change set             one proposed repair of the estate's ontology, as change-set.schema.json declares it
#   writer                 the estate's declared-change kind that changes exactly one field of one declaration
#   provider binding       the declared provider capability a scenario needs, named by its identity, the result it must
#                          produce there, and the run evidence that proves it did
#   provider tag           @provider:<id> names one required provider capability, case for case, by the identity its
#                          binding declares
#   capability tag         @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                          own tags.

@project:sfx-api
@approved:2026-12-06
Feature: A change set's preview runs every writer and keeps nothing
  As sfx-platform's ontology maintenance screens, before a person submits a change set
  I want to see what each change would do to the estate
  So that the person decides on what the estate's own writers answer, not on a guess

  Settled from the owner's record: the preview is the governed change's "Preview". It composes exactly what
  submit-ontology-change-set composes, and runs on an ordinary worker, so each writer runs in full and rolls back. It is
  not a governed capability: any signed-in caller may preview, and nothing is kept. It does not hold a change set for
  its checks, which the screens evaluate and submission requires.

  Why it is not built (staging, 2026-12-06): it was built as submit-ontology-change-set's graph with mode preflight
  (c11fb82) and published in catalog generation 20. Its first run, 6e1c8d72-7e2d-34fa-96f9-b549ee5a25ac, ran on an
  ordinary worker, and its nested writers committed instead of rolling back (governed-estate-change.feature, finding
  nested-declared-change-commits). The catalog was rolled back to generation 19 (run bb3da385) and the source removed.
  A preview is built when a nested declared change runs under the worker's declaredChangeMode.

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: A preview runs each change's writer and rolls it back

    @status:not-built
    @capability:preview-ontology-change-set
    @provider:apply-declared-change
    Scenario: Each change's writer runs and rolls back
      Given a change set whose every change has a writer and a decided value
      When a signed-in caller previews it
      Then each change is applied through apply-declared-change by its writer, on an ordinary worker
      And the answer is ontology-change-set-submission.v1, status PREVIEWED and code null, with each change's
        declared-change-receipt.v1, mode preflight, disposition ROLLED_BACK, carrying the writer's result sets
      And the estate is unchanged

    @status:not-built
    @capability:preview-ontology-change-set
    Scenario Outline: A change set that cannot be applied whole is held, as submission would hold it
      Given a change set with <defect>
      When a signed-in caller previews it
      Then the answer is status HELD, code ONTOLOGY_CHANGE_SET_HELD, with <code> in holds, and no writer runs

      Examples:
        | defect                                                       | code                           |
        | a change to a field no writer changes                        | ONTOLOGY_CHANGE_UNWRITABLE     |
        | a change whose proposed value is null                        | ONTOLOGY_CHANGE_UNDECIDED      |
        | a role change to a value other than overlay or platform      | ONTOLOGY_CHANGE_VALUE_INVALID  |
        | more than 8 changes                                          | ONTOLOGY_CHANGE_SET_TOO_LARGE  |

    @status:not-built
    @capability:preview-ontology-change-set
    Scenario: A change set whose checks have not all passed is previewed
      Given a change set whose every change has a writer, and a check whose state is pending
      When a signed-in caller previews it
      Then the answer is PREVIEWED, and its openChecks names the checks submission would hold it for

    @status:not-built
    @capability:preview-ontology-change-set
    Scenario: What is not a change set is refused
      When a signed-in caller previews something keep-ontology-change-set would refuse
      Then the answer is status REFUSED, code ONTOLOGY_CHANGE_SET_INVALID, and no writer runs

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:not-built
    @capability:preview-ontology-change-set
    @provider:apply-declared-change
    Scenario: Each step of a preview honors its provider binding, proved by the run
      Given a preview depends on these provider bindings:
        | calls                          | provider capability the step needs                                 | result it must produce here                                         | run evidence that proves it                                  |
        | run each change's writer       | apply-declared-change, through generic-capability-invocation.v1   | declared-change-receipt.v1 for the change's kind, mode preflight     | the nested invocation and its returned outcome in the run    |
      When a change set is previewed
      Then each call produces the result its binding requires

  Rule: Acceptance holds only for what the runs prove

    @status:not-built
    @capability:preview-ontology-change-set
    Scenario Outline: The preview fails acceptance when a run does not keep its bound
      When acceptance previews change sets and reads the runs and the estate, and finds <defect>
      Then the preview fails acceptance and identifies the run and the defect

      Examples:
        | defect                                                                   |
        | a preview whose receipt is COMMITTED                                     |
        | a preview that held a change set submission would apply, or the reverse  |
        | an estate read after a preview that differs from the one before it       |
