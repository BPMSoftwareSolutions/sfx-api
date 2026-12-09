"""read-code-into-circuit (tools/agent_code.py, features/coding-agent-code.feature): each step's SEJ evaluated by SDA's
Python transformation evaluator in the order its graph declares, the estate database and the model answering as staging
answered them. The retained answers in evidence/read-code-into-circuit are staging's: sql-database-reader run
d77624ce-0b2d-d4ca-725a-42574957184a read earnings_quality.py (the sfx-website design's Python code scene) with the
declared read, and ask-model run bc679e4a-c5d7-4018-dd32-1097a25d8c12 read it on deepseek/deepseek-v4-pro, 2026-12-09.

    SDA=<scenario-driven-architecture checkout> python -m pytest tools/tests/test_agent_code.py

AGENT_SAMPLES=<folder> writes the occurrence there, to hold it and its program to the page's own contracts
(sfx-platform live-circuit/circuit/agent/contracts conversation.schema.json and program.schema.json).
"""
import base64
import copy
import gzip
import hashlib
import importlib.util
import json
import os
import re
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
code = built.agent_code
DOCUMENT = built.build()[code.CODE][0]
EVIDENCE = Path(__file__).resolve().parent / 'evidence' / 'read-code-into-circuit'
FILE = (EVIDENCE / 'earnings_quality.py').read_bytes()
DIGEST = 'sha256:' + hashlib.sha256(FILE).hexdigest()
RUN = 'bc679e4a-c5d7-4018-dd32-1097a25d8c12'
CALLER = '565de6d4-ebcd-408b-9359-04d21dc62183'


def retained(name):
    return json.loads(gzip.decompress((EVIDENCE / name).read_bytes()))['output']


READER = retained('sql-database-reader.json.gz')
MODEL = retained('ask-model.json.gz')


def port(step):
    graph = DOCUMENT['graphSource']
    binding = next(p for p in graph['interfaceAuthority']['portBindings'] if p['portId'] == f'{code.CODE}-{step}')
    return binding['configuration'].get('expression', binding['configuration'])


def sej(step, value, request):
    return evaluate(port(step), {'input': value, 'root': request})


def request(**more):
    return {'conversationId': None, 'messageId': 'm-read-1', 'text': 'Read this into a circuit.',
            'file': {'name': 'earnings_quality.py', 'digest': DIGEST, 'content': base64.b64encode(FILE).decode()},
            **more}


def invoked(dispatch, result):
    """What the generic capability invocation answers a step that dispatched to `dispatch`."""
    return {'executionTarget': dispatch['executionTarget'], 'disposition': 'RETURNED', 'result': result}


ECHO = 'SELECT @input AS value;'


def trail(req, reader=READER, models=(MODEL,)):
    """The whole command, each invocation answering as given: what each step sent, the occurrence as `answer`, and the
    model's answers left unasked. The estate database echoes what an echo sends it and answers a read as `reader`; the
    model gives its answers in turn."""
    asks = list(models)

    def answered(dispatch):
        if dispatch['executionTarget'] == 'ask-model':
            return invoked(dispatch, asks.pop(0))
        d = dispatch['dispatchRequest']
        if d['statement'] == ECHO:
            return invoked(dispatch, {'contractId': 'sql-database-reader-result.v1', 'status': 'READ',
                                      'value': json.dumps(d['input'])})
        return invoked(dispatch, reader)

    sent = {'check': sej('check', req, req)}
    for before, step in (('check', 'ask'), ('ask', 'again'), ('again', 'reask'), ('reask', 'answer')):
        sent[step] = sej(step, answered(sent[before]), req)
    return sent, asks


def read(req, reader=READER, model=MODEL):
    """The whole command with the model giving the same answer each time it is asked: the occurrence, and what the
    first two steps sent."""
    sent, _ = trail(req, reader, (model, model))
    return sent['check'], sent['ask'], sent['answer']


def unpacked(statement):
    z = statement.split("DECLARE @z varchar(max)='", 1)[1].split("'", 1)[0]
    return gzip.decompress(base64.b64decode(z)).decode('utf-16-le')


# The file read --------------------------------------------------------------------------------------------------------
def test_the_file_goes_to_the_estate_database_with_the_reading_s_rules_and_schema_and_no_request_value_in_its_sql():
    checked, _, _ = read(request())
    d = checked['dispatchRequest']
    assert checked['executionTarget'] == 'sql-database-reader'
    assert d['dataSource'] == 'sfx-estate-database' and d['resultColumn'] == 'value'
    assert d['input'] == {'fault': None, 'content': base64.b64encode(FILE).decode()}
    sql = unpacked(d['statement'])
    assert sql.startswith('DECLARE @rules nvarchar(max)=' + code.quoted(code.RULES) + ';')
    assert 'DECLARE @schema nvarchar(max)=' + code.quoted(json.dumps(code.SCHEMA, separators=(',', ':'))) + ';' in sql
    assert sql.endswith(code.minified(built.statement('read-code-file', built.CODE_READS)))
    assert d['statement'].endswith("EXEC sys.sp_executesql @s,N'@input nvarchar(max)',@input=@input;")
    # Read-only: it installs nothing, and writes only the table variables it declares.
    words = sql.upper()
    for installs in ('CREATE ', 'ALTER ', 'GRANT ', 'DROP ', 'TRUNCATE '):
        assert installs not in words, installs
    for write in re.finditer(r'\b(INSERT(?: INTO)?|DELETE(?: FROM)?|MERGE(?: INTO)?|UPDATE)\s+(\S+)', words):
        assert write.group(2).startswith('@') or write.group(0) == 'UPDATE SET', write.group(0)
    assert 'm-read-1' not in d['statement'] and DIGEST not in d['statement']


@pytest.mark.parametrize('change, fault', [
    ({'messageId': 'not an id!'}, 'AGENT_MESSAGE_ID_INVALID'),
    ({'conversationId': 7}, 'AGENT_CONVERSATION_ID_INVALID'),
    ({'text': ''}, 'AGENT_MESSAGE_TEXT_INVALID'),
    ({'file': {'name': 'notes.txt', 'digest': DIGEST, 'content': 'aGk='}}, 'AGENT_CODE_LANGUAGE_UNREAD'),
    ({'file': {'name': 'a/b.py', 'digest': DIGEST, 'content': 'aGk='}}, 'AGENT_CODE_FILE_INVALID'),
    ({'file': {'name': 'b.py', 'digest': 'sha256:XYZ', 'content': 'aGk='}}, 'AGENT_CODE_FILE_INVALID'),
    ({'file': {'name': 'b.py', 'digest': DIGEST, 'content': ''}}, 'AGENT_CODE_FILE_TOO_LARGE'),
    ({'file': None}, 'AGENT_CODE_FILE_INVALID'),
])
def test_a_request_that_does_not_hold_sends_its_fault_and_no_file_and_is_refused_with_it(change, fault):
    req = request(**change)
    reader = {'contractId': 'sql-database-reader-result.v1', 'status': 'READ', 'value': {'status': fault}}
    checked, asked, occurrence = read(req, reader)
    assert checked['dispatchRequest']['input'] == {'fault': fault, 'content': None}
    assert asked['executionTarget'] == 'sql-database-reader', 'no model is asked'
    assert occurrence['status'] == 'REFUSED' and occurrence['code'] == 'AGENT_CODE_INVALID'
    assert occurrence['detail'] == fault and occurrence['command'] == code.CODE


@pytest.mark.parametrize('found, refusal', [
    ({'status': 'NOT_BASE64'}, 'AGENT_CODE_NOT_BASE64'),
    ({'status': 'NOT_TEXT', 'digest': DIGEST, 'size': 3}, 'AGENT_CODE_NOT_TEXT'),
])
def test_a_file_the_estate_database_cannot_read_as_text_asks_no_model_and_is_refused_as_found(found, refusal):
    _, asked, occurrence = read(request(), {'status': 'READ', 'value': found})
    assert asked['executionTarget'] == 'sql-database-reader'
    assert occurrence['status'] == 'REFUSED' and occurrence['code'] == refusal
    assert occurrence['conversationId'] == 'm-read-1' and occurrence['messageId'] == 'm-read-1'


def test_a_file_whose_bytes_are_another_file_is_not_read():
    other = 'sha256:' + 'a' * 64
    req = request(file={'name': 'earnings_quality.py', 'digest': other, 'content': base64.b64encode(FILE).decode()})
    _, asked, occurrence = read(req)
    assert asked['executionTarget'] == 'sql-database-reader'
    assert occurrence['code'] == 'AGENT_CODE_DIGEST_MISMATCH'


# The reading ----------------------------------------------------------------------------------------------------------
def test_the_model_is_asked_with_the_numbered_code_and_the_candidates_under_the_rules_and_schema_the_read_answered():
    _, asked, _ = read(request())
    d = asked['dispatchRequest']
    found = READER['value']
    assert asked['executionTarget'] == 'ask-model'
    assert d['modelRole'] == code.CODE and d['modelProvider'] == code.MODEL_PROVIDER
    assert d['requestId'] == 'read-code-m-read-1'
    system, user = d['modelRequest']['interaction']['messages']
    assert system == {'role': 'system', 'content': found['rules']}
    assert user['role'] == 'user' and found['numbered'] in user['content'] and 'Read this into a circuit.' in user['content']
    assert all(c['capability'] in user['content'] for c in found['candidates'])
    assert d['modelRequest']['responsePolicy'] == {'format': 'json', 'maximumOutputTokens': 16000, 'temperature': 0,
                                                   'schema': found['schema']}
    # What the answer needs of the read comes back with the model's receipt.
    assert d['requestLineage'] == {'status': 'READ', 'digest': DIGEST, 'lineCount': 68, 'text': FILE.decode(),
                                   'candidates': found['candidates'], 'language': 'python'}


def kept():
    _, _, occurrence = read(request())
    assert occurrence['status'] == 'KEPT', occurrence
    return occurrence


def test_the_reading_is_kept_as_a_turn_of_a_new_conversation_named_by_its_message():
    o = kept()
    assert {k: o[k] for k in ('contractId', 'command', 'code', 'conversationId', 'messageId', 'text', 'attach', 'as')} == {
        'contractId': 'agent-occurrence.v1', 'command': code.CODE, 'code': None, 'conversationId': 'm-read-1',
        'messageId': 'm-read-1', 'text': 'Read this into a circuit.',
        'attach': {'name': 'earnings_quality.py', 'digest': DIGEST}, 'as': 'turn'}
    assert o['turn']['turnId'] == 'm-read-1' and o['turn']['state'] == 'done'
    assert read(request(conversationId='c-7'))[2]['conversationId'] == 'c-7'
    if os.environ.get('AGENT_SAMPLES'):
        Path(os.environ['AGENT_SAMPLES'], 'read-code-into-circuit.sample.json').write_text(
            json.dumps(o, indent=1, ensure_ascii=False), encoding='utf-8')


def test_the_program_is_the_file_read_each_call_bound_to_a_capability_weighed_for_it():
    P = kept()['program']
    reading = MODEL['normalizedResponse']['structuredValue']
    weighed = {c['capability'] for c in READER['value']['candidates']}
    assert P['contractId'] == 'agent-program.v1' and P['observed'] is None
    assert P['programId'] == reading['capability']['id'] == P['built']['cap']
    assert P['language'] == 'python' and P['file'] == {'name': 'earnings_quality.py', 'digest': DIGEST}
    assert P['code'] == FILE.decode() and P['entry']['name'] == reading['entry']['name']
    assert P['calls'] and all(c['capability'] in weighed for c in P['calls'])
    assert all(x['capability'] in weighed for c in P['calls'] for x in c['candidates'])
    assert P['examples'] and P['run'] == P['examples'][0]['id']
    # Each construct whose part is one the drawing names; this reading named one part "variant", with no outcome.
    named = [k['id'] for k in reading['constructs'] if re.fullmatch(code.PART, k['becomes']['part'])]
    assert [k['id'] for k in P['constructs']] == named and len(named) == len(reading['constructs']) - 1


def test_the_circuit_composes_each_call_s_request_invokes_it_and_works_each_value_out_in_the_file_s_order():
    P = kept()['program']
    reading = MODEL['normalizedResponse']['structuredValue']
    circuit = P['built']['revisions']['1']['circuit']
    names = [o['name'] for o in circuit['operations']]
    order = []
    for s in reading['steps']:
        order += [s['id'] + '-request', s['id']] if s['kind'] == 'call' else [s['id']]
    assert names == order
    for o in circuit['operations']:
        if o['kind'] == 'invocation':
            assert o['configuration'] == code.INVOKED and o['request'] == o['name'] + '-request'
    assert [s['id'] for s in circuit['slots']] == [o['slot'] for o in circuit['operations']]
    assert {p['id'] for p in circuit['providers']} == {code.PLATFORM, *(c['capability'] for c in P['calls'])}
    assert [f['name'] for f in circuit['given']['fields']] == [g['name'] for g in reading['given']]
    assert [v['id'] for v in circuit['then']['variants']] == [o['id'] for o in reading['outcomes']]
    assert set(P['revisions'][0]['sej']) == {n for n in names if not any(
        o['name'] == n and o['kind'] == 'invocation' for o in circuit['operations'])}


def test_the_turn_tells_the_reading_each_line_about_the_program_naming_its_part():
    o = kept()
    lines = o['turn']['lines']
    assert [l['lineId'] for l in lines[:3]] == ['plan', 'read', 'mapped'] and lines[-1]['kind'] == 'done'
    assert {l['at'] for l in lines} == {0} and {l['run'] for l in lines} == {None}
    about = [l['object'] for l in lines if l['object']] + [m['object'] for l in lines for m in l.get('members', [])]
    assert {a['kind'] for a in about} == {'code', 'construct', 'call', 'sej', 'blueprint', 'built'}
    assert all(a['id'] == o['program']['programId'] and a['digest'] == DIGEST and a['program'] is None for a in about)
    assert len(lines[2]['members']) == len(o['program']['constructs'])
    assert lines[-1]['finish']['open'] == ['Run the code and the circuit on the same examples.']


def test_a_call_bound_to_a_capability_not_weighed_is_left_out_with_its_step_and_a_reading_left_without_one_refused():
    model = copy.deepcopy(MODEL)
    for c in model['normalizedResponse']['structuredValue']['calls']:
        c['capability'] = 'a-capability-nobody-weighed'
    _, _, occurrence = read(request(), model=model)
    assert occurrence['status'] == 'REFUSED' and occurrence['code'] == 'AGENT_CODE_UNREAD'
    assert occurrence['detail'] == 'READING_INCOMPLETE'


def test_a_construct_the_reading_gets_wrong_is_left_out_never_guessed():
    model = copy.deepcopy(MODEL)
    constructs = model['normalizedResponse']['structuredValue']['constructs']
    before = len(kept()['program']['constructs'])
    constructs[0]['lines'] = [0, 3]
    constructs[1]['kind'] = 'vibe'
    constructs[2]['becomes'] = {'part': 'operation:x', 'step': None}
    P = read(request(), model=model)[2]['program']
    assert len(P['constructs']) == before - 2
    assert P['constructs'][0]['id'] == constructs[2]['id'] and P['constructs'][0]['becomes'] == {'part': 'operation:x'}


@pytest.mark.parametrize('disposition', ['PROVIDER_REQUEST_REJECTED', 'MODEL_RESPONSE_NOT_PARSED'])
def test_a_model_that_gives_no_reading_is_refused_saying_why(disposition):
    _, _, occurrence = read(request(), model={'disposition': disposition, 'normalizedResponse': {'format': 'text'}})
    assert occurrence['status'] == 'REFUSED' and occurrence['code'] == 'AGENT_CODE_UNREAD'
    assert occurrence['detail'] == disposition


# Asked again ----------------------------------------------------------------------------------------------------------
# Staging run 422ebce1 (2026-12-09): ask-model's normalize step failed after the provider answered, and its result
# carried no disposition. The same file read again was kept (runs 63b79616 and 2a764770).
FAILED = [None, {'disposition': 'RESPONSE_FORMAT_NOT_SATISFIED', 'normalizedResponse': {'format': 'text'}},
          {'disposition': 'MODEL_RESPONSE_OBTAINED', 'normalizedResponse': {'format': 'json', 'structuredValue': 'no'}}]


def test_a_reading_the_model_gave_is_kept_without_asking_the_model_or_reading_the_file_again():
    sent, left = trail(request(), models=(MODEL, MODEL))
    assert left == [MODEL], 'the model is asked once'
    for step in ('again', 'reask'):
        assert sent[step]['executionTarget'] == 'sql-database-reader'
        assert sent[step]['dispatchRequest']['statement'] == ECHO, step
    assert sent['answer'] == kept()


@pytest.mark.parametrize('failed', FAILED)
def test_a_model_that_gives_no_reading_is_asked_once_more_with_the_file_read_again(failed):
    sent, left = trail(request(), models=(failed, MODEL))
    assert left == []
    assert sent['again'] == sent['check'], 'the file goes to the estate database again'
    again, first = sent['reask']['dispatchRequest'], sent['ask']['dispatchRequest']
    assert sent['reask']['executionTarget'] == 'ask-model'
    assert again['requestId'] == 'read-code-m-read-1-again'
    assert {k: v for k, v in again.items() if k != 'requestId'} == {k: v for k, v in first.items() if k != 'requestId'}
    assert sent['answer'] == kept()


@pytest.mark.parametrize('second, detail', [
    (None, 'MODEL_RESPONSE_UNREAD'),
    ({'disposition': 'PROVIDER_UNAVAILABLE', 'normalizedResponse': {'format': 'text'}}, 'PROVIDER_UNAVAILABLE'),
])
def test_a_model_that_gives_no_reading_twice_is_refused_saying_why_the_second_time(second, detail):
    sent, left = trail(request(), models=(FAILED[1], second, MODEL))
    assert left == [MODEL], 'the model is asked twice, never a third time'
    assert sent['answer']['status'] == 'REFUSED' and sent['answer']['code'] == 'AGENT_CODE_UNREAD'
    assert sent['answer']['detail'] == detail


@pytest.mark.parametrize('req, reader, refusal', [
    (request(messageId='not an id!'), {'status': 'READ', 'value': {'status': 'AGENT_MESSAGE_ID_INVALID'}},
     'AGENT_CODE_INVALID'),
    (request(), {'status': 'READ', 'value': {'status': 'NOT_TEXT', 'digest': DIGEST, 'size': 3}}, 'AGENT_CODE_NOT_TEXT'),
    (request(file={'name': 'earnings_quality.py', 'digest': 'sha256:' + 'a' * 64,
                   'content': base64.b64encode(FILE).decode()}), READER, 'AGENT_CODE_DIGEST_MISMATCH'),
])
def test_a_file_not_read_is_answered_as_found_and_never_sent_to_the_model(req, reader, refusal):
    sent, left = trail(req, reader, models=(MODEL,))
    assert left == [MODEL]
    for step in ('ask', 'again', 'reask'):
        assert sent[step]['executionTarget'] == 'sql-database-reader'
        assert sent[step]['dispatchRequest']['statement'] == ECHO, step
    assert sent['answer']['status'] == 'REFUSED' and sent['answer']['code'] == refusal


# The conversation -----------------------------------------------------------------------------------------------------
def test_the_conversation_read_folds_the_reading_as_a_turn_each_program_line_naming_the_run_it_rests_on():
    o = kept()
    stored = {k: v for k, v in o.items() if k != 'program'}       # the identity read leaves the program in its run
    answer = {'value': json.dumps({'conversationId': 'm-read-1', 'title': 'Read this into a circuit.', 'occurrences': [{
        'runId': RUN, 'capabilityId': code.CODE, 'admittedAt': '2026-12-09T15:00:00.0000000Z',
        'completedAt': '2026-12-09T15:00:58.0000000Z', 'seconds': 58.0, 'occurrence': stored}]})}
    graph = built.build()['read-agent-conversation'][0]['graphSource']
    binding = {p['portId']: p['configuration'].get('expression') for p in graph['interfaceAuthority']['portBindings']}
    req = {'principalId': CALLER, 'conversationId': 'm-read-1'}
    conversation = evaluate(binding['read-agent-conversation-answer'],
                            {'input': {'executionTarget': 'sql-database-reader', 'result': answer}, 'root': req})
    turn, = conversation['turns']
    assert turn['turnId'] == 'm-read-1' and turn['attach'] == o['attach'] and turn['elapsed'] == 58.0
    assert {l['run'] for l in turn['lines']} == {RUN}
    for l in turn['lines']:
        if l['object']:
            assert l['object']['program'] == RUN, l['lineId']
        for m in l.get('members', []):
            assert m['object']['program'] == RUN
    assert turn['lines'][0]['object'] is None
