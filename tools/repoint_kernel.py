"""Repoint an exact deployed image at a new kernel install, as a forward layer.

    python3 repoint_kernel.py --root /opt/sfx --from <old digest> --to <new digest>

The new install must already sit at <root>/kernel/<new digest> with its install manifest naming that digest and a
linux-x64 csharp kernel. The script copies the host's boot configuration (kernel-host.json) from the old install,
unchanged, and repoints sfx-api.config.json's kernel.root, which every kernel role starts in. It writes nothing unless
the config's root is the old install and the old install's boot configuration exists. The old install stays in place
for rollback.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys


def repoint(root, old, new):
    kernels = root / 'kernel'
    old_root, new_root = kernels / old, kernels / new
    config_path = root / 'sfx-api.config.json'
    config = json.loads(config_path.read_bytes())
    if config['kernel']['root'] != str(old_root).replace('\\', '/'):
        raise SystemExit(f"kernel.root is {config['kernel']['root']}, not {old_root}")
    boot = old_root / 'kernel-host.json'
    if not boot.is_file():
        raise SystemExit(f'{boot} is missing')
    manifest = json.loads((new_root / 'kernel-install-manifest.json').read_bytes())
    if (manifest['artifactDigest'] != 'sha256:' + new or manifest['kernelLanguage'] != 'csharp'
            or manifest['rid'] != 'linux-x64'):
        raise SystemExit(f'{new_root} is not the linux-x64 csharp install {new}')
    shutil.copyfile(boot, new_root / 'kernel-host.json')
    config['kernel']['root'] = str(new_root).replace('\\', '/')
    config_path.write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    print(f"kernel.root {old} -> {new} (SDA {manifest['sdaRevision']})")


if __name__ == '__main__':
    arguments = argparse.ArgumentParser()
    arguments.add_argument('--root', type=Path, required=True)
    arguments.add_argument('--from', dest='old', required=True)
    arguments.add_argument('--to', dest='new', required=True)
    options = arguments.parse_args()
    repoint(options.root, options.old, options.new)
    sys.exit(0)
