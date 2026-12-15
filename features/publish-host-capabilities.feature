# Review copy for the owner, 2026-12-05.
#
# What this file is: the behavior of the proposed capability publish-host-capabilities, written as Gherkin. It is how
# the host's own capabilities change: it stores a candidate catalog and its documents in the host's catalog store,
# verifies the candidate whole, and activates it, or rolls back by activating an earlier catalog. It is a bootstrap
# capability, kept in the image, so no publication can take away the way back. The sources are:
# - the owner's directions of 2026-12-05 (features/README.md, directions 14 to 23);
# - the design it endorses, docs/stable-evolvable-execution-surface.md, sections 6 to 8: immutable artifacts, an
#   admitted catalog that names exact digests, controlled activation and rollback through catalog changes;
# - hosted-execution-profile.feature:254-266: the operator binding the host bundle carries, which this capability reuses;
# - SDA ADR-0020, decision 3: the bundle, its pin and its startup check are provider semantics.
#
# Status tags:
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms: as sfx-api-host-catalog-read.feature, and
#   candidate            a catalog stored in the catalog store and not yet active
#   activation           moving the active pointer to a verified candidate, or to an earlier catalog (a rollback)
#   receipt              the publisher's outcome (host-catalog-receipt.v1), retained as its run's output
#   provider binding     the declared provider capability a scenario needs, named by its identity, the result it must
#                        produce there, and the run evidence that proves it did
#   provider tag         @provider:<id> names one required provider capability, case for case, by the identity its
#                        binding declares
#   capability tag       @capability:<id> identifies the entry capability under test. Provider dependencies have their
#                        own tags.

@project:sfx-api
@status:proposed-for-review
Feature: The host's capabilities change by publication to its catalog store, never by a deploy or through the estate
  As the operator of the API host
  I want to publish, verify, activate and roll back the host's capabilities through the API itself
  So that a new or changed host capability, a backend for a new screen included, goes live with no rebuild or redeploy

  The owner's directions of 2026-12-05 (features/README.md):
  "The API host needs to own capabilities stored as semantic executable JSON in cloud storage as the stable surface and
  isolated specifically for the API host." (20)
  "Publishing a declaration to cloud storage must not automatically grant execution authority." (16)
  "The addition, modification, activation, retirement or replacement of any capability expressible through the
  admitted execution substrate shall require no modification, rebuild or redeployment of the API host." (14)
  "We're building out the frontend designs now, so BFF (backends for frontends) will be seemless." and "the
  sfx-platform will be where the maintenance screens get implemented." (21, 22)
  "Let's address the remaining limitations, especially moving publication policy out of C# and into declared
  capabilities, then rerun acceptance testing." (23)

  Provider acceptance applies to every scenario that invokes a provider. Each required provider has one @provider:<id>
  tag on that scenario. For each expected call, acceptance compares the tag with the accepted binding for that scenario
  and step, then reads the invocation and its returned outcome from the scenario run. Repeated calls to one tagged
  provider each need their own evidence. A probe establishes only the path it actually exercised.

  Rule: Publishing stores immutable documents and grants nothing

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: A candidate is stored without changing what the host serves
      When the operator publishes a candidate: its capability documents, its interface operations and the catalog it
        follows
      Then each document is stored under its digest, never over another
      And the candidate catalog is stored, naming each capability's document digest, the generation after the one it
        follows and that one's digest
      And the active pointer does not move, and no delivery is answered from the candidate
      # Direction 16. The documents are SEJ graph sources in the bundle's form (sfx-api-host-capability.v1), written in this
      # repo like every host declaration, and never declared into the estate.

  Rule: The operator can publish one change against the current catalog

    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-read-port.v1
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: Add or revise one capability against the exact active digest
      Given a publisher receipt advertises host-catalog-change.v1
      When the operator publishes one addition or revision against the active digest
      Then the publisher inherits every omitted document, fixture and route in order
      And it stores only the supplied document, if any, and the complete next manifest
      And its receipt binds the input digest, changed fields, candidate and actual writes
      And only a separate activation can verify and move the pointer

    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-read-port.v1
    Scenario: A change cannot stand for a replacement catalog or silently overwrite another command
      When the change has a stale parent, conflicts with membership or routes, or has ambiguous fixture edits
      Then the publisher refuses the change before writing any object
      And it never interprets the change as a full list

  Rule: A candidate is verified whole before it can be activated

    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-read-port.v1
    Scenario: The operator switches verification by publishing the complete concurrent graph
      Given the active catalogue has the reviewed dependency read and no pair command
      When I open a complete command file for this parent in New command
      Then I can review its immutable digest, scenarios, operations, joins and fixtures before staging
      And a changed digest, wrong parent, collision or broken graph cannot be staged
      And after a reload Publish preserves the entire graph and leaves the pointer unchanged
      When I activate that exact candidate through the catalogue
      Then language and fixture deliveries use its reviewed pair command under the candidate revision
      And the publisher remains the sole operator gate and pointer writer
      And rolling back to a generation without the command uses individual checks

    @capability:publish-host-capabilities
    @provider:sfx-api-contained-host-invocation.v1
    Scenario: A pinned candidate groups independent checks without reordering the evidence
      Given the candidate contains the exact reviewed verify-host-catalog-pair declaration
      When the operator activates the candidate or rolls back to it
      Then adjacent language selections may overlap within a single candidate delivery
      And every selection must succeed before any fixture starts
      And only adjacent independent fixtures of proven effect-free revisions may overlap
      And a dependent, unknown, large or cross-language fixture is an ordering barrier
      And both branches settle before the next group starts
      And the receipt contains the observed results in original ordinal order
      And a missing, failed or incomplete result prevents the pointer write
      And a generation without the exact declaration uses individual deliveries

    @capability:read-host-fixture-dependencies
    @provider:sda-authority-transformation-port.v1
    Scenario: A fixture has an explicit dependency record at its command revision and ordinal
      Given the conversion fixture writes the object its read fixture needs
      When I read the dependencies for read-sej-conversion
      Then its first case reads the conversion after keep-sej-conversion case one
      And the default for any missing record is individual delivery

    @capability:publish-host-capabilities
    @provider:sfx-api-contained-host-invocation.v1
    Scenario: Only explicitly independent cases can enter a fixture pair
      Given the candidate has both reviewed declarations at their exact digests
      When activation or rollback checks five arrangements, two turn checks and two local claim transformations
      Then four arrangements and the four other checks can occupy four adjacent pairs
      And each additional undeclared case stays individual
      And a case that reads, writes or depends on another case stays individual
      And a missing or reversed prerequisite prevents the pointer write

    @capability:verify-host-catalog-pair
    @provider:sfx-api-delivery-facts-port.v1
    @provider:sfx-api-run-language-port.v1
    @provider:generic-capability-invocation.v1
    Scenario: Two candidate checks settle by slot
      Given the delivery names the publisher's candidate revision
      When the helper receives a pair of selections or a pair of approved fixtures
      Then it uses the selector binding for both selections or invokes both fixture targets
      And it returns each observed outcome in the slot that requested it
      And an unavailable or truncated result cannot stand for a successful observation
      And a different delivery revision, unknown target or mixed pair is refused

    @capability:publish-host-capabilities
    Scenario Outline: Verification retires intermediate data after its last use
      Given a complete candidate with inherited and changed fixtures
      When the operator asks for <operation>
      Then every command is selected and every fixture request carries its input exactly once
      And the pointer check receives the ordered observations without the manifest or fixture requests
      And the receipt, including every outcome and failure, is unchanged

      Examples:
        | operation  |
        | activation |
        | rollback   |

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-read-port.v1
    Scenario: Every capability of the candidate compiles and passes its fixtures under the candidate
      When the operator asks for a candidate to be activated
      Then every capability it names is compiled under the candidate's catalog generation, without executing it
      And every fixture the candidate declares runs on a delivery that names the candidate's catalog generation, and its
        outcome is the fixture's expected one
      And the candidate is activated only when all of them pass
      # A delivery that names a catalog generation is answered under it (sfx-api-host-catalog-read.feature), so a
      # candidate is exercised before any request is answered from it.

    @status:not-built
    @capability:publish-host-capabilities
    Scenario Outline: A candidate the image cannot serve is refused
      When the operator asks for a candidate to be activated that <defect>
      Then the activation is refused with <code>, naming each offending capability, and the pointer does not move

      Examples:
        | defect                                                                         | code                            |
        | binds a provider no host provider authority of the image declares              | HOST_PROVIDER_NOT_INSTALLED     |
        | names a capability or an interface operation of the bootstrap bundle           | HOST_CATALOG_SHADOWS_BOOTSTRAP  |
        | invokes a capability neither the candidate, the bootstrap nor the estate declares | CAPABILITY_NOT_DECLARED       |
        | names a document whose digest the catalog store does not hold                  | HOST_CATALOG_DOCUMENT_MISSING   |
      # A provider's program is code in the image (providers/host-provider-authority*.json), so a capability that needs a
      # new one needs a release: the design's "Introduce a new native host dependency: Potentially" (section 8).

  Rule: Activation moves the pointer, and only from the state it was verified against

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: A verified candidate becomes active
      Given a candidate verified against the pointer's object generation the publisher read
      When the publisher activates it
      Then the pointer names the candidate on the condition that its generation is still the one read
      And a pointer another activation moved in the meantime refuses it with HOST_CATALOG_CHANGED
      And every kernel answers from it once it has read the pointer again, within the declared refresh interval

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: A rollback activates an earlier catalog
      When the operator rolls back to an earlier catalog, by its digest
      Then the pointer names that catalog, under the same precondition
      And every document it names is still stored under its digest, so it serves exactly what it served before
      # The design's "Rollback through catalog changes" (section 6). Nothing is deleted from the catalog store, so every
      # catalog that was ever active can be active again.

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    Scenario: A capability is retired by activating a catalog without it
      When the operator activates a catalog that no longer names a capability
      Then a later admission of that capability is refused with CAPABILITY_NOT_DECLARED (select-api-run-language.feature)
      And a run admitted before the activation still executes under the catalog generation it was admitted under
        (admit-api-run-live.feature)

    @status:not-built
    @capability:publish-host-capabilities
    Scenario: Every publication, activation and rollback answers a receipt
      When the publisher answers
      Then its outcome is host-catalog-receipt.v1, retained as its run's output
      And it names the operator, the candidate's digest and generation, the catalog that was active before, the pointer's
        object generation before and after, and each fixture's run and outcome

  Rule: Only the operator publishes, and the way back cannot be published away

    @status:not-built
    @capability:publish-host-capabilities
    Scenario: Only the operator bound by the host may publish, activate or roll back
      When a session asks publish-host-capabilities to act
      Then its ingress-authenticated principal is compared with the operator the host's configuration binds
      And any other principal, a missing binding or an unauthenticated caller is refused before anything is written
      # As accept-hosted-execution-profile binds its operator (hosted-execution-profile.feature:254-266). The binding is a
      # setting of the bootstrap (read-api-host-configuration.feature), so no publication can change who publishes.

    @status:not-built
    @capability:publish-host-capabilities
    Scenario: The capabilities that read, publish and roll back the catalog are kept in the image
      Then publish-host-capabilities, the host's declared-read provider, the catalog providers and the frontdoor's routes
        to them are bootstrap capabilities, read from the image's bundle under its pin
      And no catalog can name them
      And a published capability that fails cannot stop the rollback that removes it
      # The serving host must never be broken by what it serves (features/README.md, the 2026-11-03 settlement). The
      # design's section 10: the pinned host bundle keeps "Bootstrap and stable hosting capabilities".

  Rule: The rules of publication are declarations, and its providers decide nothing

    @status:not-built
    @capability:publish-host-capabilities
    Scenario: Every decision of a publication is made by the publisher's declared graph
      When the operator publishes, activates, rolls back or reads
      Then who may act, what a candidate may name, which routes it may add, its lineage, the verification of every
        capability and fixture, the receipt and every refusal code are decided by publish-host-capabilities' graph source
      And its providers only read and write the catalog store, report facts about the delivery and run a declared host
        invocation, each answering what it read, wrote or ran
      # Direction 23. The graph source is generated from tools/catalog_declarations.py into the bootstrap bundle; the
      # providers are providers/hosted/CatalogStore.cs, CatalogReadPort.cs, HostFacts.cs and ContainedInvocation.cs.
      # admit-api-run-live refuses another principal's admission of the publisher with HOST_CATALOG_OPERATOR_REQUIRED, and
      # gives the run the admitted principal beside its command (admit-api-run-live.json, its register-prepare and answer).

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-contained-host-invocation.v1
    Scenario: A failing fixture is judged by the declaration, not by the run failing
      When a fixture's run under the candidate fails
      Then the contained host invocation answers what the failed delivery answered, its code and message, as a value
      And the publisher refuses the activation with HOST_CATALOG_FIXTURE_FAILED, naming the capability, and the pointer
        does not move
      # SDA's graph has no declared containment for a failed operation: a scenario's failure transition leaves its scenario
      # cell, and a failed operation never reaches it ("What waits on SDA"). Until it has, this one provider contains the
      # failure. It runs SDA's own host invocation (sda-kernel-host-invocation.v1) and decides nothing.

  Rule: Every provider-dependent step names its provider binding and proves it

    @status:not-built
    @capability:publish-host-capabilities
    @provider:sfx-api-host-catalog-write-port.v1
    @provider:sfx-api-host-catalog-read-port.v1
    @provider:sfx-api-delivery-facts-port.v1
    @provider:sfx-api-contained-host-invocation.v1
    @provider:read-api-host-configuration
    Scenario: Each step of a publication honors its provider binding, proved by the run
      Given the publisher depends on these provider bindings:
        | calls                                   | provider capability the step needs        | result it must produce here                                  | run evidence that proves it                          |
        | read the operator binding and the store | read-api-host-configuration, through generic-capability-invocation.v1 | the operator's principal id, the bucket and the credential reference | the invocation and outcome in the publisher's run |
        | read the delivery's own facts           | sfx-api-delivery-facts-port.v1            | the delivery's invocation chain and catalog revision          | the same                                             |
        | store each document and the candidate   | sfx-api-host-catalog-write-port.v1        | WRITTEN or EXISTING under each digest                        | each invocation and outcome in the publisher's run   |
        | read the pointer, lineage and candidate | sfx-api-host-catalog-read-port.v1         | the pointer's object generation; each document, verified under its digest | the same                                |
        | select each capability's kernel and run each fixture under the candidate | sfx-api-contained-host-invocation.v1, running select-api-run-language and run-host-catalog-fixture under the candidate's revision | the selected language, or the fixture's outcome, or what its failed delivery answered | each invocation and outcome in the publisher's run, the fixture's named in the receipt |
        | move the pointer                        | sfx-api-host-catalog-write-port.v1        | the new object generation, or HOST_CATALOG_CHANGED           | the invocation and outcome in the publisher's run    |
      When the operator publishes and activates a candidate
      Then each call produces the result its binding requires

  Rule: Acceptance holds only for what the run proves

    @status:not-built
    @capability:publish-host-capabilities
    Scenario Outline: Publication acceptance fails when the run cannot prove a governed activation
      Given an accepted publication of a candidate
      When acceptance checks the publisher's run with <defect>
      Then publication acceptance fails and identifies the missing or conflicting evidence

      Examples:
        | defect                                                                        |
        | an activation whose receipt cites no passing fixture run for some capability  |
        | a fixture run answered under another catalog generation than the candidate's  |
        | a pointer moved by a principal other than the bound operator                  |
        | a candidate that names a bootstrap capability, activated                      |
        | a pointer whose before-generation differs from the one the verification read  |
