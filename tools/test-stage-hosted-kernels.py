"""Prove kernel staging derives each language's resident command from its manifest and stages only configured languages.

    python tools/test-stage-hosted-kernels.py
"""
import importlib.util
import json
from pathlib import Path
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
    skip = len(module.INTERPRETERS[language]) + (3 if language == 'node' else 0)
    return {'entryArgs': [arg.replace(root, '{installRoot}') for arg in command[skip:]] + module.ENTRY_ARGUMENTS}


class StageTest(unittest.TestCase):
    def test_reproduces_each_committed_command(self):
        config = json.loads((ROOT / 'sfx-api.config.json').read_bytes())
        for language, install in config['languages'].items():
            with self.subTest(language=language):
                self.assertEqual(module.entry_command(language, manifest_for(language, install), install['root'], language),
                                 install['command'])

    def test_java_runs_the_installed_classes_on_the_image_java(self):
        root = '/opt/sfx/kernel/' + 'a' * 64
        self.assertEqual(module.entry_command('java', {'entryArgs': JAVA_ENTRY_ARGS}, root, 'java install'),
                         ['java', '-cp', root + '/languages/java/classes', 'scenario.kernel.kernel.bootstrap.KernelEntry'])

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
