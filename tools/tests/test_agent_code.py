"""read-code-into-circuit and name-source-reading (tools/agent_code.py, features/coding-agent-code.feature): each step's
SEJ evaluated by SDA's Python transformation evaluator in the order its graph declares, the estate database, the
file's parser and the model answering as staging answered them (sfx-platform docs/sla/authoring-sla.md, Source into
declarations, SRC-01 to SRC-07). The retained answers in evidence/read-code-into-circuit are staging's, each file
naming its run: earnings_quality.py (the sfx-website design's Python code scene) read by read-code-file, parsed by
parse-python-syntax, observed by observe-source and named by the model through name-source-reading.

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
DOCUMENTS = built.build()
EVIDENCE = Path(__file__).resolve().parent / 'evidence' / 'read-code-into-circuit'
FILE = (EVIDENCE / 'earnings_quality.py').read_bytes()
DIGEST = 'sha256:' + hashlib.sha256(FILE).hexdigest()
CALLER = '565de6d4-ebcd-408b-9359-04d21dc62183'
QUESTIONS = json.loads((REPO / 'declarations/source-reading/source-reading-questions.v1.json').read_text('utf-8'))


def retained(name):
    return json.loads(gzip.decompress((EVIDENCE / name).read_bytes()))


READ = retained('read-code-file.json.gz')['output']
TREE = retained('parse-python-syntax.json.gz')['output']
OBSERVED = retained('observe-source.json.gz')['output']
MODEL = retained('ask-model.json.gz')
RUN = MODEL['run']
MODEL = MODEL['output']
FOUND = json.loads(OBSERVED['value']) if isinstance(OBSERVED['value'], str) else OBSERVED['value']


def port(command, step):
    graph = DOCUMENTS[command][0]['graphSource']
    binding = next(p for p in graph['interfaceAuthority']['portBindings'] if p['portId'] == f'{command}-{step}')
    return binding['configuration'].get('expression', binding['configuration'])


def sej(command, step, value, root):
    return evaluate(port(command, step), {'input': value, 'root': root})


def request(**more):
    return {'conversationId': None, 'messageId': 'm-read-1', 'text': 'Read this into a circuit.',
            'file': {'name': 'earnings_quality.py', 'digest': DIGEST, 'content': base64.b64encode(FILE).decode()},
            **more}


def invoked(dispatch, result):
    """What the generic capability invocation answers a step that dispatched to `dispatch`."""
    return {'executionTarget': dispatch['executionTarget'], 'disposition': 'TERMINATED', 'result': result}


def echoed(dispatch):
    return {'contractId': 'sql-database-reader-result.v1', 'status': 'READ',
            'value': json.dumps(dispatch['dispatchRequest']['input'])}


def trail(req, read=READ, tree=TREE, observed=OBSERVED, model=MODEL):
    """The whole command, each invocation answering as given, name-source-reading's own steps evaluated in turn:
    what each step sent, and the occurrence as `answer`. The estate database echoes what an echo sends it."""
    C, N = code.CODE, code.NAMING
    sent = {'check': sej(C, 'check', req, req)}
    reader = lambda d, answer: echoed(d) if d['dispatchRequest']['statement'] == code.ECHO else answer
    sent['parse'] = sej(C, 'parse', invoked(sent['check'], reader(sent['check'], read)), req)
    parsed = (echoed(sent['parse']) if sent['parse']['executionTarget'] == 'sql-database-reader' else tree)
    sent['observe'] = sej(C, 'observe', invoked(sent['parse'], parsed), req)
    sent['name'] = sej(C, 'name', invoked(sent['observe'], reader(sent['observe'], observed)), req)
    if sent['name']['executionTarget'] == N:
        inner = sent['name']['dispatchRequest']
        sent['ask'] = sej(N, 'ask', inner, inner)
        replied = model if sent['ask']['executionTarget'] == 'ask-model' else echoed(sent['ask'])
        sent['named'] = sej(N, 'answer', invoked(sent['ask'], replied), inner)
        answered = sent['named']
    else:
        answered = echoed(sent['name'])
    sent['answer'] = sej(C, 'answer', invoked(sent['name'], answered), req)
    return sent


def unpacked(statement):
    z = statement.split("DECLARE @z varchar(max)='", 1)[1].split("'", 1)[0]
    return gzip.decompress(base64.b64decode(z)).decode('utf-16-le')


def read_only(sql):
    """Installs nothing; writes only the table variables and temporary tables it declares."""
    words = sql.upper()
    for installs in ('ALTER ', 'GRANT ', 'EXEC(', 'CREATE PROC', 'CREATE TABLE MODEL', 'CREATE TABLE SOURCE'):
        assert installs not in words, installs
    for create in re.finditer(r'\bCREATE\s+(\w+)\s+(\S+)(?:\s+ON\s+(\S+))?', words):
        assert (create.group(1) == 'TABLE' and create.group(2).startswith('#')) or (
            create.group(1) == 'INDEX' and (create.group(3) or '').startswith('#')), create.group(0)
    for emptied in re.finditer(r'\bTRUNCATE\s+TABLE\s+(\S+)', words):
        assert emptied.group(1).startswith('#'), emptied.group(0)
    assert len(re.findall(r'\bTRUNCATE\b', words)) == len(re.findall(r'\bTRUNCATE\s+TABLE\s+#', words))
    for write in re.finditer(r'\b(INSERT(?: INTO)?|DELETE(?: FROM)?|MERGE(?: INTO)?|UPDATE)\s+(\S+)', words):
        target = write.group(2)
        if target[0] in '@#' or write.group(0) == 'UPDATE SET':
            continue
        # UPDATE <alias> SET ... FROM ...: the alias names a temporary table or table variable of its own FROM clause,
        # or a common table expression the statement opens with over its own temporary tables.
        statement = words[write.start():words.find(';', write.start())]
        opened = words[words.rfind(';', 0, write.start()) + 1:write.start()]
        assert re.search(r'[#@]\w+\s+(?:AS\s+)?' + re.escape(target) + r'\b', statement) or (
            re.search(r'\b' + re.escape(target) + r'\s+AS\s*\(', opened) and re.search(r'\bFROM\s*[#@]', opened)
            and not re.search(r'\bFROM\s+(?:MODEL|SOURCE|DBO)\.', opened)), write.group(0)


# The file read ------------------------------------------------------------------------------------------------------
def test_the_file_goes_to_the_estate_database_with_its_name_and_language_and_no_request_value_in_its_sql():
    d = trail(request())['check']['dispatchRequest']
    assert d['dataSource'] == 'sfx-estate-database' and d['resultColumn'] == 'value'
    assert d['input'] == {'fault': None, 'content': base64.b64encode(FILE).decode(), 'name': 'earnings_quality.py',
                          'language': 'python'}
    sql = unpacked(d['statement'])
    assert sql == code.minified(built.statement('read-code-file', built.CODE_READS))
    assert d['statement'].endswith("EXEC sys.sp_executesql @s,N'@input nvarchar(max)',@input=@input;")
    read_only(sql)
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
    sent = trail(request(**change), read={'status': 'READ', 'value': {'status': fault}})
    assert sent['check']['dispatchRequest']['input'] == {'fault': fault, 'content': None, 'name': None, 'language': None}
    for step in ('parse', 'observe', 'name'):
        assert sent[step]['dispatchRequest']['statement'] == code.ECHO, 'nothing is parsed, observed or named'
    occurrence = sent['answer']
    assert occurrence['status'] == 'REFUSED' and occurrence['code'] == 'AGENT_CODE_INVALID'
    assert occurrence['detail'] == fault and occurrence['command'] == code.CODE


@pytest.mark.parametrize('found, refusal', [
    ({'status': 'NOT_BASE64'}, 'AGENT_CODE_NOT_BASE64'),
    ({'status': 'NOT_TEXT', 'digest': DIGEST, 'size': 3}, 'AGENT_CODE_NOT_TEXT'),
    ({'status': 'MAPPINGS_NOT_DECLARED', 'language': 'csharp', 'mappings': 'csharp-syntax-mappings.v1'},
     'AGENT_CODE_MAPPINGS_NOT_DECLARED'),
])
def test_a_file_not_read_as_text_in_a_language_with_mappings_is_never_parsed_and_is_refused_as_found(found, refusal):
    sent = trail(request(), read={'status': 'READ', 'value': found})
    assert sent['parse']['dispatchRequest']['statement'] == code.ECHO
    assert sent['answer']['status'] == 'REFUSED' and sent['answer']['code'] == refusal
    assert sent['answer']['conversationId'] == 'm-read-1' and sent['answer']['messageId'] == 'm-read-1'


def test_a_file_whose_bytes_are_another_file_is_not_parsed():
    other = 'sha256:' + 'a' * 64
    sent = trail(request(file={'name': 'earnings_quality.py', 'digest': other,
                               'content': base64.b64encode(FILE).decode()}))
    assert sent['parse']['dispatchRequest']['statement'] == code.ECHO
    assert sent['answer']['code'] == 'AGENT_CODE_DIGEST_MISMATCH'


# Parsed in its own language (SRC-01) ----------------------------------------------------------------------------------
def test_the_text_goes_to_the_parser_its_language_s_authority_declares_with_what_the_authority_says_of_its_kind():
    sent = trail(request())['parse']
    found = json.loads(READ['value']) if isinstance(READ['value'], str) else READ['value']
    assert sent['executionTarget'] == found['parser']['capability'] == 'parse-python-syntax'
    assert sent['executionScenario'] == 'parse-python-syntax' and sent['inputType'] == 'json'
    assert sent['dispatchRequest'] == {'name': 'earnings_quality.py', 'source': FILE.decode(), **found['parser']['request']}
    # A parser its authority tells the file's kind is told it; the Node authority names scriptKind.
    node = {'status': 'READ', 'digest': DIGEST, 'text': 'x', 'parser': {'capability': 'parse-node-syntax',
                                                                         'request': {'scriptKind': 3}}}
    nodes = trail(request(), read={'status': 'READ', 'value': node})['parse']
    assert nodes['executionTarget'] == 'parse-node-syntax'
    assert nodes['dispatchRequest'] == {'name': 'earnings_quality.py', 'source': 'x', 'scriptKind': 3}


# Derived by its language's mechanics (SRC-02, SRC-03) -----------------------------------------------------------------
def test_the_tree_goes_with_the_file_to_the_one_derivation_every_language_shares():
    sent = trail(request())['observe']
    d = sent['dispatchRequest']
    assert sent['executionTarget'] == 'sql-database-reader' and d['dataSource'] == 'sfx-estate-database'
    # The parser answers source-syntax.v1; only its tree goes on.
    assert TREE['contractId'] == 'source-syntax.v1'
    assert d['input'] == {'language': 'python', 'name': 'earnings_quality.py', 'digest': DIGEST,
                          'content': base64.b64encode(FILE).decode(), 'syntax': TREE['tree']}
    sql = unpacked(d['statement'])
    assert sql == code.minified(built.statement('observe-source', built.CODE_READS))
    read_only(sql)
    # Nothing in it knows a language: each language is its authority's, read from the estate. No literal names a
    # language or one of its node types, or is one of its tokens: comment marks, receiver names, module prefixes and
    # separators, constant words.
    literals = {l.lower() for l in re.findall(r"N?'((?:[^']|'')*)'", sql)}
    for language in ('python', 'node', 'nodejs', 'javascript', 'typescript', 'csharp'):
        assert language not in literals, language
    for node_type in ('functiondef', 'arrowfunction', 'callexpression', 'importfrom', 'stringliteral', 'constant'):
        assert not any(re.search(r'\b' + node_type + r'\b', l) for l in literals), node_type
    for token in ('//', '/*', '*/', '#!', 'this', 'self', 'cls', 'super', 'node:', './', '../', 'true', 'false',
                  'none', 'null', '`', "''"):
        assert token not in literals, token


def test_the_reading_goes_to_be_named_without_its_tree():
    sent = trail(request())['name']
    assert sent['executionTarget'] == code.NAMING
    d = sent['dispatchRequest']
    assert set(d) == {'observation', 'asked', 'modelRole', 'requestId'}
    assert d['asked'] == 'Read this into a circuit.' and d['modelRole'] == code.CODE
    assert d['requestId'] == 'read-code-m-read-1'
    assert set(d['observation']) == set(code.CARRIED) and d['observation']['reading'] == FOUND['reading']
    assert d['observation']['questions'] == QUESTIONS


# Only words are asked (SRC-05) ----------------------------------------------------------------------------------------
def test_the_model_is_asked_the_declared_questions_with_the_numbered_code_and_the_ids_the_reading_gives():
    asked = trail(request())['ask']
    d = asked['dispatchRequest']
    assert asked['executionTarget'] == 'ask-model'
    assert d['modelRole'] == code.CODE and d['modelProvider'] == code.MODEL_PROVIDER
    assert d['requestId'] == 'read-code-m-read-1'
    system, user = d['modelRequest']['interaction']['messages']
    assert system == {'role': 'system', 'content': QUESTIONS['rules']}
    assert FOUND['numbered'] in user['content'] and 'Read this into a circuit.' in user['content']
    for k in FOUND['reading']['constructs'] + FOUND['reading']['steps'] + FOUND['reading']['outcomes']:
        assert f'"id":"{k["id"]}"' in user['content'], k['id']
    assert d['modelRequest']['responsePolicy'] == {'format': 'json', 'maximumOutputTokens': 8000, 'temperature': 0,
                                                   'schema': QUESTIONS['schema']}


def test_a_reading_with_no_questions_declared_asks_no_model_and_is_named_with_its_own_words():
    observed = json.loads(json.dumps(FOUND))
    observed['questions'] = None
    sent = trail(request(), observed={'status': 'READ', 'value': observed})
    assert sent['ask']['executionTarget'] == 'sql-database-reader'
    assert sent['named']['words'] == {} and sent['named']['unanswered'] == 'QUESTIONS_NOT_DECLARED'
    assert sent['answer']['status'] == 'KEPT'
    assert sent['answer']['program']['provenance']['inferred'] is None


# The program --------------------------------------------------------------------------------------------------------
def kept(**more):
    occurrence = trail(request(), **more)['answer']
    assert occurrence['status'] == 'KEPT', occurrence
    return occurrence


def test_the_reading_is_kept_as_a_turn_of_a_new_conversation_named_by_its_message():
    o = kept()
    assert {k: o[k] for k in ('contractId', 'command', 'code', 'conversationId', 'messageId', 'text', 'attach', 'as')} == {
        'contractId': 'agent-occurrence.v1', 'command': code.CODE, 'code': None, 'conversationId': 'm-read-1',
        'messageId': 'm-read-1', 'text': 'Read this into a circuit.',
        'attach': {'name': 'earnings_quality.py', 'digest': DIGEST}, 'as': 'turn'}
    assert o['turn']['turnId'] == 'm-read-1' and o['turn']['state'] == 'done'
    assert trail(request(conversationId='c-7'))['answer']['conversationId'] == 'c-7'
    if os.environ.get('AGENT_SAMPLES'):
        Path(os.environ['AGENT_SAMPLES'], 'read-code-into-circuit.sample.json').write_text(
            json.dumps(o, indent=1, ensure_ascii=False), encoding='utf-8')


def test_every_structural_element_of_the_program_is_the_derivation_s_with_its_provenance():
    P = kept()['program']
    D = FOUND['reading']
    assert P['contractId'] == 'agent-program.v1' and P['observed'] is None
    assert P['programId'] == D['capability']['id'] == P['built']['cap']
    assert P['language'] == 'python' and P['file'] == {'name': 'earnings_quality.py', 'digest': DIGEST}
    assert P['code'] == FILE.decode() and P['entry']['name'] == D['entry']['name']
    assert [k['id'] for k in P['constructs']] == [k['id'] for k in D['constructs']]
    for k, d in zip(P['constructs'], D['constructs']):
        assert {x: k[x] for x in ('lines', 'text', 'kind', 'becomes')} == {x: d[x] for x in ('lines', 'text', 'kind', 'becomes')}
        assert k['provenance']['how'] == 'derived' and k['provenance']['by'] == d['provenance']['by']
    assert [(c['step'], c['capability'], c['binding']) for c in P['calls']] == [
        (c['step'], c['capability'], c['binding']) for c in D['calls']]
    circuit = P['built']['revisions']['1']['circuit']
    assert [f['name'] for f in circuit['given']['fields']] == [g['name'] for g in D['given']]
    assert [v['id'] for v in circuit['then']['variants']] == [o['id'] for o in D['outcomes']]
    assert P['provenance']['derived'] == {'parser': FOUND['parser']['revision'], 'mappings': FOUND['mappings']['id'],
                                          'version': FOUND['mappings']['version'], 'digest': FOUND['mappings']['digest']}


def test_a_reading_that_derives_no_program_declares_nothing():
    # Read before the derivation wrote a program (authoring SLA SRC-04): the program carries no declaration at all.
    assert 'program' not in FOUND['reading']
    assert 'declares' not in kept()['program']


def test_the_model_s_words_replace_only_the_derived_words_under_the_ids_it_answers_about():
    P = kept()['program']
    words = MODEL['normalizedResponse']['structuredValue']
    D = FOUND['reading']
    assert P['title'] == words['capability']['title']
    assert P['specification']['capability']['promise'] == words['capability']['promise']
    for k in P['constructs']:
        inferred = k['id'] in words.get('constructs', {})
        assert k['provenance']['words'] == ('inferred' if inferred else 'derived')
        assert k['says'] == (words['constructs'][k['id']] if inferred else next(
            d['says'] for d in D['constructs'] if d['id'] == k['id']))
    say = {o['outcome']: o['say'] for o in P['specification']['experience']['outcomes']}
    assert say == {o['id']: words['outcomes'].get(o['id'], o['say']) for o in D['outcomes']}
    assert P['provenance']['inferred'] == {'questions': 'source-reading-questions.v1', 'version': QUESTIONS['authorityVersion'],
                                           'modelRole': code.CODE, 'modelProvider': code.MODEL_PROVIDER,
                                           'requestId': 'read-code-m-read-1'}


def test_a_model_answer_that_names_what_the_reading_does_not_hold_changes_nothing_of_its_structure():
    model = copy.deepcopy(MODEL)
    words = model['normalizedResponse']['structuredValue']
    words['steps']['a-step-nobody-derived'] = 'Calls the moon.'
    words['outcomes']['MADE_UP'] = 'Something the code never says.'
    words['given']['invented'] = 'A value the code is never given.'
    words['examples'] = [{'id': 'odd', 'label': 'An argument the entry does not take', 'args': {'nope': 1}}]
    P = kept(model=model)['program']
    before = kept()['program']
    assert P['calls'] == before['calls'] and P['constructs'] == before['constructs']
    circuit, was = (x['built']['revisions']['1']['circuit'] for x in (P, before))
    assert circuit['operations'] == was['operations'] and circuit['given'] == was['given']
    assert circuit['then']['variants'] == was['then']['variants']
    assert P['examples'] == [] and P['run'] is None


@pytest.mark.parametrize('failed', [
    None, {'disposition': 'RESPONSE_FORMAT_NOT_SATISFIED', 'normalizedResponse': {'format': 'text'}},
    {'disposition': 'MODEL_RESPONSE_OBTAINED', 'normalizedResponse': {'format': 'json', 'structuredValue': 'no'}}])
def test_a_model_that_gives_no_words_leaves_the_reading_with_its_derived_words_and_says_why(failed):
    o = kept(model=failed)
    P = o['program']
    D = FOUND['reading']
    assert [k['says'] for k in P['constructs']] == [k['says'] for k in D['constructs']]
    assert P['title'] == D['entry']['name'] and P['examples'] == [] and P['run'] is None
    assert P['provenance']['inferred'] is None
    assert P['provenance']['unanswered'] == ((failed or {}).get('disposition') or 'MODEL_RESPONSE_UNREAD')


@pytest.mark.parametrize('status', ['MAPPINGS_NOT_DECLARED', 'TEXT_UNREAD', 'SYNTAX_UNREAD'])
def test_a_file_the_derivation_cannot_read_is_never_named_and_is_refused_as_found(status):
    sent = trail(request(), observed={'status': 'READ', 'value': {'status': status, 'language': 'python'}})
    assert sent['name']['dispatchRequest']['statement'] == code.ECHO
    assert sent['answer']['status'] == 'REFUSED' and sent['answer']['code'] == 'AGENT_CODE_' + status


def test_the_turn_tells_the_reading_each_line_about_the_program_naming_its_part():
    o = kept()
    lines = o['turn']['lines']
    assert [l['lineId'] for l in lines[:3]] == ['plan', 'read', 'mapped'] and lines[-1]['kind'] == 'done'
    assert {l['at'] for l in lines} == {0} and {l['run'] for l in lines} == {None}
    about = [l['object'] for l in lines if l['object']] + [m['object'] for l in lines for m in l.get('members', [])]
    assert {a['kind'] for a in about} == {'code', 'construct', 'call', 'blueprint', 'built'}
    assert all(a['id'] == o['program']['programId'] and a['digest'] == DIGEST and a['program'] is None for a in about)
    assert len(lines[2]['members']) == len(o['program']['constructs'])
    declared = {c['capability'] for c in o['program']['calls'] if c['binding']['status'] == 'DECLARE'}
    assert lines[-1]['finish']['open'][-1] == 'Run the code and the circuit on the same examples.'
    assert (f'Declare the {len(declared)} dependencies' in lines[-1]['finish']['open'][0]) == bool(declared)


# The conversation -----------------------------------------------------------------------------------------------------
def test_the_conversation_read_folds_the_reading_as_a_turn_each_program_line_naming_the_run_it_rests_on():
    o = kept()
    stored = {k: v for k, v in o.items() if k != 'program'}       # the identity read leaves the program in its run
    answer = {'value': json.dumps({'conversationId': 'm-read-1', 'title': 'Read this into a circuit.', 'occurrences': [{
        'runId': RUN, 'capabilityId': code.CODE, 'admittedAt': '2026-12-10T03:00:00.0000000Z',
        'completedAt': '2026-12-10T03:00:58.0000000Z', 'seconds': 58.0, 'occurrence': stored}]})}
    graph = DOCUMENTS['read-agent-conversation'][0]['graphSource']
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
