"""The coding agent's catalog capabilities (features/coding-agent-conversations.feature), each step's SEJ evaluated by
SDA's Python transformation evaluator in the order its graph declares, with the identity database's reads and the
objective pursuit answered as staging answers them. The documents are the ones tools/build-agent-catalog.py writes to
catalog/agent; a document that departs from the generator fails here first.

    SDA=<scenario-driven-architecture checkout> python -m pytest tools/tests/test_agent_catalog.py

SDA defaults to the checkout beside this repository. AGENT_SAMPLES=<folder> writes the conversation read's answer there,
to hold it to the page's own contract.
"""
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest

REPO = Path(__file__).resolve().parents[2]
SDA = Path(os.environ.get('SDA', REPO.parent / 'scenario-driven-architecture'))
sys.path.insert(0, str(SDA / 'languages/python/src'))
from scenario_kernel.adapters.semantic_transformation_evaluator import evaluate  # noqa: E402

spec = importlib.util.spec_from_file_location('build_agent_catalog', REPO / 'tools/build-agent-catalog.py')
built = importlib.util.module_from_spec(spec)
spec.loader.exec_module(built)
DOCUMENTS = built.build()
RUN = '2733d307-5838-4f9b-99bb-167462498f21'
CALLER = '565de6d4-ebcd-408b-9359-04d21dc62183'


def document(capability):
    return DOCUMENTS[capability][0]


def port(capability, operation_id):
    graph = document(capability)['graphSource']
    operation = next(o for a in graph['executionAuthorities'] for o in a['operations']
                     if o['operationId'] == operation_id)
    if operation['kind'] == 'for-each':
        return operation
    binding = next(p for p in graph['interfaceAuthority']['portBindings'] if p['portId'] == operation['portId'])
    return binding['configuration'].get('expression', binding['configuration'])


def sej(capability, operation_id, value, root):
    return evaluate(port(capability, operation_id), {'input': value, 'root': root})


def declared(name):
    """The statement a `-- read: <name>` line opens in the declaration, as the reader is sent it."""
    lines, reading = [], False
    for line in (REPO / 'declarations/31-agent-conversations.identity-reads.sql').read_text(encoding='utf-8').splitlines():
        if line.startswith('-- read: '):
            reading = line == '-- read: ' + name
        elif reading and line.strip() and not line.lstrip().startswith('--'):
            lines.append(line)
    return '\n'.join(lines)


def read(capability, request, answer):
    """A read: prepare, the nested invocation answering `answer` at result, then the answer step."""
    prepared = sej(capability, capability + '.prepare', request, request)
    assert prepared['executionTarget'] == 'sql-database-reader'
    assert prepared['dispatchRequest']['dataSource'] == 'sfx-identity-database'
    assert prepared['dispatchRequest']['statement'] == declared(capability)
    return prepared, sej(capability, capability + '.answer', {**prepared, 'result': answer}, request)


@pytest.mark.parametrize('name', ['list-agent-conversations', 'read-agent-conversation', 'digest-agent-attachment'])
def test_each_identity_read_is_a_statement_that_needs_nothing_installed(name):
    statement = declared(name)
    assert statement.startswith('SET NOCOUNT ON;') and '@input' in statement
    words = statement.upper()
    for installs in ('CREATE ', 'ALTER ', 'GRANT ', 'DROP ', 'EXEC ', 'INSERT INTO EVIDENCE', 'UPDATE ', 'MERGE '):
        assert installs not in words, installs
    assert statement.rstrip().endswith('AS value;')


def turn_read(name):
    """The statement a `-- read: <name>` line opens in the turn's estate reads, as the reader is sent it."""
    lines, reading = [], False
    for line in (REPO / 'declarations/34-agent-turn.estate-reads.sql').read_text(encoding='utf-8').splitlines():
        if line.startswith('-- read: '):
            reading = line == '-- read: ' + name
        elif reading and line.strip() and not line.lstrip().startswith('--'):
            lines.append(line)
    return '\n'.join(lines)


# The estate as the pin read finds it: each capability it declares at the revision its current model selects.
PINS = {'resolve-equity-market-price-evidence-v2': {'revision': 3, 'digest': 'sha256:' + '5b' * 32},
        'generate-executive-financial-report': {'revision': 7, 'digest': 'sha256:' + '7e' * 32}}


def pinned(request):
    """What sql-database-reader answers the pin read: a pin for each ID the estate declares, and the carry as given."""
    return {'value': {'pins': [{'id': i, **PINS[i]} for i in sorted(set(request['ids'])) if i in PINS],
                      'carry': request['carry']}}


def run(capability, request, outcome, pins=pinned):
    """A two-step run command: the check, the fold of its zero or one invocations, each answered by outcome(element),
    where the command pins what its work names the estate's read of the pins, and the answer."""
    state = sej(capability, capability + '.check', request, request)
    fold = port(capability, capability + '-work.work')
    assert fold['kind'] == 'for-each' and fold['maximumIterations'] == 1 and fold['collectionValuePath'] == '/work'
    results = [{**element, 'result': outcome(element)} for element in state['work']]
    graph = document(capability)['graphSource']
    if not any(o['operationId'] == capability + '-work.pin' for a in graph['executionAuthorities'] for o in a['operations']):
        return state, sej(capability, capability + '-work.answer', results, state)
    pin = sej(capability, capability + '-work.pin', results, state)
    assert pin['executionTarget'] == 'sql-database-reader'
    assert pin['dispatchRequest']['dataSource'] == 'sfx-estate-database'
    assert pin['dispatchRequest']['statement'] == turn_read('pin-turn-objects')
    return state, sej(capability, capability + '-work.answer', {**pin, 'result': pins(pin['dispatchRequest']['input'])}, state)


PURSUIT = {
    'contractId': 'objective-pursuit.v1', 'objective': "What's MSFT market price today?", 'status': 'RETURNED',
    'pursuitDisposition': 'ANSWERED', 'objectiveFulfillment': 'FULFILLED',
    'verification': {'status': 'FULFILLED', 'successAuthority': 'OUTCOME_CONTRACT'},
    'capabilityId': 'resolve-equity-market-price-evidence-v2', 'childStatus': 'EQUITY_MARKET_PRICE_EVIDENCE_RESOLVED',
    'turns': [{'turn': 1, 'action': 'CALL', 'capability': 'resolve-equity-market-price-evidence-v2',
               'status': 'EQUITY_MARKET_PRICE_EVIDENCE_RESOLVED',
               'reason': 'Objective asks for MSFT market price; symbol MSFT is established from the request.'}],
    'invocationResult': {'result': {'contractId': 'equity-market-price-evidence.v1', 'payload': {
        'symbol': 'MSFT', 'currency': 'USD', 'observedPrice': 450, 'marketState': 'CLOSED'}}}}

REPORT = {
    **PURSUIT, 'objective': 'Generate a financial performance report for MCD', 'capabilityId':
        'generate-executive-financial-report', 'childStatus': 'GENERATED',
    'turns': [{'turn': 1, 'action': 'CALL', 'capability': 'generate-executive-financial-report',
               'status': 'GENERATED', 'reason': 'x' * 2500}],
    'invocationResult': {'result': {'contractId': 'executive-financial-report.v1', 'status': 'GENERATED', 'report': {
        'artifactId': '3ee26c70-8a57-4512-82f9-4cfc753daed4', 'name': 'MCD-executive-financial-report-2026-12-06.md',
        'contentDigest': 'sha256:' + '2c' * 32, 'action': 'MINTED'}, 'content': '# A report\n' * 4000}}}


def message(**more):
    return {'conversationId': None, 'messageId': 'b1a7c3d2-1111-4222-8333-944455556666',
            'text': "What's MSFT market price today?", 'attach': None, 'as': 'turn', 'about': None, **more}


def test_a_message_starts_a_conversation_named_by_its_message_and_works_its_turn_through_the_pursuit():
    state, occurrence = run('send-agent-message', message(), lambda element: PURSUIT)
    work = state['work'][0]
    assert work['executionTarget'] == 'request-capability-from-objective-v3'
    assert work['dispatchRequest'] == {'contractId': 'agent-objective-request.v1',
                                       'payload': {'objective': "What's MSFT market price today?"}}
    assert occurrence['status'] == 'KEPT' and occurrence['code'] is None
    assert occurrence['conversationId'] == 'b1a7c3d2-1111-4222-8333-944455556666'
    turn = occurrence['turn']
    assert turn['turnId'] == occurrence['messageId'] and turn['state'] == 'done'
    kinds = [(line['lineId'], line['kind']) for line in turn['lines']]
    assert kinds == [('call-0', 'did'), ('why-0', 'say'), ('result', 'say'), ('done', 'done')]
    assert turn['lines'][0]['words'] == 'Called resolve-equity-market-price-evidence-v2: EQUITY_MARKET_PRICE_EVIDENCE_RESOLVED'
    assert turn['lines'][0]['object'] == {'kind': 'capability', 'id': 'resolve-equity-market-price-evidence-v2',
                                          'revision': 3, 'digest': 'sha256:' + '5b' * 32}
    assert turn['lines'][-1]['object'] == turn['lines'][0]['object'], 'the answer names the same revision'
    assert turn['lines'][2]['words'] == 'currency USD · marketState CLOSED · observedPrice 450 · symbol MSFT'
    done = turn['lines'][-1]
    assert done['finish'] == {'changed': [], 'checked': ['The objective is FULFILLED, by OUTCOME_CONTRACT'], 'open': []}
    assert occurrence['pursuit'] == {'status': 'RETURNED', 'disposition': 'ANSWERED', 'fulfillment': 'FULFILLED',
                                     'capabilityId': 'resolve-equity-market-price-evidence-v2'}


def test_each_capability_a_turn_names_is_pinned_at_the_revision_the_estate_selects_and_one_it_does_not_declare_is_not():
    asked = []
    def pins(request):
        asked.append(request)
        return pinned(request)
    pursuit = {**PURSUIT, 'turns': [*PURSUIT['turns'], {'turn': 2, 'action': 'CALL', 'capability': 'not-declared-here',
                                                        'status': 'DONE'}]}
    _, occurrence = run('send-agent-message', message(), lambda element: pursuit, pins)
    assert asked[0]['ids'] == ['resolve-equity-market-price-evidence-v2', 'not-declared-here',
                               'resolve-equity-market-price-evidence-v2']
    objects = {line['lineId']: line['object'] for line in occurrence['turn']['lines'] if line['object']}
    assert objects['call-1'] == {'kind': 'capability', 'id': 'not-declared-here', 'revision': None, 'digest': None}
    assert objects['call-0']['revision'] == 3


def test_a_turn_whose_pins_cannot_be_read_keeps_its_lines_unpinned():
    _, occurrence = run('send-agent-message', message(), lambda element: PURSUIT,
                        lambda request: {'value': {'pins': None, 'carry': request['carry']}})
    assert occurrence['status'] == 'KEPT'
    assert occurrence['turn']['lines'][0]['object']['digest'] is None


def test_the_pin_read_is_a_statement_that_needs_nothing_installed():
    statement = turn_read('pin-turn-objects')
    assert statement.startswith('SET NOCOUNT ON;') and '@input' in statement and statement.rstrip().endswith('AS value;')
    words = statement.upper()
    for installs in ('CREATE ', 'ALTER ', 'GRANT ', 'DROP ', 'EXEC ', 'UPDATE ', 'MERGE ', 'DELETE '):
        assert installs not in words, installs


def test_a_report_is_shown_by_its_artifact_and_words_longer_than_a_line_stay_in_the_run():
    _, occurrence = run('send-agent-message', message(conversationId='c-7'), lambda element: REPORT)
    assert occurrence['conversationId'] == 'c-7'
    lines = occurrence['turn']['lines']
    assert [line['lineId'] for line in lines] == ['call-0', 'report', 'done']
    assert lines[1]['object'] == {'kind': 'artifact', 'id': '3ee26c70-8a57-4512-82f9-4cfc753daed4', 'revision': None,
                                  'digest': 'sha256:' + '2c' * 32}
    assert lines[2]['finish']['changed'] == ['Kept MCD-executive-financial-report-2026-12-06.md']


def test_a_pursuit_not_fulfilled_says_what_is_open():
    unmet = {**PURSUIT, 'objectiveFulfillment': 'NOT_FULFILLED', 'pursuitDisposition': 'DEVIATED',
             'verification': {'status': 'NOT_FULFILLED'}}
    _, occurrence = run('send-agent-message', message(), lambda element: unmet)
    done = occurrence['turn']['lines'][-1]
    assert done['words'].startswith('Not done (NOT_FULFILLED)')
    assert done['finish']['open'] == ['The objective is NOT_FULFILLED: DEVIATED']


@pytest.mark.parametrize('change, code', [
    ({'messageId': 'not an id'}, 'AGENT_MESSAGE_ID_INVALID'),
    ({'conversationId': ''}, 'AGENT_CONVERSATION_ID_INVALID'),
    ({'text': ''}, 'AGENT_MESSAGE_TEXT_INVALID'),
    ({'text': 'x' * 8001}, 'AGENT_MESSAGE_TEXT_INVALID'),
    ({'as': 'later'}, 'AGENT_MESSAGE_AS_INVALID'),
    ({'attach': {'name': 'a.txt', 'digest': 'md5:1'}}, 'AGENT_MESSAGE_ATTACHMENT_INVALID'),
    ({'about': 'line'}, 'AGENT_MESSAGE_ABOUT_INVALID'),
])
def test_a_message_that_does_not_hold_starts_no_pursuit_and_is_refused_as_a_value(change, code):
    state, occurrence = run('send-agent-message', message(**change), lambda element: pytest.fail('no pursuit'))
    assert state['work'] == [] and state['code'] == code
    assert occurrence['status'] == 'REFUSED' and occurrence['code'] == 'AGENT_MESSAGE_INVALID'
    assert occurrence['detail'] == code and occurrence['conversationId'] is None


def test_a_pursuit_that_answers_nothing_is_refused_with_its_message():
    _, occurrence = run('send-agent-message', message(), lambda element: None)
    assert occurrence['status'] == 'REFUSED' and occurrence['code'] == 'AGENT_TURN_UNANSWERED'


def test_a_pursuit_that_fails_keeps_the_message_and_ends_the_turn_saying_why():
    # Staging, run a432d65c-fb30-e332-8597-c4d4cb7802ae: the nested pursuit terminated with this result.
    failed = {'code': 'CELL_EXECUTION_FAILED', 'message': 'Lock request time out period exceeded.'}
    _, occurrence = run('send-agent-message', message(), lambda element: failed)
    assert occurrence['status'] == 'KEPT'
    [done] = occurrence['turn']['lines']
    assert done['kind'] == 'done' and done['object'] is None
    assert done['words'] == 'Not done: the objective pursuit failed: Lock request time out period exceeded.'
    assert done['finish'] == {'changed': [], 'checked': [], 'open': ['The objective pursuit failed: CELL_EXECUTION_FAILED']}
    assert occurrence['pursuit'] == {'status': None, 'disposition': None, 'fulfillment': None, 'capabilityId': None}


def test_a_pursuit_that_fails_without_words_says_its_code():
    _, occurrence = run('send-agent-message', message(), lambda element: {'code': 'CELL_EXECUTION_FAILED'})
    assert occurrence['turn']['lines'][-1]['words'] == 'Not done: the objective pursuit failed: CELL_EXECUTION_FAILED.'


def test_a_pursuit_that_calls_no_capability_says_so():
    unmet = {'contractId': 'objective-pursuit.v1', 'objective': 'Hello', 'status': 'RETURNED',
             'pursuitDisposition': 'NO_CAPABILITY', 'objectiveFulfillment': 'NOT_FULFILLED', 'turns': []}
    _, occurrence = run('send-agent-message', message(text='Hello'), lambda element: unmet)
    [done] = occurrence['turn']['lines']
    assert done['words'] == 'Not done (NOT_FULFILLED): no capability was called; the pursuit RETURNED.'
    assert done['finish']['open'] == ['The objective is NOT_FULFILLED: NO_CAPABILITY']


def kept_file(content=b'hello agent\n', **more):
    return {'name': 'notes.txt', 'digest': 'sha256:' + hashlib.sha256(content).hexdigest(), 'size': len(content),
            'mediaType': 'text/plain', 'content': base64.b64encode(content).decode(), **more}


def measured(element):
    """The digest-agent-attachment read, as the identity database answers it."""
    content = json.loads(json.dumps(element['dispatchRequest']['input']))['content']
    data = base64.b64decode(content)
    return {'value': json.dumps({'digest': 'sha256:' + hashlib.sha256(data).hexdigest(), 'size': len(data)})}


def test_a_file_is_kept_once_its_bytes_are_measured_to_be_the_file_it_names():
    state, occurrence = run('keep-agent-attachment', kept_file(), measured)
    assert state['work'][0]['dispatchRequest']['statement'] == declared('digest-agent-attachment')
    assert occurrence['status'] == 'KEPT' and occurrence['conversationId'] is None
    assert occurrence['digest'] == kept_file()['digest'] and occurrence['content'] == kept_file()['content']


def test_a_file_whose_bytes_are_another_file_is_not_kept():
    _, occurrence = run('keep-agent-attachment', kept_file(digest='sha256:' + '0' * 64), measured)
    assert occurrence['status'] == 'REFUSED' and occurrence['code'] == 'AGENT_ATTACHMENT_DIGEST_MISMATCH'


def test_a_file_larger_than_the_agent_keeps_is_refused_before_it_is_measured():
    state, occurrence = run('keep-agent-attachment', kept_file(size=524289), lambda element: pytest.fail('measured'))
    assert state['work'] == [] and occurrence['detail'] == 'AGENT_ATTACHMENT_TOO_LARGE'


@pytest.mark.parametrize('capability', ['arrange-agent-conversation', 'stop-agent-turn', 'resume-agent-turn',
                                        'withdraw-agent-message'])
def test_each_fixture_answers_its_expected_occurrence(capability):
    fixtures = DOCUMENTS[capability][1]
    assert fixtures
    for fixture in fixtures:
        assert sej(capability, capability + '.answer', fixture['input'], fixture['input']) == fixture['expected']


def occurrences(*sends):
    return {'conversationId': 'b1a7c3d2-1111-4222-8333-944455556666', 'title': "What's MSFT market price today?",
            'occurrences': list(sends)}


def sent(seconds=41.5):
    _, occurrence = run('send-agent-message', message(), lambda element: PURSUIT)
    return {'runId': RUN, 'capabilityId': 'send-agent-message', 'admittedAt': '2026-12-05T18:06:17.9773140Z',
            'completedAt': '2026-12-05T18:07:00.0251860Z', 'seconds': seconds, 'occurrence': occurrence}


def test_a_conversation_is_read_whole_each_line_resting_on_its_turns_run():
    prepared, conversation = read('read-agent-conversation', {'principalId': CALLER, 'conversationId': 'b1a7'},
                                  {'value': json.dumps(occurrences(sent()))})
    assert prepared['dispatchRequest']['input'] == {'principalId': CALLER, 'conversationId': 'b1a7'}
    assert conversation['contractId'] == 'agent-conversation.v1' and conversation['working'] is False
    turn = conversation['turns'][0]
    assert turn['startedAt'] == '2026-12-05T18:06:17.9773140Z' and turn['elapsed'] == 41.5
    assert turn['text'] == "What's MSFT market price today?" and turn['steers'] == [] and turn['stop'] is None
    assert {line['run'] for line in turn['lines']} == {RUN} and {line['at'] for line in turn['lines']} == {41.5}
    if os.environ.get('AGENT_SAMPLES'):
        # The answer as a sample, for holding to sfx-platform's live-circuit/circuit/agent/contracts.
        Path(os.environ['AGENT_SAMPLES'], 'agent-conversation.sample.json').write_text(
            json.dumps(conversation, indent=1), encoding='utf-8')


def test_a_conversation_the_caller_has_no_message_in_answers_not_found():
    _, conversation = read('read-agent-conversation', {'principalId': CALLER, 'conversationId': 'c-9'},
                           {'value': json.dumps({'conversationId': 'c-9', 'title': None, 'occurrences': []})})
    assert conversation['status'] == 'NOT_FOUND' and conversation['code'] == 'AGENT_CONVERSATION_NOT_FOUND'


def test_a_read_the_identity_database_does_not_answer_is_refused():
    _, conversation = read('read-agent-conversation', {'principalId': CALLER, 'conversationId': 'c-9'},
                           {'code': 'SQL_READ_FAILED'})
    assert conversation == {'code': 'AGENT_CONVERSATION_UNAVAILABLE', 'message': 'AGENT_CONVERSATION_UNAVAILABLE'}


def test_the_list_answers_the_callers_conversations_as_the_identity_database_reads_them():
    listed = {'conversations': [{'conversationId': 'b1a7', 'title': 'What is MSFT', 'project': None, 'pinned': False,
                                 'archived': False, 'working': False, 'updatedAt': '2026-12-05T18:07:00.0251860Z'}]}
    prepared, answer = read('list-agent-conversations', {'principalId': CALLER}, {'value': json.dumps(listed)})
    assert prepared['dispatchRequest']['input'] == {'principalId': CALLER, 'limit': 200}
    assert answer == {'contractId': 'agent-conversation-list.v1', **listed}
    _, refused = read('list-agent-conversations', {'principalId': CALLER}, {'value': 'not json'})
    assert refused['code'] == 'AGENT_CONVERSATIONS_UNAVAILABLE'


def test_the_reads_take_the_caller_from_the_request_never_from_what_the_caller_wrote():
    for capability in ('list-agent-conversations', 'read-agent-conversation'):
        operation = DOCUMENTS[capability][2]
        assert operation['input']['principalId'] == '$caller.principalId' and operation['callers'] == ['user']
    assert DOCUMENTS['read-agent-conversation'][2]['path'] == '/conversations/{conversationId}'


def test_the_written_catalog_is_the_generators():
    for capability, (capability_document, fixtures, *rest) in DOCUMENTS.items():
        folder = REPO / 'catalog/agent' / capability
        assert json.loads((folder / 'capability.json').read_text(encoding='utf-8')) == capability_document
        assert json.loads((folder / 'fixtures.json').read_text(encoding='utf-8')) == fixtures
        if rest:
            assert json.loads((folder / 'operation.json').read_text(encoding='utf-8')) == rest[0]
