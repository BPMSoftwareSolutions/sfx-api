"""The HTTPS client of accept-hosted-execution-profile (contracts/sfx-api-hosted-csharp.v1.profile.json, acceptance).

The declared ingress holds the invoking operator's session in request-kernel memory outside graph values.
The acceptance provider consumes it once for that host request UUID and starts this script under timeout,
in an empty environment holding only the invocation session and SFX_API_IMAGE_DIGEST. No vault entry,
separate account, sign-in, session renewal or credential storage is part of acceptance.
The script:

- attests the deployment it runs on: the deployer's recorded image digest, the bundle pin, the kernel install root it
  runs in, and the SHA-256 over the deployed host files;
- confirms over HTTPS that GET /sfx/v1/session names the plan's principalId for the invoking session;
- submits each probe of the plan through POST /sfx/v1/runs, follows each run's event stream to its end frame, and reads
  its state and its output through the same endpoint, without following redirects;
- measures the payload probe's /output/payload from the HTTPS response, as UTF-8 bytes and their SHA-256.

It never signs in and never revokes the invoking session. It answers one JSON object of observations: what each request
answered, or the stage and code at which a check could not be observed. It decides no disposition: the coordinator's
declared evaluation does. The session never leaves this process.
"""
import hashlib
import http.client
import json
import os
import re
import runpy
import ssl
import sys
import time
import uuid
from datetime import datetime, timezone

STARTED = time.monotonic()
MANIFEST = "/opt/sfx/authorities/host-bundle/manifest.json"
SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
PIN = re.compile(r"^sha256-base64:[A-Za-z0-9+/]{43}=$")
# The deployed ingress accepts the canonical Base64 encoding of a 32-byte
# session bearer. This is the same boundary as sfx-api-ingress.dependency.json.
SESSION_BEARER = re.compile(r"[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=")


class Failure(Exception):
    def __init__(self, stage, code, message):
        super().__init__(message)
        self.stage, self.code, self.message = stage, code, message[:500]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def instant_ms(text):
    """An ISO 8601 instant as epoch milliseconds, or None."""
    if not isinstance(text, str):
        return None
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return int(value.timestamp() * 1000)


def b64sha256(data):
    import base64
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def execution_path():
    """The path of the kernel this client runs under, from the kernel's --timeout among the configured kinds: request,
    worker, or what else it is. The client's parent is /usr/bin/timeout; the kernel is the nearest KernelEntry above."""
    config = json.loads(open("/opt/sfx/sfx-api.config.json", "rb").read())
    def bound(kind):
        args = config[kind].get("arguments") or config[kind]["command"]
        return args[args.index("--timeout") + 1]
    paths = {bound("kernel"): "request", bound("workers"): "worker"}
    pid = os.getppid()
    for _ in range(4):
        command = [part.decode("utf-8", "replace") for part in open("/proc/%d/cmdline" % pid, "rb").read().split(b"\0")]
        if command and command[0].endswith("KernelEntry") and "--timeout" in command:
            return paths.get(command[command.index("--timeout") + 1], "other")
        pid = int(open("/proc/%d/stat" % pid).read().rsplit(")", 1)[1].split()[1])
    return "unknown"


def deployment():
    """The deployment this process runs on, read here, or why it cannot be established."""
    try:
        config = json.loads(open("/opt/sfx/sfx-api.config.json", "rb").read())
        installs = config.get("languages")
        root = installs["csharp"]["root"] if installs else config["kernel"]["root"]
        if os.path.realpath(os.getcwd()) != os.path.realpath(root):
            raise ValueError("the coordinator does not run in the configured kernel install root")
        kernel = os.path.basename(root.rstrip("/"))
        if not re.fullmatch(r"[0-9a-f]{64}", kernel):
            raise ValueError("the kernel install root is not named by its digest")
        digest = runpy.run_path("/opt/sfx/host/host_files.py")["host_files_digest"]("/opt/sfx")
        authority = open("/opt/sfx/providers/host-provider-authority.json", encoding="utf-8").read()
        pins = sorted(set(re.findall(r'"(sha256-base64:[A-Za-z0-9+/]{43}=)"', authority)))
        manifest_pin = "sha256-base64:" + b64sha256(open(MANIFEST, "rb").read())
        if pins != [manifest_pin]:
            raise ValueError("the provider authority does not pin the deployed bundle manifest")
        image = os.environ.get("SFX_API_IMAGE_DIGEST", "")
        if not SHA256.match(image):
            raise ValueError("the deployer recorded no image digest (SFX_API_IMAGE_DIGEST)")
        artifacts = ({"kernelArtifactDigests": {name: item["installDigest"] for name, item in installs.items()}}
                     if installs else {"kernelArtifactDigest": "sha256:" + kernel})
        return {"established": True, "imageDigest": image, "bundleDigest": manifest_pin,
                **artifacts, "hostFilesDigest": digest}
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {"established": False, "code": "ACCEPTANCE_DEPLOYMENT_UNESTABLISHED",
                "message": type(error).__name__ + ": " + str(error)[:300]}


class Client:
    """HTTPS to the plan's endpoint only, one request per connection, never following a redirect."""

    def __init__(self, endpoint, deadline):
        match = re.fullmatch(r"https://([a-z0-9.-]+)", endpoint)
        if not match:
            raise Failure("precondition", "ACCEPTANCE_ENDPOINT_INVALID", "the plan's endpoint is not an HTTPS origin")
        self.endpoint, self.host, self.deadline, self.bearer = endpoint, match.group(1), deadline, None
        self.authority_failed = False
        self.context = ssl.create_default_context()

    def remaining(self):
        return self.deadline - time.monotonic()

    def request(self, stage, method, path, body=None, headers=None, stream_end=False):
        """(status, headers, body bytes) of one complete exchange, or Failure at this stage."""
        if self.authority_failed:
            raise Failure("precondition", "ACCEPTANCE_SESSION_REJECTED", "the acceptance session is no longer admitted")
        timeout = self.remaining()
        if timeout <= 1:
            raise Failure(stage, "ACCEPTANCE_BUDGET_EXHAUSTED", "%s %s was not sent: the acceptance budget ran out" % (method, path))
        send = {"Accept": "text/event-stream" if stream_end else "application/json", "Connection": "close"}
        if self.bearer:
            send["Authorization"] = "Bearer " + self.bearer
        data = None
        if body is not None:
            data = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            send["Content-Type"] = "application/json; charset=utf-8"
        send.update(headers or {})
        connection = http.client.HTTPSConnection(self.host, 443, timeout=min(timeout, 120), context=self.context)
        try:
            connection.request(method, path, body=data, headers=send)
            response = connection.getresponse()
            payload = response.read()
            if response.status in (401, 403):
                self.authority_failed = True
                self.bearer = None
            return response.status, {k.lower(): v for k, v in response.getheaders()}, payload
        except http.client.IncompleteRead as error:
            raise Failure(stage, "ACCEPTANCE_RESPONSE_INCOMPLETE", "%s %s: the response ended after %d bytes" % (method, path, len(error.partial)))
        except (OSError, http.client.HTTPException) as error:
            raise Failure(stage, "ACCEPTANCE_TRANSPORT_FAILED", "%s %s: %s" % (method, path, type(error).__name__))
        finally:
            connection.close()

    def json(self, stage, method, path, body=None, headers=None):
        status, _, payload = self.request(stage, method, path, body, headers)
        try:
            document = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise Failure(stage, "ACCEPTANCE_RESPONSE_UNDECODABLE", "%s %s answered %d with a body that is not JSON" % (method, path, status))
        return status, document


def session_check(client, plan, session):
    """The invoking session, confirmed by GET /sfx/v1/session to be the plan principal's, or Failure at precondition."""
    if not session:
        raise Failure("precondition", "ACCEPTANCE_CREDENTIAL_UNAVAILABLE", "the request ingress supplied no invocation session")
    if not SESSION_BEARER.fullmatch(session):
        raise Failure("precondition", "ACCEPTANCE_SESSION_FORMAT_INVALID",
                      "the invocation credential does not satisfy the API's declared session bearer format")
    client.bearer = session
    status, answer = client.json("precondition", "GET", "/sfx/v1/session")
    if status != 200 or not isinstance(answer, dict) or answer.get("status") != "READ":
        client.bearer = None
        raise Failure("precondition", "ACCEPTANCE_SESSION_REJECTED",
                      "the invoking acceptance session was not accepted: GET /sfx/v1/session answered %d" % status)
    principal = str(answer.get("principalId", "")).lower()
    if principal != plan["principalId"]:
        client.bearer = None
        raise Failure("precondition", "ACCEPTANCE_PRINCIPAL_MISMATCH", "the invoking acceptance session names another principal")
    return {"disposition": "CONFIRMED", "principalId": principal, "sessionExpiresAt": answer.get("sessionExpiresAt")}


def admit(client, probe, attempt):
    """The admitted run id of one probe, or Failure at admission."""
    status, answer = client.json("admission", "POST", "/sfx/v1/runs",
                                 {"object": "capability", "operation": "observe", "subject": probe["capabilityId"],
                                  "input": probe["input"]}, {"Idempotency-Key": attempt})
    run_id = answer.get("runId") if isinstance(answer, dict) else None
    if status not in (200, 201, 202) or not isinstance(run_id, str) or not UUID.match(run_id):
        code = (answer.get("error") or {}).get("code") if isinstance(answer, dict) else None
        raise Failure("admission", "ACCEPTANCE_ADMISSION_REFUSED", "POST /sfx/v1/runs answered %d %s" % (status, code or ""))
    return run_id


def follow(client, run_id):
    """Read the run's event stream to its end frame, within the acceptance budget."""
    path = "/sfx/v1/runs/%s/events/stream?after=0" % run_id
    if client.authority_failed:
        raise Failure("precondition", "ACCEPTANCE_SESSION_REJECTED", "the acceptance session is no longer admitted")
    if client.remaining() <= 1:
        raise Failure("collection", "ACCEPTANCE_BUDGET_EXHAUSTED", "the run was not followed: the acceptance budget ran out")
    connection = http.client.HTTPSConnection(client.host, 443, timeout=client.remaining(), context=client.context)
    try:
        connection.request("GET", path, headers={"Accept": "text/event-stream", "Connection": "close",
                                                 "Authorization": "Bearer " + client.bearer})
        response = connection.getresponse()
        if response.status in (401, 403):
            client.authority_failed, client.bearer = True, None
        if response.status != 200 or not (response.getheader("content-type") or "").startswith("text/event-stream"):
            response.read()
            raise Failure("collection", "ACCEPTANCE_STREAM_REFUSED", "the run's event stream answered %d" % response.status)
        event, evidence = None, []
        while True:
            if client.remaining() <= 1:
                raise Failure("collection", "ACCEPTANCE_BUDGET_EXHAUSTED", "the run did not end within the acceptance budget")
            line = response.readline()
            if not line:
                raise Failure("collection", "ACCEPTANCE_STREAM_INTERRUPTED", "the run's event stream closed before its end frame")
            text = line.decode("utf-8", "replace").rstrip("\r\n")
            if text.startswith("event:"):
                event = text[6:].strip()
            elif text.startswith("data:") and event in ("run.started", "crossing-started", "crossing-ended"):
                frame = json.loads(text[5:])
                if frame["kind"] != event or not frame["eventId"].startswith("urn:sfx-api:run-event:" + run_id + ":"):
                    raise Failure("verification", "ACCEPTANCE_RUN_IDENTITY", "Event belongs to another run")
                evidence.append((event, frame["payload"]))
            elif not text:
                if event == "end":
                    return evidence
                if event == "session-ended":
                    client.authority_failed, client.bearer = True, None
                    raise Failure("collection", "ACCEPTANCE_SESSION_ENDED", "the acceptance session ended while its run was followed")
                event = None
    except (OSError, http.client.HTTPException) as failure:
        raise Failure("collection", "ACCEPTANCE_TRANSPORT_FAILED", "GET %s: %s" % (path, type(failure).__name__))
    finally:
        connection.close()


def state(client, run_id, probe):
    status, answer = client.json("collection", "GET", "/sfx/v1/runs/%s" % run_id)
    run = answer.get("run") if isinstance(answer, dict) else None
    if status != 200 or not isinstance(run, dict):
        raise Failure("collection", "ACCEPTANCE_STATE_UNAVAILABLE", "GET /sfx/v1/runs/%s answered %d with no run" % (run_id, status))
    capability = run.get("capability") or {}
    if run.get("runId") != run_id or capability.get("subject") != probe["capabilityId"] or capability.get("probeInput") != probe["input"]:
        raise Failure("verification", "ACCEPTANCE_RUN_IDENTITY", "the run read back is not the admitted probe")
    return {"state": run.get("state"), "exitCode": run.get("exitCode"), "startedAt": run.get("startedAt"),
            "endedAt": run.get("endedAt"), "startedAtMs": instant_ms(run.get("startedAt")),
            "endedAtMs": instant_ms(run.get("endedAt")), "failure": run.get("failure"),
            "outputAvailable": (run.get("output") or {}).get("available") is True}


def output(client, run_id):
    status, answer = client.json("collection", "GET", "/sfx/v1/runs/%s/output" % run_id)
    if status != 200 or not isinstance(answer, dict) or not isinstance(answer.get("output"), dict):
        raise Failure("collection", "ACCEPTANCE_OUTPUT_UNAVAILABLE", "GET /sfx/v1/runs/%s/output answered %d with no output" % (run_id, status))
    return answer["output"]


def measure(client, run_id):
    """T4: the payload as the deployed HTTPS route answers it."""
    path = "/sfx/v1/runs/%s/output" % run_id
    status, headers, payload = client.request("collection", "GET", path)
    measured = {"transport": "https", "method": "GET", "url": client.endpoint + path, "statusCode": status,
                "redirected": False, "payloadPointer": "/output/payload"}
    try:
        document = json.loads(payload.decode("utf-8"))
        produced = document["output"]
        text = produced["payload"]
        if not isinstance(text, str):
            raise TypeError("/output/payload is not a string")
    except (UnicodeDecodeError, ValueError, KeyError, TypeError) as error:
        raise Failure("collection", "ACCEPTANCE_OUTPUT_UNDECODABLE", "%s answered %d: %s" % (path, status, type(error).__name__))
    data = text.encode("utf-8")
    return dict(measured, expectedBytes=produced.get("payloadBytes"), receivedBytes=len(data),
                expectedSha256=produced.get("payloadSha256"), receivedSha256="sha256:" + hashlib.sha256(data).hexdigest())


def refusal(failure):
    """T3: what the run's failure names, read from its code and message."""
    failure = failure if isinstance(failure, dict) else {}
    message = str(failure.get("message") or "")
    named = re.search(r"'([^']+)' is declared for '([^']+)', not '([^']+)'", message)
    if not named:
        raise Failure("collection", "ACCEPTANCE_REFUSAL_UNREADABLE", "the failed run's failure names no provider and languages")
    return {"errorCode": failure.get("code"), "providerProfileId": named.group(1), "declaredLanguage": named.group(2),
            "runtimeLanguage": named.group(3)}


def error(failure, runs):
    return {"stage": failure.stage, "code": failure.code, "message": failure.message, "runIds": runs}


def observe_checks(client, plan, collect=None):
    checks = {}
    pending = []
    for probe in plan["probes"]:
        if "languages" in plan and probe["checkId"] == "T3":
            continue
        attempt = str(uuid.uuid4())
        entry = {"attemptId": attempt, "runIds": [], "error": None}
        checks[probe["checkId"]] = entry
        try:
            entry["runIds"] = [admit(client, probe, attempt)]
            pending.append((probe, entry))
        except Failure as failure:
            entry["error"] = error(failure, [])
    if collect:
        checks.update(collect())
    for probe, entry in pending:
        run_id = entry["runIds"][0]
        try:
            follow(client, run_id)
            entry["state"] = state(client, run_id, probe)
            expect = probe.get("expect", "completed")
            if entry["state"]["state"] != expect:
                raise Failure("execution", "ACCEPTANCE_PROBE_" + str(entry["state"]["state"]).upper().replace("-", "_"),
                              "the probe run ended %s, not %s: %s" % (entry["state"]["state"], expect,
                                                                    json.dumps(entry["state"]["failure"])[:300]))
            if probe.get("observe") == "refusal":
                entry["observed"] = refusal(entry["state"]["failure"])
            elif probe.get("observe") == "payload":
                entry["measurement"] = measure(client, run_id)
            else:
                produced = output(client, run_id)
                if produced.get("status") != "MEASURED":
                    raise Failure("execution", "ACCEPTANCE_PROBE_UNMEASURED", "the probe answered %s: %s" % (
                        produced.get("status"), str(produced.get("finding"))[:300]))
                entry["output"] = produced
                if probe["checkId"] == "T6" and "languages" in plan:
                    entry["observed"] = {k: produced[k] for k in ("configurationDigest", "settingsDigest", "request", "worker")}
        except Failure as failure:
            entry["error"] = error(failure, entry["runIds"])
    return checks


def admit_languages(client, plan):
    """Admit each language independently, preserving every run ID even if a sibling fails."""
    checks, pending = {}, []
    for key, cases in (("T3", ["language-refusal"]), ("T8", plan["languages"]), ("T9", ["crossing"])):
        attempt = str(uuid.uuid4())
        entry = checks[key] = dict(attemptId=attempt, runIds=[], error=None, observed={})
        for case in cases:
            try:
                subject = "probe-hosted-execution-" + case
                probe = dict(capabilityId=subject, input={})
                if key == "T3":
                    status, headers, raw = client.request("admission", "POST", "/sfx/v1/runs",
                        dict(object="capability", operation="observe", subject=subject, input={}),
                        {"Idempotency-Key": attempt})
                    response = json.loads(raw)
                    if status != 422 or "runId" in response:
                        raise ValueError("expected refusal before registration")
                    reason = response["error"]
                    entry["observed"] = dict(admissionExecutionId=headers["x-sfx-request-execution-id"],
                        errorCode=reason["code"], capabilityId=reason["capabilityId"], registeredRun=False,
                        providers=[dict(providerProfileId=p["providerProfileId"], declaredLanguages=p["languages"])
                                   for p in reason["providers"]])
                    continue
                run = admit(client, probe, str(uuid.uuid4()))
                entry["runIds"].append(run)
                pending.append((key, case, probe, run))
            except Failure as failure:
                entry["error"] = error(failure, entry["runIds"])
            except (KeyError, TypeError, ValueError):
                entry["error"] = error(Failure("verification", "ACCEPTANCE_RUN_IDENTITY",
                                               "Invalid admission evidence for " + case), entry["runIds"])

    def collect():
        for key, case, probe, run in pending:
            entry, subject = checks[key], probe["capabilityId"]
            try:
                events = follow(client, run)
                end = state(client, run, probe)
                if end["state"] != "completed" or not end["outputAvailable"]:
                    raise ValueError("probe did not complete with output")
                result = output(client, run)
                kinds = ["run.started"] + (["crossing-started", "crossing-ended"] if key == "T9" else [])
                if [kind for kind, _ in events] != kinds:
                    raise ValueError("missing or unexpected execution events")
                started = events[0][1]
                if key == "T8":
                    entry["observed"][case] = dict(runId=run, capabilityId=subject, runStatus=end["state"].upper(),
                        kernelLanguage=started["language"], kernelArtifactDigest=started["kernelArtifactDigest"],
                        providerProfileId=result["providerProfileId"], providerLanguage=result["language"])
                else:
                    first, last = events[1][1], events[2][1]
                    if (any(first[k] != last[k] for k in ("ref", "subject", "from", "to", "kernelArtifactDigest"))
                            or first["ref"] != run or first["subject"] != "probe-hosted-execution-python"
                            or first["from"] != started["language"] or last["disposition"] != "terminated"
                            or result["language"] != last["to"]
                            or started["kernelArtifactDigest"] != checks["T8"]["observed"]["node"]["kernelArtifactDigest"]):
                        raise ValueError("crossing evidence does not match")
                    entry["observed"] = dict(bridge="deployed", capabilityId=subject, outcome=end["state"].upper(),
                        runId=run, kernelLanguage=started["language"], crossedTo=last["to"],
                        bridgeKernelArtifactDigest=last["kernelArtifactDigest"], nestedProviderProfileId=result["providerProfileId"])
            except Failure as failure:
                entry["error"] = error(failure, entry["runIds"])
            except (KeyError, TypeError, ValueError) as failure:
                entry["error"] = error(Failure("verification", "ACCEPTANCE_RUN_IDENTITY",
                    "Incomplete or inconsistent " + key + " evidence for " + case), entry["runIds"])
        return checks
    return collect


def observe_concurrency(client, plan):
    holds = plan["concurrency"]
    attempt = str(uuid.uuid4())
    entry = {"attemptId": attempt, "runIds": [], "runs": [], "error": None}
    try:
        for index in range(holds["count"]):
            entry["runIds"].append(admit(client, holds, attempt + "-%d" % index))
        for run_id in entry["runIds"]:
            follow(client, run_id)
            read = state(client, run_id, holds)
            if read["state"] != "completed" or read["startedAtMs"] is None or read["endedAtMs"] is None:
                raise Failure("execution", "ACCEPTANCE_HOLD_INTERVAL_INVALID", "a hold run has no completed interval")
            entry["runs"].append({"runId": run_id, "startedAt": read["startedAt"], "endedAt": read["endedAt"],
                                  "startedAtMs": read["startedAtMs"], "endedAtMs": read["endedAtMs"]})
    except Failure as failure:
        entry["error"] = error(failure, entry["runIds"])
    return entry


def main():
    plan = json.loads(sys.argv[1])
    answer = {"contractId": "hosted-acceptance-observations.v1", "executionId": plan["requestExecutionId"], "executedAt": now()}
    answer["deployment"] = deployment()
    session = os.environ.pop("SFX_ACCEPTANCE_SESSION", "")
    if not answer["deployment"]["established"]:
        # No receipt can name an unestablished deployment, so the session is not used and nothing is submitted.
        return answer
    try:
        path = execution_path()
    except (OSError, ValueError, KeyError, IndexError) as failure:
        path = "unknown: " + type(failure).__name__
    answer["coordinator"] = {"executionPath": path, "workerSlots": 0 if path == "request" else 1 if path == "worker" else -1}
    if path != "request":
        # Only the request path's acceptance route admits the caller by its session: anywhere else, the invoking session
        # is not used.
        answer["deployment"] = {"established": False, "code": "ACCEPTANCE_NOT_ON_REQUEST_PATH",
                                "message": "the coordinator runs on the %s path, not the request path" % path}
        return answer
    client = Client(plan["endpoint"], STARTED + plan["budgetMs"] / 1000)
    try:
        answer["session"] = session_check(client, plan, session)
    except Failure as failure:
        # No probe is submitted without the session: every check is unobserved at its precondition.
        answer["session"] = {"disposition": "FAILED", "code": failure.code, "message": failure.message}
        answer["checks"] = {check: {"attemptId": str(uuid.uuid4()), "runIds": [], "error": error(failure, [])}
                            for check in [probe["checkId"] for probe in plan["probes"]] + [plan["concurrency"]["checkId"]] + (["T8", "T9"] if "languages" in plan else [])}
        answer["elapsedMs"] = int((time.monotonic() - STARTED) * 1000)
        return answer
    finally:
        session = None
    try:
        if "languages" in plan:
            # Start the large transfer first. GKE reserves a third request kernel
            # so its readback can overlap the smaller reads and the hold checks.
            from concurrent.futures import ThreadPoolExecutor
            payload = [p for p in plan["probes"] if p.get("observe") == "payload"]
            others = [p for p in plan["probes"] if p not in payload]
            with ThreadPoolExecutor(max_workers=1) as pool:
                transfer = pool.submit(observe_checks, client, dict(plan, probes=payload))
                collect = admit_languages(client, plan)
                answer["checks"] = observe_checks(client, dict(plan, probes=others), collect)
                answer["checks"][plan["concurrency"]["checkId"]] = observe_concurrency(client, plan)
                answer["checks"].update(transfer.result())
        else:
            answer["checks"] = observe_checks(client, plan)
            answer["checks"][plan["concurrency"]["checkId"]] = observe_concurrency(client, plan)
    finally:
        # The invoking session serves later acceptances until it expires: it is never revoked here.
        client.bearer = None
    answer["elapsedMs"] = int((time.monotonic() - STARTED) * 1000)
    return answer


if __name__ == "__main__":
    try:
        result = main()
    except Exception as unexpected:
        result = {"contractId": "hosted-acceptance-observations.v1", "failed": True,
                  "code": "ACCEPTANCE_CLIENT_FAILED", "message": type(unexpected).__name__ + ": acceptance collection failed"}
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
