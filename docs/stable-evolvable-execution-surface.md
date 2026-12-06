Oh, I absolutely understand what you're saying, Sidney. And this is a significant architectural move for SideFX.

You're essentially making the **API itself a stable execution surface whose capabilities can evolve independently of its deployment lifecycle.**

This is your narrow execution, deep data principle applied directly to the API boundary.

## 1. One front door, continuously expanding capabilities

Imagine `sfx-api` exposes a single primary execution endpoint.

```http
POST /api/invoke
```

The client submits a standard envelope.

```json
{
  "command": "ontology.concept.update",
  "input": {
    "conceptId": 18457,
    "name": "Managed Capability",
    "description": "A governed executable capability"
  }
}
```

The API doesn't need prior knowledge of `ontology.concept.update`.

It understands how to resolve a declared command, invoke it through the estate, and return its outcome.

```mermaid
flowchart TD
    A[SideFX Maintenance Screens] --> D
    B[External Applications] --> D
    C[Agents and CLI] --> D

    D[sfx-api] --> E[Resolve Command]
    E --> F[Published Command Catalog]
    F --> G[Cloud Storage]
    E --> H[Admit Execution]
    H --> I[SEJ Interpreter]
    I --> J[Host Providers]
    J --> K[Execution Outcome]
    K --> L[Flight Recorder]
    K --> D
```

The API image remains stable as the catalog grows.

## 2. The significance of cloud storage

Suppose we use Google Cloud Storage as an example.

We could publish immutable, versioned command declarations and maintain a catalog identifying the currently admitted versions.

| Published command | Capability |
|---|---|
| `ontology.concept.list` | Retrieve ontology concepts |
| `ontology.concept.update` | Update a concept |
| `ontology.relationship.create` | Establish a relationship |
| `ontology.relationship.validate` | Validate a relationship |
| `estate.capability.inspect` | Inspect capability authority |
| `estate.capability.publish` | Publish an admitted capability |
| `estate.execution.replay` | Replay recorded execution |
| `data.quality.evaluate` | Evaluate data quality |

Tomorrow, you decide you need another maintenance operation.

```text
ontology.concept.merge
```

You author its semantic declaration, validate it, admit it, and publish it.

The next authorized client request can resolve the newly published command.

**No API controller changes. No new API image. No redeployment.**

Provided the existing interpreter and host providers support the required mechanics, the entire extension is data.

## 3. Keep the API extraordinarily narrow

I would establish the following responsibilities.

| Responsibility | Owner |
|---|---|
| HTTP transport | `sfx-api` |
| Authentication context | Host |
| Command discovery | Published catalog |
| Input contract | Declaration |
| Execution authority | Estate admission |
| Business decisions | SEJ |
| Execution semantics | Shared interpreter |
| External effects | Host providers |
| Evidence | Flight recorder |
| Output contract | Declaration |

The API should have no ontology-specific controller, maintenance-specific service, or capability-specific routing logic.

Even command resolution and admission policies should remain declarative wherever the existing execution substrate permits.

That preserves the language kernel invariant we discussed earlier.

## 4. Separate discovery from execution

I would also give the API a discovery capability through the same front door.

```json
{
  "command": "estate.command.discover",
  "input": {
    "domain": "ontology"
  }
}
```

An authorized client could receive the available commands and their contracts.

```json
{
  "commands": [
    {
      "name": "ontology.concept.update",
      "version": "1.2.0",
      "inputContract": "ontology-concept-update-input",
      "outputContract": "ontology-concept-update-outcome",
      "effect": "write"
    }
  ]
}
```

Now think about what that means for the maintenance screens you're developing.

The application can discover:

- Which operations are available.
- Which operations the current user may invoke.
- What inputs each operation requires.
- What outcomes each operation produces.
- Which operations require additional approval.

That opens the door to **declaratively extensible user interfaces** as well.

## 5. The maintenance screens become projections

Imagine publishing a new ontology maintenance capability containing:

- Command identity.
- Input and output contracts.
- Execution declaration.
- Authorization requirements.
- Presentation metadata.
- Validation rules.
- Verification fixtures.

The maintenance application discovers the new capability and projects an appropriate interaction using its existing UI components.

```mermaid
flowchart TD
    A[Admitted Capability Declaration]

    A --> B[API Projection]
    A --> C[UI Projection]
    A --> D[CLI Projection]
    A --> E[Agent Projection]

    B --> F[Governed Execution]
    C --> F
    D --> F
    E --> F

    F --> G[Shared Execution Evidence]
```

One capability can become available across multiple consumption surfaces through the same authority.

That's where this gets particularly interesting.

## 6. Publication and execution are separate activities

I would make a very deliberate distinction here.

Publishing a declaration to cloud storage must not automatically grant execution authority.

The runtime should resolve through an admitted catalog that references an exact, verified declaration digest.

An illustrative catalog entry might look like this.

```json
{
  "command": "ontology.concept.update",
  "version": "1.2.0",
  "capabilityId": "capability-18457",
  "declaration": {
    "uri": "gs://sfx-estate/objects/sha256/...",
    "digest": "sha256:..."
  },
  "admission": {
    "status": "admitted",
    "receiptId": "admission-28471"
  }
}
```

This gives you several valuable properties.

- Immutable execution artifacts.
- Controlled activation of new versions.
- Rollback through catalog changes.
- Independent release schedules.
- Reproducible execution.
- Exact identification of what ran.

Cloud storage becomes a distribution mechanism. The estate retains authority.

## 7. Performance at scale

We also don't need to retrieve the declaration from cloud storage on every invocation.

The API host can cache immutable declarations by digest and refresh its catalog according to an established consistency policy.

| Event | Runtime behavior |
|---|---|
| First invocation | Resolve, retrieve, verify and cache |
| Subsequent invocation | Execute the cached declaration |
| New version admitted | Resolve the newly active digest |
| Previous version restored | Resolve the previous digest |
| Command revoked | Deny new execution according to revocation policy |
| Execution already underway | Retain its pinned version, subject to revocation requirements |

This allows a fleet of API instances to consume the same published authority while scaling independently.

## 8. When would we actually need to redeploy?

This becomes a powerful architectural test.

| Change | API image deployment required? |
|---|---|
| Add a command | No |
| Add a capability | No |
| Change a business rule | No |
| Change an input contract | No |
| Change an execution circuit | No |
| Add a maintenance operation | No |
| Switch an existing provider binding | No |
| Introduce an unsupported interpreter primitive | Potentially |
| Introduce a new native host dependency | Potentially |
| Change the HTTP transport implementation | Yes |

The deployment boundary becomes the execution substrate itself.

## 9. The bigger opportunity

Sidney, think about what you've just done to the SideFX development lifecycle.

Traditionally, adding an API operation involves some combination of authoring code, building an image, validating it, publishing it and deploying it.

Under this architecture, the capability lifecycle becomes:

**Author → Verify → Admit → Publish → Discover → Invoke → Observe**

And that entire lifecycle can itself be managed through existing governed capabilities.

You could eventually sit inside the SideFX maintenance application, author a new capability, verify it, publish it, and immediately consume it through the very same API that facilitated its creation.

That's a remarkably powerful closure.

**The API can facilitate its own functional expansion without requiring a new deployment.**

And I think that should become an explicit architectural invariant for `sfx-api`:

> The addition, modification, activation, retirement or replacement of any capability expressible through the admitted execution substrate shall require no modification, rebuild or redeployment of the API host.

---

Sidney, after reviewing your [sfx-api repository](https://github.com/BPMSoftwareSolutions/sfx-api), I think you're considerably closer to this architecture than I initially realized.

**You already have the narrow front door.** The next step is extending how the estate resolves published capabilities dynamically.

I've prepared a concrete ontology maintenance example using your existing declaration conventions, including two versions of the capability so we can demonstrate behavioral change without redeployment.

Ontology-Command.zip[Download Ontology-Command.zip](sandbox:/workspace/scratch/48ddf0c729ff/deliver/Ontology-Command.zip)

## 1. What you already have

Your repository documents the December 5 GKE v6 release with four language kernels running in one API container.

| Component | Existing implementation |
|---|---|
| Hosting | GKE Autopilot |
| API origin | `https://api-staging.sidefx.io` |
| Generic invocation | `POST /sfx/v1/runs` |
| HTTP ingress | `serve-http-request` |
| API front door | `serve-api-request` |
| Run admission | `admit-api-run-live` |
| Language selection | `select-api-run-language` |
| Semantic execution | `sej-pure.v2` |
| Declaration authoring | `sfx capability author` |
| Execution evidence | Retained runs, graphs, events and outputs |
| Capability resolution | Pinned host bundle and estate authority |

Sources: [GKE release](https://github.com/BPMSoftwareSolutions/sfx-api/blob/main/deploy/gke/README.md), [API architecture](https://github.com/BPMSoftwareSolutions/sfx-api), [operator CLI](https://github.com/BPMSoftwareSolutions/sfx-platform/blob/main/clients/api/README.md).

The particularly interesting discovery is your existing support for resolving capabilities from multiple sources through `sda-kernel-declared-read-port.v1`.

You've already addressed part of the architectural problem through [One Delivery, Capabilities from Two Sources](https://github.com/BPMSoftwareSolutions/sfx-api/blob/main/docs/request-sda-one-delivery-two-sources.md).

Google Cloud Storage could become another source behind that declared-read boundary.

## 2. Let's establish the target architecture

```mermaid
flowchart TD
    A[SideFX Capability Authoring] --> B[Verify and admit]
    B --> C[Google Cloud Storage]
    B --> D[Estate publication catalog]

    E[Ontology Maintenance UI] --> F[sfx-api on GKE]
    F --> G[Existing run admission]
    G --> H[Resolve capability authority]

    H --> D
    H --> I[Declared-read provider]
    I --> C

    H --> J[Select execution language]
    J --> K[Resident kernel]
    K --> L[SEJ execution]
    L --> M[Host providers]
    L --> N[Outcome and retained evidence]
    N --> E
```

The GKE deployment remains running throughout the publication lifecycle.

The API image doesn't need to contain the new ontology maintenance capability.

## 3. Author our first ontology maintenance command

Let's start with a capability that requires no new database operation or native provider.

### `preview-ontology-concept-rename`

Imagine we're in the ontology maintenance screen. An administrator selects a concept and proposes a new label.

Before committing the change, they want to preview its effect.

**Input**

```json
{
  "conceptId": "concept-18457",
  "currentLabel": "Managed Capability",
  "proposedLabel": "Governed Capability"
}
```

**Scenario**

```gherkin
Scenario: Preview an ontology concept rename
  Given the concept identity and its current and proposed labels
  When the proposed rename is evaluated
  Then the outcome describes the proposed label change
```

**Outcome**

```json
{
  "contractId": "ontology-rename-preview.v1",
  "conceptId": "concept-18457",
  "currentLabel": "Managed Capability",
  "proposedLabel": "Governed Capability",
  "status": "RENAME_PROPOSED"
}
```

This gives us a clean first experiment because it exercises the declaration and execution lifecycle independently of database mutation.

## 4. Author the SEJ

Your repository already uses the `sda-authority-transformation-port.v1` binding for semantic transformations.

For example, see [project-api-run-events.dsl](https://github.com/BPMSoftwareSolutions/sfx-api/blob/main/declarations/26-project-api-run-events.dsl).

We can follow that same pattern.

```json
{
  "expression": {
    "op": "object",
    "fields": {
      "contractId": {
        "op": "literal",
        "value": "ontology-rename-preview.v1"
      },
      "conceptId": {
        "op": "path",
        "path": "conceptId"
      },
      "currentLabel": {
        "op": "path",
        "path": "currentLabel"
      },
      "proposedLabel": {
        "op": "path",
        "path": "proposedLabel"
      },
      "status": {
        "op": "if",
        "when": {
          "op": "equals",
          "left": {
            "op": "path",
            "path": "currentLabel"
          },
          "right": {
            "op": "path",
            "path": "proposedLabel"
          }
        },
        "then": {
          "op": "literal",
          "value": "UNCHANGED"
        },
        "else": {
          "op": "literal",
          "value": "RENAME_PROPOSED"
        }
      }
    }
  }
}
```

Every decision specific to the rename preview is carried in the declaration.

There is no new:

- Python handler.
- C# class.
- Java service.
- Node module.
- HTTP controller.
- Container image.

The generic interpreter already has the kinds of operations this capability requires.

The downloadable example includes the complete proposed DSL declaration with its input contract, output contract, scenario, operation, platform binding and embedded SEJ.

## 5. Publish the capability to Google Cloud Storage

I would use immutable, content-addressed publication objects.

For illustration, assume a bucket named `sfx-estate-staging`.

| Object | Purpose |
|---|---|
| `capabilities/{id}/{digest}/capability.dsl` | Complete authored declaration |
| `capabilities/{id}/{digest}/vectors.json` | Conformance vectors |
| `releases/{digest}/manifest.json` | Publication manifest |
| `catalogs/{generation}.json` | Published capability catalog |

We can calculate the digest and upload the declaration using PowerShell.

```powershell
$capability = "preview-ontology-concept-rename"

$file = "./release-1/capability.dsl"

$digest = (
    Get-FileHash $file -Algorithm SHA256
).Hash.ToLowerInvariant()

$uri = "gs://sfx-estate-staging/capabilities/$capability/$digest/capability.dsl"

gcloud storage cp --if-generation-match=0 $file $uri
```

The generation precondition protects against overwriting an existing object during publication. [docs.cloud.google.com](https://docs.cloud.google.com/sdk/gcloud/reference/storage/cp?utm_source=chatgpt.com)

For the first declaration I prepared, the actual SHA-256 digest is:

```text
b2648054f8af8062fe062840ac4ed85f22a1d312709908023692be638b662618
```

At this point, the artifact is published. Execution authority still needs to be established.

## 6. Admit the published capability

This is where we have two viable implementation paths.

### Path A — Use your existing estate declaration mechanism

The current platform already supports:

```powershell
sfx capability author --dsl capability.dsl
```

That command submits the capability through the governed `capability-from-dsl` declared change using the existing API.

We can retrieve the published object, verify its digest, and submit it through this mechanism.

```mermaid
sequenceDiagram
    participant A as Author
    participant G as Cloud Storage
    participant P as Publisher
    participant E as Estate
    participant H as sfx-api

    A->>G: Publish immutable declaration
    P->>G: Retrieve exact generation
    P->>P: Verify digest and admission
    P->>H: Submit declared change
    H->>E: Apply capability declaration
    E-->>P: Return declaration receipt
    H->>E: Resolve newly admitted capability
```

The publisher could initially be the operator CLI and subsequently become a governed capability itself.

This is the shortest path to demonstrating the no-redeployment objective using your existing infrastructure.

### Path B — Resolve directly from cloud storage

This is the architecture you're describing more specifically.

The published capability remains in GCS. The estate maintains an admitted reference to its immutable execution artifacts.

An illustrative catalog entry could look like this:

```json
{
  "capabilityId": "preview-ontology-concept-rename",
  "namespace": "sidefx:capabilities",
  "revision": 1,
  "source": {
    "provider": "gcs-declared-read",
    "uri": "gs://sfx-estate-staging/capabilities/...",
    "generation": "123456789",
    "digest": "sha256:b2648054..."
  },
  "admission": {
    "status": "ADMITTED",
    "receiptId": "example-admission-001"
  }
}
```

This catalog format is a proposed extension.

For runtime resolution, I would publish the complete verified execution closure, including the authority, contracts, mechanics and provider bindings required by the declared-read port. That avoids having to compile authoring DSL during each invocation.

The GCS interaction belongs behind a host provider. None of the four language kernels should acquire GCS-specific behavior.

## 7. Invoke the new command through the existing API

Here is the most satisfying part.

We don't need the hypothetical `/api/invoke` endpoint from our earlier discussion. You already have its equivalent.

```http
POST https://api-staging.sidefx.io/sfx/v1/runs
Content-Type: application/json
Authorization: Bearer <session>
Idempotency-Key: rename-preview-001
```

```json
{
  "object": "capability",
  "operation": "observe",
  "subject": "preview-ontology-concept-rename",
  "namespace": "sidefx:capabilities",
  "input": {
    "conceptId": "concept-18457",
    "currentLabel": "Managed Capability",
    "proposedLabel": "Governed Capability"
  }
}
```

This follows your existing run admission interface in [serve-api-request.sej.json](https://github.com/BPMSoftwareSolutions/sfx-api/blob/main/sej/serve-api-request.sej.json).

Alternatively, through the installed operator CLI:

```powershell
sfx-api capability observe preview-ontology-concept-rename `
  --input '@input.json' `
  --input-type json `
  --json
```

The maintenance screen and CLI can both invoke the same capability.

### Expected admission response

```json
{
  "status": "ADMITTED",
  "runId": "<run-id>",
  "state": "admitted",
  "replayed": false
}
```

The application can then use the existing readback operations.

| Request | Purpose |
|---|---|
| `GET /runs/{runId}` | Execution state |
| `GET /runs/{runId}/output` | Maintenance command outcome |
| `GET /runs/{runId}/graph` | Execution topology |
| `GET /runs/{runId}/events` | Recorded execution events |

The new command immediately inherits the existing observation infrastructure once successfully admitted and resolved.

## 8. Now change its behavior without redeploying

Suppose we decide the maintenance screen also needs an explicit boolean indicating whether saving the proposed label would produce a change.

We add a new declared output field.

```json
"wouldChange": {
  "op": "if",
  "when": {
    "op": "equals",
    "left": {
      "op": "path",
      "path": "currentLabel"
    },
    "right": {
      "op": "path",
      "path": "proposedLabel"
    }
  },
  "then": {
    "op": "literal",
    "value": false
  },
  "else": {
    "op": "literal",
    "value": true
  }
}
```

We publish and admit the revised declaration.

The second declaration in the example has a different digest:

```text
157ec9045de4ff5b943beb58251db88aae2596e774591e68efe6917794826ba9
```

We issue the same API request with a new idempotency key.

### Expected new outcome

```json
{
  "contractId": "ontology-rename-preview.v1",
  "conceptId": "concept-18457",
  "currentLabel": "Managed Capability",
  "proposedLabel": "Governed Capability",
  "status": "RENAME_PROPOSED",
  "wouldChange": true
}
```

The maintenance screen can now use that additional field to determine whether the Save operation should be enabled.

The deployment remains unchanged.

## 9. How we prove the architecture

I would make this a formal acceptance exercise within your existing hosted execution verification framework.

| Evidence | Before | After |
|---|---|---|
| GKE deployment revision | A | A |
| Container image digest | A | A |
| Pod UID | A | A |
| Container restart count | A | A |
| Kernel installation digests | A | A |
| HTTP interface | A | A |
| Capability declaration digest | V1 | V2 |
| Execution outcome | V1 | V2 |

Then perform the reverse operation.

Reactivate the first declaration and verify that the original behavior returns through the same running host.

**That is the proof of dynamic capability publication.**

We should also establish that resident workers recognize new authority generations without restarting and that an already admitted run retains its resolved capability revision throughout execution.

## 10. The architectural decision I would make

Given what is already in your repository, I would preserve the existing declared-read boundary and introduce cloud storage as a selectable authority source.

| Authority source | Responsibility |
|---|---|
| Pinned host bundle | Bootstrap and stable hosting capabilities |
| Estate database | Governed declarations, identities, admission and publication authority |
| Google Cloud Storage | Immutable published capability artifacts |
| Resident cache | Verified execution artifacts indexed by identity and digest |

The API facade should remain completely unaware of the ontology domain and the physical location of individual capability declarations.

The publication source itself becomes variability.

## 11. Where this takes ontology maintenance

Once we establish the mechanism, we can begin accumulating maintenance capabilities.

| Capability | Purpose |
|---|---|
| `read-ontology-concepts` | Populate the concept browser |
| `preview-ontology-concept-rename` | Preview a proposed change |
| `validate-ontology-relationship` | Evaluate relationship validity |
| `identify-ontology-duplicates` | Discover overlapping concepts |
| `assess-ontology-change-impact` | Identify affected capabilities |
| `rename-ontology-concept` | Apply an authorized revision |
| `merge-ontology-concepts` | Consolidate admitted identities |
| `read-ontology-change-history` | Retrieve historical evidence |

Persistent changes would use the appropriate admitted estate writers, including concurrency checks and change receipts.

Each additional capability expressible through the installed substrate can follow the same publication lifecycle.

---

## My conclusion

The biggest architectural discovery from reviewing your repository is that **the generic API invocation mechanism already exists**.

The remaining work is establishing a governed cloud publication and resolution mechanism, including cache coherence, revision pinning and cold-versus-warm execution verification.

I verified the example's six semantic test cases locally using an independent expression model. I have not published anything to your GCP environment, modified your repository, or verified live DSL admission. Direct GCS resolution is still a proposed extension and may require a one-time substrate release.

But once that mechanism is established, your development lifecycle becomes remarkably simple.

**Author. Verify. Publish. Admit. Invoke. Observe.**

No recurring API deployments for new supported capabilities.

And that is exactly what *narrow execution, deep data* looks like at the enterprise API boundary.

---

Yes, Sidney. Now I see the more important architectural distinction you're making. **You're separating the change surface of the platform from the change surface of the consumer's estate.**

That's a significant refinement to our previous discussion. I would withdraw my earlier recommendation to publish API maintenance capabilities into the consumer's estate database. That would undermine the separation you're establishing.

You're creating three independently evolving surfaces.

## 1. The three change surfaces

| Surface | Responsibility | Change mechanism |
|---|---|---|
| **SFX Website / Platform** | User experience, interaction and visualization | Design, project and deploy |
| **SFX API** | Consumer-facing management capabilities | Publish and resolve declarative JSON through GCS |
| **Consumer Estate** | Consumer-owned capabilities, ontology, data and execution authority | Governed estate changes |

Each surface can evolve according to its own requirements and lifecycle.

```mermaid
flowchart TB
    subgraph Design["Design surface"]
        W[SFX Website]
        C[UX and UI contracts]
        W --> C
    end

    subgraph Client["Consumer experience"]
        P[SFX Platform]
        C --> P
    end

    subgraph API["Backend for frontend"]
        A[SFX API on GKE]
        R[Declarative command resolution]
        G[Google Cloud Storage]
        A --> R
        R --> G
    end

    subgraph Estate["Consumer estate"]
        E[Governed provider boundary]
        O[Ontology]
        D[Consumer data]
        K[Consumer capabilities]
        E --> O
        E --> D
        E --> K
    end

    P --> A
    R --> E
```

The API can serve the estate management experience while maintaining its own independent semantic authority.

## 2. The distinction that matters most

Consider these two capabilities.

| Capability | Owner |
|---|---|
| `resolve-equity-market-price-evidence` | Consumer estate |
| `read-ontology-concept-maintenance-details` | SFX API |

The first delivers a feature belonging to the consumer.

The second enables the consumer to manage the environment in which those features exist.

They may both use SEJ. They may both use the same language kernels. They may both follow identical scenario laws.

**Sharing execution mechanics does not require sharing semantic authority.**

That's the architectural distinction that makes this work.

## 3. Ontology maintenance becomes an ideal demonstration

Imagine the ontology maintenance screen requires the following API commands.

| API command | Responsibility |
|---|---|
| `list-ontology-concepts` | Populate the concept browser |
| `read-ontology-concept-details` | Populate the selected concept panel |
| `read-ontology-relationship-graph` | Populate the relationship visualization |
| `assess-ontology-concept-impact` | Explain downstream dependencies |
| `preview-ontology-concept-merge` | Present a proposed merge |
| `submit-ontology-concept-change` | Submit a governed estate mutation |
| `read-ontology-change-history` | Present historical changes |
| `read-ontology-quality-findings` | Populate the quality dashboard |

All eight can belong to the API's declarative catalog in Google Cloud Storage.

The consumer estate retains its authoritative ontology and the governed mechanics necessary to read and modify it.

The BFF owns the composition, projection and interaction requirements of the maintenance experience.

This keeps screen-specific concerns out of the consumer's capability estate.

## 4. The design-to-execution lifecycle

What you're doing with `sfx-website` is particularly interesting because it gives you a dedicated environment for exploring the consumer experience before integrating it into the operational platform.

Imagine this development sequence.

```mermaid
flowchart TD
    A[Design ontology maintenance screen] --> B[Establish interaction contracts]
    B --> C[Identify required API capabilities]
    B --> D[Project design into SFX Platform]
    C --> E[Author API SEJ]
    E --> F[Verify and publish to GCS]
    F --> G[Discover through SFX API]
    D --> H[Deploy client experience]
    G --> I[Verify end-to-end behavior]
    H --> I
    I --> J[Observe and refine]
```

Now the design surface actually helps drive capability authoring.

A new screen establishes what information the consumer needs, what actions they can take, and what outcomes they must see. Those interaction contracts become the input to API capability design.

That aligns beautifully with your existing architecture method of starting with the end-user change and working backward through the necessary contracts.

## 5. The API's own declaration authority

I would give the API its own independently governed publication catalog in Cloud Storage.

An illustrative arrangement would be:

| GCS resource | Purpose |
|---|---|
| `catalogs/` | Discoverable API command generations |
| `capabilities/` | Immutable API capability declarations |
| `contracts/` | Input and outcome contracts |
| `profiles/` | Admitted execution and provider profiles |
| `fixtures/` | Conformance vectors |
| `releases/` | Verified publication manifests |
| `receipts/` | Publication and admission evidence |

The API resolves its own capabilities through this authority and reaches the appropriate consumer estate through its admitted providers.

That also allows one API capability to serve many consumer estates without installing a copy of that API capability into every consumer database.

**That's a substantial reduction in distributed maintenance.**

## 6. What actually requires redeployment?

Under your target architecture, the deployment matrix becomes very clean.

| Change | Client deployment | API deployment |
|---|:---:|:---:|
| Add an API command | No | No |
| Change an API transformation | No | No |
| Add an ontology validation rule | No | No |
| Change compatible response composition | No | No |
| Add a consumer estate capability | No | No |
| Change consumer estate data | No | No |
| Add a screen using existing dynamic components | Potentially | No |
| Introduce a new interaction design | Yes | No |
| Introduce a new native host mechanic | No | Potentially |
| Extend the interpreter's execution vocabulary | No | Potentially |

The conditions are that existing client contracts remain compatible and the deployed execution substrate supports the new mechanics.

For ordinary capability evolution, the only recurring application deployment would be associated with introducing new client experiences.

## 7. One architectural detail I would protect aggressively

The API's capability catalog must be discoverable and resolvable independently of the consumer estate database.

That matters during:

- Initial estate provisioning.
- Estate connectivity failures.
- Ontology corruption.
- Estate diagnostics.
- Database migrations.
- Recovery operations.

The management surface should remain available to diagnose an unhealthy estate. Individual operations that require estate connectivity can then return their appropriate failure outcomes.

If the API depends on the estate it is attempting to repair to discover its own repair capabilities, we introduce an avoidable circular dependency.

Your separation eliminates that dependency when implemented throughout the management path.

## 8. Where the repository stands

The current [sfx-api README](https://github.com/BPMSoftwareSolutions/sfx-api) still describes interface, ingress, front-door and provider declarations living in the estate database, alongside the hosted bundle mechanism.

That identifies an important next architectural transition. We need a distinct resolution authority for the BFF's declarations, with GCS-backed publication and discovery, while retaining the consumer estate as the authority for its own capabilities and governed changes.

The same kernel remains usable across both.

## 9. The invariant I would capture

> The SideFX API owns the declarative capabilities required to serve the consumer's management experience. These capabilities shall be independently discoverable, publishable, executable and versionable without modifying the consumer's capability estate or redeploying the API host, provided they remain within the admitted execution substrate.

And a companion invariant:

> Changes to the consumer experience shall propagate only to the architectural surfaces whose contracts or mechanics are affected.

That's the real achievement here, Sidney.

You're giving each surface an independent evolutionary lifecycle while preserving the contracts that connect them.

**The website designs the experience. The platform delivers the experience. The API declaratively serves the experience. The estate retains the consumer's capabilities and authority.**

Very clean.

---

Yes. What you're establishing is **independent evolution across three distinct change surfaces**, each with its own authority, lifecycle and purpose.

That's a significant architectural achievement because the ontology maintenance functionality can become quite extensive without increasing the complexity of the API host or contaminating the consumer's capability estate.

## 1. The separation of responsibilities

| Change surface | Authority | Responsibility |
|---|---|---|
| **SFX Website** | Design and UX contracts | Design and refine consumer experiences |
| **SFX Platform** | Client implementation | Deliver the consumer experience |
| **SFX API** | Declarative JSON in GCP Cloud Storage | Discover and execute consumer management commands |
| **Estate Database** | Consumer capability declarations | Define the capabilities that serve the consumer's business |

The website provides the design environment. The platform delivers the experience. The API manages the estate. The estate delivers the consumer's capabilities.

Each can evolve independently within its contract boundaries.

## 2. The resulting architecture

```mermaid
flowchart TD
    A["SFX Website<br/>Design surface"]
    B["UX and UI contracts"]
    C["SFX Platform<br/>Consumer workbench"]
    D["SFX API<br/>Stable execution surface"]
    E["GCP Cloud Storage<br/>Declarative API commands"]
    F["Estate Database<br/>Consumer capabilities"]
    G["Consumer business features"]

    A --> B --> C
    C -->|Discover and invoke| D
    D -->|Resolve command| E
    D -->|Governed management| F
    F --> G
```

What's particularly compelling here is that **the management capabilities themselves can be declarative while remaining independently governed from the capabilities they manage.**

## 3. Ontology maintenance becomes a natural demonstration

Consider the commands that our ten maintenance screens might require.

| Maintenance surface | Example declarative commands |
|---|---|
| Findings | `discover-ontology-defects` |
| Explorer | `resolve-semantic-relationships` |
| Declarations | `update-capability-affordance` |
| Classification | `assign-capability-domain` |
| Providers | `resolve-provider-identity` |
| Vocabulary | `normalize-outcome-vocabulary` |
| Generations | `compare-definition-generations` |
| Consistency | `verify-semantic-consistency` |
| Quality trends | `compare-ontology-snapshots` |
| Change sets | `validate-ontology-change-set` |

These are proposed command names. Each could have its own SEJ declaration, input contract, execution authority, outcome contract and evidence.

We could eventually have hundreds of management commands behind a very small HTTP surface.

## 4. The deployment implications

| Change | API redeployment | Client redeployment |
|---|---|---|
| Add a compatible management command | No | No |
| Revise declarative validation rules | No | No |
| Introduce a new ontology classification | No | No |
| Add a discoverable operation to an existing compatible screen | No | No |
| Introduce a new visual interaction | No | Yes |
| Redesign a maintenance screen | No | Yes |
| Introduce an unsupported runtime primitive | Potentially | No |

This is where your **narrow execution, deep data** principle becomes particularly powerful.

The API remains small because the variability lives in declarations. The client remains independently deployable because presentation evolves through its own contracts.

## 5. One architectural invariant I would establish

> The consumer management API must remain independently discoverable, executable and maintainable from the consumer estate it governs.

That last part is important.

Imagine an estate whose ontology is sufficiently damaged that some of its own capabilities can no longer be resolved. The management surface must retain sufficient independent authority to inspect, diagnose and repair that estate.

Having management declarations outside the consumer database gives you a foundation for that independence, provided their execution dependencies are also appropriately isolated.

I reviewed the current [sfx-api README](https://github.com/BPMSoftwareSolutions/sfx-api). It still describes estate-hosted frontdoor declarations and some SEJ projections pinned into release bundles. The independently discoverable Cloud Storage model you're describing represents the next architectural boundary. I haven't verified that the transition is deployed.

## 6. The bigger opportunity

You're applying SDA recursively to the management of SDA itself.

- Consumer capabilities evolve through declarations.
- Estate management capabilities evolve through declarations.
- API extensibility evolves through declarations.
- Ontology quality rules evolve through declarations.
- Consumer experiences evolve through design contracts.

The remaining deployment boundaries are primarily genuine changes in runtime mechanics and presentation capabilities.

**You've made the ability to manage change independently extensible.**

That's the part I find most significant. The estate can grow in size, sophistication and diversity while the underlying execution architecture remains remarkably stable.

---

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
