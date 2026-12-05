# Google Cloud staging

The staging API runs on GKE Autopilot in project `sidefx-514513`, region
`us-east4`, cluster `sfx-api-staging`, namespace `sfx-api`. Its base URL is
`https://api-staging.sidefx.io/sfx/v1`. The browser gateway remains on Azure.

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
The GKE Dockerfile derives a separate image from that copy. It binds the v5
profile, probe plan, receipt schemas, discovery text and bundle pins to GCP.
Build from this directory. After pushing, update both image references and
`SFX_API_IMAGE_DIGEST` in the manifest to the new registry digest.

## Authenticated acceptance

The original installed v5 verifier pins Azure in its generated validators.
Use a separate copy for GCP. Run the following from this directory in PowerShell,
setting `$source` to the installed v5 directory containing `hosted-validators.cjs`
and `$client` to a new directory. The verifier uses the existing OS session.
The digest below is for the reviewed GCP profile in this release.

```powershell
$origin = 'https://api-staging.sidefx.io'
py profile.py client $source $client ac325e15e1d13dfdfc5e676f1b34c8172bcfbb86c6c46882f9226a0c91df1eb6
sfx-api login --endpoint $origin
node "$client/sfx-api.mjs" capability observe accept-hosted-execution-profile --input '{}' --input-type json --json --auth user --endpoint $origin
```

Keep the delivery proof and readback. If transport fails after dispatch, recover
the retained attempt by ID before considering another invocation.
On 2026-12-05 attempt `0b5e483b-9e32-4b69-bb38-6b60a908134e` passed T1–T7
and produced a verified FULFILLED delivery proof. Its image digest matches
the deployed application container.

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
