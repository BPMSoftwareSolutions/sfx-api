"""Prove kernel staging derives each language's resident command from its manifest and stages only configured languages.

    python tools/test-stage-hosted-kernels.py
"""
import importlib.util
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('stage', Path(__file__).with_name('stage-hosted-kernels.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

# The entry arguments SDA 5d48c96's Java installer (KernelInstall.java) writes for a class-directory build.
JAVA_ENTRY_ARGS = ['-cp', '{installRoot}/languages/java/classes', 'scenario.kernel.kernel.bootstrap.KernelEntry',
                   '--stdin-envelope', '--config', 'kernel-host.json']


def manifest_for(language, install):
    """The manifest a committed command was staged from: its arguments after the interpreter (and node's host-added
    read grants), with the install root as the installer's token."""
    command, root = install['command'], install['root']
    if language == 'csharp':
        return {'entryPoint': command[0][2:], 'entryArgs': [*command[1:], *module.ENTRY_ARGUMENTS]}
    skip = len(module.INTERPRETERS[language]) + (5 if language == 'node' else 0)
    return {'entryArgs': [arg.replace(root, '{installRoot}') for arg in command[skip:]] + module.ENTRY_ARGUMENTS}


class StageTest(unittest.TestCase):
    def test_reproduces_each_committed_command(self):
        config = json.loads((ROOT / 'sfx-api.config.json').read_bytes())
        for role in ('kernel', 'workers', 'bridges', 'publisher', 'drawings', 'bookkeeping', 'facts'):
            self.assertLessEqual(set(config[role]['instances']), set(config['languages']), role)
        for language, install in config['languages'].items():
            with self.subTest(language=language):
                self.assertEqual(module.entry_command(language, manifest_for(language, install), install['root'], language),
                                 install['command'])

    def test_java_runs_the_installed_classes_on_the_image_java(self):
        root = '/opt/sfx/kernel/' + 'a' * 64
        self.assertEqual(module.entry_command('java', {'entryArgs': JAVA_ENTRY_ARGS}, root, 'java install'),
                         ['java', '-cp', root + '/languages/java/classes', 'scenario.kernel.kernel.bootstrap.KernelEntry'])

    def test_java_uses_the_jar_named_by_the_manifest(self):
        root = '/opt/sfx/kernel/' + 'b' * 64
        args = list(JAVA_ENTRY_ARGS)
        args[1] = '{installRoot}/languages/java/scenario-kernel.jar'
        command = module.entry_command('java', {'entryArgs': args}, root, 'java install')
        self.assertEqual(command[2], root + '/languages/java/scenario-kernel.jar')

    def test_build_and_deployed_host_attest_the_same_bytes(self):
        digest = runpy.run_path(str(ROOT / 'host/host_files.py'))['host_files_digest']
        with tempfile.TemporaryDirectory() as directory:
            stage, image = (Path(directory) / name for name in ('stage', 'image'))
            names = ('host/serve.py', 'host/host_files.py', 'start.sh', 'providers/host-provider-authority.json',
                     'providers/hosted/Sfx.HostedProviders.dll', 'providers/hosted/validate.py',
                     'contracts/validate-hosted-execution-receipt.py', 'providers/content/package.py',
                     'providers/content/requirements.txt', 'providers/host-provider-authority.java.json',
                     'providers/hosted/java/src/Provider.java', 'boot/123/sfx-kernel-host.json',
                     'providers/host-provider-authority.node.json', 'boot/456/sfx-kernel-host.json',
                     'node_modules/validator/package.json', 'node_modules/sfx-flight-foundation/package.json',
                     'node_modules/sfx-flight-foundation/src/lib/flight-release.js')
            for name in names:
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(name.encode())
            install = image / 'kernel/123'
            config = {'languages': {'java': {'root': str(install)},
                                    'node': {'root': str(image / 'kernel/456'),
                                             'command': ['node', '--allow-fs-read=/opt/sfx/node_modules']}}}
            (stage / 'sfx-api.config.json').write_text(json.dumps(config), encoding='utf-8')
            shutil.copytree(stage, image)
            (image / 'boot').rename(image / 'kernel')
            expected = digest(stage, 'boot')
            self.assertEqual(digest(image), expected)
            for name in ('providers/hosted/java/src/Provider.java',
                         'node_modules/sfx-flight-foundation/src/lib/flight-release.js'):
                with self.subTest(name=name):
                    (image / name).write_bytes(b'changed')
                    self.assertNotEqual(digest(image), expected)
                    shutil.copyfile(stage / name, image / name)

    def test_refuses_unexpected_entry_arguments(self):
        with self.assertRaises(ValueError):
            module.entry_command('java', {'entryArgs': JAVA_ENTRY_ARGS[:-1]}, '/opt/sfx/kernel/x', 'java install')

    def test_stages_exactly_the_languages_the_config_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            unused = target / 'unused'
            four = {language: unused for language in ('csharp', 'node', 'python', 'java')}
            without_java = {language: unused for language in ('csharp', 'node', 'python')}
            for installs in (without_java, {**four, 'go': unused}):
                with self.subTest(installs=sorted(installs)), self.assertRaises(ValueError):
                    module.stage(ROOT, target, installs, unused)
            self.assertEqual(list(target.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
