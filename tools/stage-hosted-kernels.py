"""Stage three Linux installs and derive their resident commands from the published manifests."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile


def runtime_authority(checkout, revision):
    archive = subprocess.check_output(['git', '-C', str(checkout), 'archive', revision, 'kernel/contracts', 'kernel/schemas'])
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        return {item.name: files.extractfile(item).read() for item in files if item.isfile()}


def stage(repo, target, installs, checkout):
    config = json.loads((repo / 'sfx-api.config.json').read_bytes())
    revision = None
    for language, source in installs.items():
        manifest = json.loads((source / 'kernel-install-manifest.json').read_bytes())
        digest = manifest['artifactDigest']
        if (manifest['kernelLanguage'] != language or manifest['rid'] != 'linux-x64'
                or digest != 'sha256:' + source.name or manifest['sourceState'] != 'clean'):
            raise ValueError(f'{source} is not a clean Linux x64 {language} kernel install')
        if revision and revision != manifest['sdaRevision']:
            raise ValueError('Kernel installs must share an SDA revision')
        if not revision:
            revision = manifest['sdaRevision']
            authority = runtime_authority(checkout, revision)
        root = '/opt/sfx/kernel/' + source.name
        command = {'csharp': ['./' + manifest['entryPoint']], 'node': ['node'],
                   'python': ['python3', '-I', '-S', '-B']}[language]
        args = manifest['entryArgs']
        if args[-3:] != ['--stdin-envelope', '--config', 'kernel-host.json']:
            raise ValueError(f'Unexpected entry arguments in {source}')
        if language == 'node':
            command.extend('--allow-fs-read=' + path for path in
                           (root + '/sfx-kernel-host.json', '/opt/sfx/providers', '/opt/sfx/authorities/host-bundle'))
        command.extend(arg.replace('{installRoot}', root) for arg in args[:-3])
        config['languages'][language] = {'installDigest': digest, 'root': root, 'command': command}
        # npm file dependencies are relative Linux symlinks. A Windows tree
        # copy dereferences them, changing both ESM resolution and the install digest.
        archive = (target / f'kernel-{language}.tar').resolve()
        if os.name == 'nt':
            def linux_path(path):
                return subprocess.check_output(['wsl', '-d', 'Ubuntu', '--exec', 'wslpath', '-u', str(path)],
                                               encoding='utf-8').strip()
            command_tar = ['wsl', '-d', 'Ubuntu', '--exec', 'tar', '-cf', linux_path(archive),
                           '-C', linux_path(source.resolve().parent), source.name]
        else:
            command_tar = ['tar', '-cf', str(archive), '-C', str(source.resolve().parent), source.name]
        subprocess.run(command_tar, check=True)
        destination = target / 'boot' / source.name
        destination.mkdir(parents=True)
        # SDA's installers include semantic-authority. Delivery admission also
        # opens contract and schema files relative to sdaRoot, including R5/R6.
        pin = hashlib.sha256()
        for name, data in sorted(authority.items()):
            present = source / name
            if present.is_file() and present.read_bytes() != data:
                raise ValueError(f'{present} differs from {revision}')
            output = destination / name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
            pin.update(name.encode() + b'\0' + hashlib.sha256(data).digest())
        config['languages'][language]['runtimeAuthorityDigest'] = 'sha256:' + pin.hexdigest()
        suffix = '' if language == 'csharp' else '.' + language
        shutil.copyfile(repo / f'deploy/kernel-host{suffix}.json', destination / 'sfx-kernel-host.json')
    (target / 'sfx-api.config.json').write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    repo, target, csharp, node, python, checkout = map(Path, sys.argv[1:])
    stage(repo, target, {'csharp': csharp, 'node': node, 'python': python}, checkout)
