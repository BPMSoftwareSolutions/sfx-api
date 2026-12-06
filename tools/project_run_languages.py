"""Project run-language admission and its probes into the same pinned bundle.

The languages are the ones sfx-api.config.json gives workers, in PREFERENCE order: the order select-api-run-language
tries them in, and the one the host checks its resident kernels against at startup.
"""
import base64
import copy
import hashlib
import json
from pathlib import Path

import catalog_declarations as cd

# Java comes last, so a run goes to a Java kernel only when no other language holds every provider it needs.
PREFERENCE = ('csharp', 'node', 'python', 'java')

HOST_MODULES = tuple({'profile': profile, 'mechanic': mechanic, 'module': module, 'effect': effect}
                     for profile, mechanic, module, effect in (
    ('sfx-api-run-language', 'sfx-api-run-language-port.v1', 'RunLanguage', 'observation'),
    ('sfx-api-host-catalog-read', 'sfx-api-host-catalog-read-port.v1', 'CatalogReadPort', 'observation'),
    ('sfx-api-host-catalog-write', 'sfx-api-host-catalog-write-port.v1', 'CatalogStore', 'effect'),
    ('sfx-api-catalog-interface', 'sfx-api-catalog-interface-port.v1', 'CatalogInterface', 'observation'),
    ('sfx-api-delivery-facts', 'sfx-api-delivery-facts-port.v1', 'HostFacts', 'observation'),
    ('sfx-api-run-trace-decode', 'sfx-api-run-trace-port.v1', 'RunTrace', 'observation'),
    ('sfx-api-contained-host-invocation', 'sfx-api-contained-host-invocation.v1', 'ContainedInvocation', 'effect')))
# Host modules whose decisions moved into the declarations.
RETIRED_MODULES = ('sfx-api-catalog-evolution',)


def run_languages(root):
    running = json.loads((root / 'sfx-api.config.json').read_bytes())['workers']['instances']
    unknown = sorted(set(running) - set(PREFERENCE))
    if unknown:
        raise ValueError('sfx-api.config.json runs workers in languages with no preference: ' + ', '.join(unknown))
    return [language for language in PREFERENCE if language in running]


def governed_languages(root):
    """The languages of the host's governed kernels (governed-estate-change.feature), in PREFERENCE order."""
    config = json.loads((root / 'sfx-api.config.json').read_bytes())
    running = config.get('governed', {}).get('instances', {})
    unknown = sorted(set(running) - set(config['workers']['instances']))
    if unknown:
        raise ValueError('sfx-api.config.json runs governed kernels in languages with no worker: ' + ', '.join(unknown))
    return [language for language in PREFERENCE if running.get(language)]


def derive_tables():
    """tools/derive-language-authorities.py, for its tables of declared programs and host module ports."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('derive_language_authorities',
                                                  Path(__file__).with_name('derive-language-authorities.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def project(root, authority):
    directory = root / 'authorities/host-bundle/capabilities'
    languages = run_languages(root)

    def read(name):
        return json.loads((directory / (name + '.json')).read_bytes())

    def save(doc):
        source = doc['graphSource']
        digest = hashlib.sha256(json.dumps(source, ensure_ascii=False, separators=(',', ':')).encode()).digest()
        for row in doc['closure']:
            if row['owning_capability_id'] == doc['capabilityId']:
                row['scenario_definition_digest'] = base64.b64encode(digest).decode()
        (directory / (doc['capabilityId'] + '.json')).write_text(
            json.dumps(doc, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')

    def lit(value):
        return {'op': 'literal', 'value': value}

    def ref(path, source=None):
        return {'op': 'path', 'path': path, **({'from': source} if source else {})}

    def obj(**fields):
        return {'op': 'object', 'fields': fields}

    def ports(doc):
        return doc['graphSource']['interfaceAuthority']['portBindings']

    def port(doc, suffix):
        return next(b for b in ports(doc) if b['portId'] == doc['capabilityId'] + '-' + suffix)

    def operation(doc, suffix, binding):
        name = doc['capabilityId']
        new = {**copy.deepcopy(binding), 'portId': name + '-' + suffix}
        ports(doc).append(new)
        return {'operationId': name + '.' + suffix, 'kind': 'invoke-port', 'portId': new['portId']}

    def expression(value):
        return {'platformCapabilityId': 'sda-authority-transformation-port.v1', 'configuration': {'expression': value}}

    def dispatch(target, payload):
        return obj(executionTarget=lit(target), executionNamespace=lit('sidefx:capabilities'),
                   executionScenario=lit(target), inputType=lit('json'), dispatchRequest=payload)

    def replace(section, key, item):
        entries = authority.setdefault(section, [])
        entries[:] = [old for old in entries if old[key] != item[key]]
        entries.append(item)

    settings = read('read-api-host-configuration')
    runs = port(settings, 'answer')['configuration']['expression']['value']['runs']
    runs['languagePreference'] = languages
    runs['queue']['waitingByLanguage'] = dict.fromkeys(languages, runs['queue']['waiting'])
    runs['bridgeWaiting'] = dict.fromkeys(languages, 4)
    # The capabilities and principals are the owner's declaration in read-api-host-configuration; the languages are
    # the kernels the host runs governed.
    governed = port(settings, 'answer')['configuration']['expression']['value']['governedChanges']
    governed['languages'] = governed_languages(root)
    save(settings)

    reader_id = 'sfx-api-run-language'
    # The C# host modules the host's own declarations bind. Each is mechanical: run selection, the catalog store's
    # reads and writes, the frontdoor's catalog read, facts about the delivery, trace decoding and a contained host
    # invocation. The rules that use them are declared (tools/catalog_declarations.py).
    for module in HOST_MODULES:
        source = root / 'providers/hosted' / (module['module'] + '.cs')
        digest = 'sha256:' + hashlib.sha256(source.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
        replace('schedulerProviders', 'providerProfileId', {
            'providerProfileId': module['profile'], 'providerAssembly': 'hosted/Sfx.HostedProviders.dll',
            'providerModule': 'Sfx.HostedProviders.' + module['module'], 'providerExport': 'Create',
            'factory': True, 'effectClassification': module['effect']})
        replace('overlayBindings', 'mechanicId', {
            'mechanicId': module['mechanic'], 'providerProfileId': module['profile'], 'providerProfileDigest': digest,
            'implementationRef': 'providers/hosted/' + module['module'] + '.cs#Create'})
    for section, key in (('schedulerProviders', 'providerProfileId'), ('overlayBindings', 'providerProfileId')):
        authority[section][:] = [entry for entry in authority[section] if entry[key] not in RETIRED_MODULES]

    # The dependency is the single authority for each probe's program.
    for lang in languages:
        profile = 'sfx-api-acceptance-' + lang + '-only'
        file = root / 'providers' / (profile + '.dependency.json')
        dep = json.loads(file.read_bytes())
        program = dep['operations'][0]
        runtime = dep['runtimes'][lang]
        # A Java operation program names its class and no export (SDA DeclaredProviderOperation.java).
        native = ({**runtime, 'factory': True} if lang == 'csharp'
                  else {'module': runtime['package'], **({'export': runtime['export']} if 'export' in runtime else {})})
        digest = 'sha256:' + hashlib.sha256(file.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
        replace('declaredProviders', 'providerProfileId', {
            'providerProfileId': profile, 'language': lang, **native, 'effectClassification': 'observation',
            'sourceProviderDefinitionDigest': digest, 'operations': [{
                'operationId': program['operationId'], 'parameters': program['parameters'],
                'result': program['result'], 'program': program['programs'][lang]}]})
        replace('overlayBindings', 'mechanicId', {'mechanicId': profile + '-port.v1', 'providerProfileId': profile,
                'providerProfileDigest': digest, 'implementationRef': 'sidefx:dependencies/' + profile})

    # Reuse the single-step capability shape. Rebuild from the same base on every projection.
    def capability(name):
        base = 'probe-hosted-execution-language-refusal'
        doc = read(base)
        doc = json.loads(json.dumps(doc).replace(base, name))
        doc['graphSource']['executionAuthorities'][0]['operations'] = [
            op for op in doc['graphSource']['executionAuthorities'][0]['operations'] if op['portId'] == name + '-answer']
        ports(doc)[:] = [p for p in ports(doc) if p['portId'] in (name + '-port', name + '-answer')]
        doc['closure'] = doc['closure'][:1]
        return doc

    def probe(lang, name):
        doc = capability(name)
        profile = 'sfx-api-acceptance-' + lang + '-only'
        port(doc, 'answer').update(platformCapabilityId=profile + '-port.v1',
            configuration={'providerId': profile, 'dependency': {
                'objectKind': 'DEPENDENCY', 'namespace': 'sidefx:dependencies', 'id': profile}})
        doc['closure'][0]['responsibility'] = 'Execute ' + profile
        return doc

    for lang in languages:
        save(probe(lang, 'probe-hosted-execution-' + lang))

    # Preserve the negative case on a host that now offers Python.
    negative = probe('python', 'probe-hosted-execution-language-refusal')
    operations = negative['graphSource']['executionAuthorities'][0]['operations']
    operations.append(operation(negative, 'incompatible', port(read('probe-hosted-execution-node'), 'answer')))
    save(negative)

    admit = read('admit-api-run-live')
    invoke = port(admit, 'register')
    child = read('probe-hosted-execution-python')
    crossing = probe('node', 'probe-hosted-execution-crossing')
    operations = crossing['graphSource']['executionAuthorities'][0]['operations']
    operations.append(operation(crossing, 'prepare', expression(dispatch(child['capabilityId'], ref('')))))
    operations.append(operation(crossing, 'invoke', invoke))
    operations.append(operation(crossing, 'result', expression(ref('result'))))
    crossing['closure'].append({**child['closure'][0], 'minimum_depth': 1})
    save(crossing)

    selector = capability('select-api-run-language')
    # Host-added languages augment Q1's current-language registry read: each declared program's languages, and the
    # Java ports of the C# host modules (both from tools/derive-language-authorities.py, which declares them).
    installed = {p['providerProfileId']: [p['language']] for p in authority['declaredProviders']}
    derivation = derive_tables()
    for (dependency, operation_id), profile in derivation.PROGRAMS.items():
        definition = json.loads((root / 'providers' / (dependency + '.dependency.json')).read_bytes())
        operation = next(o for o in definition['operations'] if o['operationId'] == operation_id)
        installed[profile] = list(operation['programs'])
    for profile in derivation.HOSTED_PORTS:
        installed[profile] = ['csharp', 'java']
    for module in HOST_MODULES:
        installed[module['profile']] = ['csharp']
    settings = port(read('read-api-host-configuration'), 'answer')['configuration']['expression']['value']
    operator = settings['hostCatalog']['operatorPrincipalId']
    port(selector, 'answer').update(platformCapabilityId=reader_id + '-port.v1',
        configuration={'preference': runs['languagePreference'], 'providerLanguages': installed})
    selector = json.loads(json.dumps(selector).replace('hosted-execution-probe.v1', 'api-run-language.v1'))
    selector['closure'][0]['responsibility'] = 'Select workers from the compiled provider requirements of the closure.'
    save(selector)

    operations = admit['graphSource']['executionAuthorities'][0]['operations']
    if not any(op['portId'].endswith('-select') for op in operations):
        operations[:0] = [operation(admit, 'select-prepare', expression(dispatch(selector['capabilityId'], ref('')))),
                          operation(admit, 'select', invoke)]
    prepare = port(admit, 'register-prepare')['configuration']
    sql = cd.ungated(prepare['expression'])
    if sql['op'] == 'if':
        sql = sql['else']
    sql['fields']['dispatchRequest']['fields']['input'] = ref('result.registration')
    refusal = obj(contractId=lit('api-response.v1'), disposition=lit('RESPONDED'), status=lit(422),
                  headers=lit({'content-type': 'application/json; charset=utf-8'}), body=obj(error=ref('result.error')))
    prepare['expression'] = {'op': 'if', 'when': ref('result.error'),
                             'then': dispatch('answer-api-response', refusal), 'else': sql}
    answer = port(admit, 'answer')['configuration']['expression']
    answer['bindings']['capability']['fields']['inputDigest'] = ref('admission.inputDigest', 'admitted')
    run = answer['value']['then']['fields']['body']['values'][1]['else']['fields']['run']['fields']
    run['language'] = ref('admission.language', 'admitted')
    run['queue'] = cd.governed_queue(governed)
    envelope = run['envelope']['fields']
    request = envelope['request']
    if request.get('op') == 'merge':
        request = request['values'][0]
    request['fields']['crossings'] = ref('admission.crossings', 'admitted')
    revision = ref('admission.authorityRevision', 'admitted')
    envelope['request'] = {'op': 'merge', 'values': [request, {
        'op': 'if', 'when': revision, 'then': obj(authorityRevision=revision), 'else': obj()},
        cd.operator_run_input()]}
    # Only the host catalog's operator is admitted to the catalog's operator capabilities, and a governed capability
    # only for the principals the host declares for it (governed-estate-change.feature).
    cd.admission(admit, operator, governed)
    save(admit)

    events = read('project-api-run-events')
    def evidence(node):
        if isinstance(node, list):
            for item in node:
                evidence(item)
        if not isinstance(node, dict):
            return
        if node.get('op') == 'object' and node['fields'].get('kind') == lit('run.exited'):
            terminal = node['fields']['payload']['values'][0]['fields']
            terminal['authorities'] = ref('outcome.evidence.authorities', 'd')
        if node.get('op') == 'if' and node['when'].get('right') == lit('admitted'):
            node['then']['fields']['payload']['fields']['authorityRevision'] = ref('authorityRevision', 'x')
        if node.get('op') == 'if' and node['when'].get('right') == lit('started'):
            fields = node['then']['fields']['payload']['fields']
            fields.update(language=ref('language', 'x'), kernelArtifactDigest=ref('kernelArtifactDigest', 'x'))
            fields.update(facadeInstance=ref('facadeInstance', 'x'), imageDigest=ref('imageDigest', 'x'))
            fields.update(queue=ref('queue', 'x'))
            if node['else'].get('when', {}).get('op') != 'includes':
                node['else'] = {'op': 'if', 'when': {'op': 'includes', 'in': lit(['crossing-started', 'crossing-ended']),
                    'value': ref('kind', 'x')}, 'then': obj(kind=ref('kind', 'x'), payload=ref('', 'x')), 'else': node['else']}
        for value in node.values():
            evidence(value)
    evidence(port(events, 'project')['configuration']['expression'])
    save(events)
