# Request to sfx-platform: read hosted execution profiles and receipts of version 2

Date: 2026-11-30. From: sfx-api. To: the sfx-platform maintainers.

Status: built on 2026-11-30 in the worktree `C:\lab\worktrees\sfx-platform-hosted-profile-v2` (branch `hosted-execution-profile-v2` from `origin/main`), uncommitted. sfx-api added the read-result and delivery-proof v2 contracts the client needs, and its validators are generated from sfx-api by tools/build-hosted-client-validators.cjs. Nothing deployed uses version 2 yet.

## Why there is a version 2

On 2026-11-30 the owner directed that the host run a C#, a Node and a Python kernel, and execute each run in a language
whose kernel holds every provider the run needs (sfx-api features/README.md, directions 10 to 13). Version 1 cannot
describe that deployment: its runtime promise is "H1. Every run this deployment executes runs in this language", with one
`runtime.language`, and its receipt records one `kernelArtifactDigest` and exactly the checks T1 to T7.

The two contracts are in sfx-api:
- `contracts/hosted-execution-profile.v2.schema.json`;
- `contracts/hosted-execution-acceptance.v2.schema.json`.

## What changes for a consumer

| Member | Version 1 | Version 2 |
| --- | --- | --- |
| `runtime` (H1) | `language` and one `kernel` | `languages`: each language with its kernel and `artifactDigest`; `requestPath.language`; `runs`: the selection rule, `select-api-run-language`, and the language `preference` |
| `providers` (H2) | `selection: entry-for-runtime-language`; the refusal when a run reaches a provider | `selection: entry-for-selected-language`; also `admissionRefusal`, which registers no run, and `crossings.bridge`, `not-deployed` or `deployed` |
| `executionPaths.worker` (H5) | `concurrentRuns` and `waitingRuns` | `languages`: each language's `concurrentRuns` and `waitingRuns` |
| `acceptance.receiptContract` | `hosted-execution-acceptance.v1` | `hosted-execution-acceptance.v2` |
| `acceptance.repeatWhenChanged` | `kernelArtifactDigest` | `kernelArtifactDigests` |
| receipt `profileId`, `profileVersion` | `sfx-api-hosted-csharp`, 5 | `sfx-api-hosted`, 6 |
| receipt `deployment` | `kernelArtifactDigest` | `kernelArtifactDigests` for csharp, node, python and, when installed, java |
| receipt T3 | a run that reached a python-only provider on C# | the refused admission of a capability binding a node-only and a python-only provider; it names no run |
| receipt T6 | one worker count | each language's worker count and waiting bound |
| receipt T8, T9 | none | T8: each language executes the probe its provider needs. T9: the crossing from node to python, or its refusal at admission while the bridge is not deployed |

The v2 deployment name comes from the discovered profile. T4's output URL, the acceptance POST and the proof's
readback URL use the authenticated discovery origin, with the exact route and corresponding run or attempt ID.
Checks T1, T2, T5 and T7 keep their v1 shapes.

## Requested

1. The CLI that discovers the host's profile and checks its receipt accepts version 2 beside version 1, and refuses a
   profile or receipt whose contract it does not know.
2. A consumer's acceptance names the profile digest and image digest of an ACCEPTED version 2 receipt, as it does for
   version 1 (sfx-api features/hosted-execution-profile.feature, "A consumer's acceptance names the profile it ran
   against").
3. The receipt checks the schema cannot make are the evaluator's. sfx-platform's independent readback check makes them
   too: each language's `kernelArtifactDigest` in T8 equals `deployment.kernelArtifactDigests`, each T8 run is one of its
   `runIds`, and T9's `bridge` equals the profile's `providers.crossings.bridge`.

This is sfx-platform's workspace's to do. sfx-api changes nothing in sfx-platform.
