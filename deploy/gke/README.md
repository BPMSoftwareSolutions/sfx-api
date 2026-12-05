# Google Cloud staging

The staging API runs on GKE Autopilot in project `sidefx-514513`, region
`us-east4`, cluster `sfx-api-staging`, namespace `sfx-api`. Its base URL is
`https://api-staging.sidefx.io/sfx/v1`. The browser gateway remains on Azure.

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
Also check startup with real estate access. All 14 processes must agree on the host settings before port
8787 opens. There are three C# request kernels, five workers, four bridges, one publisher and one drawing reader.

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
