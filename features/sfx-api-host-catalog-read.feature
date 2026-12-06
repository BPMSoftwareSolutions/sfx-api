# Review copy for the owner, 2026-12-05.
#
# What this file is: the behavior of the proposed provider capability sfx-api-host-catalog-read-port.v1 (provider
# sfx-api-host-catalog-read), written as Gherkin. It reads the host's published capabilities from the host's catalog
# store in cloud storage for answer-host-declared-read: the active pointer, the catalog it names, and each document,
# each answered only under its SHA-256 digest. The sources are:
# - the owner's direction of 2026-12-05 (features/README.md, direction 20), quoted below;
# - SDA ADR-0020, decision 3 (docs/decisions/0020-host-authority-is-served-by-a-host-selected-provider.md:35-39,
#   0c422b54): the bundle, its format, its pin and the routing between the host's declarations and the estate are
#   provider semantics, never kernel code or configuration;
# - SDA declared-read-port rule D11 (kernel/semantic-authority/execution/declared-read-port.semantic-authority.json,
#   0c422b54), which this feature needs amended (features/README.md, "What waits on SDA");
# - sfx-api-host-bundle-read.feature, whose digest rule this provider keeps for documents read from cloud storage;
# - deploy/gke/staging.yaml:22 at 2ef8dbf: the Pod mounts no service account token, and no workload identity is bound.
#
# Status tags:
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   catalog store        the cloud storage bucket the host's configuration names, holding only the host's published SEJ
#   document             an object of the store kept under its own SHA-256 digest (documents/sha256/<hex>.json): a
#                        capability's graph source, in the bundle's form (sfx-api-host-capability.v1), or a catalog
#   catalog              a document (sfx-api-host-catalog.v1) naming each published capability, its namespace and its
#                        document's digest, each published interface operation, its generation number and the digest of
#                        the catalog it follows
#   active pointer       the one mutable object of the store (active.json), naming the active catalog's digest
#   catalog generation   the active catalog's digest: the pin of every published capability's answers
#   bootstrap bundle     the host's capabilities kept in the image under authorities/host-bundle/, read by
#                        sfx-api-host-bundle-read: those that read, publish, activate and roll back the catalog, and the
#                        frontdoor's routes to them
#   provider binding     the declared provider capability a scenario needs, named by its identity, the result it must
#                        produce there, and the run evidence that proves it did
#   provider tag         @provider:<id> names one required provider capability, case for case, by the identity its
#                        binding declares
#   capability tag       @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                        own tags.

@project:sfx-api
@status:proposed-for-review
Feature: The host's published capabilities are read from its catalog store, each only under its digest
  As the owner
  I want the host's capabilities read from cloud storage the host alone owns, each document under its digest
  So that the host's stable surface is isolated from the estate and changes without a rebuild or a redeploy

  The owner's direction of 2026-12-05: "there is a reason why I am specifying "cloud storage" for the API host. Because
  the estate database is a high change surface (which is risky for API host configurations) and the capability surface
  for the ontology. The API host needs to own capabilities stored as semantic executable JSON in cloud storage as the
  stable surface and isolated specifically for the API host."

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: A document is answered only under its digest

    @status:not-built
    @capability:answer-host-declared-read
    @provider:sfx-api-host-catalog-read-port.v1
    Scenario: A document whose bytes have its digest is answered
      When answer-host-declared-read reads a document of the catalog store by its digest
      Then the provider answers the document's text only when the SHA-256 digest of its bytes is that digest
      # As sfx-api-host-bundle-read answers a bundle document (sfx-api-host-bundle-read.feature). A document is never
      # rewritten under its digest (sfx-api-host-catalog-write.feature), so a digest names one text for good.

    @status:not-built
    @capability:answer-host-declared-read
    @provider:sfx-api-host-catalog-read-port.v1
    Scenario Outline: A document that is not the one its digest names fails the read
      When the provider reads a document that <defect>
      Then the read fails, and the delivery with it
      And nothing of the document is answered, and nothing is read from the estate or the image in its place

      Examples:
        | defect                                         |
        | has bytes whose SHA-256 digest is another      |
        | is missing from the catalog store              |
        | is not UTF-8 JSON                              |
        | could not be read before the delivery's deadline |

  Rule: The active catalog is the one the pointer names, read within a declared bound

    @status:not-built
    @capability:answer-host-declared-read
    @provider:sfx-api-host-catalog-read-port.v1
    @provider:read-api-host-configuration
    Scenario: The pointer is read at most once per declared interval in each kernel
      When a delivery that names no catalog generation reads a published capability
      Then the provider answers under the catalog the active pointer names
      And it has read the pointer at most once in the declared refresh interval in that kernel
      # read-api-host-configuration declares the interval (proposed: 10 s). A delivery that names a catalog generation, as
      # a run's does (admit-api-run-live.feature), is answered under that one and reads no pointer.

    @status:not-built
    @capability:answer-host-declared-read
    @provider:sfx-api-host-catalog-read-port.v1
    @provider:read-api-host-configuration
    Scenario: A pointer not read within the declared bound fails every published read
      Given the provider has not read the active pointer within the declared staleness bound
      When a delivery that names no catalog generation reads a published capability
      Then the read fails with HOST_CATALOG_STALE
      And every read of a bootstrap capability is still answered from the image
      # Fail closed, with no fallback to the last pointer read: a rollback or a retirement may have moved it. The bound is
      # declared (proposed: 60 s). The bootstrap stays readable, so the host can still report and roll back.

    @status:not-built
    @capability:answer-host-declared-read
    @provider:sfx-api-host-catalog-read-port.v1
    Scenario: A catalog is served whole or not at all
      When the active catalog names a document the store lacks, or one whose digest fails
      Then no capability of that catalog is answered
      # The publisher verified the catalog whole before it activated it (publish-host-capabilities.feature), so a
      # partial answer would serve a combination that was never verified.

  Rule: Verified documents are kept by digest

    @status:not-built
    @capability:answer-host-declared-read
    @provider:sfx-api-host-catalog-read-port.v1
    @slo:warm-definitions
    Scenario: A warm envelope reads no document from the catalog store
      When an envelope runs a published capability its kernel has already answered under the same catalog generation
      Then the provider reads no document from the catalog store
      And a document is served from the kernel's memory only under the digest it was verified against
      # As "A warm envelope reads no bundle document" (sfx-api-host-bundle-read.feature). A document is immutable under
      # its digest, so a kept copy never goes stale; only the pointer is read again. Needs SDA D11 amended so the
      # declaration cache keys a provider's answers by the catalog generation (features/README.md, "What waits on SDA").

  Rule: The provider reads with the Pod's identity, and only reads

    @status:not-built
    @capability:answer-host-declared-read
    @provider:sfx-api-host-catalog-read-port.v1
    Scenario: The provider holds no secret and cannot write
      Then the provider reads the catalog store with the Pod's workload identity, and holds no key or secret
      And that identity may read the catalog store and write nothing anywhere
      # At 2ef8dbf the Pod mounts no service account token and binds no workload identity (deploy/gke/staging.yaml:22).
      # The binding and the bucket are platform work for the release that brings this provider (host-facade.feature).
      # Writing is sfx-api-host-catalog-write's, under the publisher's own credential.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:not-built
    @capability:answer-host-declared-read
    @provider:sfx-api-host-catalog-read-port.v1
    Scenario: Each catalog read honors its binding, proved by the delivery's evidence
      Given the reads depend on this provider binding:
        | calls                                   | provider capability they need                                       | result it must produce here                                  | run evidence that proves it                                                        |
        | read the active pointer                 | sfx-api-host-catalog-read-port.v1, operation read-pointer           | the active catalog's digest and the pointer's object generation | the catalog generation in outcome.evidence.authorities for each published capability |
        | read a catalog or a capability document | sfx-api-host-catalog-read-port.v1, operation read-document          | the document's text, under its digest                        | the same entry, naming the catalog generation as the capability's pin               |
      When a delivery runs a published capability
      Then each read produces the result its binding requires

  Rule: Acceptance holds only for what the delivery proves

    @status:not-built
    @capability:answer-host-declared-read
    Scenario Outline: Provider acceptance fails when the evidence cannot prove a catalog read
      Given the accepted binding of sfx-api-host-catalog-read-port.v1
      When acceptance checks a delivery with <defect>
      Then provider acceptance fails for that read and identifies the missing or conflicting evidence

      Examples:
        | defect                                                                                    |
        | a published capability whose evidence names no catalog generation                        |
        | a published capability answered under a catalog generation the pointer never named       |
        | a run's published capability answered under another catalog generation than its admission's |
        | a published capability answered from the image or the estate                              |
        | a document whose bytes the acceptance cannot produce for the digest the evidence names    |
