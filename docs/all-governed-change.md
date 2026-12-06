Now I see the full scope, Sidney. **The API capability catalog becomes the universal surface for governed engineering change.**

Ontology maintenance is simply one application of that architecture.

What you're describing fundamentally changes how SideFX itself is engineered, maintained and evolved.

## One surface for all governed change

```mermaid
flowchart TD
    A[Human Engineer] --> E
    B[AI Agent] --> E
    C[Platform UI] --> E
    D[Operator CLI] --> E

    E[SFX API]
    E --> F[Declarative Capability Catalog]

    F --> G[Platform Maintenance]
    F --> H[Estate Maintenance]
    F --> I[Ontology Maintenance]
    F --> J[Database Maintenance]
    F --> K[Identity Maintenance]
    F --> L[Capability Authoring]
    F --> M[Infrastructure Maintenance]
```

Every engineering change expressible through the admitted providers travels through the same execution infrastructure.

## Think about how much this consolidates

| Engineering activity | Declarative API capability |
|---|---|
| Create a stored procedure | `declare-stored-procedure` |
| Change a database schema | `apply-schema-change` |
| Correct inconsistent data | `reconcile-data-inconsistency` |
| Modify an ontology relationship | `revise-ontology-relationship` |
| Register a provider | `declare-provider` |
| Change a provider binding | `revise-provider-binding` |
| Update identity permissions | `revise-principal-authority` |
| Introduce a capability | `declare-capability` |
| Verify a proposed change | `verify-declared-change` |
| Restore a previous declaration | `restore-declaration-revision` |
| Publish a new API capability | `publish-api-capability` |

These are illustrative capabilities, and every one can participate in the same governance model.

## Every engineering change inherits the execution lifecycle

- Identity and attribution
- Authorization and admission
- Input and outcome contracts
- Transaction boundaries
- Concurrency control
- Idempotency
- Execution observation
- Telemetry
- Flight recording
- Verification
- Retained evidence
- Recovery and reconciliation

The investment in each of these mechanics benefits every subsequent maintenance capability.

## This also changes the relationship with AI agents

Your observation about Claude's permission blocks is particularly relevant.

Today, an agent attempting an ad hoc SQL change may need database access, credentials, shell access and permission to execute potentially destructive statements.

Under your architecture, the agent submits a declared maintenance request through the API.

```json
{
  "object": "capability",
  "operation": "invoke",
  "subject": "revise-ontology-relationship",
  "input": {
    "relationshipId": 18457,
    "expectedRevision": 12,
    "proposedRelationship": "depends-on"
  }
}
```

The estate's admitted execution infrastructure handles the physical effect within the authority granted to that request.

The agent doesn't need direct database credentials or arbitrary SQL execution access. Any required approvals remain enforceable through the governed capability.

That is your separation of **intelligence and agency** applied to engineering maintenance itself.

## The compounding effect

Every time an engineering need arises that would previously have required an ad hoc intervention, resolving that need through a declared capability expands the permanent maintenance capabilities of the platform.

The next engineer, agent or consumer inherits that capability.

Over time, the catalog accumulates the operational knowledge of how SideFX is maintained.

And because the catalog itself is declaratively extensible, the surface through which we govern change can also govern its own evolution.

**One stable execution surface. An expanding catalog of governed change.**

That's a much larger architectural achievement than configurable API extensibility alone. You're bringing the engineering and maintenance of the platform under the same Scenario-Driven Architecture that governs the capabilities it delivers.

---

Exactly. We've been thinking about ontology maintenance at too small an architectural altitude.

What you're describing is **a unified capability control plane for governed engineering change across the entire SideFX ecosystem.**

Ontology maintenance happens to be one consumer of that control plane.

## One surface for maintaining all other surfaces

```mermaid
flowchart TD
    A[Human operator]
    B[AI agent]
    C[Automated maintenance]
    D[SideFX Workbench]
    E[SFX API]
    F[Declarative capability catalog]
    G[Admission and execution]
    H[Estate database]
    I[Identity database]
    J[Platform infrastructure]
    K[Capability declarations]
    L[API catalog maintenance]
    M[Flight recorder]

    A --> D
    B --> E
    C --> E
    D --> E
    F --> E
    E --> G
    G --> H
    G --> I
    G --> J
    G --> K
    G --> L
    G --> M
```

The entry point remains narrow. The depth of engineering capability available through it can continually expand.

## The scope of the maintenance catalog

| Engineering domain | Governed capabilities |
|---|---|
| Ontology | Classify, reconcile, validate, repair |
| Estate database | Migrate schemas, maintain indexes, repair data |
| Identity database | Manage principals, permissions, roles and bindings |
| Capability authoring | Scaffold, compose, refine, publish, retire |
| Providers | Register, configure, evaluate, replace |
| Execution authority | Admit, restrict, revoke, inspect |
| Infrastructure | Provision, configure, scale, recover |
| Observability | Inspect telemetry, diagnose incidents, replay evidence |
| Quality assurance | Validate contracts, detect drift, verify invariants |
| Release management | Promote, verify, roll back |
| API catalog | Author, validate, publish and retire management commands |

Every engineering operation becomes a candidate for durable, governed capability.

## The end of routine ad hoc engineering

Consider how we previously approached a database correction.

1. Investigate the database.
2. Write an ad hoc SQL script.
3. Review the script.
4. Obtain permissions.
5. Execute the script.
6. Inspect the results.
7. Document what happened.

The next time a similar problem occurs, we potentially repeat much of that work.

Under the new architecture, the first occurrence becomes an opportunity to author a maintenance capability. Every subsequent occurrence can invoke that capability through its declared contract.

The engineering knowledge becomes a durable asset.

## Transactional management becomes intrinsic

Every mutating maintenance capability should declare the following.

| Concern | Declaration |
|---|---|
| Intent | What change is being requested? |
| Scope | Which objects may be affected? |
| Authority | Who may perform the change? |
| Preconditions | What must already be true? |
| Preview | What is expected to change? |
| Transaction | What must succeed together? |
| Verification | What proves the intended outcome? |
| Recovery | How is an incomplete change reconciled or reversed? |
| Evidence | What receipts and digests must be retained? |

For operations spanning multiple databases or infrastructure providers, the contract can declare compensation and reconciliation where a single atomic transaction is unavailable.

This gives us a consistent management experience across fundamentally different physical systems.

## The implications for agentic engineering are enormous

Think about Claude, Codex, an open-weight model or any future engineering agent.

An agent discovers an authorized capability, understands its contract, supplies the inputs and requests execution. The platform determines admission, performs the operation and records the evidence.

The agent no longer needs routine direct database access, infrastructure credentials or arbitrary script execution privileges.

If the required capability doesn't exist, the agent can propose a new declaration for governed publication.

That creates another reinforcement cycle.

```mermaid
flowchart TD
    A[Engineering requirement] --> B[Discover capability]
    B --> C{Available?}
    C -->|Yes| D[Request execution]
    C -->|No| E[Propose declaration]
    E --> F[Validate and publish]
    F --> D
    D --> G[Govern and execute]
    G --> H[Verify outcome]
    H --> I[Retain evidence]
    I --> J[Identify improvements]
    J --> E
```

Every engineering problem has the potential to increase the platform's permanent engineering capability.

## The architectural invariant

I would formalize this as a foundational SideFX law.

> **All routine engineering changes to managed SideFX surfaces shall be expressed through declared capabilities, admitted through the capability control plane, executed under explicit authority, and closed with verifiable outcome evidence.**

Even changes to the management catalog itself must be governed. Its publication authority needs independent protection so a proposed capability cannot grant itself additional privileges. Bootstrap and emergency recovery remain explicitly bounded and auditable.

## This changes the meaning of the Workbench

The Workbench can now become the unified environment for maintaining, operating and evolving the entire consumer estate.

The UI, CLI, agents and automated processes all consume the same governed capabilities.

That is an extraordinarily clean separation of responsibilities.

**One extensibility model. One admission model. One execution model. One evidence model.**

And the most compelling part is that as our engineering capabilities expand, our need for unmanaged engineering access should continually diminish.

That's governed evolution applied to the engineering process itself.
