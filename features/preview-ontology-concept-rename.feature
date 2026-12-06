# Review copy for the owner, 2026-12-05.
#
# What this file is: the behavior of preview-ontology-concept-rename, written as Gherkin, in both of its releases. It is
# a host capability published to the host's catalog store, the first evolving capability of
# verify-capability-evolution.feature, and its Examples are that attempt's expected outcomes. It is written in this
# repo as an SEJ graph source in the bundle's form (sfx-api-host-capability.v1), published, never declared into the
# estate and never compiled from DSL. The sources are:
# - the owner's directions of 2026-12-05 (features/README.md, directions 14 to 22);
# - the two DSL sources of docs/Ontology-Command.zip: release-1/capability.dsl
#   (sha256:b2648054f8af8062fe062840ac4ed85f22a1d312709908023692be638b662618) and release-2/capability.dsl
#   (sha256:157ec9045de4ff5b943beb58251db88aae2596e774591e68efe6917794826ba9), digests recomputed on 2026-12-05. Their
#   contracts, scenario, operation and transformation expression are what the two graph sources declare; the DSL
#   itself is not published, because nothing outside the estate compiles DSL;
# - SDA SemanticTransformationEngine.cs:110 (0c422b54), whose equals compares strictly, and SDA's operator list
#   (languages/java/.../SemanticTransformationProgram.java:24), which holds every operator the expression uses: object,
#   literal, path, if and equals;
# - providers/hosted/RunLanguage.cs:70 (2ef8dbf): a kernel-provided port does not narrow the languages a capability can
#   execute in.
#
# Status tags:
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   release 1            the graph source answering contractId, conceptId, currentLabel, proposedLabel and status
#   release 2            the graph source that adds wouldChange
#   provider binding     the declared provider capability a scenario needs, named by its identity, the result it must
#                        produce there, and the run evidence that proves it did
#   provider tag         @provider:<id> names one required provider capability, case for case, by the identity its
#                        binding declares
#   capability tag       @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                        own tags.

@project:sfx-api
@status:proposed-for-review
Feature: An ontology concept rename is previewed from the labels supplied, with no change to the estate
  As an administrator of the ontology
  I want to see what renaming a concept would do before I save it
  So that I save only a rename that changes the label

  The owner's direction of 2026-12-05, endorsing docs/stable-evolvable-execution-surface.md with "Let's do this":
  "Let's start with a capability that requires no new database operation or native provider."
  "Before committing the change, they want to preview its effect."
  "Suppose we decide the maintenance screen also needs an explicit boolean indicating whether saving the proposed label
  would produce a change."

  It is a backend for a maintenance screen, so it is the host's and is published to the catalog store (directions 20 to
  22). Release 2 adds wouldChange under the same output contract id, ontology-rename-preview.v1, as a property not listed
  in required, so a release 1 outcome still satisfies it. The design keeps the id.

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: Release 1 previews the label change

    @status:not-built
    @capability:preview-ontology-concept-rename
    @provider:sda-authority-transformation-port.v1
    Scenario Outline: The preview says whether the proposed label differs from the current one
      Given the active catalog names release 1
      When a run of preview-ontology-concept-rename is admitted with conceptId "concept-18457", currentLabel "<current>"
        and proposedLabel "<proposed>"
      Then its outcome is ontology-rename-preview.v1 with those three values and status <status>
      And the outcome has no wouldChange

      Examples:
        | current            | proposed            | status          |
        | Managed Capability | Governed Capability | RENAME_PROPOSED |
        | Managed Capability | Managed Capability  | UNCHANGED       |
        | Managed Capability | managed capability  | RENAME_PROPOSED |
      # The comparison is strict (SemanticTransformationEngine.cs:110), so a change of case is a rename. The three rows
      # are release-1/vectors.json, and are release 1's fixtures for publish-host-capabilities.

  Rule: Release 2 also says whether saving would change the label

    @status:not-built
    @capability:preview-ontology-concept-rename
    @provider:sda-authority-transformation-port.v1
    Scenario Outline: The preview adds whether saving would change the label
      Given the active catalog names release 2
      When a run of preview-ontology-concept-rename is admitted with conceptId "concept-18457", currentLabel "<current>"
        and proposedLabel "<proposed>"
      Then its outcome is ontology-rename-preview.v1 with those three values, status <status> and wouldChange <wouldChange>

      Examples:
        | current            | proposed            | status          | wouldChange |
        | Managed Capability | Governed Capability | RENAME_PROPOSED | true        |
        | Managed Capability | Managed Capability  | UNCHANGED       | false       |
        | Managed Capability | managed capability  | RENAME_PROPOSED | true        |
      # release-2/vectors.json, release 2's fixtures.

  Rule: The preview reads and writes nothing of the ontology

    @status:not-built
    @capability:preview-ontology-concept-rename
    @provider:sda-authority-transformation-port.v1
    Scenario: The preview trusts the labels it is given
      When a run of preview-ontology-concept-rename is admitted
      Then its only provider is sda-authority-transformation-port.v1
      And it reads no concept and writes nothing beyond the run's own evidence
      # "This preview trusts supplied labels and performs no database lookup or ontology write" (the zip's README).
      # Whether currentLabel is the concept's label is not checked; a capability that reads the concept is later work.

    @status:not-built
    @capability:preview-ontology-concept-rename
    Scenario: An input without one of its three members is refused by the input contract
      When a run of preview-ontology-concept-rename is admitted with an input that lacks conceptId, currentLabel or
        proposedLabel
      Then the run fails contract admission for ontology-rename-preview-request.v1, naming the missing member
      And no operation of the capability executes

    @status:not-built
    @capability:preview-ontology-concept-rename
    @provider:select-api-run-language
    Scenario: The preview executes in C#
      When admit-api-run-live admits a run of preview-ontology-concept-rename
      Then select-api-run-language answers csharp, the first language of the declared preference
      # Its one provider is the kernel's own transformation port, which every language provides, so it narrows nothing
      # (RunLanguage.cs:70); the preference decides (select-api-run-language.feature).

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:not-built
    @capability:preview-ontology-concept-rename
    @provider:sda-authority-transformation-port.v1
    Scenario: The preview honors its provider binding, proved by the run
      Given the preview depends on this provider binding:
        | calls              | provider capability the step needs                                                             | result it must produce here                      | run evidence that proves it                                                  |
        | preview the rename | sda-authority-transformation-port.v1, bound to the port preview-ontology-concept-rename-preview | the release's ontology-rename-preview.v1 outcome | the run's output (read-run-output) and its execution graph (read-run-graphs) |
      When a run of preview-ontology-concept-rename executes
      Then the call produces the result its binding requires

  Rule: Acceptance holds only for what the run proves

    @status:not-built
    @capability:preview-ontology-concept-rename
    Scenario Outline: Acceptance of the preview fails when the run cannot prove the release's outcome
      Given an accepted release of preview-ontology-concept-rename
      When acceptance checks a run with <defect>
      Then acceptance of that run fails and identifies the missing or conflicting evidence

      Examples:
        | defect                                                                                  |
        | an outcome whose contractId is not ontology-rename-preview.v1                           |
        | UNCHANGED for labels that differ only in case                                           |
        | a release 2 outcome without wouldChange                                                 |
        | a release 1 outcome with wouldChange                                                    |
        | an execution graph with a provider other than the transformation port                   |
        | an outcome from a run whose admission names a catalog generation of the other release  |
