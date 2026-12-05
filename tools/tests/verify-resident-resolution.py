"""Run inside the image as the runtime user with its unlocked keyring and Java estate setting.

Use the production command entry points and provider authorities. Only identities and
digests leave this check. No fixture rows, provider substitutions or change invocations.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path("/opt/sfx")
sys.path.insert(0, str(ROOT / "host"))
import serve


def invoke(kernel, subject, payload):
    delivery = kernel.deliver({
        "deliveryType": "sfx-command-delivery.v1", "operation": "invoke",
        "request": {"object": "capability", "verb": "invoke", "subject": subject,
                    "input": payload, "inputType": "json"}}, deadline=time.monotonic() + 120)
    result = (delivery.get("outcome") or {}).get("result") or {}
    if delivery.get("disposition") != "terminated" or result.get("disposition") != "completed":
        error = delivery.get("error") or result.get("outcome") or {}
        raise ValueError(subject + " failed " + str(error.get("code", "UNKNOWN")))
    return result["outcome"], result["cellTestimony"]


def check(kernel):
    language = kernel.language
    provider = "sfx-api-acceptance-" + language + "-only"
    answer, cells = invoke(kernel, "probe-hosted-execution-" + language, {})
    if answer != {"providerProfileId": provider, "language": language} or not any(
            c.get("providerProfileId") == provider and c.get("disposition") == "completed" for c in cells):
        raise ValueError("provider result or cell testimony mismatch")
    target = "count-declared-capabilities"
    document, _ = invoke(kernel, "read-declared-capability-document", {"capabilityId": target})
    if (document.get("capabilityId") != target or document.get("documentInstalled") is not True
            or not document.get("documentDigest") or not document.get("document")):
        raise ValueError("estate document was not resolved")
    digest = hashlib.sha256(json.dumps(document, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(language=language, providerProfileId=provider, kernelArtifactDigest=kernel.kind["installDigest"],
                capabilityId=target, documentDigest=document["documentDigest"], resultSha256=digest)


def main():
    serve.host = json.loads((ROOT / "sfx-api.config.json").read_bytes())
    env = serve.kernel_environments(serve.host, os.environ)
    workers = serve.configured_kernels("workers", env)
    results = []
    try:
        for language, kernel in {k.language: k for k in workers}.items():
            try:
                results.append(check(kernel))
                print(json.dumps(results[-1]), flush=True)
            except Exception as exc:
                print(json.dumps(dict(language=language, failure=str(exc) if type(exc) is ValueError
                                      else type(exc).__name__)), flush=True)
    finally:
        for kernel in workers:
            kernel.stop()
    return 0 if ({r["language"] for r in results} == {"csharp", "node", "python", "java"}
                 and len({r["resultSha256"] for r in results}) == 1) else 1


if __name__ == "__main__":
    sys.exit(main())
