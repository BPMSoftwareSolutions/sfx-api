"""Only provider answers are substitutes. Exercise the publisher's generated expressions."""
import hashlib
from itertools import product
import json
import runpy

import pytest

from catalog_bytes import stored_bytes
from test_catalog_change import (BASE, DOC, ENTRY, FIXTURE, PARENT, ROOT, cd, evaluate, examine, transform)


def entry(name, digest, fixtures):
    return {**ENTRY, 'capabilityId': name, 'documentDigest': digest, 'fixtures': fixtures}


def prepare(entries, operation='activate'):
    child = {**BASE, 'operations': [], 'previousCatalogDigest': PARENT, 'capabilities': entries}
    state = examine({'operation': operation, 'candidateDigest': 'child'}, child,
                    ancestors=[{'digest': PARENT}, {'digest': 'child'}])
    composed = transform('compose', {**state, 'written': []})
    documents = [{'document': {**DOC, 'capabilityId': x['capabilityId']}} for x in entries]
    return transform('select-prepare', {**composed, 'manifestWritten': [], 'candidateDocuments': documents})


def payload(request):
    return request['envelope']['request']['input']


def subjects(requests):
    return [cd.PAIR if r['envelope']['request']['subject'] == cd.PAIR else payload(r)['executionTarget']
            for r in requests]


def pair_answer(a, b):
    return {'outcome': {'contractId': 'host-catalog-pair-result.v1', 'answers': [a, b]}}


def candidate():
    return [entry('stop-agent-turn', cd.INDEPENDENT['stop-agent-turn'], [FIXTURE, FIXTURE]),
            entry('unknown-writer', 'write', [FIXTURE]), entry('unknown-reader', 'read', [FIXTURE]),
            entry(cd.DEPENDENCIES, cd.DEPENDENCIES_DIGEST, []), entry(cd.PAIR, cd.PAIR_DIGEST, [])]


LANG = {'outcome': {'language': 'csharp', 'crossings': []}}
PASS = {'outcome': FIXTURE['expected']}


def fixture_plan(items, operation='activate'):
    ready = prepare(items, operation)
    selections = [pair_answer(LANG, LANG) if name == cd.PAIR else LANG for name in subjects(ready['selections'])]
    return transform('select-plan', selections, ready)


@pytest.mark.parametrize('operation', ['activate', 'rollback'])
def test_profiles_are_per_revision_and_ordinal_and_require_both_pins(operation):
    names = ['arrange-agent-conversation', 'resume-agent-turn', 'keep-run-claim', 'keep-run-claim-finding']
    leaves = [entry(name, cd.INDEPENDENT[name], [FIXTURE] * n) for name, n in zip(names, [5, 2, 1, 1])]
    registry, helper = candidate()[-2:]
    def schedule(commands):
        return subjects(fixture_plan(commands, operation)['fixtureRequests'])
    assert schedule([*leaves, registry, helper]) == [names[0]] + [cd.PAIR] * 4
    leaves[0]['fixtures'].append(FIXTURE)
    assert schedule([*leaves, registry, helper]) == [names[0], cd.PAIR, cd.PAIR, names[0], cd.PAIR, cd.PAIR]
    for tail in [[helper], [{**registry, 'documentDigest': 'unreviewed'}, helper], [registry]]:
        assert cd.PAIR not in schedule([*leaves, *tail])


def test_read_after_write_is_required_even_when_receipts_would_match():
    names = ['keep-sej-conversion', 'read-sej-conversion']
    writer, reader = [entry(name, cd.PROFILES[name]['documentDigest'], [FIXTURE]) for name in names]
    pins = candidate()[-2:]
    assert subjects(fixture_plan([writer, reader, *pins])['fixtureRequests']) == names
    for order in [[reader, writer], [reader], [{**writer, 'fixtures': []}, reader],
                  [{**writer, 'documentDigest': 'changed'}, reader]]:
        plan = fixture_plan([*order, *pins])
        assert not plan['fixtureRequests'] and plan['failures'][0]['code'] == 'HOST_CATALOG_DEPENDENCY_INVALID'
        assert not transform('verify-judge', [], plan)['activation']['catalogDigest']


def test_pins_cover_the_generated_pair_and_only_reviewed_transformations():
    build = runpy.run_path(str(ROOT / 'tools/build-catalog-pair.py'))['build']
    generated, examples = build()
    # These revisions are authored by the platform's project and claim forms.
    # The delivery comparison verifies their actual bytes and leaf structure.
    external = {
        'arrange-agent-conversation': 'sha256:a11135ee52795bcd0bfe9e9a217c03893b1d28a1eefeda51a688c49efb51e274',
        'keep-run-claim': 'sha256:eefae33b8b7f0ae7cf9cda36be1e74d7b457a65aa15855cd4d81c7428ed6bf15',
        'keep-run-claim-finding': 'sha256:0a533d5529fc114e5edfb4163c35039b8802d79bd38c73717c570264b62b7db5',
    }
    assert external.items() <= cd.INDEPENDENT.items()
    for name, pin in {cd.PAIR: cd.PAIR_DIGEST, cd.DEPENDENCIES: cd.DEPENDENCIES_DIGEST, **cd.INDEPENDENT}.items():
        if name in external:
            continue
        [folder] = (ROOT / 'catalog').glob('*/' + name)
        doc = json.loads((folder / 'capability.json').read_bytes())
        assert 'sha256:' + hashlib.sha256(stored_bytes(doc)).hexdigest() == pin, name
        graph = doc['graphSource']
        if name == cd.PAIR:
            assert doc == generated and json.loads((folder / 'fixtures.json').read_bytes()) == examples
            assert graph['dispatchAuthorities'][0]['maximumActiveBranches'] == 2
            assert graph['executionBudget']['maximumInFlightEffects'] == 2
        else:
            [authority] = graph['executionAuthorities']
            [operation] = authority['operations']
            assert operation['kind'] == 'invoke-port'
            [binding] = [p for p in graph['interfaceAuthority']['portBindings'] if p['portId'] == operation['portId']]
            assert binding['platformCapabilityId'] == 'sda-authority-transformation-port.v1'
            if name == cd.DEPENDENCIES:
                expr = binding['configuration']['expression']
                for case in json.loads((folder / 'fixtures.json').read_bytes()):
                    assert evaluate(expr, {'input': case['input']}) == case['expected']
                for key in [*cd.PROFILES, 'unknown', 'keep-run-claim.fixtures', None]:
                    result = evaluate(expr, {'input': {'capabilityId': key}})
                    assert result['defaultMode'] == 'serial' and result['profile'] == cd.PROFILES.get(key)


def test_join_uses_slot_identity_and_never_substitutes_an_expectation():
    graph = json.loads((ROOT / 'catalog/maintenance' / cd.PAIR / 'capability.json').read_bytes())['graphSource']
    ports = {port['portId']: port['configuration'] for port in graph['interfaceAuthority']['portBindings']}
    join = ports[cd.PAIR + '-fixture-join-answer']['expression']
    def settled(n):
        return {'disposition': 'completed', 'outcomeEnvelope': {
            'payload': {'disposition': 'terminated', 'result': {'n': n}}}}
    slots = {'right': settled(2), 'left': settled(1)}
    for value in [slots, [{'slotId': key, 'settlement': value} for key, value in slots.items()]]:
        answers = evaluate(join, {'input': value})['answers']
        assert answers == [{'outcome': {'n': 1}}, {'outcome': {'n': 2}}]
    for bad in [None, {'disposition': 'cancelled'}, {'disposition': 'failed'},
                {'disposition': 'completed', 'outcomeEnvelope': {'payloadDigest': 'oversize'}}]:
        answers = evaluate(join, {'input': {'left': bad, 'right': settled(2)}})['answers']
        assert answers[0].get('failure') and answers[1] == {'outcome': {'n': 2}}


@pytest.mark.parametrize('operation', ['activate', 'rollback'])
def test_pinned_candidate_joins_in_ordinal_order_and_serializes_unknowns(operation):
    entries = candidate()
    ready = prepare(entries, operation)
    assert subjects(ready['selections']) == [cd.PAIR, cd.PAIR, 'select-api-run-language']
    assert all(r['envelope']['request']['authorityRevision'] == '7@child' for r in ready['selections'])
    selections = [pair_answer(LANG, LANG), pair_answer(LANG, LANG), LANG]
    plan = transform('select-plan', selections, ready)
    assert subjects(plan['fixtureRequests']) == [cd.PAIR, 'unknown-writer', 'unknown-reader']
    judged = transform('verify-judge', [pair_answer(PASS, PASS), PASS, PASS], plan)
    assert judged['activation'] == {'catalogDigest': 'child', 'expectedGeneration': 9}
    assert [f['fixtureOrdinal'] for f in judged['fixtures']] == [1, 2, 3, 4]
    assert [f['capabilityId'] for f in judged['fixtures']] == ['stop-agent-turn'] * 2 + ['unknown-writer', 'unknown-reader']
    for bad in [{'failure': 'failed'}, pair_answer(PASS, {'failure': 'failed'}),
                pair_answer(PASS, {}), pair_answer(PASS, {'outcome': {}}),
                {'outcome': {'contractId': 'host-catalog-pair-result.v1', 'answers': [PASS]}}]:
        failed = transform('verify-judge', [bad, PASS, PASS], plan)
        assert failed['failures'] and failed['activation']['catalogDigest'] is None
        assert failed['fixtures'][2]['passed'] and failed['fixtures'][3]['passed']
    rejected = transform('select-plan', [pair_answer(LANG, {}), *selections[1:]], ready)
    assert rejected['failures'] and rejected['fixtureRequests'] == []
    assert not transform('verify-judge', [], rejected)['activation']['catalogDigest']


def test_unpinned_helper_and_unproven_fixtures_stay_serial():
    entries = candidate()
    entries[-1]['documentDigest'] = 'different'
    assert subjects(prepare(entries)['selections']) == ['select-api-run-language'] * 5
    for change in ['revision', 'large', 'crossing', 'language']:
        entries = candidate()
        if change == 'revision':
            entries[0]['documentDigest'] = 'changed'
        if change == 'large':
            entries[0]['fixtures'][1] = {**FIXTURE, 'expected': {'text': 'x' * 17000}}
        first = {'outcome': {'language': 'node' if change == 'language' else 'csharp',
                             'crossings': ['other'] if change == 'crossing' else []}}
        plan = transform('select-plan', [pair_answer(first, LANG), pair_answer(LANG, LANG), LANG], prepare(entries))
        assert subjects(plan['fixtureRequests']) == ['stop-agent-turn'] * 2 + ['unknown-writer', 'unknown-reader']


def test_a_barrier_resets_grouping_and_the_helpers_own_fixture_is_one_result():
    entries = candidate()
    leaf, writer, reader, registry, helper = entries
    examples = json.loads((ROOT / 'catalog/maintenance' / cd.PAIR / 'fixtures.json').read_bytes())
    second = entry('withdraw-agent-message', cd.INDEPENDENT['withdraw-agent-message'], [FIXTURE])
    plan = fixture_plan([writer, leaf, reader, second, registry, {**helper, 'fixtures': examples}])
    requests = plan['fixtureRequests']
    assert subjects(requests) == ['unknown-writer', cd.PAIR, 'unknown-reader', 'withdraw-agent-message', cd.PAIR]
    assert requests[-1]['envelope']['request']['subject'] == cd.FIXTURE
    results = [PASS, pair_answer(PASS, PASS), PASS, PASS, {'outcome': examples[0]['expected']}]
    judged = transform('verify-judge', results, plan)
    assert len(judged['fixtures']) == 6 and not judged['failures']
    assert judged['fixtures'][-1]['outcome'] == examples[0]['expected']
    for incorrect in [results[:-1], results + [PASS]]:
        assert transform('verify-judge', incorrect, plan)['activation']['catalogDigest'] is None
    collision = transform('verify-receipt', {**judged, 'activated': {'failure': 'HOST_CATALOG_CHANGED'}})
    assert collision['status'] == 'REFUSED' and collision['writes'] == []


def test_pairs_cannot_evade_the_existing_logical_fold_limits():
    for mode, bound in [('select', 256), ('fixture', 1024)]:
        rows = [{'capabilityId': 'stop-agent-turn', 'language': 'csharp', 'crossings': [],
                 'independent': True, 'input': {}}] * (bound + 1)
        requests = cd.verification_requests(mode, cd.ref('rows'), cd.lit(True), bound)
        result = evaluate(requests, {'input': {'rows': rows}, 'root': {}})
        assert len(result) == bound + 1
        assert all(job['envelope']['request']['subject'] == cd.FIXTURE for job in result)


def test_every_six_case_dependency_pattern_keeps_inputs_in_order():
    expr = cd.verification_requests('fixture', cd.ref('cases'), cd.lit(True), 1024)
    for flags in product([True, False], repeat=6):
        cases = [dict(independent=flag, capabilityId='stop-agent-turn', input=dict(i=i),
                      language='csharp', crossings=[]) for i, flag in enumerate(flags)]
        schedule = evaluate(expr, {'input': {'cases': cases}, 'root': {'revision': '7@child'}})
        observed = []
        for job in schedule:
            request = job['envelope']['request']
            data = request['input']
            if request['subject'] == cd.PAIR:
                assert data['candidateRevision'] == request['authorityRevision'] == '7@child'
                assert len(data['items']) == 2 and all(flags[x['dispatchRequest']['i']] for x in data['items'])
                observed.extend(x['dispatchRequest']['i'] for x in data['items'])
            else:
                observed.append(data['dispatchRequest']['i'])
        assert observed == list(range(len(cases)))
        runs = ''.join('1' if f else '0' for f in flags).split('0')
        assert len(cases) - len(schedule) == sum(len(run) // 2 for run in runs)
