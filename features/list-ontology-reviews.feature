# The owner's record, 2026-12-06 (approved: "approved, raise the limit and build the batch read next").
#
# What this file is: the behavior of list-ontology-reviews, the backend of the ontology maintenance screens' Quality trends,
# written as Gherkin. It is a host capability published to the host's catalog store with its own GET operation, written in
# this repo as an SEJ graph source in the bundle's form (sfx-api-host-capability.v1), never declared into the estate. The
# sources are:
# - the owner's directions, quoted in keep-ontology-review.feature;
# - sfx-platform docs/request-ontology-maintenance-backends-2026-12-06.md, call 2 ("Earlier reviews"): "a read that lists
#   the reviews kept for an environment, newest first, up to six, as the trend's span offers", and
#   docs/ontology-maintenance/integration-status.md: "The trends screen reads that list when it opens, so the list must be
#   a read, not a run.";
# - list-retained-runs.feature and read-run-output.feature, the host's run views it reads through;
# - catalog/ontology/list-ontology-reviews/capability.json and operation.json, the graph source and its operation.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:probed         ran on staging through the API; the comment cites what ran and names what it did not show
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   kept review            a completed run of keep-ontology-review; its stored output is the review (keep-ontology-review.feature)
#   provider binding       the declared provider capability a scenario needs, named by its identity, the result it must
#                          produce there, and the run evidence that proves it did
#   provider tag           @provider:<id> names one required provider capability, case for case, by the identity its
#                          binding declares
#   capability tag         @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                          own tags.

@project:sfx-api
@approved:2026-12-06
Feature: Quality trends reads the caller's earlier reviews in one read
  As sfx-platform's ontology maintenance screens, when Quality trends opens
  I want GET /sfx/v1/ontology/reviews to answer the reviews kept, newest first, up to six
  So that a trend draws its earlier points without starting a run

  Settled from the owner's directions and the platform's request: the history is a published read, so opening the screen
  admits no run. It lists the caller's completed runs of keep-ontology-review, newest first, reads the stored output of
  the twelve newest, and answers the first six of those that kept a review (status KEPT), each whole, so the trend has
  what the platform asked of it: when it was read, the catalogue it read, what it tried and read, each refusal's code and
  each check's findings, as the screens laid them out. A keep that was refused also completes, so twelve are read to find
  six; more than six refusals among the twelve newest keeps shorten the history. The run store answers a principal only
  its own runs, so the reviews are the caller's own: a review another person kept is not in their trend.

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: The kept reviews are read through the backend's GET operation

    @status:proven
    @capability:list-ontology-reviews
    @provider:list-retained-runs
    @provider:read-run-output
    Scenario: The caller's kept reviews are read, newest first, up to six
      Given the caller has kept reviews with keep-ontology-review
      When GET /sfx/v1/ontology/reviews is read with a signed-in caller
      Then it answers 200 with ontology-review-history.v1, status READ, and at most six reviews, newest first
      And a keep that was refused is not among them
      And each names its runId, when it was kept and the review as kept
      And no run is admitted for the read
      # Catalog generation 17, 2026-12-06T15:31:01Z, a signed-in user session: 200 in 1.8 s, status READ, the reviews of
      # runs 9b4f352a-eafd-c7f9-66c3-227ed2603e01 then 11e81064-57f0-9d40-4e2e-49d2889db67a, each equal to the review sent,
      # and not the newer refused keep 0f046254-2c88-ed96-cda8-665271a213b7. list-retained-runs narrowed to
      # list-ontology-reviews then answered no runs (run 07a6e403-0e7b-5614-0bf5-ec9e49f8a79f). More than six kept
      # reviews were not read.

    @status:proven
    @capability:list-ontology-reviews
    @provider:list-retained-runs
    Scenario: A caller who kept no review reads an empty history
      When GET /sfx/v1/ontology/reviews is read by a signed-in caller who kept none
      Then it answers 200 with status READ and no reviews
      # Catalog generation 17, 2026-12-06T15:29:20Z, before the caller kept any review: 200 in 1.8 s, status READ, no
      # reviews.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:installed
    @capability:list-ontology-reviews
    @provider:sda-authority-transformation-port.v1
    @provider:list-retained-runs
    @provider:read-run-output
    Scenario: The backend honors its provider bindings
      Given the backend depends on these provider bindings:
        | calls                 | provider capability the step needs     | result it must produce here                                                          | evidence that proves it                    |
        | list the kept runs    | list-retained-runs                     | retained-run-list.v1 of the caller's keep-ontology-review runs, newest first, limit 12 | the answer's reviews in the list's order    |
        | read each kept review | read-run-output                        | status READ and the run's stored output, for each of the twelve newest completed runs | each review equal to its run's output       |
        | answer the history    | sda-authority-transformation-port.v1   | ontology-review-history.v1 from the list and the outputs                              | the answer                                  |
      When list-ontology-reviews answers
      Then each call produces the result its binding requires
      # Catalog generation 17 (sha256:6a3e9bfac6f55e304171b961297db09223e80af7c058a9eb9c8598d8e42b85d4) holds these
      # bindings. A GET operation retains no run, so no invocation of them is read here; the answers above agree with
      # them.

  Rule: Acceptance holds only for what the reads prove

    @status:not-built
    @capability:list-ontology-reviews
    Scenario Outline: The history fails acceptance when it is not the caller's kept reviews
      When acceptance keeps reviews and reads GET /sfx/v1/ontology/reviews, and finds <defect>
      Then the history fails acceptance and identifies the defect

      Examples:
        | defect                                                         |
        | a status other than 200                                        |
        | a review missing that the caller kept, among the six newest    |
        | reviews out of newest-first order, or more than six            |
        | a review that differs from its run's output                    |
        | a refused keep among the reviews                               |
        | a run admitted for the read                                    |
