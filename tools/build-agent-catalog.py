"""The coding agent's commands as host catalog capabilities (features/coding-agent-conversations.feature).

sfx-platform's coding agent (`/circuit/agent`, docs/request-coding-agent-backends-2026-12-08.md there) calls the
commands the sfx-website design coding-agent names. A conversation lives in the identity database as the caller's own
retained runs of these commands: each run command answers one occurrence, agent-occurrence.v1, which the host stores
with the run's completion (evidence.run_completion.output_json) under the principal who admitted it. The reads fold a
caller's occurrences back with the statements in declarations/31-agent-conversations.identity-reads.sql, sent through
the declared sql-database-reader, so a caller reads only their own. Nothing is installed in the database.

    python tools/build-agent-catalog.py

writes catalog/agent/<capability>/{capability.json, fixtures.json[, operation.json]}. Reads carry an operation;
run commands are admitted through POST /sfx/v1/runs and carry none.
"""
import base64
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog_declarations import (  # noqa: E402
    INVOKE, NAMESPACE, Graph, arr, both, each, either, entries, eq, first, flat, fmt, gt, includes, is_kind, items, join,
    keep, length, let, lit, lookup, matches, merge, no, obj, ref, text, var, when)
import agent_code  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'catalog' / 'agent'
OCCURRENCE = 'agent-occurrence.v1'
OBJECTIVE = 'request-capability-from-objective-v3'
ID = r'^[A-Za-z0-9-]{1,80}$'
DIGEST = r'^sha256:[0-9a-f]{64}$'
WORDS = 8000
SAID = 2000                       # the most of a provider's own words or result a line carries; more stays in the run
ATTACHMENT_BYTES = 524288         # the largest file kept, in bytes
ATTACHMENT_TEXT = 699052          # its base64 length: 4 * ceil(524288 / 3)
READS = ROOT / 'declarations' / '31-agent-conversations.identity-reads.sql'
TURN_READS = ROOT / 'declarations' / '34-agent-turn.estate-reads.sql'
CODE_READS = ROOT / 'declarations' / '33-agent-code.estate-reads.sql'
PROGRAM_KINDS = ['code', 'construct', 'call', 'sej', 'blueprint', 'built', 'parity', 'live']


def statement(name, reads_file=READS):
    """The read a `-- read: <name>` line opens, to the next one, without its full-line comments."""
    reads, current = {}, None
    for line in reads_file.read_text(encoding='utf-8').splitlines():
        if line.startswith('-- read: '):
            current = reads.setdefault(line[len('-- read: '):].strip(), [])
        elif current is not None and line.strip() and not line.lstrip().startswith('--'):
            current.append(line)
    if not reads.get(name):
        raise ValueError('AGENT_IDENTITY_READ_MISSING: ' + name)
    return '\n'.join(reads[name])


def parse_json(value):
    return {'op': 'try-parse-json', 'value': value, 'stripBom': True}


def stringify(value):
    return {'op': 'json-stringify', 'value': value}


def longest(value, limit):
    return no(gt(length(value), lit(limit)))


def is_id(value):
    return both(is_kind(value, 'string'), matches(value, ID))


def nullable(value, test):
    return either(is_kind(value, 'null'), test)


def sql(statement, request, data_source='sfx-identity-database'):
    """A read of the identity database (or the one named) through the declared sql-database-reader, its one JSON
    column answered."""
    return obj(executionTarget=lit('sql-database-reader'), executionNamespace=lit(NAMESPACE),
               executionScenario=lit('sql-database-reader'), inputType=lit('json'),
               dispatchRequest=obj(dataSource=lit(data_source), statement=lit(statement),
                                   resultColumn=lit('value'), input=request))


def answered(path='result.value'):
    """The JSON a sql-database-reader answered: parsed when it is text, as it is otherwise."""
    value = ref(path)
    return when(is_kind(value, 'string'), lookup(parse_json(value), lit('value')), value)


def occurrence(command, status, code, conversation, **fields):
    return obj(contractId=lit(OCCURRENCE), command=lit(command), status=lit(status), code=code,
               conversationId=conversation, **fields)


def refused(command, code, **fields):
    return occurrence(command, 'REFUSED', lit(code), lit(None), **fields)


def finish(graph, capability):
    """The capability document with its closure digest, as tools/stage-host-catalog.py computes it."""
    document = graph.document(graph.input_contract)
    source = json.dumps(document['graphSource'], ensure_ascii=False, separators=(',', ':'))
    digest = base64.b64encode(hashlib.sha256(source.encode('utf-8')).digest()).decode()
    for entry in document['closure']:
        entry['scenario_definition_digest'] = digest
    return document


def operation(capability, path, segments, output, meaning, telemetry, inputs):
    return {
        'operationId': capability, 'method': 'GET', 'path': path, 'callers': ['user'],
        'resolves': {'kind': 'capability', 'capabilityId': capability, 'outputContractId': output,
                     'timeoutMilliseconds': 90000},
        'input': {'principalId': '$caller.principalId', **inputs},
        'meaning': meaning, 'telemetry': telemetry,
        'segments': {str(i): s for i, s in enumerate(['', 'sfx', 'v1', *segments])}}


# Reads --------------------------------------------------------------------------------------------------------------
def list_conversations():
    """GET /conversations: the caller's conversations, most recently changed first."""
    c = 'list-agent-conversations'
    g = Graph(c, "List the caller's coding agent conversations, most recently changed first, from the identity database.",
              'list-agent-conversations-request.v1', 'agent-conversation-list.v1')
    page = answered()
    g.scenario(c, 'list-agent-conversations-request.v1', 'agent-conversation-list.v1', [
        g.sej(c, 'prepare', sql(statement(c), obj(principalId=ref('principalId'), limit=lit(200)))),
        g.port(c, 'read', 'generic-capability-invocation.v1', INVOKE),
        g.sej(c, 'answer', let(
            when(is_kind(ref('conversations', 'page'), 'array'),
                 obj(contractId=lit('agent-conversation-list.v1'), conversations=ref('conversations', 'page')),
                 obj(code=lit('AGENT_CONVERSATIONS_UNAVAILABLE'), message=lit('AGENT_CONVERSATIONS_UNAVAILABLE'))),
            page=page)),
    ], True)
    return finish(g, c), [], operation(
        c, '/conversations', ['conversations'], 'agent-conversation-list.v1',
        "The caller's coding agent conversations, most recently changed first: each one's title, project, pin, "
        "archive, whether its work goes on and when it last changed, read from the caller's own retained runs of "
        "the agent's commands in the identity database.",
        'agent.conversations', {})


def capability_object(capability):
    """A capability a line names, pinned at the revision and digest the turn read for it (bound as `pins`, the
    pin-turn-objects read), so the line still opens onto what it named after later edits; unpinned when the estate
    does not declare it."""
    pin = var('pin')
    return let(let(obj(kind=lit('capability'), id=var('named'),
                       revision=when(is_kind(pin, 'object'), ref('revision', 'pin'), lit(None)),
                       digest=when(is_kind(pin, 'object'), ref('digest', 'pin'), lit(None))),
                   pin=first(items(var('pins')), 'held', eq(ref('id', 'held'), var('named')))),
               named=capability)


def bounded(value, otherwise):
    """A provider's own words or value as a line says them, or otherwise when they are longer than a line carries."""
    return when(both(is_kind(value, 'string'), gt(length(value), lit(0)), longest(value, SAID)), value, otherwise)


def turn_lines():
    """The lines of a turn, from its pursuit (bound as `pursuit`)."""
    p = lambda path: ref(path, 'pursuit')
    calls = each(items(p('turns')), 'call', obj(
        lineId=fmt('call-{n}', n=var('callIndex')), at=lit(0), kind=lit('did'),
        words=when(text(ref('capability', 'call')),
                   fmt('Called {capability}: {status}', capability=ref('capability', 'call'),
                       status=when(text(ref('status', 'call')), ref('status', 'call'), lit('no status'))),
                   fmt('{action}', action=when(text(ref('action', 'call')), ref('action', 'call'), lit('Worked')))),
        object=when(text(ref('capability', 'call')), capability_object(ref('capability', 'call')), lit(None)),
        run=lit(None)))
    reasons = each(keep(items(p('turns')), 'call', both(
        text(ref('reason', 'call')), longest(ref('reason', 'call'), SAID))), 'call', obj(
        lineId=fmt('why-{n}', n=var('callIndex')), at=lit(0), kind=lit('say'), words=ref('reason', 'call'),
        object=lit(None), run=lit(None)))
    report = var('report')
    shown = when(both(is_kind(report, 'object'), text(ref('artifactId', 'report')),
                      is_kind(ref('contentDigest', 'report'), 'string'),
                      matches(ref('contentDigest', 'report'), DIGEST)),
                 arr(obj(lineId=lit('report'), at=lit(0), kind=lit('show'),
                         words=when(text(ref('name', 'report')), ref('name', 'report'), lit('The report')),
                         object=obj(kind=lit('artifact'), id=ref('artifactId', 'report'), revision=lit(None),
                                    digest=ref('contentDigest', 'report')),
                         run=lit(None))),
                 lit([]))
    result = p('invocationResult.result.payload')
    said = let(when(both(is_kind(result, 'object'), no(is_kind(report, 'object')), longest(var('written'), SAID)),
                    arr(obj(lineId=lit('result'), at=lit(0), kind=lit('say'), words=var('written'),
                            object=lit(None), run=lit(None))),
                    lit([])),
               written=join(each(entries(when(is_kind(result, 'object'), result, lit({}))), 'entry', fmt(
                   '{key} {value}', key=ref('key', 'entry'),
                   value=when(is_kind(ref('value', 'entry'), 'string'), ref('value', 'entry'),
                              stringify(ref('value', 'entry'))))), ' · '))
    fulfilled = eq(p('objectiveFulfillment'), lit('FULFILLED'))
    # A pursuit that failed answers {code, message} in place of objective-pursuit.v1.
    failed = both(text(p('code')), no(text(p('objectiveFulfillment'))))
    answer = when(text(p('capabilityId')),
                  fmt('{capability} answered {status}', capability=p('capabilityId'),
                      status=when(text(p('childStatus')), p('childStatus'),
                                  when(text(p('status')), p('status'), lit('no status')))),
                  when(text(p('status')), fmt('no capability was called; the pursuit {status}', status=p('status')),
                       lit('no capability was called')))
    failure = obj(
        lineId=lit('done'), at=lit(0), kind=lit('done'),
        words=let(when(matches(when(is_kind(var('why'), 'string'), var('why'), lit('')), r'[\s\S]*[.!?]'),
                       fmt('Not done: the objective pursuit failed: {why}', why=var('why')),
                       fmt('Not done: the objective pursuit failed: {why}.', why=var('why'))),
                  why=bounded(p('message'), p('code'))),
        object=lit(None), run=lit(None),
        finish=obj(changed=lit([]), checked=lit([]),
                   open=arr(fmt('The objective pursuit failed: {code}', code=p('code')))))
    done = obj(
        lineId=lit('done'), at=lit(0), kind=lit('done'),
        words=when(fulfilled, fmt('Done: {answer}.', answer=answer),
                   fmt('Not done ({fulfillment}): {answer}.', answer=answer,
                       fulfillment=when(text(p('objectiveFulfillment')), p('objectiveFulfillment'),
                                        lit('not verified')))),
        object=when(text(p('capabilityId')), capability_object(p('capabilityId')), lit(None)),
        run=lit(None),
        finish=obj(
            changed=when(both(is_kind(report, 'object'), eq(ref('action', 'report'), lit('MINTED')),
                              text(ref('name', 'report'))),
                         arr(fmt('Kept {name}', name=ref('name', 'report'))), lit([])),
            checked=when(text(p('verification.status')),
                         arr(fmt('The objective is {status}, by {authority}',
                                 status=p('verification.status'),
                                 authority=when(text(p('verification.successAuthority')),
                                                p('verification.successAuthority'), lit('its verification')))),
                         lit([])),
            open=when(fulfilled, lit([]),
                      arr(fmt('The objective is {fulfillment}: {disposition}',
                              fulfillment=when(text(p('objectiveFulfillment')), p('objectiveFulfillment'),
                                               lit('not verified')),
                              disposition=when(text(p('pursuitDisposition')), p('pursuitDisposition'),
                                               lit('no disposition')))))))
    return let(when(failed, arr(failure),
                    {'op': 'flat-map', 'from': arr(calls, reasons, shown, said, arr(done)), 'as': 'group',
                     'value': var('group')}), report=p('invocationResult.result.report'))


TURNS = ['send-agent-message', agent_code.CODE]


def program_run(about, run):
    """What a line is about, with the run whose output holds the program when it is a part of one: a code
    reading keeps its program in its run, and the conversation carries only the run."""
    return when(both(is_kind(about, 'object'), includes(lit(PROGRAM_KINDS), lookup(about, lit('kind')))),
                merge(about, obj(program=run)), about)


def read_conversation():
    """GET /conversations/{conversationId}: one of the caller's conversations whole, as the screen draws it."""
    c = 'read-agent-conversation'
    g = Graph(c, "Read one of the caller's coding agent conversations whole, from the identity database.",
              'read-agent-conversation-request.v1', 'agent-conversation.v1')
    page = answered()
    occurrences = items(ref('occurrences', 'page'))
    sends = keep(occurrences, 'o', includes(lit(TURNS), ref('capabilityId', 'o')))
    s = lambda path: ref(path, 's')
    turn = obj(
        turnId=s('occurrence.turn.turnId'), messageId=s('occurrence.messageId'), text=s('occurrence.text'),
        attach=s('occurrence.attach'), startedAt=s('admittedAt'), state=s('occurrence.turn.state'),
        elapsed=s('seconds'), status=lit(None), stop=lit(None), steers=lit([]),
        lines=each(items(s('occurrence.turn.lines')), 'line', merge(
            var('line'), obj(at=s('seconds'), run=s('runId'), object=program_run(ref('object', 'line'), s('runId'))),
            when(is_kind(ref('members', 'line'), 'array'),
                 obj(members=each(ref('members', 'line'), 'member', merge(
                     var('member'), obj(object=program_run(ref('object', 'member'), s('runId')))))),
                 lit({})))))
    g.scenario(c, 'read-agent-conversation-request.v1', 'agent-conversation.v1', [
        g.sej(c, 'prepare', sql(statement(c),
                                obj(principalId=ref('principalId'), conversationId=ref('conversationId')))),
        g.port(c, 'read', 'generic-capability-invocation.v1', INVOKE),
        g.sej(c, 'answer', let(
            when(no(is_kind(ref('occurrences', 'page'), 'array')),
                 obj(code=lit('AGENT_CONVERSATION_UNAVAILABLE'), message=lit('AGENT_CONVERSATION_UNAVAILABLE')),
                 when(eq(length(var('sends')), lit(0)),
                      obj(contractId=lit('agent-conversation.v1'), status=lit('NOT_FOUND'),
                          code=lit('AGENT_CONVERSATION_NOT_FOUND'), conversationId=ref('conversationId', 'root')),
                      obj(contractId=lit('agent-conversation.v1'), conversationId=ref('conversationId', 'page'),
                          title=ref('title', 'page'), working=lit(False),
                          turns=each(var('sends'), 's', turn), queue=lit([])))),
            page=page, sends=sends)),
    ], True)
    return finish(g, c), [], operation(
        c, '/conversations/{conversationId}', ['conversations', {'param': 'conversationId'}],
        'agent-conversation.v1',
        "One of the caller's coding agent conversations whole: every turn, each line with the object it names and "
        "the run it rests on, read from the caller's own retained runs of the agent's commands in the identity "
        "database. A conversation the caller has no message in answers 404 "
        "AGENT_CONVERSATION_NOT_FOUND.",
        'agent.conversation', {'conversationId': '$path.conversationId'})


# Run commands -------------------------------------------------------------------------------------------------------
def two_step(c, responsibility, request_contract, checks, work, answer):
    """A run command that does its work only when its request holds: the first scenario checks the request and
    names the work, zero or one invocation; the second does it in a fold bounded at one and answers."""
    g = Graph(c, responsibility, request_contract, OCCURRENCE)
    state = g.contract(c + '-state.v1')
    worked = c + '-work'
    g.scenario(c, request_contract, state, [
        g.sej(c, 'check', let(obj(request=ref(''), code=var('code'),
                                  work=when(is_kind(var('code'), 'null'), arr(work), lit([]))),
                              code=checks)),
    ], False)
    g.scenario(worked, state, OCCURRENCE, [
        g.fold(worked, 'work', '/work', 'generic-capability-invocation.v1', 1, c + '-invocation.v1',
               c + '-invocations.v1', INVOKE),
        g.sej(worked, 'answer', let(answer, done=first(items(ref('')), 'element', lit(True)))),
    ], True)
    g.transition(c, worked, state)
    return g


def pinned_step(c, responsibility, request_contract, checks, work, answer, named):
    """A two-step run command whose work names capabilities: after the work, one read of the estate pins each one it
    names (`named`, over the work's first invocation bound as `done`) at the revision the current model selects, and the
    answer has the pins bound as `pins`. The work is carried through that read, as each step sees only the one before."""
    g = Graph(c, responsibility, request_contract, OCCURRENCE)
    state = g.contract(c + '-state.v1')
    worked = c + '-work'
    g.scenario(c, request_contract, state, [
        g.sej(c, 'check', let(obj(request=ref(''), code=var('code'),
                                  work=when(is_kind(var('code'), 'null'), arr(work), lit([]))),
                              code=checks)),
    ], False)
    held = answered()
    g.scenario(worked, state, OCCURRENCE, [
        g.fold(worked, 'work', '/work', 'generic-capability-invocation.v1', 1, c + '-invocation.v1',
               c + '-invocations.v1', INVOKE),
        g.sej(worked, 'pin', let(sql(statement('pin-turn-objects', TURN_READS),
                                     obj(ids=keep(named, 'named', text(var('named'))), carry=var('done')),
                                     'sfx-estate-database'),
                                 done=first(items(ref('')), 'element', lit(True)))),
        g.port(worked, 'pins', 'generic-capability-invocation.v1', INVOKE),
        g.sej(worked, 'answer', let(let(answer, done=ref('carry', 'held'), pins=items(ref('pins', 'held'))), held=held)),
    ], True)
    g.transition(c, worked, state)
    return g


def send_message():
    """send-agent-message: the message, and the turn it starts worked to its finish by the objective pursuit."""
    c = 'send-agent-message'
    r = lambda path: ref('request.' + path, 'root')
    q = lambda path: ref(path)
    attach = q('attach')
    about = q('about')
    checks = when(no(is_id(q('messageId'))), lit('AGENT_MESSAGE_ID_INVALID'),
             when(no(nullable(q('conversationId'), is_id(q('conversationId')))), lit('AGENT_CONVERSATION_ID_INVALID'),
             when(no(both(text(q('text')), longest(q('text'), WORDS))), lit('AGENT_MESSAGE_TEXT_INVALID'),
             when(no(includes(lit(['turn', 'steer', 'queue']), q('as'))), lit('AGENT_MESSAGE_AS_INVALID'),
             when(no(nullable(attach, both(is_kind(attach, 'object'), text(ref('name', 'attach')),
                                           longest(ref('name', 'attach'), 260),
                                           is_kind(ref('digest', 'attach'), 'string'),
                                           matches(ref('digest', 'attach'), DIGEST)))),
                  lit('AGENT_MESSAGE_ATTACHMENT_INVALID'),
             when(no(either(is_kind(about, 'null'), is_kind(about, 'object'))),
                  lit('AGENT_MESSAGE_ABOUT_INVALID'), lit(None)))))))
    checks = let(checks, attach=attach, about=about)
    work = obj(executionTarget=lit(OBJECTIVE), executionNamespace=lit(NAMESPACE), executionScenario=lit(OBJECTIVE),
               inputType=lit('json'),
               dispatchRequest=obj(contractId=lit('agent-objective-request.v1'), payload=obj(objective=q('text'))))
    pursuit = ref('result', 'done')
    kept = occurrence(
        c, 'KEPT', lit(None), when(is_kind(r('conversationId'), 'string'), r('conversationId'), r('messageId')),
        messageId=r('messageId'), text=r('text'), attach=r('attach'), **{'as': r('as')}, about=r('about'),
        turn=obj(turnId=r('messageId'), state=lit('done'), lines=let(turn_lines(), pursuit=pursuit)),
        pursuit=obj(status=lookup(pursuit, lit('status')),
                    disposition=lookup(pursuit, lit('pursuitDisposition')),
                    fulfillment=lookup(pursuit, lit('objectiveFulfillment')),
                    capabilityId=lookup(pursuit, lit('capabilityId'))))
    answer = when(no(is_kind(ref('code', 'root'), 'null')),
                  refused(c, 'AGENT_MESSAGE_INVALID', detail=ref('code', 'root'), messageId=lit(None)),
                  when(no(is_kind(pursuit, 'object')),
                       refused(c, 'AGENT_TURN_UNANSWERED', messageId=r('messageId')), kept))
    # Each capability the pursuit called, and the one it answered with, pinned at the revision the estate selects as
    # the turn ends (pinned-lines): its lines then open onto those revisions by digest, whatever is edited later.
    named = flat(arr(
        each(items(ref('result.turns', 'done')), 'call', ref('capability', 'call')),
        arr(ref('result.capabilityId', 'done'))), 'group', var('group'))
    g = pinned_step(c, 'Keep the person\'s message in its conversation and work the turn it starts to its finish '
                       'through the objective pursuit, each capability its lines name pinned at the revision the '
                       'estate selects, answering the turn as an occurrence of the conversation.',
                    'send-agent-message-request.v1', checks, work, answer, named)
    return finish(g, c), []


def keep_attachment():
    """keep-agent-attachment: a file kept once as the person's, named by the SHA-256 of its bytes."""
    c = 'keep-agent-attachment'
    q = lambda path: ref(path)
    r = lambda path: ref('request.' + path, 'root')
    checks = when(no(both(text(q('name')), longest(q('name'), 260))), lit('AGENT_ATTACHMENT_NAME_INVALID'),
             when(no(both(is_kind(q('digest'), 'string'), matches(q('digest'), DIGEST))),
                  lit('AGENT_ATTACHMENT_DIGEST_INVALID'),
             when(no(both(is_kind(q('size'), 'number'), no(gt(lit(0), q('size'))),
                          no(gt(q('size'), lit(ATTACHMENT_BYTES))))), lit('AGENT_ATTACHMENT_TOO_LARGE'),
             when(no(nullable(q('mediaType'), both(text(q('mediaType')), longest(q('mediaType'), 200)))),
                  lit('AGENT_ATTACHMENT_MEDIA_TYPE_INVALID'),
             when(no(both(is_kind(q('content'), 'string'), longest(q('content'), ATTACHMENT_TEXT))),
                  lit('AGENT_ATTACHMENT_CONTENT_INVALID'), lit(None))))))
    work = sql(statement('digest-agent-attachment'), obj(content=q('content')))
    digest = let(var('parsed'), parsed=when(is_kind(ref('result.value', 'done'), 'string'),
                                            lookup(parse_json(ref('result.value', 'done')), lit('value')),
                                            ref('result.value', 'done')))
    answer = when(no(is_kind(ref('code', 'root'), 'null')),
                  refused(c, 'AGENT_ATTACHMENT_INVALID', detail=ref('code', 'root')),
                  let(when(no(is_kind(var('measured'), 'object')),
                           refused(c, 'AGENT_ATTACHMENT_UNREAD', detail=lit(None)),
                           when(no(both(eq(ref('digest', 'measured'), r('digest')),
                                        eq(ref('size', 'measured'), r('size')))),
                                refused(c, 'AGENT_ATTACHMENT_DIGEST_MISMATCH', detail=lit(None)),
                                occurrence(c, 'KEPT', lit(None), lit(None), name=r('name'), digest=r('digest'),
                                           size=r('size'), mediaType=r('mediaType'), content=r('content')))),
                      measured=digest))
    g = two_step(c, 'Keep a file once as the person\'s, named by the SHA-256 of its bytes, once its bytes are '
                    'measured to be the file it names.', 'keep-agent-attachment-request.v1', checks, work, answer)
    return finish(g, c), []


def one_step(c, responsibility, request_contract, checks, kept):
    g = Graph(c, responsibility, request_contract, OCCURRENCE)
    g.scenario(c, request_contract, OCCURRENCE, [
        g.sej(c, 'answer', let(when(is_kind(var('code'), 'null'), kept,
                                    refused(c, 'AGENT_REQUEST_INVALID', detail=var('code'))), code=checks)),
    ], True)
    return finish(g, c)


def conversation_checks():
    return when(no(is_id(ref('conversationId'))), lit('AGENT_CONVERSATION_ID_INVALID'), lit(None))


def turn_command(c, responsibility):
    checks = when(no(is_id(ref('conversationId'))), lit('AGENT_CONVERSATION_ID_INVALID'),
                  when(no(is_id(ref('turnId'))), lit('AGENT_TURN_ID_INVALID'), lit(None)))
    kept = occurrence(c, 'KEPT', lit(None), ref('conversationId'), turnId=ref('turnId'))
    fixtures = [
        {'input': {'conversationId': 'c-1', 'turnId': 't-1'},
         'expected': {'contractId': OCCURRENCE, 'command': c, 'status': 'KEPT', 'code': None,
                      'conversationId': 'c-1', 'turnId': 't-1'}},
        {'input': {'conversationId': 'c-1', 'turnId': 'not an id'},
         'expected': {'contractId': OCCURRENCE, 'command': c, 'status': 'REFUSED', 'code': 'AGENT_REQUEST_INVALID',
                      'conversationId': None, 'detail': 'AGENT_TURN_ID_INVALID'}}]
    return one_step(c, responsibility, c + '-request.v1', checks, kept), fixtures


def withdraw_message():
    c = 'withdraw-agent-message'
    checks = when(no(is_id(ref('conversationId'))), lit('AGENT_CONVERSATION_ID_INVALID'),
                  when(no(is_id(ref('messageId'))), lit('AGENT_MESSAGE_ID_INVALID'), lit(None)))
    kept = occurrence(c, 'KEPT', lit(None), ref('conversationId'), messageId=ref('messageId'))
    fixtures = [
        {'input': {'conversationId': 'c-1', 'messageId': 'm-2'},
         'expected': {'contractId': OCCURRENCE, 'command': c, 'status': 'KEPT', 'code': None,
                      'conversationId': 'c-1', 'messageId': 'm-2'}},
        {'input': {'conversationId': '', 'messageId': 'm-2'},
         'expected': {'contractId': OCCURRENCE, 'command': c, 'status': 'REFUSED', 'code': 'AGENT_REQUEST_INVALID',
                      'conversationId': None, 'detail': 'AGENT_CONVERSATION_ID_INVALID'}}]
    return one_step(c, "Take a queued message back before its turn starts, as an occurrence of its conversation.",
                    c + '-request.v1', checks, kept), fixtures


ARRANGED = ['archived', 'pinned', 'project', 'title']


def arrange_conversation():
    c = 'arrange-agent-conversation'
    given = keep(entries(ref('')), 'entry', includes(lit(ARRANGED), ref('key', 'entry')))
    value = lambda key: ref(key)
    named = some_key
    checks = when(no(is_id(ref('conversationId'))), lit('AGENT_CONVERSATION_ID_INVALID'),
             when(eq(length(var('given')), lit(0)), lit('AGENT_ARRANGEMENT_EMPTY'),
             when(both(named('title'), no(nullable(value('title'), both(text(value('title')),
                                                                          longest(value('title'), 200))))),
                  lit('AGENT_ARRANGEMENT_TITLE_INVALID'),
             when(both(named('project'), no(nullable(value('project'), both(text(value('project')),
                                                                              longest(value('project'), 200))))),
                  lit('AGENT_ARRANGEMENT_PROJECT_INVALID'),
             when(both(named('pinned'), no(is_kind(value('pinned'), 'boolean'))), lit('AGENT_ARRANGEMENT_PIN_INVALID'),
             when(both(named('archived'), no(is_kind(value('archived'), 'boolean'))),
                  lit('AGENT_ARRANGEMENT_ARCHIVE_INVALID'), lit(None)))))))
    checks = let(checks, given=given)
    kept = occurrence(c, 'KEPT', lit(None), ref('conversationId'),
                      changes={'op': 'object-from-entries', 'value': given})
    fixtures = [
        {'input': {'conversationId': 'c-1', 'title': 'Market prices', 'pinned': True},
         'expected': {'contractId': OCCURRENCE, 'command': c, 'status': 'KEPT', 'code': None,
                      'conversationId': 'c-1', 'changes': {'pinned': True, 'title': 'Market prices'}}},
        {'input': {'conversationId': 'c-1', 'title': None},
         'expected': {'contractId': OCCURRENCE, 'command': c, 'status': 'KEPT', 'code': None,
                      'conversationId': 'c-1', 'changes': {'title': None}}},
        {'input': {'conversationId': 'c-1'},
         'expected': {'contractId': OCCURRENCE, 'command': c, 'status': 'REFUSED', 'code': 'AGENT_REQUEST_INVALID',
                      'conversationId': None, 'detail': 'AGENT_ARRANGEMENT_EMPTY'}},
        {'input': {'conversationId': 'c-1', 'pinned': 'yes'},
         'expected': {'contractId': OCCURRENCE, 'command': c, 'status': 'REFUSED', 'code': 'AGENT_REQUEST_INVALID',
                      'conversationId': None, 'detail': 'AGENT_ARRANGEMENT_PIN_INVALID'}}]
    return one_step(c, 'Rename, pin, archive or restore a conversation, or move it to a project, as an occurrence of '
                       'it.', c + '-request.v1', checks, kept), fixtures


def some_key(key):
    return {'op': 'some', 'from': var('given'), 'as': 'entry', 'where': eq(ref('key', 'entry'), lit(key))}


def read_code():
    """read-code-into-circuit (tools/agent_code.py): a code file the person attached, read into a capability circuit
    as a turn of their conversation. Its steps reach the estate database, its language's parser and a model, so it
    has no fixture."""
    return finish(agent_code.read_code(statement('read-code-file', CODE_READS),
                                       statement('observe-source', CODE_READS)), agent_code.CODE), []


def name_reading():
    """name-source-reading (tools/agent_code.py): the words a model gives a reading of source, by the typed questions
    the estate declares. Its middle step reaches a model, so it has no fixture."""
    return finish(agent_code.name_reading(), agent_code.NAMING), []


def build():
    documents = {}
    for name, built in (('list-agent-conversations', list_conversations()),
                        ('read-agent-conversation', read_conversation()),
                        ('send-agent-message', send_message()),
                        ('keep-agent-attachment', keep_attachment()),
                        ('arrange-agent-conversation', arrange_conversation()),
                        ('stop-agent-turn', turn_command('stop-agent-turn', 'Ask the working turn to stop at its next '
                                                         'checkpoint, as an occurrence of its conversation.')),
                        ('resume-agent-turn', turn_command('resume-agent-turn', 'Ask a stopped turn to carry on from '
                                                           'where it stopped, as an occurrence of its conversation.')),
                        ('withdraw-agent-message', withdraw_message()),
                        (agent_code.NAMING, name_reading()),
                        (agent_code.CODE, read_code())):
        documents[name] = built
    return documents


def write(documents):
    for name, built in documents.items():
        folder = OUT / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'capability.json').write_text(json.dumps(built[0], indent=1, ensure_ascii=False) + '\n',
                                                encoding='utf-8', newline='\n')
        (folder / 'fixtures.json').write_text(json.dumps(built[1], indent=1, ensure_ascii=False) + '\n',
                                              encoding='utf-8', newline='\n')
        if len(built) > 2:
            (folder / 'operation.json').write_text(json.dumps(built[2], indent=2, ensure_ascii=False) + '\n',
                                                   encoding='utf-8', newline='\n')


if __name__ == '__main__':
    write(build())
    print(json.dumps(sorted(build())))
