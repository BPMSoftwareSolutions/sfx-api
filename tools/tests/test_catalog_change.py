"""Exercise the generated publisher with SDA expressions. Only the port answers are local."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(os.environ.get('SDA', ROOT.parent / 'scenario-driven-architecture')) / 'languages/python/src'))
sys.path.insert(0, str(ROOT / 'tools'))
import catalog_declarations as cd  # noqa: E402
from scenario_kernel.adapters.semantic_transformation_evaluator import evaluate  # noqa: E402

BUNDLE = ROOT / 'authorities/host-bundle'
PUBLISHER = json.loads((BUNDLE / 'capabilities/publish-host-capabilities.json').read_bytes())
PORTS = {p['portId'][len(cd.PUBLISHER) + 1:]: p['configuration']
         for p in PUBLISHER['graphSource']['interfaceAuthority']['portBindings']}
READ = ROOT / 'catalog/maintenance/read-active-host-catalog'
DOC = json.loads((READ / 'capability.json').read_bytes())
ROUTE = json.loads((READ / 'operation.json').read_bytes())
ID = DOC['capabilityId']
PARENT = 'sha256:' + 'a' * 64
FIXTURE = {'input': {'n': 1}, 'expected': {'status': 'OK'}}
ENTRY = {'capabilityId': ID, 'namespaceId': cd.NAMESPACE, 'documentDigest': 'sha256:' + 'b' * 64,
         'fixtures': [FIXTURE]}
OTHER = {**ENTRY, 'capabilityId': 'other'}
BASE = {'contractId': 'host-catalog.v1', 'generation': 7, 'previousCatalogDigest': None,
        'capabilities': [ENTRY, OTHER], 'operations': [ROUTE]}
CHANGE = {'operation': 'publish', 'contractId': cd.CHANGE, 'previousCatalogDigest': PARENT,
          'capabilityId': ID, 'action': 'revise'}
EDIT = {'ordinal': 1, 'input': {'n': 2}}
ADD = {**CHANGE, 'action': 'add', 'document': DOC, 'fixtures': [FIXTURE], 'routes': [ROUTE]}


def transform(step, value, root=None):
    return evaluate(PORTS[step]['expression'], {'input': value, 'root': root})


def examine(command, parent=BASE, operator='operator', chain=None, ancestors=()):
    facts = {'result': {'hostCatalog': {'operatorPrincipalId': 'operator'}},
             'facts': {'invocationChain': chain or [cd.PUBLISHER]}}
    state = transform('authorize', facts, {'command': command, 'principalId': operator, 'runId': 'run'})
    planned = transform('plan-reads', {**state, 'pointer': {'catalogDigest': PARENT, 'objectGeneration': 9}})
    manifests = [{'digest': d, 'document': parent} for d in planned['reads']['digests']]
    return transform('examine', {**planned, 'manifests': manifests, 'ancestry': {'entries': list(ancestors)}})


def finish(state, written, manifest_digest):
    composed = transform('compose', {**state, 'written': written})
    docs = composed['manifestWrite']['documents']
    stored = [{'digest': manifest_digest, 'status': 'WRITTEN'}] if docs else []
    selected = transform('select-prepare', {**composed, 'manifestWritten': stored, 'candidateDocuments': []})
    assert selected['selections'] == []
    if state['change']:
        assert 'manifestWrite' not in selected and 'manifests' not in selected and 'command' not in selected
    plan = transform('select-plan', [], selected)
    assert plan['fixtureRequests'] == []
    judged = transform('verify-judge', [], plan)
    assert judged['activation']['catalogDigest'] is None
    return docs, transform('verify-receipt', {**judged, 'activated': None})


def test_generated_publisher_matches_source_and_manifest():
    generated = cd.publisher(PORTS['store'])
    assert generated['graphSource'] == PUBLISHER['graphSource']
    graph = json.dumps(generated['graphSource'], ensure_ascii=False, separators=(',', ':')).encode()
    assert base64.b64encode(hashlib.sha256(graph).digest()).decode() == PUBLISHER['closure'][0]['scenario_definition_digest']
    manifest = json.loads((BUNDLE / 'manifest.json').read_bytes())
    row = next(x for x in manifest['capabilities'] if x['capabilityId'] == cd.PUBLISHER)
    assert row['sha256Base64'] == base64.b64encode(hashlib.sha256((BUNDLE / row['document']).read_bytes()).digest()).decode()


def test_fixture_only_change_reuses_document_and_preserves_everything_else():
    command = {**CHANGE, 'edits': [EDIT]}
    state = examine(command)
    assert not state['failures'] and state['writes']['documents'] == []
    [manifest], result = finish(state, [], 'child')
    assert manifest == {**BASE, 'previousCatalogDigest': PARENT, 'generation': 8,
                        'capabilities': [{**ENTRY, 'fixtures': [{**FIXTURE, 'input': EDIT['input']}]}, OTHER]}
    assert result['writes'] == [{'operation': 'write-document', 'digest': 'child', 'status': 'WRITTEN'}]
    assert result['status'] == 'PUBLISHED' and result['candidateDigest'] == 'child'
    assert result['change']['inputDigest'] == evaluate(cd.digest_of(cd.lit(command)), {})
    assert result['change']['edits'] == [{'ordinal': 1, 'input': True, 'expected': False}]
    assert result['pointerGenerationAfter'] == result['pointerGenerationBefore'] == 9


def test_routed_add_and_document_revision_write_only_the_supplied_document():
    for command, parent, expected in [
        (ADD, {**BASE, 'operations': [], 'capabilities': [OTHER]}, [OTHER, ENTRY]),
        ({**CHANGE, 'document': DOC}, BASE, [ENTRY, OTHER]),
    ]:
        state = examine(command, parent)
        assert not state['failures'] and state['writes']['documents'] == [DOC]
        [manifest], result = finish(state, [{'digest': ENTRY['documentDigest'], 'status': 'EXISTING'}], 'child')
        assert manifest['capabilities'] == expected and manifest['operations'] == [ROUTE]
        assert result['status'] == 'PUBLISHED' and len(result['writes']) == 2


def test_replacing_route_and_expected_answer_does_not_write_a_document():
    route = {**ROUTE, 'telemetry': 'revised'}
    expected = {'result': 'revised'}
    command = {**CHANGE, 'routes': [route], 'edits': [{'ordinal': 1, 'expected': expected}]}
    state = examine(command)
    assert state['writes']['documents'] == []
    [manifest], result = finish(state, [], 'child')
    assert manifest['operations'] == [route] and result['change']['routes'] == [route['operationId']]
    assert manifest['capabilities'][0]['fixtures'] == [{**FIXTURE, 'expected': expected}]


@pytest.mark.parametrize('changes', [
    {}, {'action': 'retire'}, {'action': 'add', 'fixtures': [], 'document': DOC},
    {'capabilityId': 'missing', 'fixtures': []}, {'document': {**DOC, 'capabilityId': 'other'}},
    {'edits': [EDIT, EDIT]}, {'edits': [EDIT], 'fixtures': []}, {'edits': [{'ordinal': 1}]},
    {'edits': [{**EDIT, 'ordinal': 0}]}, {'edits': [{**EDIT, 'ordinal': 1.5}]}, {'edits': [{**EDIT, 'input': None}]},
    {'edits': [{**EDIT, 'ordinal': 2}]}, {'edits': [{**EDIT, 'extra': False}]},
    {'edits': [EDIT], 'capabilities': [], 'operations': []}, {'fixtures': None}, {'routes': []},
    {'routes': [ROUTE, ROUTE]}, {'routes': [{**ROUTE, 'operationId': 'colliding'}]},
    {'routes': [{**ROUTE, 'callers': ['anonymous']}]},
    {'capabilityId': 'other', 'routes': [{**ROUTE, 'resolves': {**ROUTE['resolves'], 'capabilityId': 'other'}}]},
    {'previousCatalogDigest': 'stale', 'document': DOC},
    {'operation': 'activate', 'candidateDigest': 'child', 'document': DOC},
])
def test_invalid_change_is_refused_without_writes(changes):
    state = examine({**CHANGE, **changes})
    assert state['failures'] and state['writes']['documents'] == []
    docs, result = finish(state, [], None)
    assert docs == [] and result['writes'] == [] and result['status'] == 'REFUSED'


def test_parent_and_direct_operator_are_required():
    for options in [{'parent': None}, {'operator': 'other'}, {'chain': ['nested', cd.PUBLISHER]}]:
        state = examine({**CHANGE, 'document': DOC}, **options)
        assert state['failures'] and not state['writes']['documents']


def test_full_publication_and_discovery():
    doc = {'document': DOC, 'fixtures': [FIXTURE]}
    full = {'operation': 'publish', 'previousCatalogDigest': PARENT, 'capabilities': [doc], 'operations': [ROUTE]}
    state = examine(full)
    assert not state['failures'] and state['writes']['documents'] == [DOC]
    [manifest], result = finish(state, [{'digest': ENTRY['documentDigest'], 'status': 'EXISTING'}], 'child')
    assert manifest['capabilities'] == [ENTRY] and result['change'] is None
    assert result['status'] == 'PUBLISHED'
    assert examine({**full, 'edits': [EDIT]})['failures']
    _, read = finish(examine({'operation': 'read'}), [], None)
    assert read['status'] == 'READ' and cd.CHANGE in read['publicationContracts']


@pytest.mark.parametrize('operation', ['activate', 'rollback'])
def test_moves_still_select_and_verify_inherited_entries_and_check_the_pointer(operation):
    published = examine({**CHANGE, 'edits': [EDIT]})
    [child], _ = finish(published, [], 'child')
    request = {'operation': operation, 'candidateDigest': 'child'}
    if operation == 'rollback':
        assert examine(request, child)['failures'][0]['code'] == 'HOST_CATALOG_NOT_ANCESTOR'
        child['previousCatalogDigest'] = 'older'
    state = examine(request, child, ancestors=[{'digest': PARENT}, {'digest': 'child'}])
    assert state['failures'] == [] and state['writes']['documents'] == []
    assert state['documentReads']['digests'] == [ENTRY['documentDigest'], OTHER['documentDigest']]
    composed = transform('compose', {**state, 'written': []})
    assert composed['manifestWrite']['documents'] == []
    documents = [{'document': {**DOC, 'capabilityId': x['capabilityId']}} for x in child['capabilities']]
    selected = transform('select-prepare', {**composed, 'manifestWritten': [], 'candidateDocuments': documents})
    assert len(selected['selections']) == 2
    plan = transform('select-plan', [{'outcome': {'language': 'node'}}] * 2, selected)
    assert [f['capabilityId'] for f in plan['fixtureCases']] == [ID, 'other']
    assert [f['input'] for f in plan['fixtureCases']] == [EDIT['input'], FIXTURE['input']]
    assert all(r['envelope']['request']['authorityRevision'] == '8@child' for r in plan['fixtureRequests'])
    success = {'outcome': FIXTURE['expected']}
    failed = transform('verify-judge', [success, {'failure': 'unavailable'}], plan)
    assert failed['activation']['catalogDigest'] is None
    assert failed['failures'][0]['capabilityId'] == 'other'
    judged = transform('verify-judge', [success, success], plan)
    assert judged['activation'] == {'catalogDigest': 'child', 'expectedGeneration': 9}
    raced = transform('verify-receipt', {**judged, 'activated': {'failure': 'HOST_CATALOG_CHANGED'}})
    assert raced['status'] == 'REFUSED' and raced['writes'] == []
    moved = transform('verify-receipt', {**judged, 'activated': {'objectGeneration': 10}})
    assert moved['status'] == 'ACTIVATED' and len(moved['fixtures']) == 2
    assert moved['writes'] == [{'operation': 'write-pointer', 'expectedGeneration': 9,
                               'objectGeneration': 10, 'digest': 'child'}]
