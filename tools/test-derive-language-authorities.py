"""Prove each language's authority is derived from the C# one, declares each profile once, and drifts nowhere."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('derive', Path(__file__).with_name('derive-language-authorities.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

CSHARP = [{'bind': 'value', 'invocation': 'new X'}]
NODE = [{'bind': 'value', 'invocation': 'createRequire'}]
PYTHON = [{'bind': 'value', 'invocation': 'import_module'}]


def operation(program):
    return {'operationId': 'read-document', 'parameters': [{'name': 'path', 'source': 'input', 'path': 'path'}],
            'result': {'from': 'value'}, 'program': program}


def load(root, name):
    return json.loads((root / 'providers' / name).read_text(encoding='utf-8'))


def languages(authority):
    return [(entry['providerProfileId'], entry['language']) for entry in authority['declaredProviders']]


class DeriveTest(unittest.TestCase):
    def fixture(self, root, csharp_in_authority=CSHARP, port='sda-kernel-declared-read-port.v1', extra=()):
        (root / 'providers').mkdir()
        authority = {
            'meaning': 'The host.',
            'eventPorts': [{'platformCapabilityId': port, 'kind': 'direct', 'invocation': 'configuration',
                            'providerModule': 'bootstrap/RequestNamedCapabilityInvocationProvider.cs',
                            'providerExport': 'InvokeConfiguredCapability', 'configuration': {'graphSource': {'pin': 'p'}}}],
            'overlayBindings': [{'mechanicId': 'sfx-api-host-bundle-read-port.v1', 'providerProfileId': 'sfx-api-host-bundle-read'}],
            'declaredProviders': [
                {'providerProfileId': 'sfx-api-host-bundle-read', 'language': 'csharp', 'type': 'X', 'method': '.ctor',
                 'effectClassification': 'observation', 'operations': [operation(csharp_in_authority)],
                 'sourceProviderDefinitionDigest': 'sha256:old'},
                {'providerProfileId': 'sfx-api-acceptance-python-only', 'language': 'python', 'module': 'json',
                 'export': 'dumps', 'effectClassification': 'observation', 'operations': [operation([])],
                 'sourceProviderDefinitionDigest': 'sha256:old'},
                {'providerProfileId': 'unrelated', 'language': 'csharp', 'type': 'Y', 'method': 'Z',
                 'effectClassification': 'observation', 'sourceProviderDefinitionDigest': 'sha256:unrelated'},
                *extra]}
        (root / 'providers/host-provider-authority.json').write_text(json.dumps(authority), encoding='utf-8')
        bundle = {'dependencyId': 'sfx-api-host-bundle',
                  'runtimes': {'csharp': {}, 'node': {'package': 'node:module', 'export': 'createRequire'},
                               'python': {'package': 'importlib', 'export': 'import_module'}},
                  'operations': [{'operationId': 'read-document', 'parameters': operation([])['parameters'],
                                  'result': {'from': 'value'},
                                  'programs': {'csharp': CSHARP, 'node': NODE, 'python': PYTHON}}]}
        (root / 'providers/sfx-api-host-bundle.dependency.json').write_text(json.dumps(bundle), encoding='utf-8')
        python_only = {'dependencyId': 'sfx-api-acceptance-python-only',
                       'runtimes': {'python': {'package': 'importlib', 'export': 'import_module'}},
                       'operations': [{'operationId': 'answer', 'parameters': [], 'result': {'from': 'value'},
                                       'programs': {'python': PYTHON}}]}
        (root / 'providers/sfx-api-acceptance-python-only.dependency.json').write_text(json.dumps(python_only), encoding='utf-8')

    def test_each_authority_declares_each_profile_once_in_its_language(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            module.derive(root)
            csharp, node, python = (load(root, 'host-provider-authority.json'),
                                    load(root, 'host-provider-authority.node.json'),
                                    load(root, 'host-provider-authority.python.json'))
            self.assertEqual(languages(csharp), [('sfx-api-host-bundle-read', 'csharp'),
                                                 ('sfx-api-acceptance-python-only', 'python'), ('unrelated', 'csharp')])
            self.assertEqual(languages(node), [('sfx-api-host-bundle-read', 'node'),
                                               ('sfx-api-acceptance-python-only', 'python'), ('unrelated', 'csharp')])
            self.assertEqual(languages(python), [('sfx-api-host-bundle-read', 'python'),
                                                 ('sfx-api-acceptance-python-only', 'python'), ('unrelated', 'csharp')])
            self.assertEqual(csharp['declaredProviders'][0]['operations'][0]['program'], CSHARP)
            self.assertNotEqual(csharp['declaredProviders'][0]['sourceProviderDefinitionDigest'], 'sha256:old')
            self.assertEqual((csharp['declaredProviders'][1]['module'], csharp['declaredProviders'][1]['export']),
                             ('importlib', 'import_module'))
            self.assertEqual(csharp['declaredProviders'][2]['sourceProviderDefinitionDigest'], 'sha256:unrelated')
            self.assertEqual((node['declaredProviders'][0]['module'], node['declaredProviders'][0]['operations'][0]['program']),
                             ('node:module', NODE))
            self.assertEqual(python['declaredProviders'][0]['operations'][0]['program'], PYTHON)
            self.assertEqual(csharp['eventPorts'][0]['providerModule'], 'bootstrap/RequestNamedCapabilityInvocationProvider.cs')
            for language, derived in (('node', node), ('python', python)):
                port_module, export = module.PORT_MODULES['sda-kernel-declared-read-port.v1'][language]
                self.assertEqual((derived['eventPorts'][0]['providerModule'], derived['eventPorts'][0]['providerExport']),
                                 (port_module, export))
                self.assertEqual(derived['eventPorts'][0]['configuration'], csharp['eventPorts'][0]['configuration'])
                self.assertEqual(derived['overlayBindings'], csharp['overlayBindings'])
            before = [path.read_bytes() for path in sorted((root / 'providers').glob('host-provider-authority*.json'))]
            module.derive(root)
            after = [path.read_bytes() for path in sorted((root / 'providers').glob('host-provider-authority*.json'))]
            self.assertEqual(before, after)

    def test_refuses_a_csharp_program_the_authority_does_not_carry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root, csharp_in_authority=[{'bind': 'value', 'invocation': 'new Other'}])
            with self.assertRaises(module.DerivationRefused):
                module.derive(root)

    def test_refuses_an_event_port_with_no_module_for_a_language(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root, port='some-other-port.v1')
            with self.assertRaises(module.DerivationRefused):
                module.derive(root)
            self.assertFalse((root / 'providers/host-provider-authority.node.json').exists())

    def test_refuses_a_profile_declared_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            twice = {'providerProfileId': 'sfx-api-host-bundle-read', 'language': 'node', 'module': 'node:module',
                     'export': 'createRequire', 'effectClassification': 'observation'}
            self.fixture(root, extra=(twice,))
            before = (root / 'providers/host-provider-authority.json').read_bytes()
            with self.assertRaises(module.DerivationRefused):
                module.derive(root)
            self.assertEqual((root / 'providers/host-provider-authority.json').read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
