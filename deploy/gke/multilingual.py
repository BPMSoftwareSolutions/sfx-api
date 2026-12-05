"""Project the installed kernels and the admitted worker limits into discovery and acceptance."""
from copy import deepcopy
import hashlib
import json


def lit(value):
    return {"op": "literal", "value": value}


def ref(path, source=None):
    return {"op": "path", "path": path, **({"from": source} if source else {})}


def obj(**fields):
    return {"op": "object", "fields": fields}


def choose(test, yes, no):
    return {"op": "if", "when": test, "then": yes, "else": no}


def matches(values):
    result = lit(True)
    for path, expected in reversed(list(values.items())):
        actual = ref(path, "checks" if path.startswith("T") else "e")
        result = choose({"op": "structural-equals", "left": actual, "right": lit(expected)}, result, lit(False))
    return result


def binding(doc, suffix):
    return next(b["configuration"] for b in doc["graphSource"]["interfaceAuthority"]["portBindings"]
                if b["portId"] == doc["capabilityId"] + "-" + suffix)


def build(root, config, profile):
    settings = json.loads((root / "authorities/host-bundle/capabilities/read-api-host-configuration.json").read_bytes())
    runs = binding(settings, "answer")["expression"]["value"]["runs"]
    preference = runs["languagePreference"]
    if sorted(preference) != ["csharp", "java", "node", "python"] or set(preference) != set(config["languages"]):
        raise ValueError("The four-language release requires matching installs and preference")
    languages, limits = [], []
    for name in preference:
        install = config["languages"][name]
        manifest = json.loads((root / "kernel" / install["installDigest"][7:] / "kernel-install-manifest.json").read_bytes())
        if manifest["kernelLanguage"] != name or manifest["artifactDigest"] != install["installDigest"]:
            raise ValueError("Kernel manifest mismatch for " + name)
        languages.append(dict(language=name, kernel=dict(implementation="sda-scenario-kernel",
            sdaRevision=manifest["sdaRevision"], rid=manifest["rid"], artifactDigest=install["installDigest"][7:])))
        limits.append(dict(language=name, concurrentRuns=config["workers"]["instances"][name],
                           waitingRuns=runs["queue"]["waitingByLanguage"][name]))
    profile.update(contractId="hosted-execution-profile.v2", profileId="sfx-api-hosted", profileVersion=6)
    profile["runtime"] = dict(promiseId="H1", languages=languages, requestPath=dict(language="csharp"),
        runs=dict(selection="first-preferred-language-holding-every-provider-of-the-entry-capability",
                  selectedBy="select-api-run-language", preference=preference))
    profile["providers"].update(selection="entry-for-selected-language", crossings=dict(bridge="deployed"),
        admissionRefusal=dict(code="PROVIDER_LANGUAGE_UNAVAILABLE", registersRun=False,
                              names=["capabilityId", "providerProfileId", "declaredLanguages"]))
    profile["executionPaths"]["request"]["kernels"] = config["kernel"]["instances"]["csharp"]
    worker = profile["executionPaths"]["worker"]
    del worker["concurrentRuns"], worker["waitingRuns"]
    worker["languages"] = limits
    profile["consumerObligations"][0]["statement"] = "Each capability needs a common admitted language for its providers. Declare nested calls that require another language."
    acceptance = profile["acceptance"]
    acceptance["coordinator"]["budgetMs"] = 170000
    acceptance["repeatWhenChanged"][2] = "kernelArtifactDigests"
    checks = {c["checkId"]: c for c in acceptance["checks"]}
    checks["T1"]["establishes"] = checks["T1"]["establishes"].replace("runtime.language", "the C# worker language")
    checks["T3"].update(executionPath="request", establishes="Admission refuses incompatible providers before registering a run and names both bindings.")
    checks["T6"]["establishes"] = "The deployed request limits and each language's worker and queue limits match discovery."
    checks["T7"]["establishes"] = checks["T7"]["establishes"].replace("both workers", "both C# workers")
    for key, promises, description in [
        ("T8", ["H1", "H2"], "Each language runs its own exclusive provider with the advertised kernel digest."),
        ("T9", ["H2"], "A Node run crosses to the Python kernel and returns the nested provider result.")]:
        acceptance["checks"].append(dict(checkId=key, promiseIds=promises, executionPath="worker",
                                         evidence="execution", establishes=description))
    data = json.dumps(profile, ensure_ascii=False, indent=2) + "\n"
    for name in ("profile", "acceptance", "delivery-proof", "acceptance-read-result"):
        data = data.replace("hosted-execution-" + name + ".v1", "hosted-execution-" + name + ".v2")
    (root / "contracts/sfx-api-hosted.v2.profile.json").write_bytes(data.encode())
    return dict(contractId="hosted-execution-profile-reading.v1", profileId=profile["profileId"], profileVersion=6,
                profileDigest="sha256:" + hashlib.sha256(data.encode()).hexdigest(), profileText=data)


def evaluator(expression, discovery):
    profile = json.loads(discovery["profileText"])
    body = expression["else"]["else"]
    fields = body["value"]["fields"]
    fields.update(contractId=lit("hosted-execution-acceptance.v2"), profileId=lit(discovery["profileId"]),
                  profileVersion=lit(6), profileDigest=lit(discovery["profileDigest"]))
    deployment = fields["deployment"]["fields"]
    del deployment["kernelArtifactDigest"]
    deployment["kernelArtifactDigests"] = ref("deployment.kernelArtifactDigests")
    checks = body["bindings"]["checks"]["fields"]
    template = deepcopy(checks["T3"])
    pins = {x["language"]: "sha256:" + x["kernel"]["artifactDigest"] for x in profile["runtime"]["languages"]}
    worker = deepcopy(profile["executionPaths"]["worker"])
    worker["languages"] = {x["language"]: {k: x[k] for k in ("concurrentRuns", "waitingRuns")} for x in worker["languages"]}
    request = dict(profile["executionPaths"]["request"])
    del request["platformBoundMs"]
    expected = {
        "T3": {"errorCode": "PROVIDER_LANGUAGE_UNAVAILABLE", "registeredRun": False,
               "capabilityId": "probe-hosted-execution-language-refusal",
               "providers": [dict(providerProfileId="sfx-api-acceptance-" + n + "-only", declaredLanguages=[n])
                             for n in ("node", "python")]},
        "T6": {"request": request, "worker": worker},
        "T8": {},
        "T9": dict(bridge="deployed", capabilityId="probe-hosted-execution-crossing", outcome="COMPLETED",
                   kernelLanguage="node", crossedTo="python", bridgeKernelArtifactDigest=pins["python"],
                   nestedProviderProfileId="sfx-api-acceptance-python-only")}
    for name, digest in pins.items():
        for k, value in dict(capabilityId="probe-hosted-execution-" + name, runStatus="COMPLETED",
                             kernelLanguage=name, kernelArtifactDigest=digest, providerLanguage=name,
                             providerProfileId="sfx-api-acceptance-" + name + "-only").items():
            expected["T8"][name + "." + k] = value
    for key, assertions in expected.items():
        check = checks[key] = deepcopy(template)
        check["bindings"]["e"] = ref("checks." + key)
        result = dict(kind=lit("OBSERVED"), runIds=ref("runIds", "e"), observed=ref("observed", "e"))
        check["value"]["else"] = choose(matches({"observed." + k: v for k, v in assertions.items()}),
            obj(**result, status=lit("PASSED")),
            obj(**result, status=lit("FAILED"), finding=lit("Measurements differ from the discovered profile.")))
    fields["status"]["when"] = matches({k + ".status": "PASSED" for k in checks})


def project(doc, discovery):
    name = doc["capabilityId"]
    if name == "read-run-state":
        # Keep the serving three-step read. SDA 01ac26e3 returns only the nested
        # invocation envelope, so the experimental bounds call loses the authorized answer.
        graph = doc["graphSource"]
        timing = next((t for t in graph["semanticTransformations"] if t["id"] == "read-run-state-timing"), None)
        if timing:
            select = next(t for t in graph["semanticTransformations"] if t["id"] == "read-run-state-select")
            select["expression"] = timing["expression"]["value"]["fields"]["answer"]
            graph["semanticTransformations"].remove(timing)
            ports = graph["interfaceAuthority"]["portBindings"]
            ports[:] = [p for p in ports if not p["portId"].endswith(("-bounds", "-timing"))]
            ops = graph["executionAuthorities"][0]["operations"]
            ops[:] = [op for op in ops if not op["portId"].endswith(("-bounds", "-timing"))]
    elif name == "read-hosted-execution-profile":
        binding(doc, "answer")["expression"] = lit(discovery)
    elif name == "accept-hosted-execution-profile":
        config = binding(doc, "exchange")
        config["receiptVersion"] = "v2"
        evaluator(config["receiptExpression"], discovery)
        plan = binding(doc, "authorize")["expression"]["fields"]["context"]["fields"]["plan"]
        plan["values"][0]["value"]["budgetMs"] = json.loads(discovery["profileText"])["acceptance"]["coordinator"]["budgetMs"]
        plan["values"][0]["value"]["languages"] = [x["language"] for x in json.loads(discovery["profileText"])["runtime"]["languages"]]
    elif name == "read-hosted-execution-acceptance":
        for port in doc["graphSource"]["interfaceAuthority"]["portBindings"]:
            config = port.get("configuration", {})
            if "recordDirectory" in config:
                config["receiptVersion"] = "v2"
    return doc
