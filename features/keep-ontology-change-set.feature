# The owner's record, 2026-12-06 (approved: "approved, raise the limit and build the batch read next").
#
# What this file is: the behavior of keep-ontology-change-set, which keeps a change set a person drafted on the ontology
# maintenance screens, written as Gherkin. It is a host capability published to the host's catalog store, written in this
# repo as an SEJ graph source in the bundle's form (sfx-api-host-capability.v1), never declared into the estate. The
# sources are:
# - the owner's directions, quoted below;
# - docs/stable-evolvable-execution-surface.md, "The three change surfaces" (the owner's addition of 2026-12-06): the SFX
#   API owns "consumer-facing management capabilities", published as declarative JSON through GCS; the consumer estate
#   changes only by "governed estate changes"; "This keeps screen-specific concerns out of the consumer's capability
#   estate"; and its ontology maintenance commands, among them `submit-ontology-concept-change`, "Submit a governed estate
#   mutation";
# - sfx-platform docs/request-ontology-maintenance-backends-2026-12-06.md, call 3 ("Change sets"), "Save a draft: keeps
#   the person's proposed changes, with each change's current and proposed value", and its open question, "Which
#   component keeps a draft, and whether submission is a request in the estate's lifecycle";
# - sfx-platform live-circuit/circuit/ontology/contracts/change-set.schema.json, the change set the screens draft;
# - catalog/ontology/keep-ontology-change-set/capability.json, the graph source.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   change set             one proposed repair of the estate's ontology, as change-set.schema.json declares it: the finding
#                          it answers, its subject and level, each change's current and proposed value, its checks and the
#                          rule that stops the issue coming back
#   draft                  a change set kept before it is submitted to the estate
#   kept change set        a completed run of keep-ontology-change-set that answered KEPT; its stored output is the draft
#   capability tag         @capability:<id> identifies the entry capability under test

@project:sfx-api
@approved:2026-12-06
Feature: A change set the person drafted is kept as a run's output
  As sfx-platform's ontology maintenance screens, when a person saves a change set they drafted
  I want to keep it
  So that the Change sets screen can list it and open it again, until it is submitted to the estate

  The owner's directions of 2026-12-06:
  "stop coming back for approval. We need to serve the frontend and we already have the direction."
  "approved, raise the limit and build the batch read next" (and of the integration status's open items: "we still have
  stuff undone")

  Settled from those directions and the owner's three change surfaces, which answer the platform's open question:
  - The API keeps a draft, not the estate. A draft is the screens' interaction before anything is proposed to the estate,
    a screen-specific concern the surfaces keep out of the consumer's capability estate; the estate changes only by its
    governed change, which submission hands the change set to (submit-ontology-change-set.feature).
  - The draft is kept as a run's retained output, in the run store the host already keeps, as a review is
    (keep-ontology-review.feature). Saving again keeps a newer version; the list answers the newest of each change set.
  - The change set stays the screens': this capability checks only that it is a change set (its schema, id, title,
    status, finding, level, subject, changes, checks, recurrence and author) and keeps it as sent.
  - What is not a change set is answered as a refusal, status REFUSED with code ONTOLOGY_CHANGE_SET_INVALID and no change
    set, and the run completes: the kernel passes a refuse inside a transformation through instead of failing the run
    (read-ontology-declaration-set.feature).
  - A kept change set belongs to the person who kept it: the run store answers a principal only its own runs.

  Rule: A change set is kept as it was sent

    @status:proven
    @capability:keep-ontology-change-set
    Scenario: A change set is kept as the run's output
      When a signed-in caller starts keep-ontology-change-set with {changeSet}
      Then the run completes with ontology-change-set-kept.v1, status KEPT and code null, carrying the change set as sent
      And GET /sfx/v1/ontology/change-sets/{runId} answers it
      # Catalog generation 18 (sha256:59c470b940e0e3fbdafea5d196cef7bd06feed2e6350498c4935e772fd9d9e4b), a signed-in user session, 2026-12-06T15:57Z to 15:58Z: runs
      # d715387c-e637-fd76-de24-6d21be1de52e (cs-0901), 8ab2cd9a-c492-3257-ff92-f311f7f07ccf (cs-0902) and
      # ff27b82a-d524-c0d8-e850-ac11ac8c579c (cs-0901 again, awaiting-evidence) completed KEPT with each change set as sent,
      # each valid against change-set.schema.json; GET /sfx/v1/ontology/change-sets/ff27b82a-d524-c0d8-e850-ac11ac8c579c
      # answered 200 with it.

    @status:proven
    @capability:keep-ontology-change-set
    Scenario Outline: What is not a change set is refused before anything is kept
      When a signed-in caller starts keep-ontology-change-set with <input>
      Then the run completes with ontology-change-set-kept.v1, status REFUSED, code ONTOLOGY_CHANGE_SET_INVALID and no
        change set
      # Catalog generation 18: no changeSet, run 4f2228a1-aee8-7617-4c38-3999f01a2404; an id of cs-1, run
      # 90dd7f20-6973-4bb6-0299-53f75555793b; no changes, run 0ecad1d8-0b18-2079-7b3f-2fa394dee0ab. Each completed with
      # status REFUSED, code ONTOLOGY_CHANGE_SET_INVALID and no change set.

      Examples:
        | input                                          |
        | no changeSet                                   |
        | a change set whose id is not cs- and 4 digits  |
        | a change set with no changes                   |

  Rule: Acceptance holds only for what the runs prove

    @status:not-built
    @capability:keep-ontology-change-set
    Scenario Outline: Keeping fails acceptance when the kept change set is not the one sent
      When acceptance keeps a change set and reads the run's output, and finds <defect>
      Then keeping fails acceptance and identifies the run and the defect

      Examples:
        | defect                                                              |
        | a run that ended other than completed                               |
        | an output whose change set differs from the one sent                |
        | a change set answered KEPT that is not one, or one refused that is  |
