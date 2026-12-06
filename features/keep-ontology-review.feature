# The owner's record, 2026-12-06 (approved: "approved, raise the limit and build the batch read next").
#
# What this file is: the behavior of keep-ontology-review, which keeps a review the ontology maintenance screens laid out,
# written as Gherkin. It is a host capability published to the host's catalog store, written in this repo as an SEJ graph
# source in the bundle's form (sfx-api-host-capability.v1), never declared into the estate. The sources are:
# - the owner's directions, quoted below;
# - sfx-platform docs/request-ontology-maintenance-backends-2026-12-06.md, call 2 ("Earlier reviews"): "Something must also
#   keep a review when the checks run. If call 1 is a run, the run's retained output could be the kept review, listed
#   through list-retained-runs narrowed to that capability.";
# - sfx-platform live-circuit/circuit/ontology/contracts/review.schema.json, $defs/review, the review the screens lay out
#   (ontology-review.js reviewOf);
# - catalog/ontology/keep-ontology-review/capability.json, the graph source.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   review                 what the screens' review makes of one Run checks: the read, its figures, every check's findings,
#                          as review.schema.json's $defs/review declares it
#   kept review            a completed run of keep-ontology-review; its stored output is the review
#   capability tag         @capability:<id> identifies the entry capability under test

@project:sfx-api
@approved:2026-12-06
Feature: A review the screens laid out is kept as a run's output
  As sfx-platform's ontology maintenance screens, when the person's Run checks has read the estate
  I want to keep the review they laid out
  So that Quality trends can read earlier reviews

  The owner's directions of 2026-12-06:
  "stop coming back for approval. We need to serve the frontend and we already have the direction."
  "approved, raise the limit and build the batch read next" (and of the integration status's open items: "we still have
  stuff undone")

  Settled from those directions and the platform's request:
  - The review is kept where the request proposed: a run's retained output, in the run store the host already keeps.
    Batch reads come in pages of 16, so no single read run holds a review; the screens keep the review they lay out with
    one more run, on the same Run checks.
  - The review stays the screens': this capability checks only that it is a review (an object whose read names when it
    was read, with its findings) and keeps it as sent. It stores no copy anywhere else.
  - A kept review belongs to the person who kept it: the run store answers a principal only its own runs.
  - What is not a review is answered as a refusal, status REFUSED with code ONTOLOGY_REVIEW_INVALID and no review, and the
    run completes. The kernel passes a refuse inside a transformation through instead of failing the run (SDA c919dab7,
    SemanticExecutionGraphMechanicProvider.cs lines 39 to 43), so a refusal can only be an answer; the history reads only
    KEPT answers (list-ontology-reviews.feature).

  Rule: A review is kept as it was sent

    @status:proven
    @capability:keep-ontology-review
    Scenario: A review is kept as the run's output
      When a signed-in caller starts keep-ontology-review with {review}
      Then the run completes with ontology-review-kept.v1, status KEPT and code null, carrying the review as sent
      And GET /sfx/v1/runs/{runId}/output answers it
      # Catalog generation 17, a signed-in user session: run 11e81064-57f0-9d40-4e2e-49d2889db67a (2026-12-06T15:30:35Z) and
      # run 9b4f352a-eafd-c7f9-66c3-227ed2603e01 (15:30:47Z) completed KEPT with the review as sent, and
      # GET /sfx/v1/runs/11e81064-57f0-9d40-4e2e-49d2889db67a/output answered 200 with it (15:38:30Z, 1.3 s).

    @status:proven
    @capability:keep-ontology-review
    Scenario Outline: What is not a review is refused before anything is kept
      When a signed-in caller starts keep-ontology-review with <input>
      Then the run completes with ontology-review-kept.v1, status REFUSED, code ONTOLOGY_REVIEW_INVALID and no review
      # Catalog generation 17: no review, run 9534f03a-2545-5db0-abc2-c39d23873012; a review whose read has no at, run
      # 0f046254-2c88-ed96-cda8-665271a213b7; a review without findings, run e7acac54-2e23-8d9e-7bd6-ecafcc49c60a. Each
      # completed with status REFUSED, code ONTOLOGY_REVIEW_INVALID and no review.

      Examples:
        | input                                          |
        | no review                                      |
        | a review whose read has no at                  |
        | a review without findings                      |

  Rule: Acceptance holds only for what the runs prove

    @status:not-built
    @capability:keep-ontology-review
    Scenario Outline: Keeping fails acceptance when the kept review is not the one sent
      When acceptance keeps a review and reads the run's output, and finds <defect>
      Then keeping fails acceptance and identifies the run and the defect

      Examples:
        | defect                                     |
        | a run that ended other than completed      |
        | an output whose review differs from the one sent |
        | a review answered KEPT that is not a review, or one refused that is |
