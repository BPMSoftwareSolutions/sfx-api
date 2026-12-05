# Review copy for the owner and the owner's team, 2026-12-04.
#
# What this file is: the behavior of read-observation-telemetry-authority, the estate capability every sampled
# delivery of the host's kernels reads to filter its observations, and of the kernel seam that applies it
# (KernelObservation.CreateObservationFilter in C#, createObservationFilter in Node, create_observation_filter in
# Python, the Java equivalent), written as Gherkin. A run's events on sfx-api are what this filter lets through: the
# host projects each filtered observation unchanged (project-api-run-events.feature).
# The sources are SDA's conformance corpus conformance/corpus/kernel/observation-filter.v1.json (rules 13 and 14, the
# event and invocation budgets), SDA languages/csharp/src/ScenarioKernel/bootstrap/KernelObservation.cs:189-277 at
# 19326cd3, the authority's installed statement in sfx-embody sql/migrations/extend-observation-telemetry-shapes.sql
# (shapes inputShape, outcomeShape, requestShape, responseShape, modelResponse; payloadByteBound 4096,
# eventByteBudget 65536, invocationByteBudget 524288), and two staging runs sfx-platform saved on 2026-12-04
# (desktop/.test-output/live-panel-diagnosis).
#
# Why: the owner, 2026-12-04: "Fix the publisher. Longer runs need to publish results as each source returns, even
# after the 512 KiB budget is spent." sfx-platform's evidence (docs/implementation-skills/capability-experience/
# README.md, "Publication needed for longer reports"): run 30a9ca71 published 2,987 contiguous events with zero drops,
# and no event after cursor 418 carried a shape; OV3 called the financial report at cursor 1218.
#
# Status tags:
#   @status:proven         ran on sfx-api-test, and the run is cited
#   @status:installed      the kernel or the estate does this today (read from the source named, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   shape                 a declared object member of an observation (objectFields.shapes): the cell's input or
#                         outcome, an exchange's request or response, a model response
#   source return         the cell-execution testimony of a scenario cell (cellAltitude scenario): a capability
#                         invocation returning to its call site. It names the invocation (rootExecutionId), the call
#                         site (parentCellExecutionId), the output contract (outcomeContractId) and its outcome shape,
#                         which is the outcome of the scenario's return mechanic
#   diagnostic budget     invocationByteBudget: the running sum of emitted observation bytes through one filter, past
#                         which the filter suppresses every later shape
#   exemption             an entry of objectFields.invocationBudgetExempt: the declared top-level members an
#                         observation must carry, with their exact values, and the shapes it keeps past the
#                         diagnostic budget
#   capability tag        @capability:<id> identifies the entry capability under test
#   component tag         @component:<id> the part under test, where that part is not a capability

@project:sfx-api
@approved:2026-12-04
Feature: A source's return is published as it returns, past the diagnostic budget
  As anyone watching a run live, Live circuit and Live experience included
  I want every capability a run invokes to publish its result on the run's events when it returns
  So that a long run's figures can be drawn while it runs, and the diagnostic budget bounds only diagnostics

  The owner's directions (features/README.md, "The owner's direction"):
  "If you take a look at the history of this serve.py, you'll noticed that the intention was for it to be a facade,
  while everything else is declared up to the profile schema boundary via SEJ." (2026-11-02)
  "Fix the publisher. Longer runs need to publish results as each source returns, even after the 512 KiB budget is
  spent." (2026-12-04)

  Which observation is a source return, and which shapes it keeps, is declared in the estate's authority; the kernel
  names no testimony member and the host's facade composes nothing. The run's events carry what the filter answers.

  Rule: The diagnostic budget bounds diagnostics

    @status:installed
    @capability:read-observation-telemetry-authority
    @component:sda-kernel-observation-filter
    Scenario: Shapes stop once a delivery's observations pass the invocation budget
      Given the authority declares invocationByteBudget 524288
      When the running sum of a delivery's emitted observation bytes passes 524288
      Then the observation that crosses it keeps its shapes
      And every later observation keeps its declared scalars, display and provider evidence, and no shape
      # observation-filter.v1 rule 14; KernelObservation.cs:254-276. Run 30a9ca71-50ad-4327-961d-37d4f83d6699 (staging,
      # 2026-12-04, O'Reilly report): last shape at cursor 418 of 2,987. Run 45b4672f-c0ac-45d7-9653-07abff10b251
      # (AVGO): last shape at cursor 335 of 1,919; Finance15's second call returned at cursor 501 with no shape.
      # Most of the budget is expression sub-cells: Finance15's 2 KB response is published six times on its way to
      # fetch-finance15-module.result.

  Rule: A source's return keeps its outcome past the diagnostic budget

    @status:not-built
    @capability:read-observation-telemetry-authority
    @component:sda-kernel-observation-filter
    Scenario: The authority declares which returns are exempt
      Then the authority's objectFields carries invocationBudgetExempt:
        | when                         | shapes       |
        | {"cellAltitude": "scenario"} | outcomeShape |
      And observation-telemetry-authority.v1 admits invocationBudgetExempt: an array of {when, shapes}, where when maps
        a declared observationFields member to the exact string it must hold, and shapes names declared shapes
      And an authority without invocationBudgetExempt filters as it does today

    @status:not-built
    @capability:read-observation-telemetry-authority
    @component:sda-kernel-observation-filter
    Scenario: A capability's return publishes its outcome after the budget is spent
      Given a delivery's observations have passed invocationByteBudget
      When a capability the run invokes returns, and its scenario cell's testimony is observed
      Then that observation carries its outcomeShape, with its contractId and its payload
      And it carries rootExecutionId, parentCellExecutionId, cellId and outcomeContractId as before
      And every other observation of the delivery still carries no shape

    @status:not-built
    @capability:read-observation-telemetry-authority
    @component:sda-kernel-observation-filter
    Scenario: An exempt shape keeps every disclosure and size rule
      When an exempt shape is published after the budget is spent
      Then its declared members only are copied, and every denied member is removed at any depth
      And a payload over payloadByteBound is replaced by its payloadRef, as it is before the budget is spent
      And the observation is held to eventByteBudget, which drops its shapes first
      And its bytes count toward the running sum
      # A return over 4096 bytes stays a digest, as it is today before the budget is spent. Finance15's
      # financial-data result is 2,064 bytes (run 45b4672f, cursor 335), so it publishes whole.

    @status:not-built
    @capability:read-observation-telemetry-authority
    @component:sda-kernel-observation-filter
    Scenario: Every kernel language filters alike
      Then observation-filter.v1 holds vectors for an exempt return after the budget, a non-matching observation after
        the budget, an exempt return over the event budget, and an authority without invocationBudgetExempt
      And the C#, Node, Python and Java filters pass them

    @status:not-built
    @capability:read-observation-telemetry-authority
    Scenario: The circuit record is untouched
      Then execution-graph-captured.v1 still passes the filter unchanged, outside every budget

  Rule: The figures reach Live experience while the run runs

    @status:not-built
    @capability:read-observation-telemetry-authority
    Scenario: A long AVGO report draws Finance15's figures before its output can be read
      Given sfx-api-test runs the kernel with the exemption, and the estate's authority declares it
      When the owner asks OV3 "Generate a financial performance report for AVGO" from the desktop client
      And switches between Live circuit and Live experience while the run runs
      Then a Finance15 call that returns after the run's last diagnostic shape publishes its outcome on the run's events
      And Live experience draws that call's figures before the run's output can be read
      And Live circuit shows the same run, and switching keeps the run, playhead and pause state
      # sfx-platform's client draws a Finance15 panel from the fetch-finance15-module result's outcomeShape
      # (experience/data/stream-bindings.json); it reads the scenario cell's return as one of that result's projections.

  Rule: Acceptance fails when a return cannot be shown published

    @status:not-built
    @capability:read-observation-telemetry-authority
    Scenario Outline: Acceptance of a source's return fails
      When acceptance reads a qualifying run with <defect>
      Then acceptance fails and names the event

      Examples:
        | defect                                                                               |
        | a scenario return after the last diagnostic shape with no outcomeShape               |
        | a non-exempt observation after the budget carrying a shape                           |
        | an exempt outcome carrying a denied member                                           |
        | an exempt payload over payloadByteBound published whole                              |
        | a financial figure first drawn only after the root output was read                   |
        | a capture with dropped records, so the run's events are not contiguous               |

  Rule: Publication keeps its service levels

    @status:not-built
    @capability:read-observation-telemetry-authority
    @slo:run-events-bound
    Scenario: The exemption stays inside the run's event bounds
      Given the service level:
        | SLI                                             | SLO target                                  | baseline                |
        | bytes the exemption adds to one delivery        | at most one payloadByteBound shape a return | run 30a9ca71: 60 returns |
      When a run is observed
      Then each exempt observation is at most eventByteBudget, and the run keeps at most 50000 events
      # Run 30a9ca71 made 60 capability returns. Each exempt shape is under 4.2 KB, so the exemption adds at most about
      # 250 KB to that run.

# Open questions: none. Which observations are returns, where it is declared and which bounds hold follow from the
# owner's direction (declared, not decided in code) and the filter's existing rules.
