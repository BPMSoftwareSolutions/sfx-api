"""Compute the host-files attestation from a staged context or its installed image."""
import hashlib
import json
from pathlib import Path


def host_files_digest(base, kernel_directory=None):
    base = Path(base)
    config = json.loads((base / "sfx-api.config.json").read_bytes())
    files = ["host/serve.py", "sfx-api.config.json", "start.sh"]
    if (base / "providers/hosted/catalog_snapshot.py").is_file():
        files.extend(["providers/hosted/catalog_snapshot.py", "providers/hosted/catalog_read.mjs",
                      "providers/hosted/catalog_publisher.py"])
    installs = config.get("languages", {})
    if not installs:
        files.append(Path(config["kernel"]["root"]) / "kernel-host.json")
    files.extend(["providers/host-provider-authority.json", "providers/hosted/Sfx.HostedProviders.dll",
                  "providers/hosted/validate.py", "contracts/validate-hosted-execution-receipt.py",
                  "providers/content/package.py", "providers/content/requirements.txt", "host/host_files.py"])
    for language, install in installs.items():
        installed_root = Path(install["root"])
        boot = installed_root if kernel_directory is None else Path(kernel_directory) / installed_root.name
        files.append(boot / "sfx-kernel-host.json")
        if language != "csharp":
            files.append(f"providers/host-provider-authority.{language}.json")
        if language == "node" and "--allow-fs-read=/opt/sfx/node_modules" in install.get("command", []):
            modules = base / "node_modules"
            for package in ("validator", "sfx-flight-foundation"):
                if not (modules / package / "package.json").is_file():
                    raise ValueError(f"Missing Node provider package {package}")
                files.extend(sorted(path.relative_to(base).as_posix()
                                    for path in (modules / package).rglob("*") if path.is_file()))
        if language == "java":
            sources = base / "providers/hosted/java/src"
            java_files = sorted(path.relative_to(base).as_posix() for path in sources.rglob("*.java"))
            if not java_files:
                raise ValueError("Missing Java provider sources")
            files.extend(java_files)
    digest = hashlib.sha256()
    for name in files:
        digest.update((base / name).read_bytes())
    return "sha256:" + digest.hexdigest()
