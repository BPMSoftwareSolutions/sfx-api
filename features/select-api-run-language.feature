# Review copy for the owner, 2026-11-30.
#
# What this file is: the behavior of the proposed capability select-api-run-language, written as Gherkin. It answers,
# for a capability admitted as a run, the kernel language the run executes in, and, for each nested capability that
# language cannot execute, the language its invocation crosses to. admit-api-run-live puts the answer in the run's
# execute-run directive, and the facade executes the run on a worker of that language. The sources are:
# - the owner's direction of 2026-11-30, quoted below;
# - SDA ADR-0019 section 4a (docs/decisions/0019-the-profile-schema-is-the-architecture-boundary.md:146-167, SDA 797bd83);
# - SDA's three refusals of a provider with no entry for the kernel's language: DeclaredProviderResolver.cs:47 (C#),
#   declared_provider_operation.py:273 (Python) and declared-provider-operation.mjs:260 (Node), SDA 797bd83;
# - providers/host-provider-authority.json, sfx-api.config.json and host/serve.py at 19145ad, the commit the image on
#   sfx-api-test (call-chain-20261109-v2, sha256:2567c3d6...) was built from;
# - hosted-execution-profile.feature, whose deployment executes every run in C# today.
#
# Status tags:
#   @status:proven         ran on sfx-api-test or against the estate, and the run is cited
#   @status:probed         ran on its own against the estate or sfx-api-test; README.md records it without a run id
#   @status:installed      the host does this today (read from the code or the bundle at 19145ad, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   kernel language      the language of the SDA kernel a delivery runs in: csharp, node or python, as SDA's
#                        implementations name them
#   provider entry       a provider profile's program for one language: a C# type in an assembly, a Node module export or
#                        a Python module export
#   own providers        the providers a capability's own steps bind, not those of the capabilities it invokes
#   closure              the entry capability and every capability it invokes, at any depth
#   language preference  the order in which the host prefers kernel languages when more than one can execute a capability,
#                        declared by read-api-host-configuration
#   bridge               the host-owned provider at the declared invocation boundary that hands a nested invocation to a
#                        kernel of another language (host-language-crossing.feature)
#   provider binding     the declared provider capability a scenario needs, named by its identity, the result it must
#                        produce there, and the run evidence that proves it did
#   provider tag         @provider:<id> names one required provider capability, case for case, by the identity its
#                        binding declares
#   capability tag       @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                        own tags.

@project:sfx-api
@status:proposed-for-review
Feature: A run executes in a language whose kernel holds every provider it needs
  As anyone admitting a run through POST /sfx/v1/runs
  I want the host to execute the run on a kernel that holds an entry for each provider the run binds
  So that a capability declared once runs on this host whatever language its providers are written in

  The owner's direction of 2026-11-30, endorsed with "Let's do this":
  "The host should read the admitted provider bindings for an invocation and select a kernel that can satisfy them. A
  Python-only provider goes to the Python kernel. If one graph requires both a Node-only provider and a Python-only
  provider, choosing a language once at the start cannot satisfy the whole graph. That case needs an explicit host-owned
  bridge at the declared invocation boundary, preserving the run identity, result, and failure across the handoff. This
  keeps the consumer's declaration intact."
  "Keep role and language as separate configuration choices. For example, the existing C# publisher can stay on C# while
  capability workers gain Node and Python slots."

  SDA ADR-0019, 4a: "The host/consumer platform selects the target language for the invocation and supplies the matching
  provider module or assembly. If a capability is declared for Node and the API host only runs the C# kernel, the host
  must route the invocation to a Node runtime or supply a host-owned bridge; it must not ask the consumer to redeclare
  the provider in C#."

  Approved 2026-11-01 (features/README.md): "The hosting facade holds connections and the channel's buffer and does what
  the declared capabilities answer; it decides nothing itself." So "the host" that selects is this declared capability,
  and host/serve.py reads no binding.

  Where the answer is used: admit-api-run-live puts it in the run's execute-run directive and refuses a capability it
  refuses (admit-api-run-live.feature); the facade queues the run for that language's workers (host-facade.feature).
  Request-path capabilities stay on the C# request kernels (hosted-execution-profile.feature).

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: The run executes in a language whose kernel holds an entry for every provider of the entry capability

    @status:not-built
    @capability:select-api-run-language
    Scenario Outline: A capability whose own providers share one language executes in it
      Given a capability whose own providers are each declared only for <declared>
      When select-api-run-language answers for it
      Then the run's language is <language>

      Examples:
        | declared | language |
        | csharp   | csharp   |
        | node     | node     |
        | python   | python   |
      # The Python row is the case hosted-execution-profile.feature's T3 refuses today on a C# worker:
      # sfx-api-acceptance-python-only, PROVIDER_LANGUAGE_UNAVAILABLE.

    @status:proven
    @capability:select-api-run-language
    Scenario: A slot the scheduler composes itself places no language on the run
      Given a capability whose scenario invokes another of its scenarios, an invoke-scenario operation
      And the estate's realization binds that operation's slot to a provider profile with no declared provider entry,
        such as node:provider:invoke-scenario
      When select-api-run-language answers for it
      Then that profile counts with no language and refuses nothing
      And the capability's other providers choose the run's language as before
      # SDA's kernels compile an invoke-scenario operation as a decomposition of the nested scenario and never call the
      # slot's provider: conformance/suites/graph-execution.v1.json, vector
      # a-nested-scenario-root-is-the-executing-scenario-input, binds cell:mechanic:root.invoke to a provider and expects
      # no call to it among its exact provider calls; DeclaredProviderResolver.cs:43-48 requires an entry only for a
      # profile declared for another language (SDA d7727c36). The 2026-12-06 refusal this answers: open-capability-change,
      # admitted on revision 9 with {}, answered 422 PROVIDER_BINDING_DIVERGENCE naming node:provider:invoke-scenario with
      # no languages (submit-ontology-change-set.feature). A profile bound at any other slot keeps ADR-0019 4a's
      # divergence below. Built in providers/hosted/RunLanguage.cs (43cda16), released in staging revision 10. Proven
      # there by run ba0091a2-b241-1e50-2d8e-59dc7ef192cf: open-capability-change, its six invoke-scenario slots still
      # bound to node:provider:invoke-scenario, was admitted and started in csharp
      # (docs/gke-staging-2026-12-06/governed-run-ba0091a2.json).

    @status:not-built
    @capability:select-api-run-language
    @provider:read-api-host-configuration
    Scenario: When several languages can execute a capability, the declared preference decides
      Given a capability whose own providers each have entries for more than one language
      When select-api-run-language answers for it
      Then the run's language is the first of those languages in the declared language preference
      And the declared preference is csharp, then node, then python
      # Proposed order. With csharp first, every run that executes on sfx-api-test today keeps executing in C#, so adding
      # languages changes no run that works now. The order is a declared setting (read-api-host-configuration.feature).

    @status:not-built
    @capability:select-api-run-language
    Scenario: Providers the host binds count with the languages the host declares for them
      Given a capability whose step binds a port the host's provider authority binds, such as
        sfx-api-host-child-process-port.v1
      When select-api-run-language answers for it
      Then that provider counts with the languages providers/host-provider-authority.json declares for it
      # At 19145ad the host declares every provider it binds for csharp only, except sfx-api-acceptance-python-only
      # (python). So a capability on a host port executes in C# until the host declares that provider's Node or Python
      # program, which ADR-0019 4a allows: "The platform may package every runtime profile a capability needs".

    @status:not-built
    @capability:select-api-run-language
    Scenario: A capability no single language can execute is refused, naming each provider
      Given a capability whose own steps bind a provider declared only for node and another declared only for python
      When select-api-run-language answers for it
      Then it refuses with PROVIDER_LANGUAGE_UNAVAILABLE
      And the refusal names the capability, each of its providers and the languages each is declared for
      # ADR-0019 4a: a bound provider with no entry for the selected language is "a host/consumer configuration failure
      # (PROVIDER_LANGUAGE_UNAVAILABLE or an equivalent host error), not PROVIDER_BINDING_DIVERGENCE". The bridge works at
      # the declared invocation boundary, between capabilities, so it cannot join two providers of one capability's steps.

    @status:not-built
    @capability:select-api-run-language
    Scenario: A provider with no entry for any language stays a binding divergence
      Given a capability that binds a provider profile with no declared provider entry at all
      When select-api-run-language answers for it
      Then it refuses with PROVIDER_BINDING_DIVERGENCE, not PROVIDER_LANGUAGE_UNAVAILABLE
      # ADR-0019 4a: "A bound profile with no declared provider entry at all remains PROVIDER_BINDING_DIVERGENCE; the two
      # failures are distinct."

  Rule: A capability nothing declares is refused, naming it

    @status:not-built
    @capability:select-api-run-language
    @provider:sda-kernel-declared-read-port.v1
    Scenario: A capability nothing declares is refused, naming it
      Given an admission whose subject neither the bootstrap bundle, the active catalog nor the estate declares, because
        it was never declared or was retired
      When select-api-run-language answers for it
      Then it refuses with CAPABILITY_NOT_DECLARED, naming the capability and its namespace
      And admit-api-run-live registers no run for it
      # Proposed 2026-12-05 (publish-host-capabilities.feature: a capability is retired by activating a catalog without
      # it). At 2ef8dbf the provider reads the capability's authority and throws CAPABILITY_CLOSURE_UNAVAILABLE when no
      # closure recordset comes back (providers/hosted/RunLanguage.cs:26-29). A thrown failure is not a declared refusal.
      # What the read does for an undeclared capability, and what the caller then receives, is not cited. The code's name
      # is proposed.

  Rule: A nested capability that needs another language crosses through the host's bridge

    @status:not-built
    @capability:select-api-run-language
    @provider:sda-kernel-host-invocation.v1
    Scenario: A nested capability the run's language cannot execute is named with the language it crosses to
      Given an entry capability whose own providers are declared only for node
      And it invokes a capability whose own providers are declared only for python
      When select-api-run-language answers for it
      Then the run's language is node
      And the answer names the nested capability and python as the language its invocation crosses to
      And every other capability of the closure executes in node
      # The owner's direction: "choosing a language once at the start cannot satisfy the whole graph. That case needs an
      # explicit host-owned bridge at the declared invocation boundary". The crossing is executed by the bridge
      # (host-language-crossing.feature).

    @status:not-built
    @capability:select-api-run-language
    Scenario: A closure that needs the bridge is refused while the bridge is not deployed
      Given a closure with a nested capability the run's language cannot execute
      And the deployed host has no bridge
      When select-api-run-language answers for it
      Then it refuses with PROVIDER_LANGUAGE_UNAVAILABLE, naming the nested capability, its providers and their languages
      And no run is registered
      # Fail closed, with no fallback: the run is not started in the hope that its path never reaches that capability.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:not-built
    @capability:select-api-run-language
    @provider:sda-kernel-declared-read-port.v1
    @provider:sda-kernel-provider-requirements.v1
    @provider:read-api-host-configuration
    Scenario: Each step of the selection honors its provider binding, proved by the run
      Given the selection depends on these provider bindings:
        | calls                                   | provider capability the step needs                                    | result it must produce here                                            | run evidence that proves it                                        |
        | read the admitted capability's closure  | sda-kernel-declared-read-port.v1, bound to answer-host-declared-read  | every capability of the closure, under the delivery's generation and pin | the delivery's outcome.evidence.authorities for the closure read |
        | read each capability's bound providers  | sda-kernel-provider-requirements.v1 (SDA Q1)                           | each bound provider profile and the languages its declared entries name | the read's invocation and returned outcome in the same delivery   |
        | read the host's providers' languages    | not built: a table derived from the host's three authorities           | the languages each provider the host binds is declared in              | the table's digest under the bundle's pin                          |
        | read the language preference            | read-api-host-configuration                                           | the declared order: csharp, node, python                                | the settings' digest the facade holds (T6)                         |
      When select-api-run-language answers for an admitted capability
      Then each call produces the result its binding requires
      And the answer names only languages the deployed host runs
      # Which profiles a step binds is decided when the kernel realizes the plan. SDA's built-in port
      # sda-kernel-provider-requirements.v1 (rule Q1, kernel/semantic-authority/execution/provider-requirements.semantic-authority.json)
      # compiles the capability to the compile-only stop and answers the realized overlay's bindings with each profile's
      # declared languages, so no host graph realizes it again. Built on 2026-11-30 in SDA's working tree, uncommitted;
      # C#, Node and Python replay conformance/corpus/provider-requirements/provider-requirements.v1.json. The host's own
      # providers are declared once per language authority, so the C# request kernel sees only their C# entry
      # (host-facade.feature); their languages come from a table derived from the three authorities, owed with this
      # capability.

  Rule: Acceptance proves where each run executed

    @status:not-built
    @capability:select-api-run-language
    Scenario Outline: Language acceptance fails when the evidence cannot prove where a run executed
      Given an accepted selection that names <expected> for a probe capability
      When acceptance checks a run with <defect>
      Then language acceptance fails for that run and identifies the missing or conflicting evidence

      Examples:
        | expected | defect                                                                                    |
        | python   | a run.started event that names another kernel language                                    |
        | python   | a run.started event that names no kernel language or no kernel install digest             |
        | node     | a kernel install digest that is not the one the deployed configuration names for node     |
        | node     | a directive whose language differs from the selection's answer                            |
        | csharp   | a provider outcome produced by an entry for another language                              |
        | csharp   | a selection answered from a closure of another generation or pin                          |
        | node     | a crossing to python whose nested delivery carries another run id                         |
        | node     | a crossing to python whose nested failure is not the step's failure                       |
        | python   | the right language observed only in another run                                           |
      # The four acceptance runs that must pass are under hosted-execution-profile.feature's rule "A deployment of three
      # languages executes each run in the language its providers need".
