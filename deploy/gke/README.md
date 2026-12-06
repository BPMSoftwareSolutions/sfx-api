# Google Cloud staging

The staging API runs on GKE Autopilot in project `sidefx-514513`, region
`us-east4`, cluster `sfx-api-staging`, namespace `sfx-api`. Its base URL is
`https://api-staging.sidefx.io/sfx/v1`. The browser gateway remains on Azure.

## Host catalog

Deployment revision 6 uses image
`sha256:c9c1a214f660799df624aec6eaf6e893cedbbcd4ecf324f246a12c3ee4532fe6`.
It is revision 5's base with four C# request kernels, and the Pod requests
4 vCPU. Its hosted profile is
`sha256:2cf5a7fd234b8a7e9dd7e01158df27935446714c98db2894f8ed8ad95c997ecf`,
its deployed host files digest is
`sha256:962cdbdf2dee66d4abeca3392e6191a9e53938474e66aa551533a6ba891e9aa2`,
and its bootstrap pin is
`sha256-base64:h/0QqNQ356wDyT6dSJfWshufx0Ehwp4/zd3IZ148mfE=`.
Its release record is
`docs/sla/ledger/2026-12-06-release-integrity-c9c1a214.json`. Attempt
`85b33e2d-0c55-4fe0-950c-7c406775e049` is `ACCEPTED`, with T1 through T9
`PASSED`. T7 began 124 s into the 170 s budget, and its last run ended at
149 s.

Deployment revision 5 used image
`sha256:67b2d25a1c2fc9492baaa5cc4fe572604a658301a09286e8de16750fd4c724c0`,
built from 5a2bf19, with hosted profile
`sha256:16d6e6338e496001bae7fd7a0a7526055408ec55abc5c617a7e5dad1802fca15`.
The deployed host files digest is
`sha256:155c53bcea8fd5c61a00244cba696c614584088eed84ef11f68cf60e42a21bac`.
The bootstrap manifest pin is
`sha256-base64:5lm93ZF4suIuTsL0WMMGRAQwYfTb9A0rmV8eEzuygtw=`.
Its release record is
`docs/sla/ledger/2026-12-06-release-integrity-67b2d25a.json`.
Revision 5 moved publication policy and the evolution proof into declared
graphs. The declared publisher then published catalog
`sha256:574932688a5267b0500825b898fb08abdd92c7de97f4d4b2e6d28a916852e79b`,
generation 6, through read `2c66dfdd-b765-5c14-5a69-5630e26e0491`,
publish `174dda82-b1f3-968e-a7c2-72667f048f3d` and activation
`e579bae2-7342-1570-7a60-af132b1579c5`.
The pointer moved from object generation `1796525025004528` to
`1796530920140471`. The facts capture of each of those three runs reached
its 55 s bound (`KERNEL_TIMEOUT`), so their facts are not in the estate.

Deployment revision 4 used image
`sha256:a07f66a0eb35b90f3aa05dafd6bbbd0ee4ef2dbc7b0a9a2df73ac580a9cb8990`,
host files `sha256:a824789488951cd64024dc8fa53afa0da9502a3b9e39df5684506a67533d89de`
and bootstrap pin `sha256-base64:PIunGh0mGrMIEM5TuBsmfSkndim226LzCdnHqRMa/w8=`.
Deployment revision 3 is the preceding image described under v6 below.

Build all four kernels from the same commit on SDA's `codex/catalog-release`
branch. It extends the estate reader deployed in v6. The image contains the
request, session, run, recovery and hosted acceptance machinery. The image
builder writes the initial content and estate-scope publication beside the
build directory as `<destination>-catalog.json`. Keep that input with the
release. An empty catalog cannot serve those 18 routes.

Each resident kernel reads `active.json` in
`gs://sidefx-514513-sfx-api-staging-catalog` through the `catalog-reader`
Kubernetes service account. Documents live under
`documents/sha256/<hex>.json`. The revision on an admitted run combines
the catalog generation and manifest digest. A queued run can resolve that
immutable revision after a later activation. Retain old documents.

The per-kernel refresh interval is 10 seconds and the transient failure
limit is 60 seconds. Both are provisional. Thirty successful authenticated
pointer reads from a staging check Pod had median 42 ms, p95 86 ms and
maximum 89 ms. These measurements cover one object read. A cold selection
also verifies the catalog and its documents.

Only the configured operator can use `publish-host-capabilities` and
`verify-capability-evolution`. Admission refuses anyone else with 422
`HOST_CATALOG_OPERATOR_REQUIRED`, and both declarations check again. Every
rule of publication and of the evolution proof is in their declared graphs
(`tools/catalog_declarations.py`). Their C# providers only read and write
the store, report facts, decode traces and run a contained host invocation.
The
writer opens `sfx-api-staging-catalog-publisher` in the separate
`host-catalog-vault` on the home claim. Its bucket permissions cover
creating and reading immutable documents and conditionally replacing the
pointer. Keep the claim, vault key record and login keyring together.

Use the signed-in source client with a JSON file for each operation.

```powershell
$client = 'C:/lab/repos/sfx-platform/clients/api/sfx-api.mjs'
$origin = 'https://api-staging.sidefx.io'
node $client capability observe publish-host-capabilities --input '@command.json' --input-type json --auth user --endpoint $origin
```

1. Send `{"operation":"read"}` and record the current digest and pointer generation.
2. Publish a complete catalog with `operation` set to `publish`, the observed
   `previousCatalogDigest`, all retained `capabilities` and all retained
   `operations`. Each capability supplies a SEJ `document` and a `fixtures`
   array of input and expected outcome pairs. The generated initial catalog
   is a starting point for first setup. Preserve subsequent publications.
3. Send `{"operation":"activate","candidateDigest":"sha256:…"}` with the
   returned digest. Check for `ACTIVATED` and a changed pointer generation.
   A completed operator run can carry a refusal. Read its failures before
   retrying. Reconcile concurrent changes against the current catalog.
4. To roll back, send `rollback` with the earlier digest. To retire a
   capability, publish and activate a complete catalog omitting that
   capability and its routes.

The preview documents and expected outcomes are in `catalog/preview`.
For a same-instance proof, retain each activation and invocation run ID.
Run `verify-capability-evolution` before replacing the Pod. Its input names
`capabilityId`, `hostFilesDigest`, `bootstrapPin` and ordered `steps`.
Each step supplies `activationRunId` and `catalogDigest`. An invocation
step also supplies `invocationRunId`, `input` and `expected`. A retirement
step has no invocation. The verifier reads the catalog the step activated
and runs the capability's admission selection under that revision itself,
which must answer `CAPABILITY_NOT_DECLARED`. Include another invocation if
the first two ran on different workers.

### Release checks

On revision 5, attempt `ded057f4-e71f-4760-acc5-30ab2a5a4d78` is
`ACCEPTED`: T1 through T9 `PASSED` and its delivery proof `FULFILLED`
(`docs/gke-staging-2026-12-06`). Two earlier attempts on revision 5 ran
while the Pod was still busy with the three operator runs. Attempt
`e8ac00bb-164c-4a5f-b92d-0a1614184b2a` returned `REJECTED`, with T7
`ACCEPTANCE_BUDGET_EXHAUSTED`, and attempt
`0de6c8d9-8586-4c4f-bfcf-9bb0f740a85a` returned
`ACCEPTANCE_CLIENT_FAILED` 503. Even on a quiet Pod, T7 began 138 s into
the 170 s budget and its last run ended at 163 s. Run completion, traces,
facts capture and session rechecks all wait on the one drawing reader's
kernel.

On revision 4, the public hosted execution acceptance receipt for attempt
`9a128163-8f3c-4c4f-8d29-7e8f2cd9901d` is `ACCEPTED`. T1 through T9
each returned `PASSED`. The client verified delivery for run
`91bf1913-91e3-2586-a464-0b52af9dc3ca`. This retry followed an earlier
`ACCEPTANCE_CLIENT_FAILED` during the catalog exercise. Read the receipt
with an authenticated GET to
`/sfx/v1/hosted-execution/acceptance/9a128163-8f3c-4c4f-8d29-7e8f2cd9901d`.

The release uses SDA `29a2e01c36a2289e4b5e52cfa3c56f37b2708d07`.
The isolated GKE checks ran the first preview revision, the second and
the first again in one process per language. C#, Node, Python and Java
each returned all three expected outputs and execution pins. To repeat
that check, run `tools/tests/verify-catalog-kernels.py` in the installed
host environment with the unlocked vault and the fixture array on stdin.

The initial catalog carries the 17 content operations and the estate-scope
operation. Its declarations compile at activation. Their generated fixture
arrays are empty. Check the authenticated content API and a published
website asset after activation. During the isolated check, activating the
catalog made the content sites route available on the same Pod. The public
asset matched the v6 response byte for byte. A deliberately incorrect
preview fixture produced `HOST_CATALOG_FIXTURE_FAILED` and the pointer
stayed at object generation `1796523317114858`.

On a cold start the facade admits two kernels at a time. Two attempts to
start all of them concurrently against the populated catalog produced SQL
connection failures. The deployment uses Recreate and needs time for the
home volume to attach, every kernel to answer and the load balancer to
mark the backend healthy.

### Staging evolution proof on 2026-12-05

Verifier run `fd225889-d204-0dee-1b9b-ae00aca87054` returned `HELD` for
all six properties on facade instance `fe22481f-c886-41a3-ac90-ee8192caf162`.
Use the operator session to read the retained receipt.

```powershell
node $client run fd225889-d204-0dee-1b9b-ae00aca87054 --events --auth user --endpoint $origin
```

| Step | Activation run | Invocation or refusal |
| --- | --- | --- |
| Add preview | `dc6dc2f3-8a23-6dd4-00cc-e506dff14487` | `cb74e814-12aa-c17a-479e-975f981f3fa7` |
| Revise | `c8508fb1-eb1c-44b5-0e4a-1b9ed2437858` | `4746ec45-8c37-1cae-bc7a-d5a87098cd6c`, then `a9802c43-bee7-9d92-e5c5-35fc136cc69f` |
| Roll back | `27b212b7-450f-7df1-2449-50ff02a8d30c` | `b80bc648-b00a-a01c-df94-7c3e636953e7` |
| Retire | `ca23e9a8-db2e-6b79-afdc-20110dd63d8d` | HTTP 422, `CAPABILITY_NOT_DECLARED` |

Worker 189 returned the original result, then the revision with
`wouldChange: true`, then the original result again. Separate resident
processes in the staging Pod followed both live pointer changes in each of
the four languages and successfully executed the explicit revision 2 pin
after rollback. This exercised delayed delivery by supplying its pin
directly. The public verifier checked the admission and terminal execution
authorities of the cited runs.

The verifier completed and retained its trace, but the subsequent estate
activity capture exceeded the normal 55-second kernel deadline. For this
run we checked the four retained chunk hashes and cursor sequence, then
replayed the 1,422 events preceding `run.exited` through
`capture-estate-live-observation-facts` in an isolated kernel with a
longer deadline. It inserted 92 facts with zero conflicts or duplicates.
The authenticated provenance reader returned four entries for the run.
Large traces can still exceed the deployed capture deadline.

The final catalog digest was
`sha256:1c498f8f74ee3eb12db88373ac5627bc411ba4bf0a0df2358eb86ac2d91dbea0`
at pointer object generation `1796525025004528`. Its 18 document digests
and operations matched the initial publication. Use the full revision
when comparing runs. Two branches after a rollback can have the same
numeric generation.

## Verified v6 release

On 2026-12-05 the single staging Pod switched to SDA
`f610728a1ddfb80e9f16f9f58bd9c3d82382cff0` in image
`sha256:8725e1266df93525753f15c3b1df4382f4a03f981ca1cae246b27c9cea45f5da`.
The authenticated profile digest is
`sha256:8186d74d53b4fb91b78aed146ad9274cb1f7b9d297c4f4599e4edd16c61f2012`.

T1 through T9 passed locally and at the public origin. Staging attempt
`e8ff9f47-cb21-4314-be84-e61b173667a1` returned an ACCEPTED v2 receipt.
The client compared its bytes with retained readback and produced a FULFILLED proof.
Use the matching source client below with `read-hosted-execution-acceptance` and
`{"attemptId":"e8ff9f47-cb21-4314-be84-e61b173667a1"}` to retrieve the record.
The v5 record also verified after replacement.

| Hosted execution | Staging run ID |
| --- | --- |
| C# | `d7a2d8d4-b045-fd5d-bdc2-22c5889ddcf1` |
| Node | `55d49f02-be35-6cb9-149b-a4a6ffd61e05` |
| Python | `96205609-82fc-fd52-f09e-614c500bc777` |
| Java | `6539448a-3f1d-35e8-c9aa-308078c2fede` |
| Node calling Python | `6372accb-da68-bc8f-22cc-e937d471ceec` |

The estate retained admission and return facts for every row, including both sides of the crossing.
In a separate check, fresh processes using the installed worker commands inside the local container
and staging Pod all resolved `count-declared-capabilities` with document digest
`sha256:6dace374fafb7655879fb0298948268c76c344bce87e6a87c47feb281087cb16`.
All eight normalized results matched. These checks do not establish capacity under sustained load.

For rollback, verify the desired revision in deployment history before undoing the rollout.
Revision 2 at cutover used v5 image
`sha256:8e995d84df37b95246b60f76300a525e0035ff366f7e154dd5671b8ab49e85f2`.
Restore both image references, the image digest setting and the matching environment together.
Recreate interrupts service while the Pod restarts. Keep the home claim.

## Apply and check

Use an isolated kubeconfig for this cluster. The manifest assumes the namespace,
the `vault` Secret, the reserved global address `sfx-api-staging-ingress`,
and the private network with Cloud NAT already exist.

```sh
gcloud container clusters get-credentials sfx-api-staging --region us-east4 --project sidefx-514513
kubectl apply -f deploy/gke/staging.yaml
kubectl -n sfx-api rollout status deployment/sfx-api
kubectl -n sfx-api get pvc,ingress,managedcertificate
curl -i https://api-staging.sidefx.io/sfx/v1/session
curl -i https://api-staging.sidefx.io/sfx/v1/nope
```

Expect a trusted certificate, then 401 `CALLER_REQUIRED` and 404
`OPERATION_NOT_DECLARED`, respectively. The load balancer probes a separate
listener on port 8081 that checks the API socket. These checks do not establish
authenticated acceptance. DNS points to `34.111.46.109`. Azure SQL allows
the NAT address `136.70.73.181`.

The initial Azure image digest was
`sha256:b5ac4438fc0e22dbaf75fd247baee0d3c32cd45927d1cd4e493082170949e04f`.
The registry copy changed the manifest digest. Both images have config digest
`sha256:ef8eb167effe2a3339d632fb0baa1f98cc4d083a843de2e4e14aa454b9d34c1f`.
The original GKE build derived a separate image from that copy. It bound the v5
profile, probe plan, receipt schemas, discovery text and bundle pins to GCP.
Build from this directory. After pushing, update both image references and
`SFX_API_IMAGE_DIGEST` in the manifest to the new registry digest.

## Authenticated acceptance

Use the matching sfx-platform checkout's `clients/api/sfx-api.mjs` with the existing operator login.
The client verifies discovery bytes against the authenticated origin, compares every advertised
kernel digest and checks the returned receipt against an independent readback. It also recognizes
the pinned historical GKE v5 receipt for attempt `0b5e483b-9e32-4b69-bb38-6b60a908134e`.

```powershell
$origin = 'https://api-staging.sidefx.io'
$client = 'C:/lab/repos/sfx-platform/clients/api/sfx-api.mjs'
node $client capability observe accept-hosted-execution-profile --input '{}' --input-type json --json --auth user --endpoint $origin
```

Require an ACCEPTED receipt and FULFILLED delivery proof. Compare the image digest with the running
Pod and keep discovery, receipt, readback and proof together. A failed or uncertain attempt has its
own identity. Read it back before starting another.

## Building and verifying the four-language image

Pass `BASE` explicitly. The Dockerfile default is the historical C# base.
Build the [full Linux image](../../README.md#build-the-four-kernel-image-locally) first. From this directory,
use that image as the base to test the GKE origin and the common bundle pin in all four provider authorities.

```sh
docker build --build-arg BASE=sfx-api:four-kernel-local -t sfx-api:gke-four-candidate .
```

Run [local language acceptance](../../README.md#run-local-language-acceptance) with the candidate tag.
It covers the four language-specific providers and the Node-to-Python crossing using fixture estate rows.
Also check startup with real estate access. All 15 processes must agree on the host settings before port
8787 opens. There are four C# request kernels, five workers, four bridges, one publisher and one drawing reader.
The Pod requests 4 vCPU and 8 GiB.

The API container reads the `vault` Secret through `envFrom`. With
`SFX_JAVA_ESTATE_FROM_VAULT=1`, the facade uses the installed Python credential resolver after
the keyring opens. It passes the released estate connection only to Java workers and bridges.
Leave `SFX_ESTATE_CONNECTION_STRING` unset in this mode. The health sidecar needs no credentials.

The GKE build derives v6 discovery from the four install manifests and declared queue limits.
T3 checks refusal at admission, T8 checks each exclusive provider and T9 checks the paired
Node-to-Python events. The historical v5 readback stays available. This release keeps the serving
three-step run-state read. The experimental timing projection assumes a nested call preserves
the caller's fields, which this SDA revision does not do.

For the separate estate resolution check run `tools/tests/verify-resident-resolution.py` inside the
image as the runtime user with the unlocked session bus and the same Java source setting. It requires
completed provider testimony in every language and matching results for the estate document
`count-declared-capabilities`. The fixture check alone cannot establish those results.

Match the four T8 run IDs and the T9 run ID to admission and return rows in
`model.execution_fact`. The crossing must retain both the outer and nested executions.
Compare each T8 artifact digest to the resolution output. Check the registry manifest
against the Pod image ID and the manifest config digest against the tested local image ID.
Read the historical attempt again after replacement to verify persistence on the home claim.

## Vault and cutover

Keep one replica. The regional disk holds the writable vault under
`/home/sjones/.local/share/sfx/vault/vault.json`. The initial disk has reclaim
policy `Retain`. Check that policy again if replacing the volume. Back up the
latest sealed file before any migration.

The pod reads a Kubernetes Secret. Secret Manager holds copies of the three
original Key Vault values under their Azure names. Rotation is manual. The
Kubernetes values are `SFX_CREDENTIAL_VAULT_KEY`,
`SFX_CREDENTIAL_VAULT_KEY_RECORD_B64` and `SFX_CREDENTIAL_VAULT_B64`. The
last value seeds an empty disk from the current sealed App Service file.
Changing it does not overwrite an existing vault. Keep secret values out of
manifests, logs and shell history.

Before switching consumers, run authenticated hosted acceptance, pause vault
writes, compare both sealed files again and reconcile any changes. Verify the
result on disk and refresh the recovery copy. Record the origin and effective
time in the SLA when consumers move. Keep Azure available for rollback and
reconcile any later GKE vault writes before reverting.
