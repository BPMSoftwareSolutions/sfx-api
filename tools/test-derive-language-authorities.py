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
JAVA = [{'bind': 'value', 'invocation': 'new java.util.LinkedHashMap'}]


def operation(program):
    return {'operationId': 'read-document', 'parameters': [{'name': 'path', 'source': 'input', 'path': 'path'}],
            'result': {'from': 'value'}, 'program': program}


RUNNER = {'capabilityId': 'run-declared-graph', 'rootScenarioId': 'run-declared-graph'}
ESTATE = {'mechanicId': 'estate-read-port.v1', 'replaces': 'sda-kernel-built-in-read.v1', 'sources': 'providers/hosted/java/src',
          'declaredProvider': {'providerProfileId': 'estate-read', 'language': 'java', 'providerModule': 'E', 'providerAssembly': 'classes',
                               'providerExport': 'create', 'factory': True, 'effectClassification': 'observation'},
          'configuration': {'connectionEnvironment': 'DB_CONNECTION_STRING'}}


CHANNEL = {'platformCapabilityId': 'sda-kernel-trusted-channel-port.v1', 'kind': 'direct', 'invocation': 'configuration',
           'providerModule': 'C', 'providerExport': 'material'}


RUNNER_PORT = {'platformCapabilityId': 'sda-kernel-declared-change-runner-port.v1', 'kind': 'direct',
               'invocation': 'configuration', 'providerModule': 'R', 'providerExport': 'execute',
               'configuration': {'mode': 'preflight'}}


def port_graph(read_step='sda-kernel-built-in-read.v1'):
    steps = [{'portId': 'bundle', 'platformCapabilityId': 'sfx-api-host-bundle-read-port.v1', 'configuration': {}}]
    if read_step:
        steps.append({'portId': 'session', 'platformCapabilityId': read_step, 'configuration': {}})
    return {'pin': 'p', 'interfaceAuthority': {'portBindings': steps}}


# The fixture's own tables: the bundle read, the deployed trace profile and the Python-only probe; no host module ports.
FIXTURE_PROGRAMS = {('sfx-api-host-bundle', 'read-document'): 'sfx-api-host-bundle-read',
                    ('sfx-api-run-trace', 'encode-chunk'): 'sfx-api-run-trace-encode.v2',
                    ('sfx-api-acceptance-python-only', 'answer'): 'sfx-api-acceptance-python-only'}


def derive(root, programs=None, ports=None):
    return module.derive(root, {**FIXTURE_PROGRAMS, **(programs or {})}, ports or {})


def load(root, name):
    return json.loads((root / 'providers' / name).read_text(encoding='utf-8'))


def languages(authority):
    return [(entry['providerProfileId'], entry['language']) for entry in authority['declaredProviders']]


class DeriveTest(unittest.TestCase):
    def fixture(self, root, csharp_in_authority=CSHARP, port='sda-kernel-declared-read-port.v1', extra=(), java=None,
                read_step='sda-kernel-built-in-read.v1'):
        (root / 'providers/hosted/java/src/sfx').mkdir(parents=True)
        (root / 'providers/hosted/java/src/sfx/E.java').write_text('class E {}\n', encoding='utf-8')
        (root / 'providers/host-graph-runner.json').write_text(json.dumps({'graphSource': RUNNER}), encoding='utf-8')
        (root / 'providers/sfx-sqlserver-read-provider.json').write_text(json.dumps(ESTATE), encoding='utf-8')
        (root / 'providers/host-trusted-channel.json').write_text(json.dumps({'eventPort': CHANNEL}), encoding='utf-8')
        (root / 'providers/host-declared-change-runner.json').write_text(json.dumps({'eventPort': RUNNER_PORT}), encoding='utf-8')
        authority = {
            'meaning': 'The host.',
            'eventPorts': [{'platformCapabilityId': port, 'kind': 'direct', 'invocation': 'configuration',
                            'providerModule': 'bootstrap/RequestNamedCapabilityInvocationProvider.cs',
                            'providerExport': 'InvokeConfiguredCapability',
                            'configuration': {'graphSource': port_graph(read_step)}}],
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
        # Use the deployed trace profile, including the v2 nativeEvents projection.
        providers = module.ROOT / 'providers'
        trace = 'sfx-api-run-trace.dependency.json'
        (root / 'providers' / trace).write_bytes((providers / trace).read_bytes())
        trace_entry = next(p for p in load(module.ROOT, 'host-provider-authority.json')['declaredProviders']
                           if p['providerProfileId'] == 'sfx-api-run-trace-encode.v2')
        authority['declaredProviders'].append(trace_entry)
        (root / 'providers/host-provider-authority.json').write_text(json.dumps(authority), encoding='utf-8')
        bundle = {'dependencyId': 'sfx-api-host-bundle',
                  'runtimes': {'csharp': {}, 'node': {'package': 'node:module', 'export': 'createRequire'},
                               'python': {'package': 'importlib', 'export': 'import_module'}},
                  'operations': [{'operationId': 'read-document', 'parameters': operation([])['parameters'],
                                  'result': {'from': 'value'},
                                  'programs': {'csharp': CSHARP, 'node': NODE, 'python': PYTHON}}]}
        if java is not None:
            bundle['runtimes']['java'] = {'package': 'java.security.MessageDigest'}
            bundle['operations'][0]['programs']['java'] = java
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
            derive(root)
            csharp, node, python, java = (load(root, 'host-provider-authority.json'),
                                          load(root, 'host-provider-authority.node.json'),
                                          load(root, 'host-provider-authority.python.json'),
                                          load(root, 'host-provider-authority.java.json'))
            self.assertEqual(languages(csharp), [('sfx-api-host-bundle-read', 'csharp'),
                                                 ('sfx-api-acceptance-python-only', 'python'), ('unrelated', 'csharp'),
                                                 ('sfx-api-run-trace-encode.v2', 'csharp')])
            self.assertEqual(languages(node), [('sfx-api-host-bundle-read', 'node'),
                                               ('sfx-api-acceptance-python-only', 'python'), ('unrelated', 'csharp'),
                                               ('sfx-api-run-trace-encode.v2', 'csharp')])
            self.assertEqual(languages(python), [('sfx-api-host-bundle-read', 'python'),
                                                 ('sfx-api-acceptance-python-only', 'python'), ('unrelated', 'csharp'),
                                                 ('sfx-api-run-trace-encode.v2', 'csharp')])
            self.assertEqual(csharp['declaredProviders'][0]['operations'][0]['program'], CSHARP)
            self.assertNotEqual(csharp['declaredProviders'][0]['sourceProviderDefinitionDigest'], 'sha256:old')
            self.assertEqual((csharp['declaredProviders'][1]['module'], csharp['declaredProviders'][1]['export']),
                             ('importlib', 'import_module'))
            self.assertEqual(csharp['declaredProviders'][2]['sourceProviderDefinitionDigest'], 'sha256:unrelated')
            self.assertEqual((node['declaredProviders'][0]['module'], node['declaredProviders'][0]['operations'][0]['program']),
                             ('node:module', NODE))
            self.assertEqual(python['declaredProviders'][0]['operations'][0]['program'], PYTHON)
            # The bundle read declares no java program here, so the Java authority keeps the C# entry, which a Java
            # kernel refuses PROVIDER_LANGUAGE_UNAVAILABLE when a plan binds it. It adds the estate-read provider.
            self.assertEqual(languages(java), [('sfx-api-host-bundle-read', 'csharp'),
                                               ('sfx-api-acceptance-python-only', 'python'), ('unrelated', 'csharp'),
                                               ('sfx-api-run-trace-encode.v2', 'java'), ('estate-read', 'java')])
            self.assertEqual(csharp['eventPorts'][0]['providerModule'], 'bootstrap/RequestNamedCapabilityInvocationProvider.cs')
            for language, derived in (('node', node), ('python', python), ('java', java)):
                port_module, export = module.PORT_MODULES['sda-kernel-declared-read-port.v1'][language]
                self.assertEqual((derived['eventPorts'][0]['providerModule'], derived['eventPorts'][0]['providerExport']),
                                 (port_module, export))
            for derived in (node, python):
                self.assertEqual(derived['eventPorts'][0]['configuration'], csharp['eventPorts'][0]['configuration'])
                self.assertEqual(derived['overlayBindings'], csharp['overlayBindings'])
            self.assertEqual(csharp['eventPorts'][0]['configuration']['graphSource'], port_graph())
            before = [path.read_bytes() for path in sorted((root / 'providers').glob('host-provider-authority*.json'))]
            derive(root)
            after = [path.read_bytes() for path in sorted((root / 'providers').glob('host-provider-authority*.json'))]
            self.assertEqual(before, after)

    def test_a_java_program_is_declared_by_its_class_with_no_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root, java=JAVA)
            derive(root)
            java = load(root, 'host-provider-authority.java.json')
            entry = java['declaredProviders'][0]
            self.assertEqual((entry['providerProfileId'], entry['language'], entry['module']),
                             ('sfx-api-host-bundle-read', 'java', 'java.security.MessageDigest'))
            self.assertNotIn('export', entry)
            self.assertEqual(entry['operations'][0]['program'], JAVA)
            self.assertEqual(load(root, 'host-provider-authority.node.json')['declaredProviders'][0]['language'], 'node')
            self.assertEqual(load(root, 'host-provider-authority.json')['declaredProviders'][0]['language'], 'csharp')

    def test_every_authority_carries_the_host_runner_at_the_declared_read_port(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            names = ['host-provider-authority' + suffix + '.json' for suffix in ('', '.node', '.python', '.java')]
            derive(root)
            for name in names:
                self.assertEqual(load(root, name)['eventPorts'][0]['configuration']['runnerGraphSource'], RUNNER, name)
            # A changed runner reaches every authority at the next derivation; none keeps the one it held.
            changed = {**RUNNER, 'rootScenarioId': 'changed'}
            (root / 'providers/host-graph-runner.json').write_text(json.dumps({'graphSource': changed}), encoding='utf-8')
            derive(root)
            for name in names:
                self.assertEqual(load(root, name)['eventPorts'][0]['configuration']['runnerGraphSource'], changed, name)

    def test_java_reads_the_estate_through_the_host_provider(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            derive(root)
            csharp, java = load(root, 'host-provider-authority.json'), load(root, 'host-provider-authority.java.json')
            configuration = java['eventPorts'][0]['configuration']
            query, = java['schedulerHostFactories']
            self.assertEqual((query['member'], query['providerExport']), ('readQuery', 'graphQuery'))
            self.assertEqual(query['configuration'], ESTATE['configuration'])
            self.assertNotIn('schedulerHostFactories', csharp)
            steps = configuration['graphSource']['interfaceAuthority']['portBindings']
            self.assertEqual([(s['portId'], s['platformCapabilityId']) for s in steps],
                             [('bundle', 'sfx-api-host-bundle-read-port.v1'), ('session', 'estate-read-port.v1')])
            self.assertEqual(steps[1]['configuration'], ESTATE['configuration'])
            rule, = [o for o in java['overlayBindings'] if o['mechanicId'] == 'estate-read-port.v1']
            entry, = [p for p in java['declaredProviders'] if p['providerProfileId'] == 'estate-read']
            self.assertEqual(rule['providerProfileDigest'], entry['sourceProviderDefinitionDigest'])
            self.assertEqual(rule['providerProfileDigest'], module.tree_digest(root / 'providers/hosted/java/src'))
            self.assertTrue(entry['factory'])
            # Nothing of it reaches the authority the other kernels boot with.
            self.assertFalse(any(o['mechanicId'] == 'estate-read-port.v1' for o in csharp['overlayBindings']))
            self.assertEqual(java['eventPorts'][1:], [CHANNEL, RUNNER_PORT])
            self.assertEqual(len(csharp['eventPorts']), 1)

    def test_each_operation_of_a_dependency_declares_its_own_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            programs = {name: {'csharp': [{'bind': 'value', 'invocation': 'new ' + name}],
                               'java': [{'bind': 'value', 'invocation': 'new java.util.' + name}]} for name in ('A', 'B')}
            entries = [{'providerProfileId': 'profile-' + name, 'language': 'csharp', 'type': 'T', 'method': '.ctor',
                        'effectClassification': 'observation',
                        'operations': [{**operation(programs[name]['csharp']), 'operationId': name}],
                        'sourceProviderDefinitionDigest': 'sha256:old'} for name in ('A', 'B')]
            self.fixture(root, extra=entries)
            two = {'dependencyId': 'two', 'runtimes': {'csharp': {}, 'java': {'package': 'java.util.HashMap',
                                                                              'providerAssembly': '../../x.jar'}},
                   'operations': [{'operationId': name, 'parameters': [], 'result': {'from': 'value'},
                                   'programs': programs[name]} for name in ('A', 'B')]}
            (root / 'providers/two.dependency.json').write_text(json.dumps(two), encoding='utf-8')
            derive(root, {('two', 'A'): 'profile-A', ('two', 'B'): 'profile-B'})
            csharp, java = load(root, 'host-provider-authority.json'), load(root, 'host-provider-authority.java.json')
            for name in ('A', 'B'):
                held, = [p for p in csharp['declaredProviders'] if p['providerProfileId'] == 'profile-' + name]
                self.assertEqual(held['operations'][0]['program'], programs[name]['csharp'])
                self.assertEqual(held['sourceProviderDefinitionDigest'],
                                 module.source_digest(root / 'providers/two.dependency.json'))
                entry, = [p for p in java['declaredProviders'] if p['providerProfileId'] == 'profile-' + name]
                self.assertEqual((entry['language'], entry['module'], entry['providerAssembly']),
                                 ('java', 'java.util.HashMap', '../../x.jar'))
                self.assertEqual([(o['operationId'], o['program']) for o in entry['operations']],
                                 [(name, programs[name]['java'])])
            with self.assertRaises(module.DerivationRefused):
                derive(root, {('two', 'C'): 'profile-A'})

    def test_java_declares_the_ports_of_the_csharp_host_modules(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            hosted = {'providerProfileId': 'hosted', 'language': 'csharp', 'type': 'Sfx.HostedProviders.Content',
                      'assembly': '../../providers/hosted/Sfx.HostedProviders.dll', 'method': 'Prepare',
                      'effectClassification': 'observation', 'sourceProviderDefinitionDigest': 'sha256:cs'}
            self.fixture(root, extra=(hosted,))
            authority = load(root, 'host-provider-authority.json')
            authority['overlayBindings'].append({'mechanicId': 'hosted-port.v1', 'providerProfileId': 'hosted',
                                                 'providerProfileDigest': 'sha256:cs', 'implementationRef': 'Content.cs#Prepare'})
            (root / 'providers/host-provider-authority.json').write_text(json.dumps(authority), encoding='utf-8')
            derive(root, ports={'hosted': ('sfx.hosted.content.Content', 'prepare')})
            digest = module.tree_digest(root / 'providers/hosted/java/src')
            java = load(root, 'host-provider-authority.java.json')
            entry, = [p for p in java['declaredProviders'] if p['providerProfileId'] == 'hosted']
            self.assertEqual(entry, {'providerProfileId': 'hosted', 'language': 'java',
                                     'providerModule': 'sfx.hosted.content.Content', 'providerExport': 'prepare',
                                     'providerAssembly': '../../providers/hosted/java/classes',
                                     'effectClassification': 'observation', 'sourceProviderDefinitionDigest': digest})
            rule, = [o for o in java['overlayBindings'] if o['mechanicId'] == 'hosted-port.v1']
            self.assertEqual((rule['providerProfileDigest'], rule['implementationRef']),
                             (digest, 'providers/hosted/java/src/sfx/hosted/content/Content.java#prepare'))
            for name in ('host-provider-authority.json', 'host-provider-authority.node.json',
                         'host-provider-authority.python.json'):
                held, = [p for p in load(root, name)['declaredProviders'] if p['providerProfileId'] == 'hosted']
                self.assertEqual(held, hosted)

    def test_refuses_a_java_port_graph_without_one_built_in_read_step(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root, read_step=None)
            with self.assertRaises(module.DerivationRefused):
                derive(root)
            self.assertFalse((root / 'providers/host-provider-authority.java.json').exists())

    def test_refuses_a_csharp_program_the_authority_does_not_carry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root, csharp_in_authority=[{'bind': 'value', 'invocation': 'new Other'}])
            with self.assertRaises(module.DerivationRefused):
                derive(root)

    def test_refuses_an_event_port_with_no_module_for_a_language(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root, port='some-other-port.v1')
            with self.assertRaises(module.DerivationRefused):
                derive(root)
            self.assertFalse((root / 'providers/host-provider-authority.node.json').exists())

    def test_refuses_a_profile_declared_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            twice = {'providerProfileId': 'sfx-api-host-bundle-read', 'language': 'node', 'module': 'node:module',
                     'export': 'createRequire', 'effectClassification': 'observation'}
            self.fixture(root, extra=(twice,))
            before = (root / 'providers/host-provider-authority.json').read_bytes()
            with self.assertRaises(module.DerivationRefused):
                derive(root)
            self.assertEqual((root / 'providers/host-provider-authority.json').read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
