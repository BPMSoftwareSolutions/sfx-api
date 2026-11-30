# Review copy for the owner, 2026-11-30.
#
# What this file is: the behavior of the crossing between kernel languages, written as Gherkin. It is the host-owned
# bridge at the declared invocation boundary: when a run's kernel reaches a nested capability that select-api-run-language
# assigned to another language, the invocation executes on a kernel of that language and its result or failure returns
# as the nested invocation's own. Proposed on 2026-11-30 as a host provider, sfx-api-host-language-bridge. The same day the
# crossing was built into SDA instead, uncommitted in SDA's working tree on 797bd83:
# - resident delivery R6: the run's envelope declares its crossings, and SDA's request-named capability invocation sends a
#   crossed capability to the built-in port sda-kernel-host-invocation.v1 and never runs it in-process;
# - resident delivery R5: that port writes {envelopeId, invocation: {sequence, language, envelope}} for the host, waits,
#   and reads the host's {envelopeId, invocationAnswer: {sequence, delivery}} while the delivery runs.
# The host's part is select-api-run-language declaring the crossings and the facade carrying the two lines between kernels.
# The sources are:
# - the owner's direction of 2026-11-30, quoted below;
# - SDA ADR-0019 section 4a (docs/decisions/0019-the-profile-schema-is-the-architecture-boundary.md:146-167, SDA 797bd83),
#   which lets the host "supply a host-owned bridge" and separates it from NodePlatform (4b, :169);
# - SDA kernel/semantic-authority/execution/resident-delivery.semantic-authority.json R5 and R6, and
#   conformance/corpus/resident-delivery/host-invocations.v1.json, which the C#, Node and Python kernels replay;
# - select-api-run-language.feature and host-facade.feature.
#
# Status tags:
#   @status:proven         ran on sfx-api-test or against the estate, and the run is cited
#   @status:probed         ran on its own against the estate or sfx-api-test; README.md records it without a run id
#   @status:installed      the host does this today (read from the code or the bundle at 19145ad, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   crossing             one nested invocation the bridge hands to a kernel of another language
#   calling kernel       the kernel executing the run when it reaches the crossing
#   bridge kernel        the resident kernel of the target language that executes the crossing
#   provider capability  a declared capability that a step of another capability binds; its program is declared in a
#                        DEPENDENCY, one program per runtime language, up to the profile schema boundary
#   provider binding     the declared provider capability a scenario needs, named by its identity, the result it must
#                        produce there, and the run evidence that proves it did
#   provider tag         @provider:<id> names one required provider capability, case for case, by the identity its
#                        binding declares
#   capability tag       @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                        own tags.

@project:sfx-api
@status:proposed-for-review
Feature: A nested capability in another language is invoked through the host
  As anyone whose capability invokes a capability written in another language
  I want the host to carry that invocation to a kernel of its language and back
  So that one run can use providers of several languages, and my declaration stays as I wrote it

  The owner's direction of 2026-11-30, endorsed with "Let's do this":
  "If one graph requires both a Node-only provider and a Python-only provider, choosing a language once at the start
  cannot satisfy the whole graph. That case needs an explicit host-owned bridge at the declared invocation boundary,
  preserving the run identity, result, and failure across the handoff. This keeps the consumer's declaration intact."

  SDA ADR-0019, 4a: "the host must route the invocation to a Node runtime or supply a host-owned bridge; it must not ask
  the consumer to redeclare the provider in C#."

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: A crossing executes the nested capability in the language the selection named

    @status:not-built
    @capability:select-api-run-language
    @provider:sda-kernel-host-invocation.v1
    Scenario: The nested capability executes on a kernel of its language and its result returns to the run
      Given a run executing in node whose selection names a nested capability that crosses to python
      When the run reaches that nested invocation
      Then the bridge hands the invocation, with its declared input, to a python bridge kernel
      And the nested capability's result is the nested invocation's result in the node run
      And the node run continues from that step as if the capability had executed in node
      # The consumer's declaration is unchanged: the bridge is bound by the host's provider authority at the invocation
      # boundary, not written into the consumer's capability.

    @status:not-built
    @capability:select-api-run-language
    @provider:sda-kernel-host-invocation.v1
    Scenario: The run's identity crosses with the invocation
      When the bridge hands a nested invocation to a bridge kernel
      Then the nested delivery carries the run's id and its declared observation ref
      And every observation the bridge kernel writes for it belongs to the same run
      And the run's trace holds the crossing's start and end, naming both kernel languages
      # host-facade.feature: "An observation belongs to the execution its delivery's declared ref names". The event shape
      # is project-api-run-events'.

    @status:not-built
    @capability:select-api-run-language
    @provider:sda-kernel-host-invocation.v1
    Scenario: A failure crosses unchanged
      When the nested capability fails on the bridge kernel
      Then the nested invocation in the calling kernel fails with the same error code and message
      And the run's own failure handling applies to it as to a failure in its own language
      # No retry and no other language is tried: an envelope a kernel may have begun is never delivered again
      # (host-facade.feature).

    @status:not-built
    @capability:select-api-run-language
    @provider:sda-kernel-host-invocation.v1
    Scenario Outline: A crossing that does not complete fails its step with a named code
      When the bridge kernel <does>
      Then the nested invocation fails with <code>
      And the calling kernel's run is not stopped by the bridge

      Examples:
        | does                                        | code           |
        | overruns the run's remaining answer bound   | KERNEL_TIMEOUT |
        | ends its output without an answer           | KERNEL_EXITED  |
        | writes an answer that is not a JSON object  | KERNEL_ANSWER_INVALID |
      # The facade's existing delivery failures (host-facade.feature, "A kernel that does not answer fails its delivery").
      # A crossing has no bound of its own: it is bounded by what remains of the run's worker bound (3600 s).

  Rule: A crossing never waits for a kernel a waiting run holds

    @status:not-built
    @capability:select-api-run-language
    @provider:sda-kernel-host-invocation.v1
    Scenario: Crossings execute on bridge kernels, apart from the run workers
      Given every python run worker is executing a run that waits on a crossing to node
      And every node run worker is executing a run that waits on a crossing to python
      When those crossings are handed to the bridge
      Then each executes on a bridge kernel of its language, and every run completes
      # If crossings took run workers, two languages' runs waiting on each other could hold every worker and never end.
      # The proposal is one resident bridge kernel per language, started before the facade listens
      # (host-facade.feature). How many crossings may wait for a bridge kernel is a declared bound, as runs.queue is.

  Rule: The facade carries a crossing as it carries any envelope

    @status:not-built
    @provider:sda-kernel-host-invocation.v1
    Scenario: The facade delivers the crossing it is handed and returns the delivery unchanged
      When a calling kernel hands its host a crossing
      Then the facade writes the crossing's envelope to a bridge kernel of the named language, as one line
      And it writes the bridge kernel's delivery back to the calling kernel unchanged
      And the facade chooses neither the language nor the capability
      # Declared: which capability crosses and to which language (select-api-run-language, in the run envelope's request
      # crossings). The kernel: the nested envelope and both lines (SDA R5, R6). Facade: carrying an invocation line to a
      # bridge kernel of its language, and that kernel's delivery back as the answer line. SDA's side passes in all three
      # languages (SDA working tree, 2026-11-30, uncommitted). The facade's side is not built; until it is,
      # select-api-run-language refuses every closure that needs a crossing, and T9 of hosted-execution-acceptance.v2 passes
      # on that refusal.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:not-built
    @capability:select-api-run-language
    @provider:sda-kernel-host-invocation.v1
    @provider:select-api-run-language
    Scenario: Each crossing honors its provider binding, proved by the run
      Given a crossing depends on these provider bindings:
        | calls                          | provider capability the step needs                                 | result it must produce here                                          | run evidence that proves it                                                           |
        | name the crossing's language   | select-api-run-language                                            | the nested capability and the language it crosses to                 | the execute-run directive's language plan                                             |
        | hand over the nested invocation | sda-kernel-host-invocation.v1 (SDA R5), reached through the declared crossing (R6) | the nested capability's result or failure, unchanged          | the crossing's start and end in the run's trace, naming both languages and the bridge kernel's install digest |
      When a run crosses from one language to another
      Then each call produces the result its binding requires
      And the nested capability's own providers are proved by their own bindings in the bridge kernel's delivery

  Rule: Acceptance proves each crossing

    @status:not-built
    @capability:select-api-run-language
    Scenario Outline: Bridge acceptance fails when the evidence cannot prove the crossing
      Given an accepted selection that crosses from node to python for one nested capability
      When acceptance checks a run with <defect>
      Then bridge acceptance fails for that crossing and identifies the missing or conflicting evidence

      Examples:
        | defect                                                                           |
        | a nested capability executed in node, not python                                 |
        | a nested delivery that carries another run id or observation ref                 |
        | a nested result that differs from what the run received                          |
        | a nested failure whose code differs from the step's failure                      |
        | a crossing on a run worker, not a bridge kernel                                  |
        | a crossing the run's trace does not hold                                         |
        | a bridge kernel install digest that is not the deployed one for python           |
      # The acceptance run is hosted-execution-profile.feature's "A capability that crosses from node to python executes
      # in both".
