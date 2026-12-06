# Review copy for the owner, 2026-12-05.
#
# What this file is: the behavior of the proposed provider capability sfx-api-host-catalog-write-port.v1 (provider
# sfx-api-host-catalog-write), written as Gherkin. It writes the host's catalog store for publish-host-capabilities:
# a document only where none is, and the active pointer only from the object generation the publisher verified against.
# The sources are:
# - the owner's direction of 2026-12-05 (features/README.md, directions 16 and 20);
# - sfx-embody's ADR-0019 (sql/migrations/vault-reference-passing.sql): a port carries a credential reference unopened,
#   and the provider that consumes it opens the entry inside its own call;
# - Cloud Storage's object generation preconditions, as the design's example uses them
#   (`gcloud storage cp --if-generation-match=0`, docs/stable-evolvable-execution-surface.md:480).
#
# Status tags:
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms: as sfx-api-host-catalog-read.feature, and
#   publisher credential the vault entry, named by reference in the host's configuration, of the only identity that may
#                        write the catalog store
#   provider binding     the declared provider capability a scenario needs, named by its identity, the result it must
#                        produce there, and the run evidence that proves it did
#   provider tag         @provider:<id> names one required provider capability, case for case, by the identity its
#                        binding declares
#   capability tag       @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                        own tags.

@project:sfx-api
@status:proposed-for-review
Feature: The catalog store is written only by the publisher, never over what it holds
  As the owner
  I want every write to the host's catalog store to add an immutable document or move the pointer from the state it was
  verified against
  So that a digest names one text for good, and no activation overwrites one it did not see

  The owner's direction of 2026-12-05: "Publishing a declaration to cloud storage must not automatically grant execution
  authority." (direction 16)

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: A document is added once, under its digest

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: A new document is written only where no object is
      When the publisher writes a document
      Then the provider writes it at documents/sha256/<its digest>.json on the condition that no object is there
      And it answers the object's generation

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: A document already stored is kept only when it is the same text
      When the publisher writes a document whose digest the store already holds
      Then the provider reads the stored object and answers EXISTING when its bytes have that digest
      And it fails with HOST_CATALOG_DOCUMENT_CORRUPT, writing nothing, when they do not

  Rule: The pointer moves only from the generation the publisher verified against

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: The pointer is written on the condition that it has not changed
      When the publisher activates a catalog, naming the pointer's object generation it read before verifying
      Then the provider writes the pointer on the condition that its generation is still that one
      And it fails with HOST_CATALOG_CHANGED, writing nothing, when it is not
      And it answers the pointer's new object generation

  Rule: Only the publisher's credential writes

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: The provider writes with the publisher credential, opened inside its call
      When the provider writes
      Then it opens the publisher credential from the vault by its reference, inside its own call, and keeps none of it
      And the Pod's own identity, which reads the store, writes nothing
      # ADR-0019: the port carries the reference unopened. The credential is the owner's to provision; it is checked by its
      # store-credential receipt, never read back.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: Each write honors its binding, proved by the run
      Given the writes depend on this provider binding:
        | calls               | provider capability they need                                 | result it must produce here                                          | run evidence that proves it                               |
        | write a document    | sfx-api-host-catalog-write-port.v1, operation write-document  | WRITTEN or EXISTING, with the object's generation                    | the invocation and its outcome in the publisher's run     |
        | move the pointer    | sfx-api-host-catalog-write-port.v1, operation write-pointer   | the pointer's new object generation, or HOST_CATALOG_CHANGED         | the same                                                  |
      When publish-host-capabilities publishes or activates
      Then each write produces the result its binding requires

  Rule: Acceptance holds only for what the run proves

    @status:not-built
    @capability:publish-host-capabilities
    Scenario Outline: Provider acceptance fails when the evidence cannot prove a write
      Given the accepted binding of sfx-api-host-catalog-write-port.v1
      When acceptance checks a run with <defect>
      Then provider acceptance fails for that write and identifies the missing or conflicting evidence

      Examples:
        | defect                                                                       |
        | a document written over an object already at its digest                      |
        | a pointer written without the generation precondition                        |
        | a write made with the Pod's identity                                         |
        | a write whose outcome names no object generation                             |
