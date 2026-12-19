"""A change set, any number of capabilities as one candidate (host-catalog-change.v2), through the generated publisher.

The form is the platform's change-request schema, bound by its capability catalogue contract: a basis, who sends it, the
changes and a key. Only the port answers are local (test_catalog_change.py).
"""
import copy
import hashlib
import json

import pytest

from test_catalog_change import (BASE, CHANGE, DOC, EDIT, ENTRY, FIXTURE, ID, PARENT, ROUTE, cd, evaluate, examine,
                                 finish, transform)

OTHER = {**ENTRY, 'capabilityId': 'other', 'documentDigest': 'sha256:' + 'c' * 64}
THIRD = {**ENTRY, 'capabilityId': 'third', 'documentDigest': 'sha256:' + 'd' * 64,
         'fixtures': [{'input': {'n': n}, 'expected': {'n': n}} for n in (1, 2, 3)]}
PARENT_SET = {**BASE, 'capabilities': [ENTRY, OTHER, THIRD]}
BASIS = {'generation': 7, 'catalog': PARENT, 'pointer': '9'}


def digest(value):
    return evaluate(cd.digest_of(cd.lit(value)), {})


def document(name):
    doc = copy.deepcopy(DOC)
    doc['capabilityId'] = doc['graphSource']['capabilityId'] = name
    return doc


def stored(doc):
    return 'sha256:' + hashlib.sha256(json.dumps(doc).encode()).hexdigest()


def sent(doc):
    return {'digest': stored(doc), 'bytes': len(json.dumps(doc)), 'body': doc}


def fixture(body, ordinal=None):
    return {'digest': digest(body), 'bytes': len(json.dumps(body)), 'body': body,
            **({} if ordinal is None else {'ordinal': ordinal})}


def route(name, path, **more):
    segments = ['', 'sfx', 'v1', *path.strip('/').split('/')]
    return {**ROUTE, 'operationId': name, 'path': path, 'resolves': {**ROUTE['resolves'], 'capabilityId': name},
            'segments': {str(i): s for i, s in enumerate(segments)}, **more}


def named(change):
    """The contract's rule: a change with its bodies left out, each named by its digest."""
    out = {k: change[k] for k in ('action', 'capability', 'route') if k in change}
    if 'document' in change:
        out['document'] = change['document']['digest']
    if 'fixtures' in change:
        out['fixtures'] = {'drop': change['fixtures']['drop'], 'add': [
            {k: f[k] for k in ('digest', 'ordinal') if k in f} for f in change['fixtures']['add']]}
    return out


def request(*changes, basis=BASIS, **more):
    key = digest({'basis': basis, 'changes': sorted((named(c) for c in changes), key=lambda c: c['capability'])})
    return {'contract': 'host-catalog-change.v2', 'basis': basis, 'by': 'operator', 'changes': list(changes), 'key': key, **more}


def add(name, fixtures=(FIXTURE,), **more):
    return {'action': 'add', 'capability': name, 'document': sent(document(name)),
            'fixtures': {'add': [fixture(f) for f in fixtures], 'drop': []}, **more}


def wrote(state):
    return [{'digest': stored(d), 'status': 'WRITTEN'} for d in state['writes']['documents']]


def publish(command, parent=PARENT_SET):
    state = examine(command, parent)
    assert state['failures'] == []
    return finish(state, wrote(state), 'child')


def test_twenty_four_additions_are_one_generation_in_the_order_sent():
    names = [f'command-{n}' for n in range(24, 0, -1)]
    [manifest], result = publish(request(*[add(n) for n in names]))
    assert manifest['generation'] == 8 and manifest['previousCatalogDigest'] == PARENT
    assert manifest['capabilities'][:3] == PARENT_SET['capabilities']
    assert manifest['capabilities'][3:] == [
        {'capabilityId': n, 'namespaceId': cd.NAMESPACE, 'documentDigest': stored(document(n)), 'fixtures': [FIXTURE]} for n in names]
    assert manifest['operations'] == [ROUTE]
    assert result['status'] == 'PUBLISHED' and result['candidateDigest'] == 'child' and result['generation'] == 8
    assert [w['digest'] for w in result['writes']] == [*(stored(document(n)) for n in names), 'child']
    assert result['pointerGenerationAfter'] == result['pointerGenerationBefore'] == 9


def test_one_set_adds_revises_edits_routes_and_retires_and_the_receipt_names_each():
    old = THIRD['fixtures']
    edited = {'input': {'n': 2}, 'expected': {'n': 'two'}}
    command = request(
        add('new-read', route=route('new-read', '/new-read')),
        {'action': 'revise', 'capability': 'other', 'document': sent(document('other'))},
        {'action': 'fixtures', 'capability': 'third',
         'fixtures': {'add': [fixture(edited, 2)], 'drop': [digest(old[1])]}},
        {'action': 'retire', 'capability': ID})
    [manifest], result = publish(command)
    assert manifest == {
        **PARENT_SET, 'generation': 8, 'previousCatalogDigest': PARENT,
        'capabilities': [{**OTHER, 'documentDigest': stored(document('other'))},
                         {**THIRD, 'fixtures': [old[0], edited, old[2]]},
                         {'capabilityId': 'new-read', 'namespaceId': cd.NAMESPACE,
                          'documentDigest': stored(document('new-read')), 'fixtures': [FIXTURE]}],
        'operations': [route('new-read', '/new-read')]}
    assert result['change'] == {'contractId': 'host-catalog-change.v2', 'basis': BASIS, 'by': 'operator',
                                'key': command['key'], 'changes': [named(c) for c in command['changes']]}
    assert 'body' not in json.dumps(result)


def test_a_route_is_replaced_in_place_taken_away_and_appended():
    parent = {**PARENT_SET, 'operations': [route('other', '/other'), ROUTE, route('third', '/third')]}
    moved = route('other', '/other/again')
    [manifest], _ = publish(request({'action': 'route', 'capability': 'other', 'route': moved},
                                    {'action': 'route', 'capability': 'third', 'route': None}), parent)
    assert manifest['operations'] == [moved, ROUTE] and manifest['capabilities'] == parent['capabilities']
    # A route one change gives up is free for another in the same set.
    [manifest], _ = publish(request({'action': 'retire', 'capability': 'other'},
                                    add('taker', route=route('taker', '/other'))), parent)
    assert manifest['operations'] == [ROUTE, route('third', '/third'), route('taker', '/other')]


@pytest.mark.parametrize('adds,drops,expected', [
    ([('x', None)], [], [1, 2, 3, 'x']),
    ([('x', 1)], [], ['x', 1, 2, 3]),
    ([('x', 3), ('y', 1)], [2], ['y', 1, 'x', 3]),
    ([('x', None), ('y', None)], [1, 2, 3], ['x', 'y']),
    ([], [1], [2, 3]),
    ([(1, 3)], [1], [2, 3, 1]),
])
def test_fixtures_keep_their_order_around_what_is_added_and_dropped(adds, drops, expected):
    body = lambda n: {'input': {'n': n}, 'expected': {'n': n}}
    change = {'action': 'fixtures', 'capability': 'third', 'fixtures': {
        'add': [fixture(body(n), at) for n, at in adds], 'drop': [digest(body(n)) for n in drops]}}
    [manifest], _ = publish(request(change))
    assert [f['input']['n'] for f in manifest['capabilities'][2]['fixtures']] == expected


def test_a_new_capability_may_have_no_fixtures_and_no_route():
    [manifest], _ = publish(request(add('bare', fixtures=()), add('routeless', route=None)))
    assert [e['fixtures'] for e in manifest['capabilities'][3:]] == [[], [FIXTURE]] and manifest['operations'] == [ROUTE]


def test_the_same_key_again_answers_the_candidate_already_made():
    command = request(add('new-one'), add('new-two'))
    state = examine(command, PARENT_SET)
    composed = transform('compose', {**state, 'written': [{**w, 'status': 'EXISTING'} for w in wrote(state)]})
    selected = transform('select-prepare', {**composed, 'candidateDocuments': [],
                                            'manifestWritten': [{'digest': 'child', 'status': 'EXISTING'}]})
    result = transform('verify-receipt', {**transform('verify-judge', [], transform('select-plan', [], selected)), 'activated': None})
    assert result['status'] == 'ALREADY_PUBLISHED' and result['candidateDigest'] == 'child' and not result['failures']
    assert {w['status'] for w in result['writes']} == {'EXISTING'}


def test_the_key_is_of_what_changes_whatever_order_it_is_sent_in():
    a, b = add('a-new'), add('b-new')
    assert request(a, b)['key'] == request(b, a)['key']
    for command in (request(a, b), request(b, a)):
        assert examine(command, PARENT_SET)['failures'] == []


def test_a_document_the_store_keeps_is_named_by_its_digest_alone():
    doc = document('other')
    by_digest = {'digest': stored(doc), 'bytes': 10}
    command = request({'action': 'revise', 'capability': 'other', 'document': by_digest})
    facts = {'result': {'hostCatalog': {'operatorPrincipalId': 'operator'}}, 'facts': {'invocationChain': [cd.PUBLISHER]}}
    state = transform('authorize', facts, {'command': command, 'principalId': 'operator', 'runId': 'run'})
    planned = transform('plan-reads', {**state, 'pointer': {'catalogDigest': PARENT, 'objectGeneration': 9}})
    assert planned['reads']['digests'] == [PARENT, stored(doc)]
    parent = {'digest': PARENT, 'document': PARENT_SET}
    held = transform('examine', {**planned, 'ancestry': {'entries': []},
                                 'manifests': [parent, {'digest': stored(doc), 'document': doc}]})
    assert held['failures'] == [] and held['writes']['documents'] == []
    [manifest], _ = finish(held, [], 'child')
    assert manifest['capabilities'][1]['documentDigest'] == stored(doc)
    for answer, code in [({'failure': 'HOST_CATALOG_DOCUMENT_MISSING'}, 'HOST_CATALOG_DOCUMENT_MISSING'),
                         ({'document': document('third')}, 'HOST_CATALOG_INVALID')]:
        state = transform('examine', {**planned, 'ancestry': {'entries': []},
                                      'manifests': [parent, {'digest': stored(doc), **answer}]})
        assert state['failures'][0]['code'] == code and state['writes']['documents'] == []


def test_a_document_stored_under_another_digest_stores_no_candidate():
    state = examine(request(add('new-one'), add('new-two')), PARENT_SET)
    written = wrote(state)
    written[1] = {'digest': 'sha256:' + 'f' * 64, 'status': 'WRITTEN'}
    docs, result = finish(state, written, None)
    assert docs == [] and result['status'] == 'REFUSED'
    assert result['failures'] == [{'code': 'HOST_CATALOG_INVALID', 'capabilityId': 'new-two'}]


def test_no_document_is_carried_past_the_write():
    doc = document('big-one')
    doc['closure'][0]['responsibility'] = 'mark-' * 4096
    command = request({**add('big-one'), 'document': sent(doc)})
    state = examine(command, PARENT_SET)
    assert json.dumps(state).count(doc['closure'][0]['responsibility']) == 1
    composed = transform('compose', {**state, 'written': wrote(state)})
    assert doc['closure'][0]['responsibility'] not in json.dumps(composed)


@pytest.mark.parametrize('basis', [
    {**BASIS, 'catalog': 'sha256:' + 'e' * 64}, {**BASIS, 'pointer': '8'}, {**BASIS, 'pointer': 9}, {**BASIS, 'pointer': 'x'},
])
def test_a_basis_that_moved_is_refused_by_name(basis):
    state = examine(request(add('new-one'), basis=basis), PARENT_SET)
    assert state['failures'] == [{'code': 'HOST_CATALOG_CHANGED', 'capabilityId': None}] and not state['writes']['documents']


def altered(**more):
    return {**add('new-one'), **more}


GOOD = add('new-one')
ROUTED = route('new-one', '/new-one')


@pytest.mark.parametrize('changes,refused', [
    # Whom a change may name, and what each action carries.
    ([GOOD, GOOD], None),
    ([], None),
    ([{**GOOD, 'extra': 1}], None),
    ([{**GOOD, 'action': 'remove'}], None),
    ([{**GOOD, 'capability': 'Not-An-Id'}], None),
    ([add('other')], 'other'),
    ([{**GOOD, 'action': 'revise'}], 'new-one'),
    ([{'action': 'retire', 'capability': 'missing'}], 'missing'),
    ([{'action': 'retire', 'capability': 'other', 'route': None}], 'other'),
    ([{'action': 'revise', 'capability': 'other'}], 'other'),
    ([{'action': 'fixtures', 'capability': 'other'}], 'other'),
    ([{'action': 'route', 'capability': 'other'}], 'other'),
    ([{'action': 'fixtures', 'capability': 'other', 'document': sent(document('other')),
       'fixtures': {'add': [], 'drop': [digest(FIXTURE)]}}], 'other'),
    ([{'action': 'route', 'capability': 'other', 'route': None, 'fixtures': {'add': [], 'drop': []}}], 'other'),
    # A document is the capability's own, and a changed one.
    ([altered(document=sent(document('another')))], 'new-one'),
    ([altered(document={**sent(document('new-one')), 'digest': 'nothing'})], 'new-one'),
    ([altered(document={**sent(document('new-one')), 'body': None})], 'new-one'),
    ([{'action': 'revise', 'capability': 'other', 'document': {**sent(document('other')), 'digest': OTHER['documentDigest']}}], 'other'),
    # A fixture is whole, under its own digest, and in a place there is.
    ([altered(fixtures={'add': [{**fixture(FIXTURE), 'digest': 'sha256:' + 'e' * 64}], 'drop': []})], 'new-one'),
    ([altered(fixtures={'add': [{k: v for k, v in fixture(FIXTURE).items() if k != 'body'}], 'drop': []})], 'new-one'),
    ([altered(fixtures={'add': [fixture({'input': {}})], 'drop': []})], 'new-one'),
    ([altered(fixtures={'add': [fixture(FIXTURE, 2)], 'drop': []})], 'new-one'),
    ([altered(fixtures={'add': [fixture(FIXTURE, 0)], 'drop': []})], 'new-one'),
    ([altered(fixtures={'add': [], 'drop': [digest(FIXTURE)]})], 'new-one'),
    ([{'action': 'fixtures', 'capability': 'other', 'fixtures': {'add': [], 'drop': []}}], 'other'),
    ([{'action': 'fixtures', 'capability': 'other', 'fixtures': {'add': [fixture(FIXTURE)], 'drop': []}}], 'other'),
    ([{'action': 'fixtures', 'capability': 'other', 'fixtures': {'add': [], 'drop': [digest(FIXTURE)] * 2}}], 'other'),
    # A route is whole, its own, and no other operation's.
    ([altered(route={'method': 'GET', 'path': '/new-one'})], 'new-one'),
    ([altered(route=route('other', '/new-one'))], 'new-one'),
    ([altered(route={**ROUTED, 'operationId': ROUTE['operationId']})], 'new-one'),
    ([altered(route={**ROUTED, 'path': ROUTE['path'], 'segments': ROUTE['segments']})], 'new-one'),
    ([altered(route={**ROUTED, 'callers': ['anonymous']})], 'new-one'),
])
def test_a_set_with_one_bad_change_writes_nothing_and_names_it(changes, refused):
    good = {'action': 'retire', 'capability': 'third'}
    command = request(*changes, *([good] if changes else []))
    state = examine(command, PARENT_SET)
    assert state['failures'] and state['writes']['documents'] == []
    assert {f['capabilityId'] for f in state['failures']} == {refused}
    docs, result = finish(state, [], None)
    assert docs == [] and result['writes'] == [] and result['status'] == 'REFUSED'


@pytest.mark.parametrize('more', [
    {'key': 'sha256:' + '0' * 64}, {'by': ''}, {'by': 'x' * 81}, {'by': None}, {'operation': 'publish'}, {'contractId': cd.CHANGE},
    {'changes': None}, {'changes': {}}, {'changes': ['new-one']}, {'basis': None}, {'basis': {**BASIS, 'generation': 6}},
    {'basis': {**BASIS, 'extra': 1}},
])
def test_a_malformed_request_is_refused_without_writes(more):
    state = examine({**request(GOOD), **more}, PARENT_SET)
    assert state['failures'] and state['writes']['documents'] == []
    assert finish(state, [], None)[1]['status'] == 'REFUSED'


def test_the_image_keeps_its_own_commands_and_only_the_operator_sends_a_set():
    step = cd.PUBLISHER + '-examine'
    document_ = json.loads(json.dumps(cd.publisher({'bucket': 'b', 'publisherCredentialReference': 'r'})))
    cd.fill_bootstrap(document_, ['new-one'], [], [])
    [port] = [p for p in document_['graphSource']['interfaceAuthority']['portBindings'] if p['portId'] == step]
    state = examine(request(GOOD), PARENT_SET)
    assert state['failures'] == []
    before = {**state, 'command': request(GOOD), 'manifests': [{'digest': PARENT, 'document': PARENT_SET}]}
    kept = evaluate(port['configuration']['expression'], {'input': before, 'root': None})
    assert kept['failures'] == [{'code': 'HOST_CATALOG_INVALID', 'capabilityId': 'new-one'}]
    for options in [{'operator': 'other'}, {'chain': ['nested', cd.PUBLISHER]}]:
        state = examine(request(GOOD), PARENT_SET, **options)
        assert state['failures'][0]['code'] == 'HOST_CATALOG_OPERATOR_REQUIRED' and not state['writes']['documents']


def test_both_forms_are_advertised_and_one_change_still_goes_the_first_way():
    [_], single = finish(examine({**CHANGE, 'edits': [EDIT]}), [], 'child')
    assert single['publicationContracts'] == ['host-catalog-change.v1', 'host-catalog-change.v2']
    assert single['change']['contractId'] == cd.CHANGE
