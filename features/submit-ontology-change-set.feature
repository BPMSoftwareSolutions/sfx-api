# The owner's record, 2026-12-06 (approved: "approved, raise the limit and build the batch read next").
#
# What this file is: the behavior of submit-ontology-change-set, which hands a kept change set to the estate's governed
# change, written as Gherkin. Nothing implements it yet. The sources are:
# - the owner's directions and three change surfaces, quoted in keep-ontology-change-set.feature: the API's
#   `submit-ontology-concept-change` is to "Submit a governed estate mutation", and the consumer estate changes only by
#   "governed estate changes";
# - sfx-platform docs/request-ontology-maintenance-backends-2026-12-06.md, call 3: "Validate: evaluates the change set's
#   checks against the proposed declarations, and answers each check's result"; "Submit: hands the change set to the
#   estate's governed change. The estate owns every transition after that."; "Prevent recurrence: part of submit.
#   Registers the change set's rule (warn or block) for future declarations at publication";
# - the estate's open-capability-change, read through GET /sfx/v1/ontology/declarations/open-capability-change on
#   2026-12-06 at 15:31 UTC (200, 979,381 bytes): actor "engineer or agent"; given "one root capability identity and one
#   bounded reason for change"; then "one OPEN change set binds its identity, reason, resolved change kind and origin,
#   mutation set, impact proof set, authoring boundary, evidence stream, and authorized next action, or exact held
#   findings are returned without changing admitted authority"; root input capability-change-open-request.v1. Its
#   lifecycle goes on through seal-capability-change and publish-capability-change;
# - the same read's contracts set: capability-change-open-request.v1, schema digest
#   dc61e72518d3a8095fabf953e37f13ac2db0b6d7d79d41ddb92340c496897e49, whose schema this record has not read.
#
# Status tags:
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# What blocks it, read on 2026-12-06 (revisions 9 and 10, SDA c919dab7):
# 1. Admission, fixed. On revision 9, starting open-capability-change answered 422 PROVIDER_BINDING_DIVERGENCE naming
#    node:provider:invoke-scenario; select-api-run-language now skips a slot the scheduler composes itself (43cda16).
#    On revision 10 run ba0091a2-b241-1e50-2d8e-59dc7ef192cf admitted it.
# 2. The lifecycle cannot execute. Run ba0091a2 ran on the governed queue and failed at
#    apply-capability-change-authoring-boundary-port, open-capability-change's only effect: the estate retired that
#    projected port's binding on 2026-09-18, with seal-capability-change's and publish-capability-change's effect ports
#    (governed-estate-change.feature, sources; docs/gke-staging-2026-12-06/governed-run-ba0091a2.json). Their effects
#    were file-system batches and a capsule collapse, not estate writes. So a change set is not submitted through
#    open-capability-change. The catalog's clean SQL change is its declared-change writers: apply-declared-change and
#    43 model-* capabilities, each applying one declared change of its own kind (model-author-capability-meaning,
#    model-set-definition-label, model-declare-provider-role and the rest), which the host declares governed
#    (governed-estate-change.feature, "The governed capabilities are the estate's declared-change writers").
# 3. The request. A change set's changes are proposed values on a declaration (given, when, then, intent, outcome,
#    promise, provider, role, classification, name, purpose). Mapping each field to a writer and its payload needs each
#    writer's payload contract, which this record has not read.
# 4. Recurrence. No estate capability found registers a rule for future declarations at publication.
# Validation needs no estate change: the screens evaluate the checks (sfx-platform data/checks/checks.json) on the
# proposed values.

@project:sfx-api
@approved:2026-12-06
Feature: A kept change set is submitted to the estate's governed change
  As sfx-platform's ontology maintenance screens, when a person submits a change set they kept
  I want the change set handed to the estate's governed change
  So that the estate decides it by its own lifecycle, and owns every transition after

  Settled from the owner's directions and three change surfaces: submission is a governed estate mutation, through the
  catalog's declared-change writers; the API keeps the draft until then and owns no transition after it.

  Rule: A submitted change set is applied through the catalog's declared-change writers

    @status:not-built
    @capability:submit-ontology-change-set
    @provider:apply-declared-change
    Scenario: A kept change set is applied as governed declared changes
      Given the caller kept a change set whose subject is a capability
      When the caller submits it
      Then each of its changes is applied by the declared-change writer of its kind, on the governed lane
      And the answer carries each writer's declared-change receipt, COMMITTED, or its named refusal

    @status:not-built
    @capability:submit-ontology-change-set
    Scenario: A change set's checks are validated before it is submitted
      When the caller validates a kept change set
      Then each of its checks answers its result against the proposed declarations

    @status:not-built
    @capability:submit-ontology-change-set
    Scenario: Submission registers the change set's recurrence rule
      When a change set is submitted
      Then its rule warns or blocks future declarations at publication, as its recurrence names
