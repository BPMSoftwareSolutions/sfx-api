# The owner's record, 2026-12-06 (approved: "approved, raise the limit and build the batch read next").
#
# What this file is: the behavior of list-ontology-change-sets, the backend of the ontology maintenance screens' Change
# sets list, written as Gherkin. It is a host capability published to the host's catalog store with its own GET
# operation, written in this repo as an SEJ graph source in the bundle's form (sfx-api-host-capability.v1), never declared
# into the estate. The sources are:
# - the owner's directions and three change surfaces, quoted in keep-ontology-change-set.feature;
# - sfx-platform docs/request-ontology-maintenance-backends-2026-12-06.md, call 3: "List change sets: when the screen opens
#   (a read): the change sets proposed for this estate, each with its finding, subject, status and author";
# - list-retained-runs.feature and read-run-output.feature, the host's run views it reads through;
# - catalog/ontology/list-ontology-change-sets/capability.json and operation.json, the graph source and its operation.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   kept change set        a completed run of keep-ontology-change-set that answered KEPT (keep-ontology-change-set.feature)
#   provider binding       the declared provider capability a scenario needs, named by its identity, the result it must
#                          produce there, and the run evidence that proves it did
#   provider tag           @provider:<id> names one required provider capability, case for case, by the identity its
#                          binding declares
#   capability tag         @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                          own tags.

@project:sfx-api
@approved:2026-12-06
Feature: The Change sets screen lists the caller's drafts in one read
  As sfx-platform's ontology maintenance screens, when Change sets opens
  I want GET /sfx/v1/ontology/change-sets to answer the change sets the caller kept, each with its finding, subject,
    status and author
  So that the screen lists the drafts without starting a run

  Settled from the owner's directions and the platform's request: the list is a published read, so opening the screen
  admits no run. It lists the caller's completed runs of keep-ontology-change-set, newest first, reads the stored output
  of the 24 newest, and answers, for each change set id among them, the newest keep that answered KEPT: its runId, when
  it was kept, and the change set's id, title, status, finding, level, subject, author and drafted date. A change set
  saved more than 24 keeps ago and not since is not listed. The run store answers a principal only its own runs, so the
  list is the caller's drafts: a change set another person kept is not listed. Change sets proposed to the estate are the
  estate's, read through its governed change (submit-ontology-change-set.feature).

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: The kept change sets are read through the backend's GET operation

    @status:proven
    @capability:list-ontology-change-sets
    @provider:list-retained-runs
    @provider:read-run-output
    Scenario: The caller's kept change sets are listed, newest first, each once
      Given the caller has kept change sets with keep-ontology-change-set, one of them twice
      When GET /sfx/v1/ontology/change-sets is read with a signed-in caller
      Then it answers 200 with ontology-change-set-list.v1, status READ, and each change set once, as its newest keep
        answered it, newest first
      And a keep that was refused is not among them
      And no run is admitted for the read
      # Catalog generation 18, 2026-12-06T15:58:32Z, a signed-in user session: 200 in 2.0 s, status READ, cs-0901 once as
      # its newest keep (run ff27b82a-d524-c0d8-e850-ac11ac8c579c, awaiting-evidence) then cs-0902 (run
      # 8ab2cd9a-c492-3257-ff92-f311f7f07ccf), each with its finding, subject, status and author, and not the older keep
      # of cs-0901 nor the three refused keeps. list-retained-runs narrowed to list-ontology-change-sets then answered no
      # runs (run dadeb71e-ca70-c816-4aab-55b42a4d80a2). More than 24 keeps were not read.

    @status:proven
    @capability:list-ontology-change-sets
    @provider:list-retained-runs
    Scenario: A caller who kept no change set reads an empty list
      When GET /sfx/v1/ontology/change-sets is read by a signed-in caller who kept none
      Then it answers 200 with status READ and no change sets
      # Catalog generation 18, 2026-12-06T15:56:53Z, before the caller kept any change set: 200 in 1.9 s, status READ, no
      # change sets.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:installed
    @capability:list-ontology-change-sets
    @provider:sda-authority-transformation-port.v1
    @provider:list-retained-runs
    @provider:read-run-output
    Scenario: The backend honors its provider bindings
      Given the backend depends on these provider bindings:
        | calls                   | provider capability the step needs     | result it must produce here                                                              | evidence that proves it                  |
        | list the kept runs      | list-retained-runs                     | retained-run-list.v1 of the caller's keep-ontology-change-set runs, newest first, limit 24 | the answer's change sets in the list's order |
        | read each kept draft    | read-run-output                        | status READ and the run's stored output, for each of the 24 newest completed runs          | each entry equal to its run's output     |
        | answer the list         | sda-authority-transformation-port.v1   | ontology-change-set-list.v1 from the list and the outputs                                  | the answer                               |
      When list-ontology-change-sets answers
      Then each call produces the result its binding requires
      # Catalog generation 18 holds these bindings. A GET operation retains no run, so no invocation of them is read
      # here; the answers above agree with them.

  Rule: Acceptance holds only for what the reads prove

    @status:not-built
    @capability:list-ontology-change-sets
    Scenario Outline: The list fails acceptance when it is not the caller's kept change sets
      When acceptance keeps change sets and reads GET /sfx/v1/ontology/change-sets, and finds <defect>
      Then the list fails acceptance and identifies the defect

      Examples:
        | defect                                                              |
        | a status other than 200                                             |
        | a change set missing that the caller kept among the 24 newest keeps |
        | a change set listed twice, or not as its newest keep answered it    |
        | a refused keep among the change sets                                |
        | a run admitted for the read                                         |
