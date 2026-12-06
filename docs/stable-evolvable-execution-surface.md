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