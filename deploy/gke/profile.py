"""Build GKE discovery and acceptance from the installed release, retaining v5 readback."""
import base64
import hashlib
import json
from pathlib import Path
import sys

OLD = "9760b6001d84576090a47a1ac02a4db5d728fdb1aea8cbef66b57376ff152f33"
ORIGIN = "api-staging.sidefx.io"


def pin(data):
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def adapt(text, digest):
    for slash in ("", "\\", "\\\\"):
        separator = slash + "."
        text = text.replace(separator.join("sfx-api-test.azurewebsites.net".split(".")),
                            separator.join(ORIGIN.split(".")))
    if "azurewebsites" in text:
        raise ValueError("Unexpected Azure origin")
    return text.replace("sfx-api-test", "sfx-api-staging").replace(OLD, digest)


def host(root):
    profile = root / "contracts/sfx-api-hosted-csharp.v1.profile.json"
    if hashlib.sha256(profile.read_bytes()).hexdigest() != OLD:
        raise ValueError("Expected the pinned Azure v5 profile")
    updated = adapt(profile.read_text(), OLD).encode()
    digest = hashlib.sha256(updated).hexdigest()
    profile.write_bytes(updated)
    for schema in profile.parent.glob("*.schema.json"):
        schema.write_bytes(adapt(schema.read_text(), digest).encode())
    bundle = root / "authorities/host-bundle"
    manifest = bundle / "manifest.json"
    old_pin = pin(manifest.read_bytes())
    index = json.loads(manifest.read_bytes())
    config = json.loads((root / "sfx-api.config.json").read_bytes())
    discovery = None
    if "languages" in config:
        import multilingual
        # One coordinator, one large output transfer and two independent requests. The owner raised it from three on
        # 2026-12-06, until the load test sets it (host-facade.feature, @slo:pod-resources).
        config["kernel"]["instances"]["csharp"] = 4
        (root / "sfx-api.config.json").write_bytes(encode(config))
        discovery = multilingual.build(root, config, json.loads(updated))
        sys.path.insert(0, str(root / "providers/schema-python"))
        import jsonschema
        schema = json.loads((profile.parent / "hosted-execution-profile.v2.schema.json").read_bytes())
        jsonschema.Draft202012Validator(schema).validate(json.loads(discovery["profileText"]))
    for entry in index["capabilities"]:
        path = bundle / entry["document"]
        raw = path.read_bytes()
        if pin(raw) != entry["sha256Base64"]:
            raise ValueError(path)
        original = raw.decode()
        changed = adapt(original, digest) if OLD in original else original
        if discovery:
            changed = changed.replace("sha256:" + digest, discovery["profileDigest"])
            for contract in ("hosted-execution-acceptance", "hosted-execution-acceptance-read-result"):
                changed = changed.replace(contract + ".v1", contract + ".v2")
            doc = multilingual.project(json.loads(changed), discovery)
            if doc != json.loads(original):
                changed = encode(doc).decode()
        if changed != original:
            doc = json.loads(changed)
            graph = json.dumps(doc["graphSource"], ensure_ascii=False, separators=(",", ":")).encode()
            for row in doc["closure"]:
                row["scenario_definition_digest"] = pin(graph)
            path.write_bytes(encode(doc))
            entry["sha256Base64"] = pin(path.read_bytes())
    manifest.write_bytes(encode(index))
    # Every resident kernel admits this same manifest through its own authority.
    new_pin = pin(manifest.read_bytes())
    for language in config.get("languages", {"csharp": {}}):
        suffix = "" if language == "csharp" else "." + language
        authority = root / "providers" / f"host-provider-authority{suffix}.json"
        source = authority.read_text(encoding="utf-8")
        if old_pin not in source:
            raise ValueError(f"Missing bundle pin in {authority}")
        authority.write_bytes(source.replace(old_pin, new_pin).encode())
    print(discovery["profileDigest"] if discovery else digest)


if __name__ == "__main__":
    if sys.argv[1] == "host":
        host(Path("/opt/sfx"))
    elif sys.argv[1] == "client":
        import shutil
        source, dest = map(Path, sys.argv[2:4])
        digest = sys.argv[4]
        if len(bytes.fromhex(digest)) != 32:
            raise ValueError("Invalid profile digest")
        dest.mkdir(parents=True, exist_ok=False)
        for file in source.iterdir():
            if file.is_file():
                shutil.copy2(file, dest / file.name)
        for name in ("hosted-acceptance.mjs", "hosted-validators.cjs"):
            path = dest / name
            path.write_bytes(adapt(path.read_text(encoding="utf-8"), digest).encode())
    else:
        raise ValueError("Expected host or client")
