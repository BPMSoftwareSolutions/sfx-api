"""Check the one-time catalogue read against the publisher's ports and SDA expressions."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(os.environ.get('SDA', ROOT.parent / 'scenario-driven-architecture')) / 'languages/python/src'))
from scenario_kernel.adapters.semantic_transformation_evaluator import evaluate  # noqa: E402

ID = 'read-active-host-catalog'
FOLDER = ROOT / 'catalog/maintenance' / ID
DOCUMENT = json.loads((FOLDER / 'capability.json').read_bytes())
GRAPH = DOCUMENT['graphSource']
ROUTE = json.loads((FOLDER / 'operation.json').read_bytes())
CHAIN = ['serve-http-request', 'serve-api-request', ID]
PUBLISHER = json.loads((ROOT / 'authorities/host-bundle/capabilities/publish-host-capabilities.json').read_bytes())
PORTS = {p['portId'][len(ID) + 1:]: p for p in GRAPH['interfaceAuthority']['portBindings']}


def transform(step, value, principal='operator'):
    return evaluate(PORTS[step]['configuration']['expression'], {'input': value, 'root': {'principalId': principal}})


def test_declaration():
    source = json.dumps(GRAPH, ensure_ascii=False, separators=(',', ':')).encode()
    assert DOCUMENT['closure'][0]['scenario_definition_digest'] == base64.b64encode(hashlib.sha256(source).digest()).decode()
    assert ROUTE['callers'] == ['user'] and ROUTE['input'] == {'principalId': '$caller.principalId'}
    assert ROUTE['method'] == 'GET' and ROUTE['path'] == '/host-catalog/active'
    assert '/'.join(ROUTE['segments'].values()) == '/sfx/v1' + ROUTE['path']
    assert ROUTE['resolves']['capabilityId'] == ID
    assert ROUTE['resolves']['outputContractId'] == GRAPH['scenarios'][0]['outcome']['contract']['contractId']
    steps = [op['portId'][len(ID) + 1:] for op in GRAPH['executionAuthorities'][0]['operations']]
    assert steps == ['settings-prepare', 'settings', 'facts', 'authorize', 'pointer', 'plan-manifest',
                     'manifests', 'plan-documents', 'documents', 'answer']
    for name in ('settings-prepare', 'settings', 'facts', 'pointer', 'manifests', 'documents'):
        port = next(p for p in PUBLISHER['graphSource']['interfaceAuthority']['portBindings']
                    if p['portId'] == 'publish-host-capabilities-' + name)
        assert PORTS[name] == {**port, 'portId': ID + '-' + name}
    assert all('write' not in p['platformCapabilityId'] for p in PORTS.values())


def request(principal, operator, chain):
    settings = {'result': {'hostCatalog': {'operatorPrincipalId': operator}}, 'facts': {'invocationChain': chain}}
    state = transform('authorize', settings, principal)
    return transform('plan-manifest', {**state, 'pointer': {'catalogDigest': 'active'}})


@pytest.mark.parametrize('principal,operator,chain', [
    ('other', 'operator', CHAIN), ('operator', 'operator', [ID]), ('operator', 'operator', ['other', ID]),
    ('', '', CHAIN), (None, None, CHAIN),
])
def test_only_the_operator_through_the_authenticated_route_reads_documents(principal, operator, chain):
    state = request(principal, operator, chain)
    assert state['reads'] == {'digests': []}
    planned = transform('plan-documents', {**state, 'manifests': []})
    assert planned['documentReads'] == {'digests': []}
    answer = transform('answer', {**planned, 'candidateDocuments': []})
    assert answer['code'] == 'HOST_CATALOG_OPERATOR_REQUIRED' and 'documents' not in answer


def test_manifest_selects_every_document_and_only_the_manifest_and_documents_are_returned():
    state = request('operator', 'operator', CHAIN)
    assert state['reads'] == {'digests': ['active']}
    manifest = {'contractId': 'host-catalog.v1', 'generation': 1, 'operations': [ROUTE],
                'capabilities': [{'documentDigest': 'one'}, {'documentDigest': 'two'}]}
    plan = transform('plan-documents', {**state, 'manifests': [{'document': manifest}]})
    assert plan['documentReads'] == {'digests': ['one', 'two']}
    items = [{'digest': 'one', 'document': DOCUMENT}, {'digest': 'two', 'document': DOCUMENT}]
    assert transform('answer', {**plan, 'candidateDocuments': items}) == {
        'contractId': 'active-host-catalog.v1', 'catalogDigest': 'active', 'manifest': manifest, 'documents': items}
    for manifest_rows, documents in [([], []), ([{'document': manifest}], items[:1]), ([{'document': manifest}], [{'failure': 'HOST_CATALOG_DOCUMENT_MISSING'}])]:
        plan = transform('plan-documents', {**state, 'manifests': manifest_rows})
        assert transform('answer', {**plan, 'candidateDocuments': documents})['code'] == 'HOST_CATALOG_INCOMPLETE'
