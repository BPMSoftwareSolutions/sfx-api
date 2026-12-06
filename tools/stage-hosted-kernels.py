"""Stage one Linux install per kernel language and derive its resident command from its published manifest.

The languages are the ones sfx-api.config.json gives workers, each staged from the same SDA revision:

    python tools/stage-hosted-kernels.py <repo> <target> <csharp> <node> <python> <sda-checkout> [<java>]
"""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

ENTRY_ARGUMENTS = ['--stdin-envelope', '--config', 'kernel-host.json']
# The interpreter each language's command starts with. An install manifest records the installing machine's own
# interpreter path (entryInterpreter), so the image's is named here; C# runs its published entry point directly.
INTERPRETERS = {'node': ['node'], 'python': ['python3', '-I', '-S', '-B'], 'java': ['java']}


FACT_KINDS = 'conformance/corpus/runtime-facts/execution-fact-kinds.v1.json'


def runtime_authority(checkout, revision):
    archive = subprocess.check_output(['git', '-C', str(checkout), 'archive', revision, 'kernel/contracts', 'kernel/schemas',
                                       FACT_KINDS])
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        return {item.name: files.extractfile(item).read() for item in files if item.isfile()}


def entry_command(language, manifest, root, source):
    """The resident command of one install at its image root: the manifest's entry arguments before the one-shot
    envelope and boot configuration, which the host replaces with its own."""
    args = manifest['entryArgs']
    if args[-3:] != ENTRY_ARGUMENTS:
        raise ValueError(f'Unexpected entry arguments in {source}')
    command = ['./' + manifest['entryPoint']] if language == 'csharp' else list(INTERPRETERS[language])
    if language == 'node':
        command.extend('--allow-fs-read=' + path for path in
                       (root + '/sfx-kernel-host.json', root + '/' + FACT_KINDS,
                        '/opt/sfx/providers', '/opt/sfx/authorities/host-bundle',
                        '/opt/sfx/node_modules'))
    command.extend(arg.replace('{installRoot}', root) for arg in args[:-3])
    return command


def stage(repo, target, installs, checkout):
    config = json.loads((repo / 'sfx-api.config.json').read_bytes())
    running = set(config['workers']['instances'])
    if set(installs) != running:
        raise ValueError('Stage one install for each language sfx-api.config.json runs (' + ', '.join(sorted(running))
                         + '), not ' + ', '.join(sorted(installs)))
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
        command = entry_command(language, manifest, root, source)
        config['languages'][language] = {'installDigest': digest, 'root': root, 'command': command}
        if language == 'java':
            classpath = command[command.index('-cp') + 1]
            relative = Path(classpath).relative_to(root)
            if '..' in relative.parts or not (source / relative).exists():
                raise ValueError(f'Java classpath is missing from {source}')
            (target / 'kernel-java.classpath').write_text(classpath + '\n', encoding='utf-8', newline='\n')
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
        # opens contract and schema files relative to sdaRoot. Fact producers also
        # load the shared kind mapping at emission, including in resident runs.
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
        # A governed kernel boots with its own configuration, whose declared changes commit
        # (governed-estate-change.feature).
        if config.get('governed', {}).get('instances', {}).get(language):
            shutil.copyfile(repo / f'deploy/kernel-host{suffix}.governed.json', destination / 'sfx-kernel-host.governed.json')
    (target / 'sfx-api.config.json').write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    repo, target, csharp, node, python, checkout, *rest = map(Path, sys.argv[1:])
    installs = {'csharp': csharp, 'node': node, 'python': python}
    if rest:
        installs['java'], = rest
    stage(repo, target, installs, checkout)
