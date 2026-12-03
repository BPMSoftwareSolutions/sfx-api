# Review copy for the owner and the owner's team, 2026-12-03.
#
# What this file is: the behavior of list-retained-runs, the capability GET /sfx/v1/retained-runs resolves to, written
# as Gherkin. The sources are its declaration (sej/list-retained-runs.sej.json, projected by
# tools/build-hosted-release.py), the identity read it calls (declarations/29-list-retained-runs.identity.sql) and the
# interface operation list-retained-runs. Status tags as in read-run-state.feature. Released to sfx-api-test on
# 2026-12-03; a proven scenario ran there, read with the owner's session (docs/azure-test-2026-12-03.md).
#
# Why: Explorer, in sfx-platform, lists runs of every capability and replays any of them on the capability it executed.
# The run store retains every run; until this read, the API read a run only by its ID.

@project:sfx-api
@status:proposed-for-review
Feature: A caller lists its retained runs
  As a caller of the declared API
  I want to list the runs the run store retains for me, newest first
  So that I can open and replay any earlier run without knowing its ID

  Rule: The run store lists the caller's own runs

    @status:proven
    @capability:list-retained-runs
    @provider:sql-database-reader
    Scenario: A signed-in caller lists its runs of every capability
      Given the identity database owner has installed evidence.list_run_summaries
      When a user caller reads GET /sfx/v1/retained-runs
      Then list-retained-runs reads the run store with the caller's principalId
      And it answers retained-run-list.v1 with status READ and the caller's runs, newest first
      And each run names its runId, capabilityId, namespaceId, admittedAt, completedAt, state, exitCode and captureStatus
      And admittedAt and completedAt are UTC instants with their stored precision

    @status:proven
    @capability:list-retained-runs
    Scenario: The list narrows to one capability
      When the caller reads GET /sfx/v1/retained-runs?capabilityId=<capability>
      Then only runs of that capability are listed

    @status:proven
    @capability:list-retained-runs
    Scenario: A run that has not completed is listed without an inferred completion
      Given a run with no completion row
      Then it is listed with captureStatus capturing and a null completedAt, state and exitCode

    @status:installed
    @capability:list-retained-runs
    Scenario: A machine caller has no principal to list
      When a machine caller reads GET /sfx/v1/retained-runs
      Then the frontdoor does not resolve list-retained-runs for it

  Rule: A page is bounded and the next one is named

    @status:proven
    @capability:list-retained-runs
    Scenario: A page holds at most limit runs
      When the caller reads GET /sfx/v1/retained-runs?limit=<n>
      Then at most n runs are listed; without limit, at most 50; never more than 200
      And before is the admission of the last listed run when an earlier run exists, otherwise null

    @status:proven
    @capability:list-retained-runs
    Scenario: The next page starts before the last one
      When the caller reads GET /sfx/v1/retained-runs?before=<instant>
      Then only runs admitted before that instant are listed

    @status:not-built
    @capability:list-retained-runs
    Scenario: The input names the caller and the declared query members only
      When list-retained-runs is invoked with other members, a before that is not an ISO 8601 instant with its offset,
        or a limit that is not 1 to 999
      Then its input contract refuses it
      # list-retained-runs-request.v1: required principalId, additionalProperties false. The store also clamps limit
      # to 1..200 and lists nothing for an unreadable before.
      # On sfx-api-test, 2026-12-03, the host answered these values instead of refusing them: limit=0 listed 1 run,
      # limit=abc 50, limit=1000 200, before=yesterday none. The frontdoor carries only the declared members.

  Rule: Failures are said, never an empty list

    @status:installed
    @capability:list-retained-runs
    @provider:sql-database-reader
    Scenario: A store failure reaches the caller
      When the run store read fails, for example before evidence.list_run_summaries is installed
      Then the caller receives that failure's code and message, not an empty list

  Rule: Listing keeps its service levels

    @status:not-built
    @capability:list-retained-runs
    @slo:dispatched-request-latency
    Scenario: Listing runs has a latency objective
      Given the service level:
        | SLI                                                       | SLO target                  | baseline |
        | server time on sfx-api-test of GET /sfx/v1/retained-runs  | set from its first baseline | none     |
      When a caller lists its runs through the frontdoor
      Then its server time is measured, and its target is set from that measurement
