# sfx-api-test, 2026-12-03: the retained run list

`GET /sfx/v1/retained-runs` ([list-retained-runs](../features/list-retained-runs.feature)) has been live on
`sfx-api-test` since 20:13:15 UTC.

| | |
| --- | --- |
| Image | `sfx-api:retained-run-list-f58bd20`, `sha256:dbc28dec4a36440e547320e1369c86073f5223a7ac0a5c49cb80fe146e378126` |
| Built from | `f58bd20`, as a layer over the deployed image `sha256:2567c3d684551fce0b3ae41fdf8332a4451779dbdfe5981fd0bcf4db606d0e0b` |
| Bundle pin | `cJ6sh+0GT2dzBtWy4yNNVwb/LZVQ4w71/g5T/8Nggqo=` (was `GM4LXkZSu7QqlnFO7nkiemPZbr2QqR1b6mfbnDuUn2k=`) |
| Rollback | `sha256:2567c3d684551fce0b3ae41fdf8332a4451779dbdfe5981fd0bcf4db606d0e0b`, the image it replaced. Not used. |
| Outage | about 65 s, 20:12:10 to 20:13:15 |

## What was released

The identity database owner installed `evidence.list_run_summaries`
([29-list-retained-runs.identity.sql](../declarations/29-list-retained-runs.identity.sql)) before the release. It
grants EXECUTE to `sfx_evidence_runtime`. The identity reader holds that role.

Main also carries the run-timing read and the four-language hosting work, and this release leaves both out. It is a
layer over the exact deployed image, like the [trace projection repair](automatic-call-chain-indexing.md).
[deploy/retained-run-list.Dockerfile](../deploy/retained-run-list.Dockerfile) runs
[tools/bundle_retained_run_list.py](../tools/bundle_retained_run_list.py) over `/opt/sfx`. The script changes four
files and no provider, kernel or host file:

| File | Change |
| --- | --- |
| `authorities/host-bundle/capabilities/list-retained-runs.json` | new, projected from [sej/list-retained-runs.sej.json](../sej/list-retained-runs.sej.json) |
| `authorities/host-bundle/capabilities/serve-api-request.json` | operation `list-retained-runs` added (48 to 49 operations), closure digest recomputed |
| `authorities/host-bundle/manifest.json` | the entries of those two documents |
| `providers/host-provider-authority.json` | both bundle pins |

The script writes nothing unless every manifest digest verifies and the authority's old pin matches. ACR run `cafg` in
`bpmaiengineacr` built the image with `BASE_IMAGE` set to the deployed digest. The pin it printed equals the pin of the
local projection that `tools/tests/list-retained-runs.mjs` passed, so the image holds the tested bytes.

## The swap

| UTC | |
| --- | --- |
| 20:11:28 to 20:11:33 | `SFX_API_IMAGE_DIGEST` set. App Service restarts the site on the previous image. |
| 20:11:48 | That container runs and its warm-up begins. The serving container keeps answering. |
| 20:11:50 to 20:11:59 | Image set to `dbc28dec…`. |
| 20:12:07 | App Service abandons the warm-up after 18.06 s (`ContainerStartupFailure`) and kills that container. |
| 20:12:10 | Site stopped. |
| 20:12:12 | `GET /sfx/v1/nope` answers 503. |
| 20:12:22, 20:12:40, 20:12:59 | Probes time out after 9 s. |
| 20:12:30 to 20:12:33 | The previously serving container is stopped and deleted. |
| 20:12:58 | The new image starts. |
| 20:13:15 | Warm-up succeeds after 15.6 s. Site started. |
| 20:13:17 | First probe on the new digest: `/sfx/v1/nope` 404 `OPERATION_NOT_DECLARED`, the list 200. |

Four of the 58 probe samples failed, so the release spends `api-availability`. Deploy windows are not excluded.

**Cause: two configuration changes too close together.** Each change restarts the site. While a restart warms up, the
serving container keeps answering: the probes at 20:11:52 and 20:12:02 did. At ccb82ed the two changes were
2.5 minutes apart, and no probe failed. Here the image change landed between 20:11:50 and 20:11:59, while the first
restart was still warming up. App Service abandoned that warm-up, stopped the site, and started the new image cold. In the next release, after
setting `SFX_API_IMAGE_DIGEST`, wait for `Site started` in the platform log before setting the image.

## Release probe set

All five routes answered as expected on the new digest
([release-probes.json](azure-test-2026-12-03/release-probes.json)):

| Request | Answer |
| --- | --- |
| `GET /sfx/v1/nope` | 404 `OPERATION_NOT_DECLARED` |
| `GET /sfx/v1/session`, no caller | 401 `CALLER_REQUIRED` |
| `POST /sfx/v1/session`, empty identifier | 400 `LOGIN_INPUT_INVALID` |
| `POST /sfx/v1/session`, identifier no principal has | 401 `AUTHENTICATION_REJECTED` |
| `POST /sfx/v1/hosted-execution/acceptance`, no caller | 401 `hosted-execution-invocation-error.v1`, stage `caller`, `CALLER_REQUIRED` |

## The list on staging

The owner's signed-in session read the list; nothing was admitted
([list-verification.json](azure-test-2026-12-03/list-verification.json)).

- **Content.** The newest ten runs match the rows the owner read from the run store. For example, run
  `9a0d4a0d-f2a4-474a-a568-360e0b41ce5d` was admitted at 15:21:20.4644658Z and completed at 15:21:40.6015194Z,
  20.1370536 s apart, as the README's run-timing section expects.
- **Order and paging.** Runs are listed newest first. `limit=3`, followed by its `before`, gave the same six runs as
  the first six of `limit=10`.
- **One capability.** With `capabilityId=request-capability-from-objective-v3`, all five listed runs were of that
  capability. An unknown capability gave an empty page with `before` null.
- **A full page.** `limit=200` listed 200 runs of four capabilities:
  - `ask-model`: 152;
  - `ask-system-one`: 32;
  - `request-capability-from-objective-v3`: 13;
  - `generate-executive-financial-report`: 3.

  Three of them failed. One has no completion row: `5e541554-9988-a2b0-2cdd-76141f24a863` (`ask-model`, admitted
  2026-11-21T23:05:15Z). It is listed `capturing`, with null completion, state and exit code.
- **No caller.** 401 `CALLER_REQUIRED`.
- **Reads by ID.** `GET /sfx/v1/retained-runs/{runId}` and `GET /sfx/v1/runs/{runId}` still read the newest run.
- **Timing.** Client round trips took 0.65 to 1.0 s. They are not a latency sample.

### Out-of-pattern query values are answered, not refused

| Query | Answer |
| --- | --- |
| `limit=0` | 200, 1 run |
| `limit=abc` | 200, 50 runs |
| `limit=1000` | 200, 200 runs |
| `before=yesterday` | 200, no runs, `before` null |
| `foo=1&limit=2` | 200, 2 runs |

The patterns of `list-retained-runs-request.v1` would refuse the first four values. The deployed host answers them
instead. The frontdoor's input template carries only the declared members, so `foo` never reaches the capability. The
store applies its own bounds: it clamps `limit` to 1 to 200, and an unreadable `before` lists nothing. Every answer is
bounded.

sfx-platform's gateway refuses these values with 400 `RUN_LIST_QUERY_INVALID` before they reach the API; a direct
caller gets the clamped answer. A refusal here would need a guard in `list-retained-runs-prepare` and another release.
The scenario that requires the refusal stays `not-built`.

## Ledger

- [Release integrity](sla/ledger/2026-12-03-release-integrity-dbc28dec.json): good, unverified. Neither the base
  image's kernel digest nor its host-files digest is retained, and the layer leaves both unchanged. The base image,
  `2567c3d6…`, has no release record of its own.
- [API availability during the swap](sla/ledger/2026-12-03-api-availability-dbc28dec-swap.json): 54 of 58 samples
  good, 4 bad, attributed to the host.

Retained evidence:
- [swap-probe.log](azure-test-2026-12-03/swap-probe.log): every 10 s, `GET /sfx/v1/nope` with no caller and the list
  with the session;
- [platform-log.txt](azure-test-2026-12-03/platform-log.txt): App Service's state lines for the swap.
