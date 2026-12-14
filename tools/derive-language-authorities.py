"""Give each kernel language the host's provider authority.

providers/host-provider-authority.json is the authority the C# kernels boot with, and the one the release build writes
(tools/build-hosted-release.py). This tool, run after it, writes providers/host-provider-authority.node.json,
providers/host-provider-authority.python.json and providers/host-provider-authority.java.json from it: the same overlay
rules and graph sources, with each event port's provider module the one SDA's kernel of that language loads, and the
declared providers below in that language.

Every authority, the C# one included, carries the host's declared graph runner (providers/host-graph-runner.json) at the
declared-read port as runnerGraphSource, so the configured form makes no read of its own (D13, amended at SDA
2026-12-01). Without it, each delivery's catalog revision lookup, which every kernel makes before the delivery has a
declaration cache, reads the estate's run-declared-graph again.

The Java kernel has no built-in read (SDA D17). So the Java authority also:
- binds the port graph's step on sda-kernel-built-in-read.v1 to the host's Java estate-read provider instead
  (providers/sfx-sqlserver-read-provider.json, module providers/hosted/java), and declares that provider;
- binds the trusted channel (providers/host-trusted-channel.json), whose material C# reads from its own environment,
  and the declared-change runner (providers/host-declared-change-runner.json), which C# runs in its own code.
A Java graph that binds sda-kernel-built-in-read.v1 is refused at realization even when that step would not run.

Every kernel refuses an authority that declares one provider profile twice, whatever the languages of the two entries:
SDA's registry merge keys declaredProviders by providerProfileId alone (MechanicRegistry.cs:61-90,
mechanic_registry.py:28-54, mechanic-registry.mjs:13-35 at SDA 797bd83), and answers PROVIDER_AUTHORITY_DUPLICATE. So
each authority declares each profile once:
- a profile whose dependency below declares a program in the authority's language is declared with that program;
- any other profile keeps the C# authority's one entry, so a kernel of another language refuses it
  PROVIDER_LANGUAGE_UNAVAILABLE when a plan requires it (DeclaredProviderResolver.cs:28-47 and its equivalents).

In the C# authority itself the tool keeps each listed profile's entry true to its dependency file, and the carried
runner true to providers/host-graph-runner.json. It refuses a
csharp entry that does not carry the dependency's csharp program, an event port it has no module for, and any authority
that would declare a profile or bind a mechanic twice. A source digest is taken over the dependency file with LF line
endings, so it does not depend on the checkout. Running it twice changes nothing. No deployment or credentials.

    python tools/derive-language-authorities.py
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_run_languages import HOST_MODULES  # noqa: E402

# Each declared program the host declares for more than the C# kernels: its dependency and operation, and the provider
# profile that declares it.
PROGRAMS = {
    ('sfx-api-host-bundle', 'read-document'): 'sfx-api-host-bundle-read',
    ('sfx-api-run-trace', 'encode-chunk'): 'sfx-api-run-trace-encode.v2',
    ('sfx-api-ingress', 'compose-response'): 'sfx-api-ingress-compose.v2',
    ('sfx-api-host-child-process', 'probe'): 'sfx-api-host-child-process',
    ('sfx-identity-login', 'open-session'): 'sfx-identity-login-open.v2',
    ('sfx-identity-login', 'derive-tag'): 'sfx-identity-login-derive.v2',
    ('sfx-api-acceptance-python-only', 'answer'): 'sfx-api-acceptance-python-only',
}
# Every host module but the catalog read, which each language's kernel ports (catalog_snapshot.py, catalog_read.mjs,
# CatalogRead.java), so every resident kernel resolves the active catalog.
CSHARP_HOST_MODULES = frozenset(module['profile'] for module in HOST_MODULES) - {'sfx-api-host-catalog-read'}

# The C# host modules (providers/hosted/*.cs, Sfx.HostedProviders.dll) and their Java ports in providers/hosted/java,
# which the Java authority declares in their place: profile -> (class, export).
HOSTED_PORTS = {
    'sfx-api-content-selection': ('sfx.hosted.content.ContentProjection', 'prepare'),
    'sfx-api-content-receipts': ('sfx.hosted.content.ContentProjection', 'receipts'),
    'sfx-api-content-retained-reference': ('sfx.hosted.content.ContentProjection', 'bodyReference'),
    'sfx-api-content-projection': ('sfx.hosted.content.ContentProjection', 'project'),
    'sfx-api-content-package': ('sfx.hosted.content.ContentProjection', 'preparePublication'),
    'sfx-api-publication-selection': ('sfx.hosted.content.PublicationProjection', 'prepare'),
    'sfx-api-publication-answer': ('sfx.hosted.content.PublicationProjection', 'answer'),
    'sfx-api-host-http-request': ('sfx.hosted.acceptance.HostedAcceptance', 'accept'),
    'sfx-api-host-acceptance-record': ('sfx.hosted.acceptance.HostedAcceptance', 'read'),
    'sfx-api-ingress-resolve.v2': ('sfx.hosted.acceptance.HostedAcceptance', 'ingress'),
}
JAVA_SOURCES = 'providers/hosted/java/src'
JAVA_CLASSES = '../../providers/hosted/java/classes'

CSHARP = 'csharp'
LANGUAGES = ('node', 'python', 'java')
# The module and export each SDA kernel loads for an event port, as SDA 797bd83's conformance binds the declared-read
# port (host-provider-bindings-in-delivery, in each language's tests). Java's is the configured form of
# RequestNamedCapabilityInvocationProvider.java at SDA 5d48c96, which its registry resolves from a .java module path.
# The host-bound ports the Java authority binds (SDA H2, H3), each declared in one file.
HOST_BOUND_PORTS = ('providers/host-trusted-channel.json', 'providers/host-declared-change-runner.json')
PORT_MODULES = {
    'sda-kernel-declared-read-port.v1': {
        'node': ('request-named-capability-invocation-provider.mjs', 'invokeConfiguredCapability'),
        'python': ('platform/request_named_capability_invocation_provider.py', 'invoke_configured_capability'),
        'java': ('platform/RequestNamedCapabilityInvocationProvider.java', 'invokeConfiguredCapability'),
    },
}


class DerivationRefused(Exception):
    pass


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def source_digest(path):
    return 'sha256:' + hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def only(declared, profile_id):
    held = [index for index, entry in enumerate(declared) if entry['providerProfileId'] == profile_id]
    if len(held) != 1:
        raise DerivationRefused(f'{profile_id}: the authority declares it {len(held)} times, not once')
    return held[0]


def operation_of(dependency, operation_id, name):
    held = [operation for operation in dependency.get('operations', []) if operation['operationId'] == operation_id]
    if len(held) != 1:
        raise DerivationRefused(f'{name}: operation {operation_id} is declared {len(held)} times, not once')
    return held[0]


def entry_for(dependency, operation, profile_id, language, classification, digest):
    runtime = dependency['runtimes'][language]
    # A Java operation program names its class (the package) and no export: its bare invocations are that class's
    # static methods (SDA DeclaredProviderOperation.java).
    native = {'module': runtime['package'], **({'export': runtime['export']} if 'export' in runtime else {})}
    if 'providerAssembly' in runtime:
        native['providerAssembly'] = runtime['providerAssembly']
    return {'providerProfileId': profile_id, 'language': language, **native, 'effectClassification': classification,
            'operations': [{'operationId': operation['operationId'],
                            'parameters': copy.deepcopy(operation['parameters']),
                            'result': copy.deepcopy(operation['result']),
                            'program': copy.deepcopy(operation['programs'][language])}],
            'sourceProviderDefinitionDigest': digest}


def tree_digest(directory):
    """SHA-256 over a module's source files, each named and LF-normalized, in path order."""
    digest = hashlib.sha256()
    for path in sorted(p for p in directory.rglob('*') if p.is_file()):
        digest.update(path.relative_to(directory).as_posix().encode() + b'\0')
        digest.update(hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).digest())
    return 'sha256:' + digest.hexdigest()


def carry_runner(authority, root):
    """The host's runner, carried at the declared-read port: the port's capability runs through it, and it is never read."""
    runner = read(root / 'providers/host-graph-runner.json')['graphSource']
    for port in authority.get('eventPorts', []):
        if port.get('platformCapabilityId') == 'sda-kernel-declared-read-port.v1':
            port['configuration']['runnerGraphSource'] = copy.deepcopy(runner)


def without_built_in_read(authority, root, ports):
    """The Java authority's reads: the port graph's built-in read step bound to the host's estate-read provider,
    declared once."""
    estate = read(root / 'providers/sfx-sqlserver-read-provider.json')
    profile = estate['declaredProvider']['providerProfileId']
    digest = tree_digest(root / estate['sources'])
    replaced = 0
    for port in authority.get('eventPorts', []):
        if port.get('platformCapabilityId') != 'sda-kernel-declared-read-port.v1':
            continue
        for binding in port['configuration']['graphSource']['interfaceAuthority']['portBindings']:
            if binding.get('platformCapabilityId') == estate['replaces']:
                binding['platformCapabilityId'] = estate['mechanicId']
                binding['configuration'] = copy.deepcopy(estate['configuration'])
                replaced += 1
    if replaced != 1:
        raise DerivationRefused(f"the declared-read port binds {estate['replaces']} {replaced} times, not once")
    authority['overlayBindings'].append({'mechanicId': estate['mechanicId'], 'providerProfileId': profile,
                                         'providerProfileDigest': digest,
                                         'implementationRef': estate['sources'] + '/sfx/hosted/estate/EstateReadProvider.java#create'})
    authority['declaredProviders'].append({**copy.deepcopy(estate['declaredProvider']),
                                           'sourceProviderDefinitionDigest': digest})
    authority['schedulerHostFactories'] = [{
        'member': 'readQuery', 'providerModule': estate['declaredProvider']['providerModule'],
        'providerAssembly': estate['declaredProvider']['providerAssembly'], 'providerExport': 'graphQuery',
        'configuration': copy.deepcopy(estate['configuration']), 'sourceProviderDefinitionDigest': digest}]
    # The C# host modules, as their Java ports.
    for profile_id, (module, export) in ports.items():
        index = only(authority['declaredProviders'], profile_id)
        held = authority['declaredProviders'][index]
        authority['declaredProviders'][index] = {
            'providerProfileId': profile_id, 'language': 'java', 'providerModule': module, 'providerExport': export,
            'providerAssembly': JAVA_CLASSES, 'effectClassification': held['effectClassification'],
            'sourceProviderDefinitionDigest': digest}
        for binding in authority['overlayBindings']:
            if binding.get('providerProfileId') == profile_id:
                binding['providerProfileDigest'] = digest
                binding['implementationRef'] = f"{JAVA_SOURCES}/{module.replace('.', '/')}.java#{export}"
    # The host-bound ports, whose work C# does in its own code: the trusted channel (H2), the change runner (H3).
    for declaration in HOST_BOUND_PORTS:
        port = read(root / declaration)['eventPort']
        if any(bound.get('platformCapabilityId') == port['platformCapabilityId'] for bound in authority['eventPorts']):
            raise DerivationRefused(f"the authority already binds {port['platformCapabilityId']}")
        authority['eventPorts'].append(copy.deepcopy(port))


def unique(authority, name):
    for section, identity in (('declaredProviders', 'providerProfileId'), ('overlayBindings', 'mechanicId')):
        ids = [entry[identity] for entry in authority.get(section, [])]
        twice = sorted({value for value in ids if ids.count(value) > 1})
        if twice:
            raise DerivationRefused(f'{name} would {section} {", ".join(twice)} twice')


def derive(root=ROOT, programs=None, ports=None):
    """Derive the language authorities from the C# one, with these tables (PROGRAMS and HOSTED_PORTS by default)."""
    root = Path(root)
    programs = PROGRAMS if programs is None else programs
    ports = HOSTED_PORTS if ports is None else ports
    authority_path = root / 'providers/host-provider-authority.json'
    authority = read(authority_path)
    unique(authority, authority_path.name)
    carry_runner(authority, root)
    dependencies = {}
    for (dependency_id, operation_id), profile_id in programs.items():
        path = root / 'providers' / (dependency_id + '.dependency.json')
        dependency = read(path)
        operation = operation_of(dependency, operation_id, path.name)
        programs = operation['programs']
        if profile_id == 'sfx-api-run-trace-encode.v2':
            # The hosted v2 projection also returns the exact source text for estate indexing.
            for language, invocation in ((CSHARP, 'value.Add'), ('java', 'value.put')):
                programs[language].append({'invocation': invocation, 'arguments': [
                    {'op': 'literal', 'value': 'nativeEvents'}, {'op': 'path', 'from': 'scope', 'path': 'events'}]})
        digest = source_digest(path)
        index = only(authority['declaredProviders'], profile_id)
        held = authority['declaredProviders'][index]
        if held.get('language') == CSHARP:
            if CSHARP not in programs or [op.get('program') for op in held.get('operations', [])] != [programs[CSHARP]]:
                raise DerivationRefused(f"{profile_id}: the authority's csharp entry does not carry "
                                        f"{path.name}'s csharp program")
            held['sourceProviderDefinitionDigest'] = digest
        else:
            if CSHARP in programs:
                raise DerivationRefused(f'{profile_id}: {path.name} declares a csharp program the authority does not')
            first = next(language for language in LANGUAGES if language in programs)
            authority['declaredProviders'][index] = entry_for(dependency, operation, profile_id, first,
                                                              held['effectClassification'], digest)
        dependencies[profile_id] = (dependency, operation, digest)
    derived_by_language = {}
    for language in LANGUAGES:
        derived = copy.deepcopy(authority)
        if 'schedulerProviders' in derived:
            # The C# host modules only a C# kernel loads; select-api-run-language sends their runs there.
            derived['schedulerProviders'] = [p for p in derived['schedulerProviders']
                                             if p['providerProfileId'] not in CSHARP_HOST_MODULES]
            for provider in derived['schedulerProviders']:
                if provider['providerProfileId'] != 'sfx-api-host-catalog-read':
                    continue
                provider.pop('factory', None)
                provider.pop('providerAssembly', None)
                provider['providerExport'] = 'read'
                if language == 'java':
                    provider.update(providerModule='sfx.hosted.catalog.CatalogRead', providerAssembly=JAVA_CLASSES)
                    source = JAVA_SOURCES + '/sfx/hosted/catalog/CatalogRead.java'
                else:
                    source = 'providers/hosted/' + ('catalog_read.mjs' if language == 'node' else 'catalog_snapshot.py')
                    provider['providerModule'] = '/opt/sfx/' + source
                binding = next(row for row in derived['overlayBindings']
                               if row['providerProfileId'] == provider['providerProfileId'])
                binding['implementationRef'] = source + '#read'
                binding['providerProfileDigest'] = source_digest(root / source)
        for port in derived.get('eventPorts', []):
            modules = PORT_MODULES.get(port.get('platformCapabilityId'))
            if modules is None:
                raise DerivationRefused(f"no {language} module is declared for event port {port.get('platformCapabilityId')}")
            port['providerModule'], port['providerExport'] = modules[language]
        for profile_id, (dependency, operation, digest) in dependencies.items():
            if language in operation['programs']:
                index = only(derived['declaredProviders'], profile_id)
                classification = derived['declaredProviders'][index]['effectClassification']
                derived['declaredProviders'][index] = entry_for(dependency, operation, profile_id, language,
                                                                classification, digest)
        if language == 'java':
            without_built_in_read(derived, root, ports)
        derived['meaning'] = (f"The host's provider authority for its {language} kernels, derived from "
                              "providers/host-provider-authority.json by tools/derive-language-authorities.py: the same "
                              "overlay rules and graph sources, each event port's module the one SDA's "
                              f"{language} kernel loads, and each provider the host declares in {language} declared in it. "
                              "Edit the C# authority or the dependency and derive again, never this file. "
                              + authority['meaning'])
        unique(derived, f'host-provider-authority.{language}.json')
        derived_by_language[language] = derived
    written = {}
    for language, derived in derived_by_language.items():
        path = root / 'providers' / f'host-provider-authority.{language}.json'
        write(path, derived)
        written[language] = str(path.relative_to(root))
    write(authority_path, authority)
    return written


if __name__ == '__main__':
    try:
        print(json.dumps(derive()))
    except DerivationRefused as refusal:
        sys.exit('[derive-language-authorities] ' + str(refusal))
