"""The host catalog's declarations: what publish-host-capabilities, verify-capability-evolution, the admission of the
catalog's operator capabilities and the frontdoor's catalog join decide, written as SEJ graph sources.

The providers they bind decide nothing. They read and write the catalog store (providers/hosted/CatalogStore.cs,
CatalogReadPort.cs), read the active catalog for the frontdoor (CatalogInterface.cs), report facts about the delivery
(HostFacts.cs), decode a run's retained trace chunks (RunTrace.cs) and run a declared host invocation, answering a failed
delivery as a value (ContainedInvocation.cs, over SDA's sda-kernel-host-invocation.v1). Every rule of publication and
of the evolution proof lives here, as features/publish-host-capabilities.feature and
features/verify-capability-evolution.feature bind them (direction 23).

build-hosted-release.py projects the publisher, the verifier and the frontdoor join into authorities/host-bundle, and
project_run_languages.py gates admit-api-run-live; stage-host-catalog.py fills the image's bootstrap capabilities,
bootstrap operations and public operations into the publisher (fill_bootstrap) and the frontdoor (interface).
"""
import copy
import json
from pathlib import Path

NAMESPACE = 'sidefx:capabilities'
PUBLISHER = 'publish-host-capabilities'
FIXTURE = 'run-host-catalog-fixture'
VERIFIER = 'verify-capability-evolution'
OPERATOR_CAPABILITIES = [PUBLISHER, VERIFIER]
METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE']
CALLERS = ['user', 'machine', 'anonymous']
LINEAGE_LIMIT = 1000


# SEJ constructors ---------------------------------------------------------------------------------------------------
def lit(value): return {'op': 'literal', 'value': value}
def ref(path='', source=None):
    if source is not None and not isinstance(source, str):
        raise TypeError('a path reads a named scope; use at(value, path) for a computed value')
    return {'op': 'path', 'path': path, **({'from': source} if source else {})}
def obj(**fields): return {'op': 'object', 'fields': fields}
def arr(*items): return {'op': 'array', 'items': list(items)}
# Structural: a value read from a request, a document or a run may be any JSON, and equals refuses an object.
def eq(left, right): return {'op': 'structural-equals', 'left': left, 'right': right}
def same(left, right): return {'op': 'structural-equals', 'left': left, 'right': right}
def when(test, yes, no): return {'op': 'if', 'when': test, 'then': yes, 'else': no}
def gt(left, right): return {'op': 'greater-than', 'left': left, 'right': right}
def add(left, right): return {'op': 'add', 'left': left, 'right': right}
def length(value): return {'op': 'length', 'value': value}
def kind(value): return {'op': 'type', 'value': value}
def includes(container, value): return {'op': 'includes', 'in': container, 'value': value}
def matches(value, pattern): return {'op': 'matches', 'value': value, 'pattern': pattern}
def join(value, separator=''): return {'op': 'join', 'value': value, 'separator': separator}
def fmt(template, **values): return {'op': 'format', 'template': template, 'values': values}
def lookup(value, path): return {'op': 'lookup', 'value': value, 'path': path}
def lower(value): return {'op': 'lower-case', 'value': value}
def unique(value): return {'op': 'unique', 'value': value}
def entries(value): return {'op': 'object-entries', 'value': value}
def merge(*values): return {'op': 'merge', 'values': list(values)}
def let(value, **bindings): return {'op': 'let', 'bindings': bindings, 'value': value}
def each(source, name, value): return {'op': 'map', 'from': source, 'as': name, 'value': value}
def flat(source, name, value): return {'op': 'flat-map', 'from': source, 'as': name, 'value': value}
def keep(source, name, where): return {'op': 'filter', 'from': source, 'as': name, 'where': where}
def first(source, name, where): return {'op': 'find', 'from': source, 'as': name, 'where': where}
def some(source, name, where): return {'op': 'some', 'from': source, 'as': name, 'where': where}
def every(source, name, where): return {'op': 'every', 'from': source, 'as': name, 'where': where}
def no(value): return when(value, lit(False), lit(True))
def var(name, path=''): return ref(path, name)


def both(*tests):
    """Every test true, evaluated in order: a later test is evaluated only when every earlier one held."""
    result = lit(True)
    for test in reversed(tests):
        result = when(test, result, lit(False))
    return result


def either(*tests):
    result = lit(False)
    for test in reversed(tests):
        result = when(test, lit(True), result)
    return result


def concat(*arrays): return flat(arr(*arrays), 'group', var('group'))
def items(value): return when(is_kind(value, 'array'), value, lit([]))
def at(value, path): return lookup(value, lit(path))
def is_kind(value, name): return eq(kind(value), lit(name))
def text(value): return both(is_kind(value, 'string'), gt(length(value), lit(0)))
def failure(code, capability=None, operation=None):
    fields = dict(code=lit(code) if isinstance(code, str) else code,
                  capabilityId=capability if capability is not None else lit(None))
    if operation is not None:
        fields['operationId'] = operation
    return obj(**fields)


def parsed(value):
    """A JSON text parsed, any other value as it is: a CLI may send the run's input as text."""
    return when(is_kind(value, 'string'), lookup({'op': 'try-parse-json', 'value': value}, lit('value')), value)


# Interface operations ----------------------------------------------------------------------------------------------
def ordered(operation):
    """An operation's declared segments in order: entry i of the map is the segment its key "i" names."""
    segments = ref('segments', operation)
    return each(entries(segments), 'position', lookup(segments, fmt('{i}', i=var('positionIndex'))))


def operation_valid(operation, capabilities, public):
    """The rules an interface operation of the catalog must meet (publish-host-capabilities.feature)."""
    o = lambda path: ref(path, operation)
    segment = var('segment')
    return both(
        text(o('operationId')),
        includes(lit(METHODS), o('method')),
        is_kind(o('path'), 'string'), matches(o('path'), r'/[\s\S]*'),
        eq(o('resolves.kind'), lit('capability')), includes(capabilities, o('resolves.capabilityId')),
        is_kind(o('callers'), 'array'), gt(length(o('callers')), lit(0)),
        every(o('callers'), 'caller', includes(lit(CALLERS), var('caller'))),
        when(includes(o('callers'), lit('anonymous')), some(public, 'allowed', same(var('allowed'), var(operation))),
             lit(True)),
        is_kind(o('segments'), 'object'),
        let(both(
                every(var('order'), 'segment', no(is_kind(segment, 'null'))),
                gt(length(var('order')), lit(3)),
                eq(ref('0', 'order'), lit('')), eq(ref('1', 'order'), lit('sfx')), eq(ref('2', 'order'), lit('v1')),
                every(var('order'), 'segment', either(
                    gt(lit(3), var('segmentIndex')),
                    both(is_kind(segment, 'string'), matches(segment, r'[A-Za-z0-9._~-]+'),
                         no(eq(segment, lit('.'))), no(eq(segment, lit('..')))),
                    both(is_kind(segment, 'object'), is_kind(ref('param', 'segment'), 'string'),
                         matches(ref('param', 'segment'), r'[a-zA-Z][a-zA-Z0-9_]*')))),
                eq(length(unique(var('params'))), length(var('params'))),
                eq(join(each(var('order'), 'segment',
                             when(is_kind(segment, 'object'), join(arr(lit('{'), ref('param', 'segment'), lit('}'))),
                                  segment)), '/'),
                   fmt('/sfx/v1{path}', path=o('path')))),
            order=ordered(operation),
            params=each(keep(var('order'), 'segment', is_kind(segment, 'object')), 'segment', ref('param', 'segment'))))


def overlaps(left, right):
    """Two operations of one method that one request could match: same length, and every position a parameter on
    either side or the same text, ignoring case."""
    a, b = ref('segments', left), ref('segments', right)
    return both(
        eq(ref('method', left), ref('method', right)),
        is_kind(b, 'object'),
        eq(length(entries(a)), length(entries(b))),
        every(entries(a), 'position', let(
            either(is_kind(ref('value', 'position'), 'object'), is_kind(var('other'), 'object'),
                   both(is_kind(var('other'), 'string'),
                        eq(lower(ref('value', 'position')), lower(var('other'))))),
            other=lookup(b, ref('key', 'position')))))


def route_failures(operations, capabilities, reserved, public):
    """One failure per catalog operation the image cannot serve: HOST_CATALOG_SHADOWS_BOOTSTRAP when it names a
    bootstrap operation or overlaps one, HOST_CATALOG_OPERATION_INVALID when it breaks a rule or collides with an
    earlier operation of the catalog."""
    candidate = var('candidate')
    return flat(operations, 'candidate', let(
        when(no(var('valid')), arr(failure('HOST_CATALOG_OPERATION_INVALID', ref('resolves.capabilityId', 'candidate'),
                                           ref('operationId', 'candidate'))),
             when(some(reserved, 'reservedOperation', either(
                     eq(ref('operationId', 'reservedOperation'), ref('operationId', 'candidate')),
                     overlaps('candidate', 'reservedOperation'))),
                  arr(failure('HOST_CATALOG_SHADOWS_BOOTSTRAP', ref('resolves.capabilityId', 'candidate'),
                              ref('operationId', 'candidate'))),
                  when(some(operations, 'earlier', both(
                          gt(var('candidateIndex'), var('earlierIndex')),
                          either(eq(ref('operationId', 'earlier'), ref('operationId', 'candidate')),
                                 overlaps('candidate', 'earlier')))),
                       arr(failure('HOST_CATALOG_OPERATION_INVALID', ref('resolves.capabilityId', 'candidate'),
                                   ref('operationId', 'candidate'))),
                       lit([])))),
        valid=operation_valid('candidate', capabilities, public)))


# Graph source scaffolding ------------------------------------------------------------------------------------------
# A host invocation whose failed delivery answers {failure, code} instead of failing the fold it is the body of
# (providers/hosted/ContainedInvocation.cs); its answer is otherwise {outcome}.
CONTAINED = 'sfx-api-contained-host-invocation.v1'
INVOKE = {'providerId': 'generic-capability-invocation', 'authoritySource': 'DATABASE',
          'capabilityIdPath': 'executionTarget', 'namespacePath': 'executionNamespace',
          'scenarioPath': 'executionScenario', 'requestPath': 'dispatchRequest', 'resultPath': 'result',
          'lineageMode': 'retain-nested-execution'}


class Graph:
    def __init__(self, capability, responsibility, input_contract, outcome_contract):
        self.capability = capability
        self.responsibility = responsibility
        self.scenarios, self.outcomes, self.transitions, self.authorities, self.ports = [], [], [], [], []
        self.contracts = {input_contract: 'object', outcome_contract: 'object'}
        self.groups = []
        self.input_contract, self.outcome_contract = input_contract, outcome_contract

    def contract(self, contract_id, schema_type='object'):
        self.contracts.setdefault(contract_id, schema_type)
        return contract_id

    def scenario(self, scenario_id, input_contract, outcome_contract, operations, terminal, variants=('RETURNED',)):
        self.contract(input_contract)
        self.contract(outcome_contract)
        self.scenarios.append({
            'scenarioId': scenario_id,
            'input': {'inputId': scenario_id + '-request', 'contract': {'contractId': input_contract}},
            'event': {'eventId': scenario_id + '-requested', 'executionAuthorityId': scenario_id + '.v1'},
            'outcome': {'outcomeId': scenario_id + '-outcome', 'contract': {'contractId': outcome_contract},
                        'terminal': terminal}})
        self.outcomes.append({'scenarioId': scenario_id,
                              'variants': [{'variantId': v, 'classification': 'success'} for v in variants]})
        declared = []
        for operation in operations:
            declared.append(operation.pop('operation'))
        self.authorities.append({'id': scenario_id + '.v1', 'owningScenarioId': scenario_id, 'operations': declared})

    def port(self, scenario, step, platform, configuration):
        port_id = f'{scenario}-{step}'
        self.ports.append({'portId': port_id, 'platformCapabilityId': platform, 'configuration': configuration})
        return {'operation': {'operationId': f'{scenario}.{step}', 'kind': 'invoke-port', 'portId': port_id}}

    def sej(self, scenario, step, expression):
        return self.port(scenario, step, 'sda-authority-transformation-port.v1', {'expression': expression})

    def fold(self, scenario, step, collection, body, maximum, element_contract, collection_contract, configuration=None):
        """A for-each fold. Its body receives the fold's own operation as its configuration, so a body that needs one
        (generic-capability-invocation.v1) reads it from the operation's other members."""
        self.contract(element_contract)
        self.contract(collection_contract, 'array')
        return {'operation': {
            **(configuration or {}),
            'operationId': f'{scenario}.{step}', 'kind': 'for-each', 'collectionContractId': collection_contract,
            'collectionValuePath': collection, 'elementContractId': element_contract, 'bodyCapabilityId': body,
            'maximumIterations': maximum}}

    def transition(self, source, target, contract, kind='sequence', variant=None):
        entry = {'transitionId': f'{source}.{target}' + ('.' + kind if kind != 'sequence' else ''),
                 'from': {'scenarioId': source, 'outcomeId': source + '-outcome', 'contractId': contract},
                 'to': {'scenarioId': target, 'inputId': target + '-request', 'contractId': contract},
                 'topologyKind': kind}
        if variant:
            entry['selectsVariant'] = variant
        self.transitions.append(entry)

    def document(self, cli_contract):
        graph = {
            'capabilityId': self.capability, 'rootScenarioId': self.capability,
            'scenarios': self.scenarios, 'scenarioOutcomes': self.outcomes, 'transitions': self.transitions,
            'executionAuthorities': self.authorities,
            'interfaceAuthority': {
                'interfaceAuthorityType': 'consumer-interface-authority.v1',
                'contractValidatorCapabilityId': 'sda-schema-contract-admission.v1',
                'contractCatalog': 'contracts/contract-catalog.json',
                'interfaces': [{'interfaceId': self.capability + '-cli', 'kind': 'cli',
                                'rootScenarioId': self.capability, 'platformCapabilityId': 'sda-json-cli.v1',
                                'configuration': {'input': {'type': 'json', 'contract': cli_contract},
                                                  'display': {'select': 'outcome', 'as': 'json'}}}],
                'portBindings': self.ports, 'projectionBindings': []},
            'semanticTransformations': [],
            'contractAuthorities': {'authorityType': 'consumer-contract-authorities.v1', 'contracts': {
                contract_id: {'schemaRef': contract_id + '.schema.json', 'schema': {'type': schema_type}}
                for contract_id, schema_type in self.contracts.items()}},
            'edgeGroups': self.groups}
        return {
            'contractId': 'sfx-api-host-capability.v1', 'capabilityId': self.capability, 'namespaceId': NAMESPACE,
            'rootScenarioId': self.capability, 'graphSource': graph,
            'cliConfiguration': {'input': {'type': 'json', 'contract': cli_contract},
                                 'display': {'select': 'outcome', 'as': 'json'}},
            'closure': [{'downstream_scenario_id': self.capability, 'minimum_depth': 0, 'cycle_detected': 0,
                         'owning_capability_id': self.capability, 'input_id': self.capability + '-request',
                         'event_id': self.capability + '-requested', 'responsibility': self.responsibility,
                         'outcome_id': self.capability + '-outcome', 'scenario_definition_digest': ''}]}


def host_invocation(language, subject, request_input, revision, crossings):
    """A host-invocation-request.v1 (SDA resident delivery R5): run subject on a kernel of language, under revision."""
    return obj(language=language, envelope=obj(operation=lit('capability invoke'), request=obj(
        object=lit('capability'), verb=lit('invoke'), subject=lit(subject), namespace=lit(NAMESPACE),
        inputType=lit('json'), input=request_input, authorityRevision=revision, crossings=crossings)))


def fixture_request(target, target_input):
    return obj(executionTarget=target, executionNamespace=lit(NAMESPACE), inputType=lit('json'),
               dispatchRequest=target_input)


# publish-host-capabilities -----------------------------------------------------------------------------------------
BOOTSTRAP_BINDINGS = ('bootstrapCapabilities', 'bootstrapOperations', 'publicOperations')


CHANGE = 'host-catalog-change.v1'
CHANGE_SET = 'host-catalog-change.v2'
CHANGES = [CHANGE, CHANGE_SET]
PAIR = 'verify-host-catalog-pair'
PAIR_RESULT = 'host-catalog-pair-result.v1'
PAIR_DIGEST = 'sha256:6b56349c5a0255a916ef5d3596e5eabab1a18cf313e995a10479edfe3bb81ed6'

DEPENDENCIES = 'read-host-fixture-dependencies'
DEPENDENCIES_DIGEST = 'sha256:bc32c581bae0d5e96e7e6640d602385744564e035a939f32d8009afd99350ca2'


def dependency_profiles():
    # Compile the reviewed read's literal into the publisher. No extra delivery,
    # no authority derived from arbitrary fixture input or a previous run.
    path = Path(__file__).resolve().parents[1] / 'catalog/maintenance' / DEPENDENCIES / 'capability.json'
    [port] = json.loads(path.read_bytes())['graphSource']['interfaceAuthority']['portBindings']
    return port['configuration']['expression']['bindings']['profiles']['value']


PROFILES = dependency_profiles()
LOCAL_CASE = dict(after=[], reads=[], writes=[])
INDEPENDENT = {name: profile['documentDigest'] for name, profile in PROFILES.items()
               if LOCAL_CASE in profile['fixtures']}


def keys(value):
    return each(entries(value), 'member', ref('key', 'member'))


def distinct(values):
    return eq(length(values), length(unique(values)))


def change_plan():
    """Validate one edit against the manifest read under the operator's expected digest.
    Keep the plan small. Only compose materializes the complete child manifest."""
    def has(key):
        return includes(var('fields'), lit(key))

    def route_id(source):
        return ref('operationId', source)

    command = ref('command')
    subject = ref('command.capabilityId')
    adding = eq(ref('command.action'), lit('add'))
    previous = ref('pointer.catalogDigest')
    entry = ref('capabilities', 'candidateManifest')
    operations = ref('operations', 'candidateManifest')
    replaced = first(var('routes'), 'route', eq(route_id('route'), route_id('old')))
    combined = concat(
        each(operations, 'old', let(when(var('replacement'), var('replacement'), var('old')), replacement=replaced)),
        keep(var('routes'), 'route', no(some(operations, 'old', eq(route_id('old'), route_id('route'))))))
    allowed = ['contractId', 'operation', 'previousCatalogDigest', 'action', 'capabilityId',
               'document', 'fixtures', 'edits', 'routes']
    valid_parent = both(
        text(previous), eq(ref('manifests.0.digest'), previous),
        eq(ref('contractId', 'candidateManifest'), lit('host-catalog.v1')),
        is_kind(ref('generation', 'candidateManifest'), 'number'), gt(ref('generation', 'candidateManifest'), lit(0)),
        is_kind(entry, 'array'), is_kind(operations, 'array'))
    valid_edit = both(
        is_kind(var('edit'), 'object'),
        every(keys(var('edit')), 'key', includes(lit(['ordinal', 'input', 'expected']), var('key'))),
        some(ref('fixtures', 'prior'), 'case', eq(add(var('caseIndex'), lit(1)), ref('ordinal', 'edit'))),
        either(is_kind(ref('input', 'edit'), 'object'), is_kind(ref('expected', 'edit'), 'object')),
        every(lit(['input', 'expected']), 'field',
              either(no(includes(keys(var('edit')), var('field'))), is_kind(lookup(var('edit'), var('field')), 'object'))))
    shape = both(
        every(var('fields'), 'field', includes(lit(allowed), var('field'))),
        includes(lit(['add', 'revise']), ref('command.action')),
        text(subject), matches(subject, r'[a-z][a-z0-9-]{0,119}'),
        no(includes(var('bootstrapCapabilities'), subject)),
        distinct(var('ids')), eq(adding, is_kind(var('prior'), 'null')),
        when(adding, both(has('document'), has('fixtures')),
             both(is_kind(ref('fixtures', 'prior'), 'array'), text(ref('documentDigest', 'prior')),
                  eq(ref('namespaceId', 'prior'), lit(NAMESPACE)))),
        either(has('document'), has('fixtures'), has('edits'), has('routes')),
        when(has('document'), both(
            eq(ref('command.document.contractId'), lit('sfx-api-host-capability.v1')),
            eq(ref('command.document.namespaceId'), lit(NAMESPACE)),
            eq(ref('command.document.capabilityId'), subject), eq(ref('command.document.graphSource.capabilityId'), subject),
            text(ref('command.document.rootScenarioId')),
            eq(ref('command.document.rootScenarioId'), ref('command.document.graphSource.rootScenarioId'))), lit(True)),
        when(has('fixtures'), both(
            no(has('edits')), is_kind(ref('command.fixtures'), 'array'),
            every(ref('command.fixtures'), 'case', both(
                is_kind(var('case'), 'object'), is_kind(ref('input', 'case'), 'object'),
                is_kind(ref('expected', 'case'), 'object')))), lit(True)),
        when(has('edits'), both(
            no(adding), is_kind(ref('command.edits'), 'array'), gt(length(var('edits')), lit(0)),
            every(var('edits'), 'edit', valid_edit),
            distinct(each(var('edits'), 'edit', ref('ordinal', 'edit')))), lit(True)),
        when(has('routes'), both(
            is_kind(ref('command.routes'), 'array'), gt(length(var('routes')), lit(0)),
            every(var('routes'), 'route', both(
                text(route_id('route')), eq(ref('resolves.capabilityId', 'route'), subject),
                no(some(operations, 'old', both(eq(route_id('old'), route_id('route')),
                                                 no(eq(ref('resolves.capabilityId', 'old'), subject))))))),
            distinct(each(var('routes'), 'route', route_id('route')))), lit(True)))
    refused = obj(failures=arr(failure('HOST_CATALOG_INVALID')))
    # The descriptor lets a consumer recover the exact input from the resulting
    # active read without copying document or fixture bodies into the receipt.
    descriptor = obj(
        contractId=lit(CHANGE), capabilityId=subject, action=ref('command.action'),
        document=has('document'), fixtures=has('fixtures'),
        edits=each(var('edits'), 'edit', obj(ordinal=ref('ordinal', 'edit'),
                                           input=is_kind(ref('input', 'edit'), 'object'),
                                           expected=is_kind(ref('expected', 'edit'), 'object'))),
        routes=each(var('routes'), 'route', route_id('route')), inputDigest=digest_of(command))
    accepted = let(obj(
        failures=when(has('routes'), route_failures(var('combined'), var('members'),
                                                    var('bootstrapOperations'), var('publicOperations')), lit([])),
        operations=var('combined'), change=descriptor),
        combined=when(has('routes'), combined, operations),
        members=when(adding, concat(var('ids'), arr(subject)), var('ids')))
    return when(valid_parent, let(when(shape, accepted, refused),
        fields=keys(command), ids=each(entry, 'member', ref('capabilityId', 'member')),
        prior=first(entry, 'member', eq(ref('capabilityId', 'member'), subject)),
        edits=items(ref('command.edits')), routes=items(ref('command.routes'))), refused)


def changed_manifest():
    """Append additions, replace revisions in place, and patch only named fixture fields."""
    subject = ref('command.capabilityId')
    parent = ref('manifests.0.document.capabilities')
    patched = each(ref('fixtures', 'prior'), 'case', let(
        merge(var('case'),
              when(is_kind(ref('input', 'edit'), 'object'), obj(input=ref('input', 'edit')), lit({})),
              when(is_kind(ref('expected', 'edit'), 'object'), obj(expected=ref('expected', 'edit')), lit({}))),
        edit=first(ref('command.edits'), 'edit', eq(ref('ordinal', 'edit'), add(var('caseIndex'), lit(1))))))
    updated = obj(
        capabilityId=subject, namespaceId=lit(NAMESPACE),
        documentDigest=when(ref('change.document'), ref('written.0.digest'), ref('documentDigest', 'prior')),
        fixtures=when(ref('change.fixtures'), ref('command.fixtures'),
                      when(is_kind(ref('command.edits'), 'array'), patched, ref('fixtures', 'prior'))))
    return let(obj(
        contractId=lit('host-catalog.v1'), generation=ref('generation'),
        previousCatalogDigest=ref('pointer.catalogDigest'),
        capabilities=when(eq(ref('command.action'), lit('add')), concat(parent, arr(var('updated'))),
                          each(parent, 'member', when(eq(ref('capabilityId', 'member'), subject),
                                                      var('updated'), var('member')))),
        operations=ref('changeOperations')),
        prior=first(parent, 'entry', eq(ref('capabilityId', 'entry'), subject)), updated=updated)


# A change set (host-catalog-change.v2): any number of changes, each whole, as one candidate. The form is the platform's
# change-request schema, which docs/sla/capability-catalogue.v1.json binds there.
SHA256 = r'sha256:[0-9a-f]{64}'


def within(value, allowed):
    return both(is_kind(value, 'object'), every(keys(value), 'key', includes(lit(allowed), var('key'))))


def has(key):
    """Whether the change in hand, with its fields bound, carries a member at all: a null route is one that is taken away."""
    return includes(var('fields'), lit(key))


def named_changes():
    """Each change with its bodies left out, in the order sent: what the key is the digest of and the receipt keeps."""
    part = lambda path: ref(path, 'change')
    optional = lambda key, value: when(has(key), obj(**{key: value}), lit({}))
    return each(ref('command.changes'), 'change', let(merge(
        obj(action=part('action'), capability=part('capability')),
        optional('document', part('document.digest')),
        optional('fixtures', obj(drop=part('fixtures.drop'), add=each(part('fixtures.add'), 'fixture', merge(
            obj(digest=ref('digest', 'fixture')),
            when(is_kind(ref('ordinal', 'fixture'), 'number'), obj(ordinal=ref('ordinal', 'fixture')), lit({})))))),
        optional('route', part('route'))), fields=keys(var('change'))))


def placed(kept):
    """Where each added fixture goes among those kept: the place it names, or after them in the order sent."""
    return each(ref('fixtures.add', 'change'), 'fixture',
                when(is_kind(ref('ordinal', 'fixture'), 'number'), ref('ordinal', 'fixture'),
                     add(length(kept), add(var('fixtureIndex'), lit(1)))))


def change_failures():
    """One failure for each change the basis cannot take, naming its capability."""
    part = lambda path: ref(path, 'change')
    subject, action = part('capability'), part('action')
    adding = eq(action, lit('add'))

    def declares(source, at_path):
        own = lambda path: ref(at_path + path, source)
        return both(
            eq(own('contractId'), lit('sfx-api-host-capability.v1')), eq(own('namespaceId'), lit(NAMESPACE)),
            eq(own('capabilityId'), subject), eq(own('graphSource.capabilityId'), subject),
            text(own('rootScenarioId')), eq(own('rootScenarioId'), own('graphSource.rootScenarioId')))

    # A body sent, or the document the store keeps under the digest named (plan-reads asked for it).
    document = let(both(
        is_kind(var('digest'), 'string'), matches(var('digest'), SHA256), is_kind(part('document.bytes'), 'number'),
        no(eq(var('digest'), ref('documentDigest', 'prior'))),
        when(has_in(part('document'), 'body'),
             both(is_kind(part('document.body'), 'object'), declares('change', 'document.body.')),
             let(declares('stored', 'document.'),
                 stored=first(ref('manifests'), 'read', eq(ref('digest', 'read'), var('digest')))))),
        digest=part('document.digest'))
    # Today's store keeps a fixture only inside a manifest, so one that is added is always sent whole.
    adds, drops = part('fixtures.add'), part('fixtures.drop')
    fixtures = both(
        is_kind(adds, 'array'), is_kind(drops, 'array'),
        either(no(eq(action, lit('fixtures'))), gt(add(length(adds), length(drops)), lit(0))),
        every(adds, 'fixture', both(
            within(var('fixture'), ['digest', 'bytes', 'body', 'ordinal']), is_kind(ref('bytes', 'fixture'), 'number'),
            is_kind(ref('body.input', 'fixture'), 'object'), is_kind(ref('body.expected', 'fixture'), 'object'),
            eq(ref('digest', 'fixture'), digest_of(ref('body', 'fixture'))))),
        let(both(
                distinct(drops), every(drops, 'gone', includes(var('held'), var('gone'))),
                no(some(adds, 'fixture', includes(var('kept'), ref('digest', 'fixture')))),
                distinct(var('places')), every(var('places'), 'place', includes(var('slots'), var('place')))),
            held=each(items(ref('fixtures', 'prior')), 'case', digest_of(var('case'))),
            kept=keep(var('held'), 'digest', no(includes(drops, var('digest')))),
            places=placed(var('kept')),
            slots=each(concat(var('kept'), var('places')), 'slot', add(var('slotIndex'), lit(1)))))
    route = both(is_kind(part('route'), 'object'), text(part('route.operationId')),
                 eq(part('route.resolves.capabilityId'), subject))
    valid = both(
        no(includes(var('bootstrapCapabilities'), subject)), eq(adding, is_kind(var('prior'), 'null')),
        either(adding, both(is_kind(ref('fixtures', 'prior'), 'array'), text(ref('documentDigest', 'prior')),
                            eq(ref('namespaceId', 'prior'), lit(NAMESPACE)))),
        when(eq(action, lit('retire')), eq(length(var('fields')), lit(2)), both(
            eq(has('document'), includes(lit(['add', 'revise']), action)),
            either(no(eq(action, lit('fixtures'))), has('fixtures')),
            either(no(eq(action, lit('route'))), both(has('route'), no(has('fixtures')))),
            either(no(has('document')), both(within(part('document'), ['digest', 'bytes', 'body']), document)),
            either(no(has('fixtures')), both(within(part('fixtures'), ['add', 'drop']), fixtures)),
            either(no(has('route')), is_kind(part('route'), 'null'), route))))
    return flat(ref('command.changes'), 'change', let(
        when(valid, lit([]), arr(failure('HOST_CATALOG_INVALID', subject))),
        fields=keys(var('change')),
        prior=first(ref('capabilities', 'candidateManifest'), 'member', eq(ref('capabilityId', 'member'), subject))))


def has_in(value, key):
    return includes(keys(value), lit(key))


def change_set_plan():
    """Validate a change set against the manifest of its basis. Nothing is written unless every change holds."""
    previous, basis = ref('pointer.catalogDigest'), ref('command.basis')
    members, operations = ref('capabilities', 'candidateManifest'), ref('operations', 'candidateManifest')
    named, routed = var('named'), var('routed')
    owner = lambda source: ref('resolves.capabilityId', source)
    valid_parent = both(
        text(previous), eq(ref('manifests.0.digest'), previous),
        eq(ref('contractId', 'candidateManifest'), lit('host-catalog.v1')),
        is_kind(ref('generation', 'candidateManifest'), 'number'), gt(ref('generation', 'candidateManifest'), lit(0)),
        is_kind(members, 'array'), is_kind(operations, 'array'))
    shape = both(
        within(ref('command'), ['contract', 'basis', 'by', 'changes', 'key']),
        within(basis, ['generation', 'catalog', 'pointer']),
        eq(ref('command.basis.generation'), ref('generation', 'candidateManifest')),
        text(ref('command.by')), no(gt(length(ref('command.by')), lit(80))),
        is_kind(ref('command.changes'), 'array'), gt(length(ref('command.changes')), lit(0)),
        every(ref('command.changes'), 'change', both(
            within(var('change'), ['action', 'capability', 'document', 'fixtures', 'route']),
            includes(lit(['add', 'revise', 'fixtures', 'route', 'retire']), ref('action', 'change')),
            text(ref('capability', 'change')), matches(ref('capability', 'change'), r'[a-z][a-z0-9-]{0,119}'))),
        distinct(each(ref('command.changes'), 'change', ref('capability', 'change'))))
    # An object's entries come back in the order of their keys in every kernel: the changes by capability, however sent.
    sorted_changes = each(entries({'op': 'object-from-entries', 'value': each(
        named, 'change', obj(key=ref('capability', 'change'), value=var('change')))}), 'member', ref('value', 'member'))
    # A capability's new route stands where its first one stood; a first route goes last.
    owned = lambda source, change: eq(owner(source), ref('capability', change))
    revised_operations = concat(
        flat(operations, 'old', let(
            when(is_kind(var('change'), 'null'), arr(var('old')),
                 when(both(is_kind(ref('route', 'change'), 'object'),
                           no(some(operations, 'earlier', both(gt(var('oldIndex'), var('earlierIndex')),
                                                               owned('earlier', 'change'))))),
                      arr(ref('route', 'change')), lit([]))),
            change=first(routed, 'candidateChange', owned('old', 'candidateChange')))),
        flat(routed, 'change', when(
            both(is_kind(ref('route', 'change'), 'object'), no(some(operations, 'old', owned('old', 'change')))),
            arr(ref('route', 'change')), lit([]))))
    revised_members = concat(
        flat(members, 'member', when(
            some(named, 'change', both(eq(ref('action', 'change'), lit('retire')),
                                       eq(ref('capability', 'change'), ref('capabilityId', 'member')))),
            lit([]), arr(ref('capabilityId', 'member')))),
        flat(named, 'change', when(eq(ref('action', 'change'), lit('add')), arr(ref('capability', 'change')), lit([]))))
    refused = obj(failures=arr(failure('HOST_CATALOG_INVALID')))
    accepted = let(
        when(eq(ref('command.key'), var('key')), obj(
            failures=when(gt(length(routed), lit(0)),
                          route_failures(var('revisedOperations'), var('revisedMembers'),
                                         var('bootstrapOperations'), var('publicOperations')), lit([])),
            operations=var('revisedOperations'),
            change=obj(contractId=lit(CHANGE_SET), basis=basis, by=ref('command.by'), key=var('key'), changes=named)),
            refused),
        named=named_changes(),
        key=digest_of(obj(basis=basis, changes=sorted_changes)),
        routed=keep(named, 'change', either(has_in(var('change'), 'route'),
                                            eq(ref('action', 'change'), lit('retire')))),
        revisedOperations=revised_operations, revisedMembers=revised_members)
    return when(both(valid_parent, shape),
                let(when(gt(length(var('faults')), lit(0)), obj(failures=var('faults')), accepted),
                    faults=change_failures()), refused)


def changed_set_manifest():
    """The child manifest: each entry where it stood, without those retired, then the additions in the order sent."""
    parent, changes = ref('manifests.0.document.capabilities'), ref('command.changes')
    drops, adds = items(ref('fixtures.drop', 'change')), ref('fixtures.add', 'change')
    fixtures = when(is_kind(adds, 'array'), let(
        each(var('slots'), 'slot', let(
            when(is_kind(var('added'), 'null'),
                 first(var('kept'), 'case', eq(add(var('caseIndex'), length(keep(
                     var('places'), 'place', gt(add(var('slotIndex'), lit(1)), var('place'))))), var('slotIndex'))),
                 ref('body', 'added')),
            added=first(adds, 'fixture', eq(first(var('places'), 'place', eq(var('placeIndex'), var('fixtureIndex'))),
                                            add(var('slotIndex'), lit(1)))))),
        kept=flat(items(ref('fixtures', 'member')), 'case',
                  when(includes(drops, digest_of(var('case'))), lit([]), arr(var('case')))),
        places=placed(var('kept')),
        slots=concat(each(var('kept'), 'case', lit(0)), each(var('places'), 'place', lit(0)))),
        items(ref('fixtures', 'member')))
    entry = obj(capabilityId=ref('capability', 'change'), namespaceId=lit(NAMESPACE),
                documentDigest=when(text(ref('document.digest', 'change')), ref('document.digest', 'change'),
                                    ref('documentDigest', 'member')), fixtures=fixtures)
    return obj(
        contractId=lit('host-catalog.v1'), generation=ref('generation'),
        previousCatalogDigest=ref('pointer.catalogDigest'),
        capabilities=concat(
            flat(parent, 'member', let(
                when(is_kind(var('change'), 'null'), arr(var('member')),
                     when(eq(ref('action', 'change'), lit('retire')), lit([]), arr(entry))),
                change=first(changes, 'candidateChange', eq(ref('capability', 'candidateChange'),
                                                            ref('capabilityId', 'member'))))),
            flat(changes, 'change', let(when(eq(ref('action', 'change'), lit('add')), arr(entry), lit([])),
                                        member=lit(None)))),
        operations=ref('changeOperations'))


def prerequisite_failures(entries_to_check):
    # A predecessor is identified by command and one-based case number.
    # Requiring a strictly earlier position also rules out cycles.
    checks = []
    for name, profile in PROFILES.items():
        for ordinal, case in enumerate(profile['fixtures'], 1):
            for edge in case['after']:
                source, index = edge['capabilityId'], edge['ordinal']
                predecessor = both(eq(ref('capabilityId', 'prior'), lit(source)),
                                   eq(ref('documentDigest', 'prior'), lit(PROFILES[source]['documentDigest'])),
                                   gt(length(ref('fixtures', 'prior')), lit(index - 1)),
                                   either(gt(var('entryIndex'), var('priorIndex')),
                                          both(eq(var('entryIndex'), var('priorIndex')), lit(index < ordinal))))
                invalid = both(eq(ref('capabilityId', 'entry'), lit(name)),
                               eq(ref('documentDigest', 'entry'), lit(profile['documentDigest'])),
                               gt(length(ref('fixtures', 'entry')), lit(ordinal - 1)),
                               no(some(entries_to_check, 'prior', predecessor)))
                checks.append(when(invalid, arr(failure('HOST_CATALOG_DEPENDENCY_INVALID', lit(name))), lit([])))
    return flat(entries_to_check, 'entry', concat(lit([]), *checks))


def independent_fixture():
    # Only small, local, effect-free calls. The graph join carries a digest
    # instead of the observed result if its payload exceeds the inline limit.
    name = ref('capabilityId', 'entry')
    reviewed = {key: [i for i, case in enumerate(profile['fixtures']) if case == LOCAL_CASE]
                for key, profile in PROFILES.items() if key in INDEPENDENT}
    return both(ref('fixturePairs', 'root'), includes(lit(list(INDEPENDENT)), name),
                eq(lookup(lit(INDEPENDENT), name), ref('documentDigest', 'entry')),
                includes(lookup(lit(reviewed), name), var('fixtureIndex')),
                eq(ref('outcome.language', 'answer'), lit('csharp')),
                eq(ref('outcome.crossings', 'answer'), lit([])),
                is_kind(ref('input', 'fixture'), 'object'), is_kind(ref('expected', 'fixture'), 'object'),
                gt(lit(2049), length({'op': 'json-canonical', 'value': var('fixture')})))


def verification_requests(mode, rows, enabled, maximum):
    """A serial fold over consecutive windows. Never pass a barrier, even to fill a pair."""
    select = mode == 'select'
    revision = ref('revision') if select else ref('revision', 'root')

    def request(row):
        name = ref('capabilityId', row)
        if select:
            return fixture_request(lit('select-api-run-language'), obj(capabilityId=name, namespaceId=lit(NAMESPACE)))
        return fixture_request(name, ref('input', row))

    def single(row):
        return host_invocation(lit('csharp') if select else ref('language', row), FIXTURE, request(row),
                               revision, lit([]) if select else ref('crossings', row))

    # Deliver directly. The helper's own ordinary fixture goes through the
    # single-call wrapper and therefore still occupies exactly one slot.
    grouped = host_invocation(lit('csharp'), PAIR, obj(
        mode=lit(mode), candidateRevision=revision, items=arr(request('row'), request('next'))), revision, lit([]))

    def even(value):
        return eq({'op': 'modulo', 'left': value, 'right': lit(2)}, lit(0))

    one = arr(single('row'))
    window = let(when(var('next'), arr(grouped), one),
                 next=first(rows, 'other', eq(var('otherIndex'), add(var('rowIndex'), lit(1)))))
    if select:
        schedule = flat(rows, 'row', when(even(var('rowIndex')), window, lit([])))
    else:
        # Count from the next barrier. In an odd run the first job stands
        # alone, then each even remaining count starts a two-job delivery.
        barriers = concat(lit([-1]), flat(rows, 'item', when(ref('independent', 'item'), lit([]),
                                                             arr(var('itemIndex')))), arr(length(rows)))
        remaining = {'op': 'subtract', 'left': first(var('barriers'), 'stop', gt(var('stop'), var('rowIndex'))),
                     'right': var('rowIndex')}
        starts = includes(var('barriers'), {'op': 'subtract', 'left': var('rowIndex'), 'right': lit(1)})
        schedule = let(flat(rows, 'row', when(no(ref('independent', 'row')), one,
                       when(even(remaining), window, when(starts, one, lit([]))))), barriers=barriers)
    # Preserve the original fold bound on logical calls, including overflow.
    return when(both(enabled, no(gt(length(rows), lit(maximum)))), schedule, each(rows, 'row', single('row')))


def verified_answers(requests):
    """Expand by the publisher's plan, never by the size or shape of an untrusted result."""
    rows = ref(requests, 'root')
    paired = eq(ref('envelope.request.subject', 'request'), lit(PAIR))
    answers = ref('outcome.answers', 'delivery')
    valid = both(no(ref('failure', 'delivery')), eq(ref('outcome.contractId', 'delivery'), lit(PAIR_RESULT)),
                 is_kind(answers, 'array'), eq(length(answers), lit(2)))
    failed = lit({'failure': 'HOST_CATALOG_PAIR_INCOMPLETE'})
    expand = let(when(paired, when(valid, answers, arr(failed, failed)), arr(var('delivery'))),
                 delivery=when(var('complete'), first(ref(), 'value', eq(var('valueIndex'), var('requestIndex'))),
                               failed))
    return when(some(rows, 'request', paired),
                let(flat(rows, 'request', expand), complete=eq(length(rows), length(ref()))), ref())


def publisher(catalog):
    """The publisher (publish-host-capabilities.feature). catalog is read-api-host-configuration's hostCatalog."""
    g = Graph(PUBLISHER, 'Publish immutable host declarations and conditionally activate a verified catalog.',
              'publish-host-capabilities-request.v1', 'host-catalog-receipt.v1')
    state = g.contract('host-catalog-publication.v1')
    store = {'bucket': catalog['bucket']}
    writer = {'bucket': catalog['bucket'], 'publisherCredentialReference': catalog['publisherCredentialReference']}
    s0, s1, s2 = PUBLISHER, PUBLISHER + '-select', PUBLISHER + '-verify'
    op, failures = ref('operation'), ref('failures')
    ok = eq(length(failures), lit(0))
    verifying = includes(lit(['activate', 'rollback']), op)

    # 1. Who asks, for what. The operator is the one the host's settings bind; the delivery must be the operator's own
    #    run of the publisher, never a nested invocation of it.
    authorize = let(
        obj(runId=ref('runId', 'root'), principalId=ref('principalId', 'root'), operatorPrincipalId=var('operator'),
            command=var('command'), operation=when(var('set'), lit('publish'), ref('operation', 'command')),
            settings=ref('result.hostCatalog'),
            failures=when(var('authorized'),
                          when(when(either(var('set'), eq(ref('contractId', 'command'), lit(CHANGE))),
                                    either(var('set'), eq(ref('operation', 'command'), lit('publish'))),
                                    includes(lit(['read', 'publish', 'activate', 'rollback']), ref('operation', 'command'))),
                               lit([]), arr(failure('HOST_CATALOG_OPERATION_INVALID'))),
                          arr(failure('HOST_CATALOG_OPERATOR_REQUIRED')))),
        command=parsed(ref('command', 'root')),
        set=eq(ref('contract', 'command'), lit(CHANGE_SET)),
        operator=ref('result.hostCatalog.operatorPrincipalId'),
        authorized=both(text(var('operator')), eq(ref('principalId', 'root'), var('operator')),
                        same(ref('facts.invocationChain'), lit([PUBLISHER]))))

    # 2. What to read: the catalog a publication follows, or the candidate an activation names, and for a rollback
    #    the lineage of the active catalog.
    previous = ref('pointer.catalogDigest')
    sending_set = eq(ref('command.contract'), lit(CHANGE_SET))
    # A set names the pointer's object version as well: the same catalogue activated again is another basis.
    basis_holds = when(sending_set, both(
        eq(ref('command.basis.catalog'), previous), is_kind(ref('command.basis.pointer'), 'string'),
        eq(lookup({'op': 'try-parse-json', 'value': ref('command.basis.pointer')}, lit('value')),
           ref('pointer.objectGeneration'))), eq(ref('command.previousCatalogDigest'), previous))
    # A document a set names by its digest alone is read, so the candidate never names one the store lacks.
    unsent = when(both(sending_set, is_kind(ref('command.changes'), 'array')), flat(
        ref('command.changes'), 'change', when(
            both(is_kind(ref('document.digest', 'change'), 'string'), is_kind(ref('document.body', 'change'), 'null')),
            arr(ref('document.digest', 'change')), lit([]))), lit([]))
    plan_reads = let(
        merge(ref(), obj(
            failures=var('checked'),
            reads=obj(digests=when(eq(length(var('checked')), lit(0)),
                                   when(eq(op, lit('publish')), when(previous, concat(arr(previous), unsent), lit([])),
                                        when(verifying, arr(ref('command.candidateDigest')), lit([]))),
                                   lit([]))),
            lineage=obj(**{'from': when(both(eq(length(var('checked')), lit(0)), eq(op, lit('rollback'))), previous,
                                        lit(None)), 'limit': lit(LINEAGE_LIMIT)}))),
        checked=concat(failures, when(both(ok, eq(op, lit('publish')),
                                           no(basis_holds)),
                                      arr(failure('HOST_CATALOG_CHANGED')), lit([]))))

    # 3. The static checks: a publication's shape; a candidate's form, its link to the active catalog (or, for a
    #    rollback, that the active catalog descends from it), and every capability and operation it names.
    candidate = ref('manifests.0.document')
    entry_ids = each(ref('capabilities', 'candidateManifest'), 'entry', ref('capabilityId', 'entry'))
    capability_failures = flat(ref('capabilities', 'candidateManifest'), 'entry', concat(
        when(includes(var('bootstrapCapabilities'), ref('capabilityId', 'entry')),
             arr(failure('HOST_CATALOG_SHADOWS_BOOTSTRAP', ref('capabilityId', 'entry'))), lit([])),
        when(both(text(ref('capabilityId', 'entry')), eq(ref('namespaceId', 'entry'), lit(NAMESPACE)),
                  is_kind(ref('documentDigest', 'entry'), 'string'), is_kind(ref('fixtures', 'entry'), 'array')),
             lit([]), arr(failure('HOST_CATALOG_INVALID', ref('capabilityId', 'entry'))))))
    incremental = both(eq(op, lit('publish')), either(sending_set, eq(ref('command.contractId'), lit(CHANGE))))
    set_bodies = flat(ref('command.changes'), 'change', when(
        is_kind(ref('document.body.contractId', 'change'), 'string'), arr(ref('document.body', 'change')), lit([])))
    # Past this step a set carries each document once, where it is written, and never again.
    set_command = obj(contract=ref('command.contract'), changes=each(ref('command.changes'), 'change', merge(
        obj(action=ref('action', 'change'), capability=ref('capability', 'change')),
        when(is_kind(ref('document.digest', 'change'), 'string'), obj(document=obj(
            digest=ref('document.digest', 'change'),
            sent=is_kind(ref('document.body.contractId', 'change'), 'string'))), lit({})),
        when(is_kind(ref('fixtures.add', 'change'), 'array'), obj(fixtures=ref('fixtures', 'change')), lit({})))))
    publish_shape = both(
        includes(lit([None, 'publish-host-capabilities-request.v1']), ref('command.contractId')),
        no(some(entries(ref('command')), 'field', includes(
            lit(['action', 'capabilityId', 'document', 'fixtures', 'edits', 'routes']), ref('key', 'field')))),
        is_kind(ref('command.capabilities'), 'array'), is_kind(ref('command.operations'), 'array'),
        every(ref('command.capabilities'), 'item', both(
            is_kind(ref('document', 'item'), 'object'), text(ref('document.capabilityId', 'item')),
            is_kind(ref('document.namespaceId', 'item'), 'string'), is_kind(ref('fixtures', 'item'), 'array'),
            every(ref('fixtures', 'item'), 'case', is_kind(var('case'), 'object')))))
    examine = let(
        merge(ref(), obj(
            failures=var('examined'),
            change=ref('change', 'delta'), changeOperations=ref('operations', 'delta'),
            generation=when(no(eq(length(var('examined')), lit(0))), lit(None),
                            when(eq(op, lit('publish')),
                                 add(when(previous, ref('manifests.0.document.generation'), lit(0)), lit(1)),
                                 when(verifying, ref('generation', 'candidateManifest'), lit(None)))),
            candidateDigest=when(verifying, ref('command.candidateDigest'), lit(None)),
            revision=when(both(verifying, eq(length(var('examined')), lit(0))),
                          fmt('{generation}@{digest}', generation=ref('generation', 'candidateManifest'),
                              digest=ref('command.candidateDigest')), lit(None)),
            writes=obj(documents=when(both(eq(op, lit('publish')), eq(length(var('examined')), lit(0))),
                                      when(sending_set, set_bodies, when(incremental,
                                           when(ref('change.document', 'delta'), arr(ref('command.document')), lit([])),
                                           each(ref('command.capabilities'), 'item', ref('document', 'item')))), lit([]))),
            documentReads=obj(
                digests=when(both(verifying, eq(length(var('examined')), lit(0))),
                             each(ref('capabilities', 'candidateManifest'), 'entry', ref('documentDigest', 'entry')),
                             lit([])),
                members=lit(['contractId', 'capabilityId', 'namespaceId']))),
            when(both(sending_set, eq(length(var('examined')), lit(0))), obj(command=set_command), lit({}))),
        bootstrapCapabilities=lit([]), bootstrapOperations=lit([]), publicOperations=lit([]),
        candidateManifest=candidate,
        read=keep(ref('manifests'), 'read', ref('failure', 'read')),
        delta=when(both(ok, incremental, eq(length(var('read')), lit(0))),
                   when(sending_set, change_set_plan(), change_plan()), lit(None)),
        examined=when(no(ok), failures, when(
            gt(length(var('read')), lit(0)),
            each(var('read'), 'read', failure(ref('failure', 'read'))),
            when(eq(op, lit('publish')),
                 when(incremental, ref('failures', 'delta'),
                      when(publish_shape, lit([]), arr(failure('HOST_CATALOG_INVALID')))),
                 when(no(verifying), lit([]), when(
                     no(both(is_kind(var('candidateManifest'), 'object'),
                             eq(ref('contractId', 'candidateManifest'), lit('host-catalog.v1')),
                             is_kind(ref('generation', 'candidateManifest'), 'number'),
                             gt(ref('generation', 'candidateManifest'), lit(0)),
                             is_kind(ref('capabilities', 'candidateManifest'), 'array'),
                             is_kind(ref('operations', 'candidateManifest'), 'array'),
                             every(ref('capabilities', 'candidateManifest'), 'entry', is_kind(var('entry'), 'object')),
                             every(ref('operations', 'candidateManifest'), 'route', is_kind(var('route'), 'object')))),
                     arr(failure('HOST_CATALOG_INVALID')),
                     when(both(eq(op, lit('activate')), no(eq(ref('previousCatalogDigest', 'candidateManifest'),
                                                             previous))),
                          arr(failure('HOST_CATALOG_CHANGED')),
                          when(both(eq(op, lit('rollback')), no(some(ref('ancestry.entries'), 'ancestor', both(
                                  gt(var('ancestorIndex'), lit(0)),
                                  eq(ref('digest', 'ancestor'), ref('command.candidateDigest')))))),
                               arr(failure('HOST_CATALOG_NOT_ANCESTOR')),
                               concat(
                                   capability_failures,
                                   when(eq(length(unique(entry_ids)), length(entry_ids)), lit([]),
                                        arr(failure('HOST_CATALOG_INVALID'))),
                                   route_failures(ref('operations', 'candidateManifest'), entry_ids,
                                                  var('bootstrapOperations'), var('publicOperations')))))))))))

    # 4. The candidate: its manifest from the documents just stored, under the next generation.
    # On an incremental publish the complete manifest is needed by just one
    # store call. Carry only receipt fields beyond it, including on refusal.
    retained = obj(**{key: ref(key) for key in (
        'runId', 'principalId', 'operation', 'pointer', 'generation', 'failures', 'change', 'written',
        'documentReads', 'candidateDigest')})
    # The store answers the digest of the bytes it keeps. A document kept under any other than its change named is not
    # the one that was reviewed, so no candidate is made of it.
    misnamed = when(both(sending_set, eq(op, lit('publish')), ok), let(
        flat(var('sent'), 'change', let(
            when(eq(ref('document.digest', 'change'), ref('digest', 'kept')), lit([]),
                 arr(failure('HOST_CATALOG_INVALID', ref('capability', 'change')))),
            kept=first(ref('written'), 'write', eq(var('writeIndex'), var('changeIndex'))))),
        sent=keep(ref('command.changes'), 'change', eq(ref('document.sent', 'change'), lit(True)))), lit([]))
    compose = let(
        merge(when(incremental, retained, ref()), when(gt(length(var('misnamed')), lit(0)),
                                                       obj(failures=var('misnamed')), lit({})),
              obj(manifestWrite=obj(documents=when(
            var('composing'), arr(when(incremental, when(sending_set, changed_set_manifest(), changed_manifest()), obj(
            contractId=lit('host-catalog.v1'), generation=ref('generation'), previousCatalogDigest=previous,
            capabilities=each(ref('command.capabilities'), 'item', let(
                obj(capabilityId=ref('document.capabilityId', 'item'), namespaceId=ref('document.namespaceId', 'item'),
                    documentDigest=ref('digest', 'stored'), fixtures=ref('fixtures', 'item')),
                stored=first(ref('written'), 'stored', eq(var('storedIndex'), var('itemIndex'))))),
            operations=ref('command.operations')))), lit([]))))),
        misnamed=misnamed, composing=both(eq(op, lit('publish')), ok, eq(length(var('misnamed')), lit(0))))

    # 5. Every document the candidate names is stored under its digest and declares what the entry says; then each
    #    capability is selected a language under the candidate, on a kernel the host runs.
    # A move needs the original pointer and receipt fields throughout. Keep the
    # revision through judging, and each large input only until its invocation.
    def move_fields(source=None, *, revision=True):
        keys = ('runId', 'principalId', 'operation', 'pointer', 'generation', 'change', 'written',
                'manifestWritten', 'candidateDigest')
        if revision:
            keys += ('revision',)
        return obj(**{key: ref(key, source) for key in keys})

    # Keep the manifest and request arrays in their original scopes. Only
    # normalize observations when a fold actually includes a grouped call.
    entries_to_check = ref('manifests.0.document.capabilities')
    ready = both(verifying, eq(length(var('documented')), lit(0)))
    moving = includes(lit(['activate', 'rollback']), ref('operation', 'root'))
    def pinned(name, digest):
        return some(entries_to_check, 'entry', both(eq(ref('capabilityId', 'entry'), lit(name)),
                                                    eq(ref('documentDigest', 'entry'), lit(digest))))
    select_prepare = let(
        merge(when(verifying, move_fields(),
                   when(is_kind(ref('change'), 'object'),
                        merge(retained, obj(manifestWritten=ref('manifestWritten'))), ref())), obj(
            failures=var('documented'),
            candidateCapabilities=when(ready, entries_to_check, lit([])),
            fixturePairs=both(var('canPair'), var('profiles')),
            selections=when(ready, verification_requests('select', entries_to_check, var('canPair'), 256), lit([])))),
        profiles=both(ok, verifying, pinned(DEPENDENCIES, DEPENDENCIES_DIGEST)),
        documents=when(no(ok), failures, when(no(verifying), lit([]), flat(entries_to_check, 'entry', let(
            when(ref('failure', 'held'), arr(failure(ref('failure', 'held'), ref('capabilityId', 'entry'))),
                 when(both(eq(ref('document.contractId', 'held'), lit('sfx-api-host-capability.v1')),
                           eq(ref('document.capabilityId', 'held'), ref('capabilityId', 'entry')),
                           eq(ref('document.namespaceId', 'held'), ref('namespaceId', 'entry'))),
                      lit([]), arr(failure('HOST_CATALOG_INVALID', ref('capabilityId', 'entry'))))),
            held=first(ref('candidateDocuments'), 'document', eq(var('documentIndex'), var('entryIndex'))))))),
        documented=when(both(var('profiles'), eq(length(var('documents')), lit(0))),
                        prerequisite_failures(entries_to_check), var('documents')),
        canPair=both(ready, pinned(PAIR, PAIR_DIGEST)))

    # 6. The selections judged, and each fixture planned on the language its capability was selected.
    plan = let(
        merge(when(moving, move_fields('root'), var('root')), obj(
            failures=var('selected'),
            fixtureCases=each(var('cases'), 'case', obj(
                capabilityId=ref('capabilityId', 'case'), expected=ref('expected', 'case'),
                declaresExpected=ref('declaresExpected', 'case'))),
            fixtureRequests=when(eq(length(var('selected')), lit(0)),
                                 verification_requests('fixture', var('cases'), ref('fixturePairs', 'root'), 1024), lit([])))),
        results=verified_answers('selections'),
        selected=when(no(eq(length(ref('failures', 'root')), lit(0))), ref('failures', 'root'),
                      flat(ref('candidateCapabilities', 'root'), 'entry', let(
                          when(ref('failure', 'answer'),
                               arr(failure(when(both(is_kind(ref('failure', 'answer'), 'string'),
                                                     includes(ref('failure', 'answer'), lit('CAPABILITY_NOT_FOUND'))),
                                                lit('CAPABILITY_NOT_DECLARED'), lit('HOST_PROVIDER_NOT_INSTALLED')),
                                           ref('capabilityId', 'entry'))),
                               when(is_kind(ref('outcome.language', 'answer'), 'string'), lit([]),
                                    arr(failure(when(eq(ref('outcome.error.code', 'answer'),
                                                        lit('CAPABILITY_NOT_DECLARED')),
                                                     lit('CAPABILITY_NOT_DECLARED'),
                                                     lit('HOST_PROVIDER_NOT_INSTALLED')),
                                                ref('capabilityId', 'entry'))))),
                          answer=first(var('results'), 'result', eq(var('resultIndex'), var('entryIndex')))))),
        cases=when(no(eq(length(ref('failures', 'root')), lit(0))), lit([]),
                   flat(ref('candidateCapabilities', 'root'), 'entry', let(
                       each(ref('fixtures', 'entry'), 'fixture', obj(
                           independent=independent_fixture(),
                           capabilityId=ref('capabilityId', 'entry'), input=ref('input', 'fixture'),
                           expected=ref('expected', 'fixture'),
                           declaresExpected=includes(each(entries(var('fixture')), 'member', ref('key', 'member')),
                                                     lit('expected')),
                           language=ref('outcome.language', 'answer'),
                           crossings=when(is_kind(ref('outcome.crossings', 'answer'), 'array'),
                                          ref('outcome.crossings', 'answer'), lit([])))),
                       answer=first(var('results'), 'result', eq(var('resultIndex'), var('entryIndex')))))))

    # 7. The fixtures judged; the pointer moved only for a verified candidate, on the generation read in step 1.
    judge = let(
        merge(when(moving, move_fields('root', revision=False), var('root')), obj(
            fixtures=var('records'),
            failures=var('judged'),
            activation=obj(
                catalogDigest=when(both(moving, eq(length(var('judged')), lit(0))),
                                   ref('candidateDigest', 'root'), lit(None)),
                expectedGeneration=ref('pointer.objectGeneration', 'root')))),
        results=verified_answers('fixtureRequests'),
        records=each(ref('fixtureCases', 'root'), 'case', let(
            obj(runId=ref('runId', 'root'), fixtureOrdinal=add(var('caseIndex'), lit(1)),
                capabilityId=ref('capabilityId', 'case'), authorityRevision=ref('revision', 'root'),
                outcome=ref('outcome', 'answer'), failure=ref('failure', 'answer'),
                passed=both(ref('declaresExpected', 'case'), no(ref('failure', 'answer')),
                            same(ref('outcome', 'answer'), ref('expected', 'case')))),
            answer=first(var('results'), 'result', eq(var('resultIndex'), var('caseIndex'))))),
        judged=concat(ref('failures', 'root'),
                      each(keep(var('records'), 'record', no(ref('passed', 'record'))), 'record',
                           failure('HOST_CATALOG_FIXTURE_FAILED', ref('capabilityId', 'record')))))

    # 8. The receipt (host-catalog-receipt.v1), retained as the run's output.
    moved = is_kind(ref('activated.objectGeneration'), 'number')
    # The same basis and changes make the same bytes, so a set sent again finds the candidate it made before.
    already = both(eq(ref('change.contractId'), lit(CHANGE_SET)), eq(ref('manifestWritten.0.status'), lit('EXISTING')))
    receipt = obj(
        contractId=lit('host-catalog-receipt.v1'), runId=ref('runId'), operatorPrincipalId=ref('principalId'),
        publicationContracts=lit(CHANGES), change=ref('change'),
        operation=op, previousCatalogDigest=previous,
        pointerGenerationBefore=ref('pointer.objectGeneration'),
        pointerGenerationAfter=when(moved, ref('activated.objectGeneration'), ref('pointer.objectGeneration')),
        candidateDigest=when(eq(op, lit('publish')), ref('manifestWritten.0.digest'), ref('candidateDigest')),
        generation=ref('generation'),
        writes=concat(
            each(concat(when(is_kind(ref('written'), 'array'), ref('written'), lit([])),
                        when(is_kind(ref('manifestWritten'), 'array'), ref('manifestWritten'), lit([]))),
                 'write', merge(obj(operation=lit('write-document')), var('write'))),
            when(moved, arr(obj(operation=lit('write-pointer'), expectedGeneration=ref('pointer.objectGeneration'),
                                objectGeneration=ref('activated.objectGeneration'), digest=ref('candidateDigest'))),
                 lit([]))),
        fixtures=when(is_kind(ref('fixtures'), 'array'), ref('fixtures'), lit([])),
        failures=concat(failures, when(ref('activated.failure'), arr(failure(ref('activated.failure'))), lit([]))),
        status=when(gt(length(failures), lit(0)), lit('REFUSED'),
                    when(ref('activated.failure'), lit('REFUSED'),
                         when(moved, lit('ACTIVATED'),
                              when(eq(op, lit('publish')), when(already, lit('ALREADY_PUBLISHED'), lit('PUBLISHED')),
                                   when(eq(op, lit('read')), lit('READ'), lit('REFUSED')))))))

    g.scenario(s0, 'publish-host-capabilities-request.v1', state, [
        g.sej(s0, 'settings-prepare', obj(executionTarget=lit('read-api-host-configuration'),
                                          executionNamespace=lit(NAMESPACE),
                                          executionScenario=lit('read-api-host-configuration'),
                                          inputType=lit('json'), dispatchRequest=lit({}))),
        g.port(s0, 'settings', 'generic-capability-invocation.v1', dict(INVOKE)),
        g.port(s0, 'facts', 'sfx-api-delivery-facts-port.v1', {'resultPath': 'facts'}),
        g.sej(s0, 'authorize', authorize),
        g.port(s0, 'pointer', 'sfx-api-host-catalog-read-port.v1',
               {**store, 'operation': 'read-pointer', 'resultPath': 'pointer'}),
        g.sej(s0, 'plan-reads', plan_reads),
        g.port(s0, 'manifests', 'sfx-api-host-catalog-read-port.v1',
               {**store, 'operation': 'read-documents', 'argumentsPath': 'reads', 'resultPath': 'manifests'}),
        g.port(s0, 'lineage', 'sfx-api-host-catalog-read-port.v1',
               {**store, 'operation': 'read-lineage', 'argumentsPath': 'lineage', 'resultPath': 'ancestry'}),
        g.sej(s0, 'examine', examine),
        g.port(s0, 'store', 'sfx-api-host-catalog-write-port.v1',
               {**writer, 'operation': 'write-documents', 'argumentsPath': 'writes', 'resultPath': 'written'}),
        g.sej(s0, 'compose', compose),
        g.port(s0, 'store-candidate', 'sfx-api-host-catalog-write-port.v1',
               {**writer, 'operation': 'write-documents', 'argumentsPath': 'manifestWrite',
                'resultPath': 'manifestWritten'}),
        g.port(s0, 'documents', 'sfx-api-host-catalog-read-port.v1',
               {**store, 'operation': 'read-documents', 'argumentsPath': 'documentReads',
                'resultPath': 'candidateDocuments'}),
        g.sej(s0, 'select-prepare', select_prepare),
    ], False)
    g.scenario(s1, state, state, [
        g.fold(s1, 'select', '/selections', CONTAINED, 256,
               'host-invocation-request.v1', 'host-invocation-requests.v1'),
        g.sej(s1, 'plan', plan),
    ], False)
    g.scenario(s2, state, 'host-catalog-receipt.v1', [
        g.fold(s2, 'fixtures', '/fixtureRequests', CONTAINED, 1024,
               'host-invocation-request.v1', 'host-invocation-requests.v1'),
        g.sej(s2, 'judge', judge),
        g.port(s2, 'activate', 'sfx-api-host-catalog-write-port.v1',
               {**writer, 'operation': 'write-pointer', 'argumentsPath': 'activation', 'resultPath': 'activated'}),
        g.sej(s2, 'receipt', receipt),
    ], True)
    g.transition(s0, s1, state)
    g.transition(s1, s2, state)
    return g.document('publish-host-capabilities-request.v1')


def fill_bootstrap(document, capabilities, operations, public):
    """The image's bootstrap capabilities and operations, and the public operations it admits, written into the
    publisher's examine step (stage-host-catalog.py, from the partition it makes)."""
    port = next(p for p in document['graphSource']['interfaceAuthority']['portBindings']
                if p['portId'] == PUBLISHER + '-examine')
    bindings = port['configuration']['expression']['bindings']
    bindings['bootstrapCapabilities'] = lit(sorted(capabilities))
    bindings['bootstrapOperations'] = lit([{key: op[key] for key in ('operationId', 'method', 'path', 'segments')}
                                           for op in operations])
    bindings['publicOperations'] = lit(public)


# verify-capability-evolution -----------------------------------------------------------------------------------------
RUN_READS = (('state', 'read-run-state'), ('trace', 'read-run-trace-chunks'), ('output', 'read-run-output'))
EVOLUTION_PROPERTIES = ('ADDED', 'REVISED', 'ROLLED_BACK', 'RETIRED', 'SAME_HOST', 'WARM_WORKER')
RUN_EVENTS = ['run.admitted', 'run.started', 'run.exited']
WORKER_FACTS = ('facadeInstance', 'imageDigest', 'language', 'kernelArtifactDigest')
MAX_STEPS = 32


def digest_of(value):
    """The admission's input digest form: sha256 of the value's canonical JSON (RFC 8785, as CanonicalDocumentDigest)."""
    return fmt('sha256:{h}', h={'op': 'sha256', 'value': {'op': 'json-canonical', 'value': value}})


def first_code(*checks):
    """The code of the first check that fails, in order, or null: each check is (failing, code)."""
    result = lit(None)
    for failing, code in reversed(checks):
        result = when(failing, lit(code) if isinstance(code, str) else code, result)
    return result


def single(events, kind_name):
    return keep(items(events), 'event', eq(ref('kind', 'event'), lit(kind_name)))


def run_failure(run, run_id, subject, publisher):
    """The first defect of one cited run's evidence (state, decoded trace and output), or null."""
    r = lambda path: ref(path, run)
    readable = lambda name: both(no(r(name + '.failure')), eq(r(name + '.value.status'), lit('READ')),
                                 eq(r(name + '.value.runId'), run_id))
    sequence, chunks = r('decoded.sequence'), r('decoded.chunks')
    rows = keep(items(ref('payload.authorities', 'exited')), 'row', eq(ref('capabilityId', 'row'), subject))
    revision = ref('payload.authorityRevision', 'admitted')
    return let(first_code(
        (no(both(readable('state'), readable('output'), no(eq(r('decoded.failure'), lit('RUN_EVIDENCE_UNAVAILABLE'))))),
         'RUN_EVIDENCE_UNAVAILABLE'),
        (no(both(eq(r('state.value.run.runId'), run_id), eq(r('state.value.run.state'), lit('completed')),
                 eq(r('state.value.run.capability.subject'), subject))), 'RUN_STATE_MISMATCH'),
        (is_kind(r('decoded.failure'), 'string'), r('decoded.failure')),
        (no(both(is_kind(sequence, 'array'), is_kind(chunks, 'array'),
                 every(chunks, 'chunk', both(
                     is_kind(ref('firstCursor', 'chunk'), 'number'), is_kind(ref('lastCursor', 'chunk'), 'number'),
                     eq(ref('recordCount', 'chunk'), ref('decodedCount', 'chunk')),
                     eq(add(ref('firstCursor', 'chunk'), ref('decodedCount', 'chunk')),
                        add(ref('lastCursor', 'chunk'), lit(1))),
                     eq(ref('firstCursor', 'chunk'), when(eq(var('chunkIndex'), lit(0)), lit(1), add(
                         at(first(chunks, 'earlier', eq(var('earlierIndex'), add(var('chunkIndex'), lit(-1)))),
                            'lastCursor'), lit(1)))))),
                 eq(length(sequence), r('decoded.lastCursor')))), 'EVIDENCE_CURSOR_GAP'),
        (no(every(sequence, 'event', both(
            eq(ref('cursor', 'event'), add(var('eventIndex'), lit(1))),
            eq(ref('eventId', 'event'), fmt('urn:sfx-api:run-event:{r}:{c}', r=run_id, c=add(var('eventIndex'), lit(1))))))),
         'EVIDENCE_EVENT_IDENTITY'),
        (no(both(eq(length(single(r('decoded.events'), 'run.admitted')), lit(1)),
                 eq(length(single(r('decoded.events'), 'run.started')), lit(1)),
                 eq(length(single(r('decoded.events'), 'run.exited')), lit(1)))), 'STEP_EVIDENCE_INVALID'),
        (lit(False) if publisher else no(both(
            text(revision), gt(length(rows), lit(0)),
            every(rows, 'row', both(eq(ref('snapshotId', 'row'), revision), eq(ref('projectionDigest', 'row'), revision),
                                   eq(ref('viewDefinitionDigest', 'row'), revision))))), 'EXECUTION_AUTHORITY_MISMATCH'),
        (no(both(eq(ref('payload.capability.subject', 'admitted'), subject),
                 is_kind(ref('payload.pid', 'started'), 'number'), gt(ref('payload.pid', 'started'), lit(0)),
                 *[text(ref('payload.' + key, 'started')) for key in WORKER_FACTS])), 'RUN_IDENTITY_MISSING'),
        (is_kind(r('output.value.output'), 'null'), 'RUN_OUTPUT_MISSING')),
        admitted=first(items(r('decoded.events')), 'event', eq(ref('kind', 'event'), lit('run.admitted'))),
        started=first(items(r('decoded.events')), 'event', eq(ref('kind', 'event'), lit('run.started'))),
        exited=first(items(r('decoded.events')), 'event', eq(ref('kind', 'event'), lit('run.exited'))))


def verifier(catalog):
    """verify-capability-evolution (verify-capability-evolution.feature): reads the operator's cited runs through
    generic invocation, decodes their traces (RunTrace), reads the catalogs they activated, asks for the retired
    capability's admission selection under its step's generation, and judges what the runs prove."""
    g = Graph(VERIFIER, 'Verify, from the cited runs, that a host capability evolved on one unchanged host.',
              'verify-capability-evolution-request.v1', 'capability-evolution-receipt.v1')
    state = g.contract('capability-evolution-verification.v1')
    store = {'bucket': catalog['bucket']}
    v0, v1, v2 = VERIFIER, VERIFIER + '-collect', VERIFIER + '-judge'
    steps = ref('steps', 'command')
    attempt_valid = both(
        is_kind(var('command'), 'object'), text(ref('capabilityId', 'command')), is_kind(steps, 'array'),
        gt(length(steps), lit(0)), no(gt(length(steps), lit(MAX_STEPS))),
        every(steps, 'step', both(is_kind(var('step'), 'object'), text(ref('activationRunId', 'step')),
                                  text(ref('catalogDigest', 'step')),
                                  either(is_kind(ref('invocationRunId', 'step'), 'null'),
                                         text(ref('invocationRunId', 'step'))))))

    # The run views answer a run the principal cannot read as a value (NOT_FOUND), so each is invoked directly.
    def read(target, run, name, run_id):
        return obj(executionTarget=lit(target), executionNamespace=lit(NAMESPACE), inputType=lit('json'),
                   dispatchRequest=obj(principalId=var('operator'), runId=run_id),
                   step=var('stepIndex'), run=lit(run), read=lit(name))

    # 1. Who asks and what the attempt cites: the operator's own run of the verifier, and every run read as the
    #    operator's, so a run of anyone else is not readable evidence.
    authorize = let(
        obj(runId=ref('runId', 'root'), principalId=ref('principalId', 'root'), operatorPrincipalId=var('operator'),
            command=var('command'), capabilityId=ref('capabilityId', 'command'), facts=ref('facts'),
            steps=when(var('valid'), steps, lit([])), failures=var('failures'),
            reads=when(var('valid'), flat(steps, 'step', concat(
                arr(*[read(target, 'activation', name, ref('activationRunId', 'step')) for name, target in RUN_READS]),
                when(text(ref('invocationRunId', 'step')),
                     arr(*[read(target, 'invocation', name, ref('invocationRunId', 'step'))
                           for name, target in RUN_READS]), lit([])))), lit([]))),
        command=parsed(ref('command', 'root')),
        operator=ref('result.hostCatalog.operatorPrincipalId'),
        authorized=both(text(var('operator')), eq(ref('principalId', 'root'), var('operator')),
                        eq(ref('facts.invocationChain'), lit([VERIFIER]))),
        valid=both(var('authorized'), attempt_valid),
        failures=when(no(var('authorized')), arr(lit('HOST_CATALOG_OPERATOR_REQUIRED')),
                      when(no(attempt_valid), arr(lit('ATTEMPT_INVALID')),
                           when(both(eq(ref('hostFilesDigest', 'command'), ref('facts.hostFilesDigest')),
                                     eq(ref('bootstrapPin', 'command'), ref('facts.bootstrapPin'))),
                                lit([]), arr(lit('RELEASE_MISMATCH'))))))

    # 2. Each read's answer beside what it read, the evidence of every step, and the traces to decode.
    pick = lambda run, name: let(
        when(is_kind(var('hit'), 'object'), obj(value=ref('value', 'hit'), failure=ref('failure', 'hit')),
             lit(None)),
        hit=first(var('answers'), 'answer', both(eq(ref('step', 'answer'), var('stepIndex')),
                                                 eq(ref('run', 'answer'), lit(run)), eq(ref('read', 'answer'), lit(name)))))
    collect = let(
        merge(var('carried'), obj(
            evidence=each(ref('steps', 'carried'), 'step', obj(
                step=var('step'),
                activation=obj(state=pick('activation', 'state'), output=pick('activation', 'output')),
                invocation=obj(state=pick('invocation', 'state'), output=pick('invocation', 'output')))),
            traces=each(var('traceAnswers'), 'answer', ref('value', 'answer')),
            traceTags=each(var('traceAnswers'), 'answer', obj(step=ref('step', 'answer'), run=ref('run', 'answer'),
                                                              failure=ref('failure', 'answer'))),
            manifestReads=obj(
                digests=unique(keep(flat(var('receipts'), 'receipt', arr(ref('candidateDigest', 'receipt'),
                                                                          ref('previousCatalogDigest', 'receipt'))),
                                    'digest', both(is_kind(var('digest'), 'string'),
                                                   matches(var('digest'), 'sha256:[0-9a-f]{64}')))),
                members=lit(['contractId', 'generation', 'previousCatalogDigest', 'capabilities'])),
            reads=lit([]))),
        carried=ref('', 'root'),
        results=items(ref('')),
        answers=each(items(ref('reads', 'carried')), 'item', let(
            obj(step=ref('step', 'item'), run=ref('run', 'item'), read=ref('read', 'item'),
                value=ref('result.result', 'answered'),
                failure=when(both(is_kind(ref('result.result', 'answered'), 'object'),
                                  eq(ref('result.result.status', 'answered'), lit('READ')),
                                  eq(ref('result.result.runId', 'answered'), ref('dispatchRequest.runId', 'item'))),
                             lit(None), lit('RUN_EVIDENCE_UNAVAILABLE'))),
            answered=obj(result=first(var('results'), 'result', eq(var('resultIndex'), var('itemIndex')))))),
        traceAnswers=keep(var('answers'), 'answer', eq(ref('read', 'answer'), lit('trace'))),
        receipts=each(var('answers'), 'answer', when(
            both(eq(ref('run', 'answer'), lit('activation')), eq(ref('read', 'answer'), lit('output')),
                 is_kind(ref('value.output', 'answer'), 'object')),
            ref('value.output', 'answer'), lit({}))))

    # 3. The decoded traces and catalogs joined to their steps; the retired steps' admission selections planned.
    decoded_for = lambda run: let(
        when(is_kind(ref('failure', 'tag'), 'string'), obj(failure=lit('RUN_EVIDENCE_UNAVAILABLE')),
             ref('decoded', 'tag')),
        tag=first(var('decodedTags'), 'tag', both(eq(ref('step', 'tag'), var('eIndex')), eq(ref('run', 'tag'), lit(run)))))
    catalog_of = lambda digest: at(first(items(ref('manifests')), 'held', both(
        eq(ref('digest', 'held'), digest), is_kind(ref('document', 'held'), 'object'))), 'document')
    join_run = lambda run: let(
        merge(ref(run, 'e'), obj(decoded=var('decoded'),
                                 admitted=first(items(ref('events', 'decoded')), 'event',
                                                eq(ref('kind', 'event'), lit('run.admitted'))),
                                 started=first(items(ref('events', 'decoded')), 'event',
                                               eq(ref('kind', 'event'), lit('run.started'))),
                                 exited=first(items(ref('events', 'decoded')), 'event',
                                              eq(ref('kind', 'event'), lit('run.exited'))))),
        decoded=decoded_for(run))
    joined = each(ref('evidence'), 'e', let(
        merge(var('e'), obj(
            activation=join_run('activation'), invocation=join_run('invocation'),
            receipt=var('receipt'), revision=var('revision'),
            catalogRead=is_kind(var('catalog'), 'object'),
            entry=when(is_kind(ref('capabilities', 'catalog'), 'array'),
                       first(ref('capabilities', 'catalog'), 'entry', both(
                           eq(ref('capabilityId', 'entry'), ref('capabilityId')),
                           eq(ref('namespaceId', 'entry'), lit(NAMESPACE)))), lit(None)),
            previousCatalog=catalog_of(ref('previousCatalogDigest', 'receipt')))),
        receipt=when(is_kind(ref('activation.output.value.output', 'e'), 'object'),
                     ref('activation.output.value.output', 'e'), lit({})),
        revision=when(both(is_kind(ref('generation', 'receipt'), 'number'),
                           is_kind(ref('candidateDigest', 'receipt'), 'string')),
                      fmt('{g}@{d}', g=ref('generation', 'receipt'), d=ref('candidateDigest', 'receipt')), lit(None)),
        catalog=catalog_of(ref('candidateDigest', 'receipt'))))
    retire_prepare = let(
        obj(runId=ref('runId'), principalId=ref('principalId'), operatorPrincipalId=ref('operatorPrincipalId'),
            command=ref('command'), capabilityId=ref('capabilityId'), facts=ref('facts'), failures=ref('failures'),
            evidence=var('joined'),
            selections=each(var('retired'), 'e', host_invocation(
                lit('csharp'), FIXTURE, fixture_request(lit('select-api-run-language'), obj(
                    capabilityId=ref('capabilityId', 'root'), namespaceId=lit(NAMESPACE))),
                ref('revision', 'e'), lit([]))),
            selectionTags=each(var('retired'), 'e', ref('stepIndex', 'e'))),
        decodedTags=each(items(ref('traceTags')), 'tag', merge(var('tag'), obj(
            decoded=first(items(ref('decoded')), 'decoded', eq(var('decodedIndex'), var('tagIndex')))))),
        joined=each(joined, 'e', merge(var('e'), obj(stepIndex=var('eIndex')))),
        retired=keep(var('joined'), 'e', both(ref('catalogRead', 'e'), is_kind(ref('entry', 'e'), 'null'),
                                              is_kind(ref('revision', 'e'), 'string'))))

    # 4. The judgment (capability-evolution-receipt.v1).
    def step_value(name, index):
        return at(first(var('basics'), 'other', eq(var('otherIndex'), index)), name)
    worker_key = lambda worker: join(arr(*[at(worker, key) for key in ('facadeInstance', 'language',
                                                                         'kernelArtifactDigest')],
                                         fmt('{p}', p=at(worker, 'pid'))), '/')
    basics = each(ref('evidence', 'carried'), 'e', let(
        obj(stepIndex=var('eIndex'), step=ref('step', 'e'), receipt=ref('receipt', 'e'), revision=ref('revision', 'e'),
            present=no(is_kind(ref('entry', 'e'), 'null')), catalogRead=ref('catalogRead', 'e'),
            documentDigest=ref('entry.documentDigest', 'e'),
            activationFailure=run_failure('activationRun', ref('step.activationRunId', 'e'), lit(PUBLISHER), True),
            invocationFailure=when(text(ref('step.invocationRunId', 'e')),
                                   run_failure('invocationRun', ref('step.invocationRunId', 'e'),
                                               ref('capabilityId', 'carried'), False),
                                   lit('STEP_EVIDENCE_INVALID')),
            activationWorker=ref('activation.started.payload', 'e'), worker=ref('invocation.started.payload', 'e'),
            activationEndedAt=ref('activation.exited.at', 'e'), admittedAt=ref('invocation.admitted.at', 'e'),
            admittedRevision=ref('invocation.admitted.payload.authorityRevision', 'e'),
            admittedInputDigest=ref('invocation.admitted.payload.capability.inputDigest', 'e'),
            output=ref('invocation.output.value.output', 'e'),
            inputDigest=digest_of(ref('step.input', 'e')),
            outputDigest=digest_of(ref('invocation.output.value.output', 'e')),
            expected=eq(ref('invocation.output.value.output', 'e'), ref('step.expected', 'e')),
            previousCatalog=ref('previousCatalog', 'e'),
            refusal=at(first(var('selected'), 'answer', eq(ref('step', 'answer'), var('eIndex'))), 'outcome.error')),
        activationRun=ref('activation', 'e'), invocationRun=ref('invocation', 'e')))
    receipt_ok = lambda b: both(
        eq(ref('receipt.contractId', b), lit('host-catalog-receipt.v1')),
        eq(ref('receipt.runId', b), ref('step.activationRunId', b)),
        eq(ref('receipt.status', b), lit('ACTIVATED')),
        eq(ref('receipt.operatorPrincipalId', b), ref('operatorPrincipalId', 'carried')),
        is_kind(ref('receipt.pointerGenerationAfter', b), 'number'), gt(ref('receipt.pointerGenerationAfter', b), lit(0)),
        no(eq(ref('receipt.pointerGenerationBefore', b), ref('receipt.pointerGenerationAfter', b))),
        some(items(ref('receipt.writes', b)), 'write', both(
            eq(ref('operation', 'write'), lit('write-pointer')), eq(ref('digest', 'write'), ref('receipt.candidateDigest', b)),
            eq(ref('objectGeneration', 'write'), ref('receipt.pointerGenerationAfter', b)),
            eq(ref('expectedGeneration', 'write'), ref('receipt.pointerGenerationBefore', b)))),
        eq(ref('receipt.candidateDigest', b), ref('step.catalogDigest', b)),
        either(eq(ref('stepIndex', b), lit(0)),
               eq(ref('step.activationRunId', b), var('previousActivationRunId')),
               eq(ref('receipt.previousCatalogDigest', b), var('previousDigest'))))
    host_ok = lambda worker: both(eq(at(worker, 'facadeInstance'), var('instance')),
                                  eq(at(worker, 'imageDigest'), var('image')),
                                  eq(var('image'), ref('facts.imageDigest', 'carried')))
    judged = each(var('basics'), 'b', let(
        merge(var('b'), obj(failure=var('failure'), origin=var('isOrigin'))),
        previousActivationRunId=when(gt(var('bIndex'), lit(0)),
                                     step_value('step.activationRunId', add(var('bIndex'), lit(-1))), lit(None)),
        previousDigest=when(gt(var('bIndex'), lit(0)),
                            step_value('receipt.candidateDigest', add(var('bIndex'), lit(-1))), lit(None)),
        previousPresent=when(gt(var('bIndex'), lit(0)), step_value('present', add(var('bIndex'), lit(-1))), lit(False)),
        isOrigin=eq(var('bIndex'), var('origin')),
        failure=first_code(
            (no(is_kind(ref('activationFailure', 'b'), 'null')), ref('activationFailure', 'b')),
            (no(host_ok(ref('activationWorker', 'b'))), 'HOST_INSTANCE_MISMATCH'),
            (no(receipt_ok('b')), 'ACTIVATION_MISMATCH'),
            (no(ref('catalogRead', 'b')), 'STEP_EVIDENCE_INVALID'),
            (both(no(ref('present', 'b')), no(both(
                var('previousPresent'),
                eq(ref('refusal.code', 'b'), lit('CAPABILITY_NOT_DECLARED')),
                eq(ref('refusal.authorityRevision', 'b'), ref('revision', 'b'))))), 'RETIREMENT_UNPROVEN'),
            (both(ref('present', 'b'), no(is_kind(ref('invocationFailure', 'b'), 'null'))), ref('invocationFailure', 'b')),
            (both(ref('present', 'b'), no(host_ok(ref('worker', 'b')))), 'HOST_INSTANCE_MISMATCH'),
            (both(ref('present', 'b'), no(both(
                is_kind(ref('admittedAt', 'b'), 'string'), is_kind(ref('activationEndedAt', 'b'), 'string'),
                gt(ref('admittedAt', 'b'), ref('activationEndedAt', 'b')),
                eq(ref('admittedRevision', 'b'), ref('revision', 'b')),
                eq(ref('admittedInputDigest', 'b'), ref('inputDigest', 'b')),
                ref('expected', 'b')))), 'INVOCATION_MISMATCH'),
            (both(var('isOrigin'), is_kind(ref('receipt.previousCatalogDigest', 'b'), 'string'), either(
                no(is_kind(ref('previousCatalog', 'b'), 'object')),
                some(items(ref('previousCatalog.capabilities', 'b')), 'entry',
                     eq(ref('capabilityId', 'entry'), ref('capabilityId', 'carried'))))), 'ADDITION_UNPROVEN'),
            (both(ref('present', 'b'), no(var('isOrigin')), eq(ref('receipt.operation', 'b'), lit('rollback')), no(both(
                eq(ref('receipt.candidateDigest', 'b'), var('originDigest')),
                eq(ref('inputDigest', 'b'), var('originInput')),
                eq(ref('outputDigest', 'b'), var('originOutput')),
                some(var('basics'), 'earlier', both(
                    gt(var('bIndex'), var('earlierIndex')), ref('present', 'earlier'),
                    no(eq(var('earlierIndex'), var('origin'))),
                    no(eq(ref('receipt.operation', 'earlier'), lit('rollback'))),
                    eq(ref('inputDigest', 'earlier'), var('originInput')),
                    no(eq(ref('outputDigest', 'earlier'), var('originOutput')))))))), 'ROLLBACK_MISMATCH'))))
    clean = lambda name: both(is_kind(ref('failure', name), 'null'), ref('present', name))
    revised = some(var('judged'), 'j', both(
        clean('j'), no(ref('origin', 'j')), no(eq(ref('receipt.operation', 'j'), lit('rollback'))),
        gt(var('jIndex'), var('origin')),
        no(eq(ref('documentDigest', 'j'), at(first(var('judged'), 'k', eq(
            var('kIndex'), add(var('jIndex'), lit(-1)))), 'documentDigest'))),
        eq(ref('inputDigest', 'j'), var('originInput')), no(eq(ref('outputDigest', 'j'), var('originOutput')))))
    held = lambda test: when(test, lit('HELD'), lit('UNOBSERVED'))
    judge = let(
        obj(contractId=lit('capability-evolution-receipt.v1'), capabilityId=ref('capabilityId', 'carried'),
            runId=ref('runId', 'carried'), operatorPrincipalId=ref('operatorPrincipalId', 'carried'),
            hostFilesDigest=ref('facts.hostFilesDigest', 'carried'), bootstrapPin=ref('facts.bootstrapPin', 'carried'),
            facadeInstance=var('instance'), imageDigest=var('image'),
            steps=each(var('judged'), 'j', obj(
                activationRunId=ref('step.activationRunId', 'j'), authorityRevision=ref('revision', 'j'),
                previousCatalogDigest=ref('receipt.previousCatalogDigest', 'j'),
                activationWorker=ref('activationWorker', 'j'),
                invocationRunId=when(ref('present', 'j'), ref('step.invocationRunId', 'j'), lit(None)),
                executedRevision=when(ref('present', 'j'), ref('admittedRevision', 'j'), lit(None)),
                worker=when(ref('present', 'j'), ref('worker', 'j'), lit(None)),
                documentDigest=ref('documentDigest', 'j'),
                outputDigest=when(ref('present', 'j'), ref('outputDigest', 'j'), lit(None)),
                expected=when(ref('present', 'j'), ref('expected', 'j'), lit(None)),
                admittedAt=when(ref('present', 'j'), ref('admittedAt', 'j'), lit(None)),
                activationEndedAt=ref('activationEndedAt', 'j'),
                refusal=when(ref('present', 'j'), lit(None), ref('refusal', 'j')),
                failure=ref('failure', 'j'))),
            properties=var('properties'), failures=var('failures'),
            disposition=when(gt(length(var('failures')), lit(0)), lit('FAILED'),
                             when(every(lit(list(EVOLUTION_PROPERTIES)), 'name',
                                        eq(lookup(var('properties'), var('name')), lit('HELD'))),
                                  lit('HELD'), lit('INCOMPLETE')))),
        carried=ref('', 'root'),
        selected=each(items(ref('selectionTags', 'carried')), 'tag', obj(
            step=var('tag'), outcome=at(first(items(ref('')), 'answer', eq(var('answerIndex'), var('tagIndex'))),
                                        'outcome'))),
        basics=basics,
        instance=at(first(var('basics'), 'b', eq(var('bIndex'), lit(0))), 'activationWorker.facadeInstance'),
        image=at(first(var('basics'), 'b', eq(var('bIndex'), lit(0))), 'activationWorker.imageDigest'),
        origin=let(when(is_kind(var('found'), 'object'), ref('stepIndex', 'found'), lit(-1)),
                   found=first(var('basics'), 'b', ref('present', 'b'))),
        originDigest=at(first(var('basics'), 'b', eq(var('bIndex'), var('origin'))), 'receipt.candidateDigest'),
        originInput=at(first(var('basics'), 'b', eq(var('bIndex'), var('origin'))), 'inputDigest'),
        originOutput=at(first(var('basics'), 'b', eq(var('bIndex'), var('origin'))), 'outputDigest'),
        judged=judged,
        failures=concat(ref('failures', 'carried'),
                        each(keep(var('judged'), 'j', no(is_kind(ref('failure', 'j'), 'null'))), 'j', ref('failure', 'j'))),
        properties=obj(
            ADDED=held(some(var('judged'), 'j', both(ref('origin', 'j'), is_kind(ref('failure', 'j'), 'null')))),
            REVISED=held(revised),
            ROLLED_BACK=held(some(var('judged'), 'j', both(clean('j'), no(ref('origin', 'j')),
                                                          eq(ref('receipt.operation', 'j'), lit('rollback'))))),
            RETIRED=held(some(var('judged'), 'j', both(is_kind(ref('failure', 'j'), 'null'), no(ref('present', 'j'))))),
            SAME_HOST=when(eq(length(var('judged')), lit(0)), lit('UNOBSERVED'),
                           when(includes(var('failures'), lit('HOST_INSTANCE_MISMATCH')), lit('NOT_HELD'),
                                held(eq(length(var('failures')), lit(0))))),
            WARM_WORKER=held(some(var('judged'), 'j', both(clean('j'), some(var('judged'), 'k', both(
                clean('k'), gt(var('kIndex'), var('jIndex')),
                eq(worker_key(ref('worker', 'j')), worker_key(ref('worker', 'k'))),
                no(eq(ref('revision', 'j'), ref('revision', 'k'))))))))))

    g.scenario(v0, 'verify-capability-evolution-request.v1', state, [
        g.sej(v0, 'settings-prepare', obj(executionTarget=lit('read-api-host-configuration'),
                                          executionNamespace=lit(NAMESPACE),
                                          executionScenario=lit('read-api-host-configuration'),
                                          inputType=lit('json'), dispatchRequest=lit({}))),
        g.port(v0, 'settings', 'generic-capability-invocation.v1', dict(INVOKE)),
        g.port(v0, 'facts', 'sfx-api-delivery-facts-port.v1', {'resultPath': 'facts', 'host': True}),
        g.sej(v0, 'authorize', authorize),
    ], False)
    g.scenario(v1, state, state, [
        g.fold(v1, 'read', '/reads', 'generic-capability-invocation.v1', MAX_STEPS * 6,
               'capability-evolution-read.v1', 'capability-evolution-reads.v1', dict(INVOKE)),
        g.sej(v1, 'collect', collect),
        g.port(v1, 'decode', 'sfx-api-run-trace-port.v1',
               {'argumentsPath': 'traces', 'resultPath': 'decoded', 'kinds': RUN_EVENTS}),
        g.port(v1, 'catalogs', 'sfx-api-host-catalog-read-port.v1',
               {**store, 'operation': 'read-documents', 'argumentsPath': 'manifestReads', 'resultPath': 'manifests'}),
        g.sej(v1, 'retire-prepare', retire_prepare),
    ], False)
    g.scenario(v2, state, 'capability-evolution-receipt.v1', [
        g.fold(v2, 'select', '/selections', CONTAINED, MAX_STEPS,
               'host-invocation-request.v1', 'host-invocation-requests.v1'),
        g.sej(v2, 'judge', judge),
    ], True)
    g.transition(v0, v1, state)
    g.transition(v1, v2, state)
    return g.document('verify-capability-evolution-request.v1')


# admit-api-run-live --------------------------------------------------------------------------------------------------
GATE = 'host-catalog-operator-gate'


GOVERNED_GATE = 'governed-change-refusal'


def ungated(expression):
    """register-prepare's expression without the operator and governed change gates admission() wraps it in."""
    if expression.get('op') == 'let' and GATE in expression.get('bindings', {}):
        expression = expression['value']['else']
    if expression.get('op') == 'let' and GOVERNED_GATE in expression.get('bindings', {}):
        expression = expression['value']['else']
    return expression


def governed_refusal(governed):
    """The code a governed capability's admission is refused with, or null (governed-estate-change.feature): its
    caller is not a principal the host declares for it, its closure crosses to another language, whose bridge kernel
    rolls its changes back, or no governed kernel runs its language."""
    registration = lambda path: ref('result.registration.' + path)
    crossings = registration('admission.crossings')
    return when(both(no(ref('result.error')), includes(lit(governed['capabilities']), registration('admission.subject'))),
                when(no(includes(lit(governed['principals']), registration('principalId'))),
                     lit('GOVERNED_CHANGE_NOT_AUTHORIZED'),
                     when(both(is_kind(crossings, 'array'), gt(length(crossings), lit(0))),
                          lit('GOVERNED_CHANGE_CROSSING_UNSUPPORTED'),
                          when(no(includes(lit(governed['languages']), registration('admission.language'))),
                               lit('GOVERNED_CHANGE_LANGUAGE_UNAVAILABLE'), lit(None)))),
                lit(None))


def governed_queue(governed):
    """The run plan's queue: governed for a capability the host declares governed, otherwise none."""
    return when(includes(lit(governed['capabilities']), ref('admission.subject', 'admitted')), lit('governed'), lit(None))


def operator_run_input():
    """The run input of an operator capability: the parsed command beside the principal the admission carried and the
    run's own identity, so the run reads who admitted it from its admission, never from what the caller wrote."""
    return when(includes(lit(OPERATOR_CAPABILITIES), ref('admission.subject', 'admitted')),
                obj(input=obj(command=parsed(ref('admission.input', 'admitted')),
                              principalId=ref('principalId', 'root'), runId=ref('runId', 'admitted'))),
                obj())


def admission(admit, operator, governed):
    """The catalog's operator capabilities are admitted for the bound operator alone: another principal's admission
    answers 422 HOST_CATALOG_OPERATOR_REQUIRED before anything is registered. A governed capability is admitted only
    as governed_refusal allows; otherwise it answers 422 with that code, before anything is registered."""
    ports = admit['graphSource']['interfaceAuthority']['portBindings']
    register = next(p for p in ports if p['portId'] == 'admit-api-run-live-register-prepare')
    expression = ungated(register['configuration']['expression'])

    def refusal(code):
        refused = copy.deepcopy(expression['then'])
        refused['fields']['dispatchRequest']['fields']['body'] = obj(error=obj(
            code=code, capabilityId=ref('result.registration.admission.subject')))
        return refused

    gated = let(when(var(GOVERNED_GATE), refusal(var(GOVERNED_GATE)), expression),
                **{GOVERNED_GATE: governed_refusal(governed)})
    register['configuration']['expression'] = let(
        when(both(no(ref('result.error')), includes(lit(OPERATOR_CAPABILITIES),
                                                    ref('result.registration.admission.subject')),
                  no(eq(ref('result.registration.principalId'), lit(operator)))),
             refusal(lit('HOST_CATALOG_OPERATOR_REQUIRED')), gated),
        **{GATE: lit(OPERATOR_CAPABILITIES)})


# serve-api-request ---------------------------------------------------------------------------------------------------
def interface(front, public):
    """The frontdoor joins the active catalog's operations after its own, so a bootstrap operation always resolves
    first; an anonymous operation joins only when the image admits it, and an operation without declared segments
    never joins."""
    ports = front['graphSource']['interfaceAuthority']['portBindings']
    combine = next(p for p in ports if p['portId'] == 'serve-api-request-combine')
    published = let(
        when(is_kind(ref('catalog.operations'), 'array'), keep(ref('catalog.operations'), 'route', both(
            is_kind(var('route'), 'object'), is_kind(ref('segments', 'route'), 'object'),
            is_kind(ref('callers', 'route'), 'array'),
            when(includes(ref('callers', 'route'), lit('anonymous')),
                 some(var('publicOperations'), 'allowed', same(var('allowed'), var('route'))), lit(True)))),
             lit([])),
        publicOperations=lit(public))
    expression = combine['configuration']['expression']

    def visit(node):
        if isinstance(node, dict):
            if node.get('op') == 'flat-map' and isinstance(node.get('from'), dict):
                items = node['from'].get('items', [])
                for index, item in enumerate(items):
                    if item == ref('publishedOperations') or (isinstance(item, dict) and item.get('op') == 'let'
                                                              and 'publicOperations' in item.get('bindings', {})):
                        items[index] = published
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)
    visit(expression)
    expression['fields']['catalogError'] = ref('catalog.error')
    catalog = next(p for p in ports if p['portId'] == 'serve-api-request-catalog')
    catalog['configuration'].pop('publicOperations', None)
