# The owner's record, 2026-12-06.
#
# What this file is: the behavior of the host's governed estate change, which lets a declared change commit to the
# estate through the API, written as Gherkin. Nothing implements it yet. The sources are:
# - the owner's directions of 2026-12-06: "The capability catalogue should provide everything we need to make SQL
#   changes cleanly via the API", and "make sure we take care of what the frontend needs to get done. I'm not accepting
#   any incomplete work. Everything is already approved.";
# - docs/all-governed-change.md, the owner's record of the same day (uncommitted): "The estate's admitted execution
#   infrastructure handles the physical effect within the authority granted to that request"; every mutating
#   maintenance capability declares "Intent, Scope, Authority, Preconditions, Preview, Transaction, Verification,
#   Recovery, Evidence"; and "Even changes to the management catalog itself must be governed. Its publication authority
#   needs independent protection so a proposed capability cannot grant itself additional privileges.";
# - deploy/kernel-host.json, kernel-host.node.json and kernel-host.python.json: declaredChangeMode "preflight", which
#   every kernel role boots with (sfx-api.config.json passes each the same sfx-kernel-host.json), so every declared
#   change a run makes is rolled back (README.md, "so every change rolls back");
# - SDA c919dab7, the kernels revision 9 runs: RuntimeConfiguration.cs reads declaredChangeMode "preflight" or
#   "install"; SDA docs/request-declared-change-execution-class.md: "the change admission still authorizes the writer
#   either way".
#
# Status tags:
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   declared change        an estate write a run makes through the kernel's declared-change runner
#   governed capability    a capability the host's configuration declares may commit declared changes, with the
#                          principals that may start it
#   governed worker        a kernel that boots with declaredChangeMode "install" and runs only governed capabilities
#   provider binding       the declared provider capability a scenario needs, named by its identity, the result it must
#                          produce there, and the run evidence that proves it did
#   provider tag           @provider:<id> names one required provider capability, case for case, by the identity its
#                          binding declares
#   capability tag         @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                          own tags.

@project:sfx-api
@approved:2026-12-06
Feature: A governed capability commits its declared changes to the estate, and nothing else does
  As the owner, an engineer or an agent changing the estate through the API
  I want a run of a capability the host declares governed, started by a principal it authorizes, to commit its changes
  So that the estate changes through declared capabilities only, under explicit authority, and every other run keeps
  rolling back

  Settled from the owner's directions and record: the API makes governed estate changes; it does so within the
  authority granted to the request, so the host does not switch every run to commit. A governed capability and the
  principals that may start it are declared in the host's settings (read-api-host-configuration, governedChanges), in
  the image's pinned bundle, which a capability cannot change for itself: the catalog's publication cannot add to it.
  admit-api-run-live refuses a governed capability's admission it does not allow, and names the governed queue in the
  run's plan; the facade hands that run to a governed kernel of its language, which boots with declaredChangeMode
  "install" (deploy/kernel-host.governed.json). A run of any other capability behaves as before.

  How it is built (sfx-api, 2026-12-06):
  - read-api-host-configuration's settings carry governedChanges: capabilities, principals, and the languages of the
    governed kernels, which tools/project_run_languages.py takes from sfx-api.config.json's governed role;
  - tools/catalog_declarations.py (admission, governed_refusal, governed_queue) declares the refusals and the queue in
    admit-api-run-live;
  - host/serve.py queues a plan whose queue is governed to the governed kernels of its language (lane), and run.events
    carries the queue in run.started.

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: Only a governed capability, started by a principal it authorizes, commits

    @status:not-built
    @capability:admit-api-run-live
    @provider:read-api-host-configuration
    Scenario: A governed capability's run executes on a governed worker and its changes commit
      Given the host's configuration declares a capability governed and authorizes the caller
      When the caller starts it through POST /sfx/v1/runs
      Then the run executes on a governed worker, and its run.started event names the queue governed
      And each declared change it makes commits, and its receipt answers disposition COMMITTED

    @status:not-built
    @capability:admit-api-run-live
    @provider:read-api-host-configuration
    Scenario: A governed capability started by a principal it does not authorize is refused
      Given the host's configuration declares a capability governed and does not authorize the caller
      When the caller starts it through POST /sfx/v1/runs
      Then admission answers 422 with GOVERNED_CHANGE_NOT_AUTHORIZED, naming the capability, and no run is admitted

    @status:not-built
    @capability:admit-api-run-live
    Scenario: Any other run's declared changes still roll back
      When a capability the host does not declare governed makes a declared change
      Then the run executes on a worker, its run.started event names no queue, and the change's receipt answers
        disposition ROLLED_BACK, as on revision 9

    @status:not-built
    @capability:admit-api-run-live
    @provider:select-api-run-language
    Scenario Outline: A governed run no governed kernel can carry whole is refused
      Given a governed capability <case>
      When the operator starts it
      Then admission answers 422 with <code>, naming the capability, and no run is admitted

      Examples:
        | case                                                                    | code                                   |
        | whose closure crosses to another language, whose bridge rolls back      | GOVERNED_CHANGE_CROSSING_UNSUPPORTED   |
        | selected for a language no governed kernel runs                         | GOVERNED_CHANGE_LANGUAGE_UNAVAILABLE   |

  Rule: The governed capabilities are the owner's to declare

    @status:not-built
    @capability:read-api-host-configuration
    Scenario: The first governed capabilities are the estate's change lifecycle
      When the host's configuration is read
      Then governedChanges declares open-capability-change and seal-capability-change for the host's operator
        principal, run by a C# governed kernel
      # submit-ontology-change-set.feature needs them. apply-estate-sql-change joins the list when it is built. The
      # operator principal is the one read-api-host-configuration already names for the host catalog
      # (hostCatalog.operatorPrincipalId).

  Rule: Acceptance holds only for what the runs prove

    @status:not-built
    @capability:select-api-run-language
    Scenario Outline: The governed change fails acceptance when a run does not keep its bound
      When acceptance starts runs and reads their events and the estate, and finds <defect>
      Then the governed change fails acceptance and identifies the run and the defect

      Examples:
        | defect                                                                  |
        | a governed run whose declared change was rolled back                    |
        | a run of a capability not declared governed whose change committed      |
        | a governed capability admitted for a principal it does not authorize    |
        | a governed run executed on a kernel booted with preflight               |
