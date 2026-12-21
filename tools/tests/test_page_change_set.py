"""The publisher answers a change set the API catalogue's page wrote, and makes the candidate the page reviewed.

evidence/page-change-set.json.gz is written by sfx-platform tools/live-circuit/change-set-vector.mjs, from the page's own code over
the retained generation 55: an addition of three, a retirement, a route, a revision and a fixture. Each digest here is of the bytes
the store keeps (catalog_bytes.py), so neither side is checked by its own code.
"""
import gzip
import hashlib
import json
from pathlib import Path

from catalog_bytes import stored_bytes
from test_catalog_change import PORTS, cd, evaluate, transform

VECTOR = json.loads(gzip.decompress((Path(__file__).parent / 'evidence/page-change-set.json.gz').read_bytes()))


# The image admits an anonymous route only where it names it whole (stage-host-catalog.py): here, the generation's own.
EXAMINE = json.loads(json.dumps(PORTS['examine']['expression']))
EXAMINE['bindings']['publicOperations'] = cd.lit(
    [op for op in VECTOR['parent']['manifest']['operations'] if 'anonymous' in op['callers']])


def stored(value):
    return 'sha256:' + hashlib.sha256(stored_bytes(value)).hexdigest()


def answered(request, parent=VECTOR['parent'], pointer=VECTOR['pointer']):
    facts = {'result': {'hostCatalog': {'operatorPrincipalId': 'operator'}}, 'facts': {'invocationChain': [cd.PUBLISHER]}}
    state = transform('authorize', facts, {'command': request, 'principalId': 'operator', 'runId': 'run'})
    planned = transform('plan-reads', {**state, 'pointer': {'catalogDigest': parent['digest'], 'objectGeneration': pointer}})
    state = evaluate(EXAMINE, {'root': None, 'input': {
        **planned, 'ancestry': {'entries': []},
        'manifests': [{'digest': d, 'document': parent['manifest']} for d in planned['reads']['digests']]}})
    written = [{'digest': stored(d), 'status': 'WRITTEN'} for d in state['writes']['documents']]
    composed = transform('compose', {**state, 'written': written})
    candidates = composed['manifestWrite']['documents']
    selected = transform('select-prepare', {**composed, 'candidateDocuments': [],
                                            'manifestWritten': [{'digest': stored(c), 'status': 'WRITTEN'} for c in candidates]})
    judged = transform('verify-judge', [], transform('select-plan', [], selected))
    return candidates, transform('verify-receipt', {**judged, 'activated': None})


def test_the_parent_is_the_one_the_page_read():
    assert stored(VECTOR['parent']['manifest']) == VECTOR['parent']['digest']


def test_the_publisher_makes_the_candidate_the_page_reviewed():
    request = VECTOR['request']
    [candidate], receipt = answered(request)
    assert receipt['failures'] == [] and receipt['status'] == 'PUBLISHED'
    assert receipt['candidateDigest'] == stored(candidate) == VECTOR['candidate']
    assert receipt['change']['key'] == request['key']
    assert [c['action'] for c in receipt['change']['changes']] == ['add', 'add', 'add', 'retire', 'route', 'revise', 'fixtures']
    assert [w['digest'] for w in receipt['writes']] == [
        *(c['document']['digest'] for c in request['changes'] if 'document' in c), VECTOR['candidate']]


def test_a_byte_the_page_did_not_review_is_refused():
    for at in range(len(VECTOR['request']['changes'])):
        request = json.loads(json.dumps(VECTOR['request']))
        change = request['changes'][at]
        if 'document' in change:
            change['document']['body']['closure'][0]['responsibility'] += ' Changed.'
        elif 'fixtures' in change:
            change['fixtures']['add'][0]['body']['input']['more'] = 1
        elif 'route' in change:
            change['route']['telemetry'] += '.more'
        else:
            change['capability'] = VECTOR['parent']['manifest']['capabilities'][0]['capabilityId']
        candidates, receipt = answered(request)
        assert candidates == [] and receipt['status'] == 'REFUSED', change['action']
