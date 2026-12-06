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
# What blocks it, read on 2026-12-06 (revision 9, SDA c919dab7):
# 1. Admission. Starting open-capability-change with {} answered 422 PROVIDER_BINDING_DIVERGENCE naming
#    node:provider:invoke-scenario with no languages. Its six invoke-scenario operations (seal-capability-change has
#    four) are bound there by the estate's realization, and nothing declares that profile. SDA's kernels never call such
#    a slot's provider, so select-api-run-language now skips it ("A slot the scheduler composes itself places no
#    language on the run", commit 43cda16). That fix is not yet in a released image.
# 2. Commit. Every kernel on the host boots with deploy/kernel-host*.json, whose declaredChangeMode is "preflight". So
#    every declared change a run makes is rolled back (README.md, "so every change rolls back"). An admitted
#    open-capability-change would answer OPEN for a change set the estate does not keep. open-capability-change itself
#    is 15 transformations and one projected invocation, apply-capability-change-authoring-boundary-port, which is the
#    estate write. The owner's record docs/all-governed-change.md (2026-12-06, uncommitted) settles that the API makes
#    governed changes: "The estate's admitted execution infrastructure handles the physical effect within the authority
#    granted to that request". It also settles that each mutating capability declares its authority, preview,
#    transaction, verification, recovery and evidence. So the commit path is the host's governed change, for the
#    capabilities and principals it declares (governed-estate-change.feature), not a host-wide change of mode.
# 3. The request. A change set's changes are proposed values on a declaration (given, when, then, intent, outcome,
#    promise, provider, role, classification, name, purpose). open-capability-change takes one root capability identity
#    and one bounded reason. Mapping one to the other field for field needs the full schema of
#    capability-change-open-request.v1, which this record has not read.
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
  estate's own change lifecycle; the API keeps the draft until then and owns no transition after it.

  Rule: A submitted change set opens a governed estate change

    @status:not-built
    @capability:submit-ontology-change-set
    @provider:open-capability-change
    Scenario: A kept change set opens one governed capability change
      Given the caller kept a change set whose subject is a capability
      When the caller submits it
      Then the estate's open-capability-change answers one OPEN change set for the subject, or its exact held findings
      And the answer names the estate's change, which the estate owns from then on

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
