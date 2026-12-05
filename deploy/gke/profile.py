"""Build the GKE variant of the pinned v5 host or a separate v5 verifier."""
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
    for entry in index["capabilities"]:
        path = bundle / entry["document"]
        raw = path.read_bytes()
        if pin(raw) != entry["sha256Base64"]:
            raise ValueError(path)
        original = raw.decode()
        changed = adapt(original, digest) if OLD in original else original
        if changed != original:
            doc = json.loads(changed)
            graph = json.dumps(doc["graphSource"], ensure_ascii=False, separators=(",", ":")).encode()
            for row in doc["closure"]:
                row["scenario_definition_digest"] = pin(graph)
            path.write_bytes(encode(doc))
            entry["sha256Base64"] = pin(path.read_bytes())
    manifest.write_bytes(encode(index))
    authority = root / "providers/host-provider-authority.json"
    source = authority.read_text()
    if old_pin not in source:
        raise ValueError("Missing bundle pin")
    authority.write_bytes(source.replace(old_pin, pin(manifest.read_bytes())).encode())
    print(digest)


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
