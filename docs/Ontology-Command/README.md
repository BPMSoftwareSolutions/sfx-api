# Preview an ontology rename on an unchanged GKE host

This is a proposed staging exercise for sfx-api at 2ef8dbf. It uses the existing runs route and estate authoring path. No deployment, upload, declaration or invocation was performed. The two DSL files follow declarations/26-project-api-run-events.dsl. Each embeds its readable binding.sej.json as the config line. Publish the DSL as one complete unit. The loose JSON is for inspection. Editing it alone does not update the DSL. The sample concept is synthetic.

Each release has three expected vectors. Local checks compared the embedded and readable expressions and evaluated the six cases with a small independent model. Live DSL admission, permissions, cache visibility and kernel parity remain to be proven. This preview trusts supplied labels and performs no database lookup or ontology write. Authoring does change the estate. Use an authorized staging scope and check the target identity is available before first publication. Release 2 revises that same identity.

## Publish and activate from PowerShell 7

Use a pre-existing staging bucket, an authenticated Google Cloud CLI and the installed SideFX clients from sfx-platform. Run from this directory. Substitute the bucket name and confirm the selected SideFX identity and endpoint before authoring. Record the deployment revision, Pod UID, image ID and restart count before and after the exercise.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true  # PowerShell 7.3+
$bucket = 'YOUR-STAGING-BUCKET'
$release = 'release-1'
$source = Join-Path $release 'capability.dsl'
$hash = (Get-FileHash $source -Algorithm SHA256).Hash.ToLowerInvariant()
$uri = "gs://$bucket/capabilities/preview-ontology-concept-rename/$hash/capability.dsl"
gcloud storage cp --if-generation-match=0 $source $uri
$generation = gcloud storage objects describe $uri --format='value(generation)'
if (!$generation) { throw 'No object generation' }
$file = Join-Path ([IO.Path]::GetTempPath()) "$hash.dsl"
gcloud storage cp "${uri}#$generation" $file
if ((Get-FileHash $file -Algorithm SHA256).Hash.ToLowerInvariant() -ne $hash) { throw 'Digest mismatch' }
sfx-api whoami --json
# Confirm https://api-staging.sidefx.io and the authorized staging principal.
sfx capability author --dsl $file
```

If an object exists, stop and verify its exact bytes before reusing it. If the CLI is signed out, use sfx-api login. Inspect the writer receipt and retained run before continuing. An upload or HTTP admission alone proves no activation. Associate the source hash and GCS generation with the actual estate definition identity returned or read back. Their digests may cover different representations.

## Invoke and verify

```powershell
sfx-api capability observe preview-ontology-concept-rename --input '@input.json' --input-type json --json
sfx-api run <runId> --json --events
```

Replace the run ID placeholder before use. request.json gives the equivalent HTTP admission body for POST /sfx/v1/runs. Use a fresh idempotency key for each new intent and retain it for identical retries. Inspect the completed output and compare its domain payload with vectors.json. A missing target can fail after admission.

Repeat with release-2 and a new run. The same sample should now include wouldChange=true. Compare the same warm worker where observable, all replicas, the provider authority evidence and the deployment facts. If the old result persists, inspect the effective authority generation, bundle shadowing and worker cache identity. Do not count a restart as proof. Re-admit release 1 under normal revision controls to test rollback. Replaying an old source may create a new estate revision.

## Publication model

The operator is the bridge from GCS to the existing writer in this exercise. For automatic publication, a governed publisher can take an admitted object generation and expected digest, fetch it through a host provider, submit it through the same writer and retain the outcome. Deduplicate notifications, prevent older events overwriting newer approvals and reconcile unknown submissions. For direct request-time GCS reads, a declared-read provider must also resolve the full execution closure under a consistent pin. Never accept a caller-supplied storage URI as executable authority.
