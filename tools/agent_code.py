"""read-code-into-circuit: a code file the person attached, read into a capability circuit (sfx-platform
docs/request-coding-agent-backends-2026-12-08.md, "Code into a circuit"; the sfx-website design coding-agent, README
"Code into a circuit" and its need of the same name).

The person's word admits it, from the coding agent's composer, with the message and the file. It is a turn of the
conversation, kept as the caller's own run as every agent command is: its output is an agent-occurrence.v1 whose turn
tells the reading in lines, each line about the program naming it, and whose `program` is the program itself,
agent-program.v1 (sfx-platform live-circuit/circuit/agent/contracts/program.schema.json). The conversation read gives
each program line its run as `object.program`, and the page reads the program from that run's output.

Its steps, each a declared port:
  check    the request held, and the file sent to the estate database: declarations/33-agent-code.estate-reads.sql
           `read-code-file` measures its bytes against the digest the person kept, numbers its lines, weighs the
           catalogue's capabilities against the code's words, and answers the reading's rules and schema; a request
           that does not hold sends its fault instead, which the read answers as its status;
  measure  sql-database-reader on sfx-estate-database;
  ask      the reading asked of the model through ask-model, with the numbered code and the candidates; a file that is
           not the one named, or not text, sends no model request and is answered as it was found;
  read     ask-model (or the estate database's echo of what was found);
  again    when ask-model's answer holds no reading, the file sent to the estate database again as `check` sent it;
           otherwise what the answer reads of it, sent to the estate database's echo to carry it on;
  remeasure  sql-database-reader on sfx-estate-database;
  reask    the model asked once more as `ask` asked it, under its own request id; or what was carried, carried on;
  reread   ask-model (or the estate database's echo);
  answer   the occurrence: the program arranged from the reading, its circuit in circuit maintenance's model (the parts
           js/layout.js lays out), and the turn's lines. A part of the reading that breaks the program's contract is
           left out, never guessed; a reading left without a call, a construct or an example is refused.
Nothing here runs the code or the circuit: what each returns on the examples is run-code-on-examples' to observe.

A publication carries every command's whole document, so the parts that are only text (the statement, the rules and
the schema) travel as one statement compressed, as sfx-platform docs/coding-agent/follow-agent-conversations/form.mjs
packs its own, and the steps repeat no expression: each constant part of what they answer is one literal.
"""
import base64
import gzip
import json
import re

from catalog_declarations import (
    INVOKE, NAMESPACE, Graph, arr, both, concat, each, either, entries, eq, first, flat, fmt, gt, includes, is_kind,
    items, keep, length, let, lit, lookup, lower, matches, merge, no, obj, ref, some, text, unique, var, when)

CODE = 'read-code-into-circuit'
OCCURRENCE = 'agent-occurrence.v1'
MODEL_PROVIDER = 'deepseek/deepseek-v4-pro'
ID = r'[a-z][a-z0-9-]{0,79}'
OUTCOME = r'[A-Z][A-Z0-9_]{0,79}'
MESSAGE = r'[A-Za-z0-9-]{1,80}'
DIGEST = r'sha256:[0-9a-f]{64}'
ENTRY = r'[A-Za-z_][A-Za-z0-9_]{0,199}'
MEMBER = r'[A-Za-z][A-Za-z0-9_]{0,199}'
FILE = r'[^/\\]+\.[A-Za-z0-9]+'
POINTER = r'(/[^/]*)*'
PART = r'(given|then|event|capability|(field|operation|model|provider|slot|variant):[A-Za-z0-9._-]+)'
WORDS = 8000
CONTENT = 699052                  # the base64 length of the largest file kept: 4 * ceil(524288 / 3)
LANGUAGES = [('node', r'[\s\S]*\.(mjs|cjs|js)'), ('python', r'[\s\S]*\.py'), ('csharp', r'[\s\S]*\.cs'),
             ('java', r'[\s\S]*\.java')]
CONSTRUCT_KINDS = ['signature', 'parameter', 'default', 'guard', 'call', 'prompt', 'schema', 'secret', 'catch',
                   'branch', 'condition', 'lookup', 'arithmetic', 'rounding', 'return', 'raise']
TYPES = ['string', 'integer', 'number', 'boolean', 'object', 'array', 'enum']
PLATFORM = 'ScenarioKernel.NodePlatform'
TRANSFORM = 'sda-authority-transformation-port.v1'
INVOCATION = 'generic-capability-invocation.v1'
INVOKED = {**INVOKE, 'providerId': PLATFORM}
ECHO = 'SELECT @input AS value;'

RULES = """You read one source file into a SideFX capability circuit, the way an engineer reads code before rebuilding \
it from declared parts. Answer with one JSON object that holds to the schema given.

The file comes with its lines numbered from 1, as "N| text". Read the one function the file exists for, its entry: \
what it is given, each call it makes outside itself, each step that works a value out, and each way it ends.

- capability: id in kebab-case says what it does (assess-earnings-quality); promise says in plain words what the \
person gets; intent, what it does; outcome, the outcomes it ends in.
- entry: name, as the code names it; deps maps each name the code calls an outside service through (a function, a \
client or a module, as the code writes it) to the call step it becomes.
- given: the values the circuit is given, named in camelCase: the entry's parameters, and each constant a caller \
could reasonably set (a threshold, a limit, a rate). Never a parameter that only carries an outside call (a client, a \
reader, a function passed in): that call is a step. type is enum, with schema.enum, when the value is one of a fixed \
set.
- steps, in the order the function does them: a call, where the code reaches outside itself (an HTTP service, a \
database, a model, a file, another module), or work, where it works a value out. A work step has sej: one SEJ \
expression whose value is an object, whose members later steps and the outcomes read.
- calls: one for each call step. capability is the closest of the candidates given, never one that is not among them, \
and request is one SEJ expression whose value is that capability's request. words are two to five of the code's own \
words that say what the call does. candidates are the three closest of those given, the bound one first, each with \
match (0 to 100), gives (what it gives this call) and lacks (what it lacks for it; empty when nothing). gives is one \
JSON pointer to the part of the capability's answer the code reads (/value, /body, /income/netIncome).
- SEJ reads a given value as {"op":"path","path":"<given name>"}, a member of an earlier step's answer as \
{"op":"path","path":"<step id>.<member>"} (an item by its index: "<step id>.<member>.0"), and a let binding as \
{"op":"path","from":"<binding>","path":""}. Its operations: literal {value}; path {path, from}; object {fields}; \
array {items}; let {bindings, value}; if {when, then, else}; equals {left, right}; greater-than {left, right} (strict); \
add, subtract, multiply, divide, modulo {left, right}; every, some {from, as, where}; includes {in, value}; type \
{value}; lookup {value, path}; format {template, values}; lower-case {value}; length {value}; map {from, as, value}; \
filter {from, as, where}; parse-json {value}. "a is at least b" is {"op":"if","when":{"op":"greater-than","left":b,\
"right":a},"then":false,"else":true}. Write the code's own arithmetic and rules exactly, its rounding included, and \
nothing it does not do.
- A work step's sej is an object even when the step decides one thing ({"op":"object","fields":{"quality":...}}), so \
an outcome's when.path names a member, never the whole answer.
- outcomes: each way the function ends, named as the code names it, in UPPER_SNAKE_CASE. when names the work step \
whose answer decides it, the member, and the value it has.
- constructs: what you read, in the file's order, 6 to 30 of them. text is words those lines hold, copied exactly. \
becomes.part is given, then, event, capability, field:<given name>, operation:<step id>, provider:<capability> or \
variant:<OUTCOME>; becomes.step is the step it belongs to, left out when it belongs to none.
- examples: three to six calls of the entry with different arguments, each chosen to reach a different outcome, with \
real values the outside services know (a real ticker, a real city). args are what the code is called with, by its own \
parameter names; given, the same as the circuit's given values, the defaults written out.
- parity.returns: each member of the code's answer and the member of the circuit's answer it is (a name such as \
freeCashFlow, not a pointer), with scale when the circuit keeps whole numbers of a smaller unit (100 for cents or \
percent); the code's outcome is the circuit's status. parity.raises maps each error type the code raises to \
admission (the request refused) or the OUTCOME it is.
- feature: the blueprint as a Gherkin feature: its title, its narrative (As a, I want, So that), and one scenario \
per outcome, each step starting Given, When, Then or And."""

S = {'type': 'string', 'minLength': 1}
ID_S = {'type': 'string', 'pattern': '^' + ID + '$'}
SEJ = {'type': 'object', 'required': ['op'], 'properties': {'op': {'type': 'string'}}}
LINES = {'type': 'array', 'minItems': 2, 'maxItems': 2, 'items': {'type': 'integer', 'minimum': 1}}


def record(needed, /, **properties):
    return {'type': 'object', 'required': needed, 'properties': properties}


def array(item, least=0, most=None):
    return {'type': 'array', 'items': item, 'minItems': least, **({'maxItems': most} if most else {})}


SCHEMA = record(
    ['capability', 'entry', 'given', 'steps', 'calls', 'outcomes', 'constructs', 'examples', 'parity', 'feature'],
    capability=record(['id', 'title', 'promise', 'intent', 'outcome'], id=ID_S, title=S, promise=S, intent=S, outcome=S),
    entry=record(['name', 'deps'], name={'type': 'string', 'pattern': '^' + ENTRY + '$'},
                 deps={'type': 'object', 'additionalProperties': ID_S}),
    given=array(record(['name', 'type', 'required', 'schema'], name={'type': 'string', 'pattern': '^[a-z][A-Za-z0-9]*$'},
                       type={'enum': TYPES}, required={'type': 'boolean'},
                       schema=record(['description'], description=S, default={}, pattern=S, enum={'type': 'array'}))),
    steps=array(record(['id', 'kind', 'says', 'lines'], id=ID_S, kind={'enum': ['call', 'work']}, says=S, lines=LINES,
                       sej=SEJ), 1),
    calls=array(record(['step', 'code', 'capability', 'request', 'words', 'candidates', 'gives'], step=ID_S, code=S,
                       capability=ID_S, request=SEJ, words=array(S, 1, 5),
                       candidates=array(record(['capability', 'match', 'gives', 'lacks'], capability=ID_S,
                                               match={'type': 'integer', 'minimum': 0, 'maximum': 100}, gives=S,
                                               lacks={'type': 'string'}), 1, 4),
                       gives={'type': 'string', 'pattern': '^' + POINTER + '$'}), 1),
    outcomes=array(record(['id', 'classification', 'when', 'say'], id={'type': 'string', 'pattern': '^' + OUTCOME + '$'},
                          classification={'enum': ['success', 'failure']},
                          when=record(['step', 'path', 'is'], step=ID_S, path=S, **{'is': {}}), say=S), 1),
    constructs=array(record(['id', 'lines', 'text', 'kind', 'says', 'becomes'], id=ID_S, lines=LINES, text=S,
                            kind={'enum': CONSTRUCT_KINDS}, says=S,
                            becomes=record(['part'], part={'type': 'string', 'pattern': '^' + PART + '$'}, step=ID_S)),
                     6, 30),
    examples=array(record(['id', 'label', 'args', 'given'], id=ID_S, label=S, args={'type': 'object'},
                          given={'type': 'object'}), 3, 6),
    parity=record(['returns', 'raises'],
                  returns=array(record(['code', 'circuit'], code=S, circuit={'type': 'string', 'pattern': '^' + MEMBER + '$'},
                                       scale={'type': 'integer', 'minimum': 2}), 1),
                  raises={'type': 'object', 'additionalProperties': {'type': 'string',
                                                                     'pattern': '^(admission|' + OUTCOME + ')$'}}),
    feature=record(['title', 'narrative', 'scenarios'], title=S, narrative=array(S),
                   scenarios=array(record(['title', 'steps'], title=S, steps=array(S, 3)), 1)))


# The estate statement -----------------------------------------------------------------------------------------------
def minified(sql):
    """A statement without its full-line comments and its spare white space: outside its literals (the even pieces
    between single quotes) each run of white space becomes one space, and none is kept beside punctuation."""
    kept = '\n'.join(line for line in sql.replace('\r\n', '\n').split('\n') if not line.lstrip().startswith('--'))
    return "'".join(piece if i % 2 else re.sub(r' ?([,()=;<>+*/]) ?', r'\1', re.sub(r'\s+', ' ', piece))
                    for i, piece in enumerate(kept.split("'"))).strip()


def quoted(value):
    return "N'" + value.replace("'", "''") + "'"


def packed(sql):
    """The read with the reading's rules and schema declared before it, compressed: the estate database decodes its
    UTF-16LE bytes and runs them with @input bound as a separate parameter. No request value is part of the SQL."""
    whole = (f'DECLARE @rules nvarchar(max)={quoted(RULES)};'
             f'DECLARE @schema nvarchar(max)={quoted(json.dumps(SCHEMA, separators=(",", ":")))};' + minified(sql))
    z = base64.b64encode(gzip.compress(whole.encode('utf-16-le'), 9, mtime=0)).decode()
    return (f"DECLARE @z varchar(max)='{z}';DECLARE @s nvarchar(max)=CONVERT(nvarchar(max),DECOMPRESS(CAST('' AS xml)"
            f".value('xs:base64Binary(sql:variable(\"@z\"))','varbinary(max)')));"
            "EXEC sys.sp_executesql @s,N'@input nvarchar(max)',@input=@input;")


# SEJ helpers --------------------------------------------------------------------------------------------------------
def parsed(value):
    """The JSON a sql-database-reader answered: parsed when it is text, as it is otherwise."""
    return when(is_kind(value, 'string'),
                lookup({'op': 'try-parse-json', 'value': value, 'stripBom': True}, lit('value')), value)


# A value's form is checked on its JSON text, one test for its kind and its form: a text is quoted, a whole number is
# its digits. Each kernel's matches takes the first match from the start (C# and Node), so a longer alternative comes
# first.
def is_text(value, pattern):
    return matches({'op': 'json-stringify', 'value': value}, '"(?:' + pattern + ')"')


def filled(value):
    return is_text(value, r'[\s\S]+')


def said(value, otherwise):
    return when(filled(value), value, otherwise)


def whole(value, pattern):
    return matches({'op': 'json-stringify', 'value': value}, pattern)


MATCH = '100|[1-9]?[0-9]'
LINE = '[1-9][0-9]{0,6}'
SCALE = '[1-9][0-9]{1,8}|[2-9]'


def shaped(constants, **fields):
    """An object whose constant members are one literal."""
    return merge(lit(constants), obj(**fields))


def object_of(entries_value):
    return {'op': 'object-from-entries', 'value': entries_value}


def entry(key, value):
    return obj(key=key, value=value)


def unless_empty(value, otherwise):
    return let(when(gt(length(var('v')), lit(0)), var('v'), otherwise), v=value)


def language_of(name):
    out = lit(None)
    for language, pattern in reversed(LANGUAGES):
        out = when(matches(name, pattern), lit(language), out)
    return when(is_kind(name, 'string'), out, lit(None))


def checks(r):
    """The request's first fault, or null. r reads a member of the request."""
    f = lambda path: r('file.' + path)
    return when(no(is_text(r('messageId'), MESSAGE)), lit('AGENT_MESSAGE_ID_INVALID'),
           when(no(either(is_kind(r('conversationId'), 'null'), is_text(r('conversationId'), MESSAGE))),
                lit('AGENT_CONVERSATION_ID_INVALID'),
           when(no(both(filled(r('text')), no(gt(length(r('text')), lit(WORDS))))), lit('AGENT_MESSAGE_TEXT_INVALID'),
           when(no(both(is_kind(r('file'), 'object'), is_text(f('name'), FILE), no(gt(length(f('name')), lit(260))),
                        is_text(f('digest'), DIGEST))), lit('AGENT_CODE_FILE_INVALID'),
           when(is_kind(language_of(f('name')), 'null'), lit('AGENT_CODE_LANGUAGE_UNREAD'),
           when(no(both(text(f('content')), no(gt(length(f('content')), lit(CONTENT))))),
                lit('AGENT_CODE_FILE_TOO_LARGE'), lit(None)))))))


def occurrence(status, code, **fields):
    root = lambda path: ref(path, 'root')
    return shaped({'contractId': OCCURRENCE, 'command': CODE, 'status': status},
                  code=code, conversationId=when(is_text(root('conversationId'), MESSAGE), root('conversationId'),
                                                 when(is_text(root('messageId'), MESSAGE), root('messageId'),
                                                      lit(None))), **fields)


def holds(scope):
    """Whether the invocation answered in `scope` (None: the step's input) is ask-model's, with a reading the program
    can be arranged from: a capability id and an entry, given on the file as the estate database read it."""
    reading = ref('result.normalizedResponse.structuredValue', scope)
    return both(eq(ref('executionTarget', scope), lit('ask-model')),
                eq(ref('result.disposition', scope), lit('MODEL_RESPONSE_OBTAINED')), is_kind(reading, 'object'),
                is_text(lookup(reading, lit('capability.id')), ID), is_text(lookup(reading, lit('entry.name')), ENTRY),
                eq(ref('result.receipt.requestLineage.status', scope), lit('READ')))


def refused(code, detail):
    return occurrence('REFUSED', code if isinstance(code, dict) else lit(code), detail=detail,
                      messageId=when(is_text(ref('messageId', 'root'), MESSAGE), ref('messageId', 'root'), lit(None)))


# The program --------------------------------------------------------------------------------------------------------
def program():
    """agent-program.v1 from the reading (`R`), the measured file (`L`), its capability id (`cap`) and the request."""
    root = lambda path: ref(path, 'root')
    r = lambda path: ref(path, 'R')
    s, c, o = (lambda path, name=name: ref(path, name) for name in ('s', 'c', 'o'))
    cap = var('cap')
    is_call = eq(s('kind'), lit('call'))
    key = fmt('{step}-request', step=s('id'))
    port = lambda suffix: fmt('{cap}-{step}' + suffix, cap=cap, step=s('id'))
    the_call = first(var('calls'), 'c', eq(c('step'), s('id')))

    # The circuit, in circuit maintenance's model: each call a request composed and an invocation of the capability
    # bound, each work step a transformation, the given its fields and the outcomes its variants.
    step_constants = {'provider': None, 'dispatch': False, 'language': 'plain', 'request': None, 'digest': None,
                      'binding': '', 'kind': 'transformation'}
    operations = flat(var('steps'), 's', when(
        is_call,
        let(arr(shaped(step_constants, name=key, slot=port('-request-port'), calls=c('capability'),
                       configuration=obj(expression=c('request')), compose=obj(target=c('capability')),
                       **{'for': s('id')}),
                shaped({'kind': 'invocation', 'provider': PLATFORM, 'calls': None, 'dispatch': True, 'language': 'plain',
                        'configuration': INVOKED, 'digest': None, 'binding': json.dumps(INVOKED), 'for': None},
                       name=s('id'), slot=port('-port'), request=key)),
            c=the_call),
        arr(shaped({**step_constants, 'calls': None, 'for': None}, name=s('id'), slot=port('-port'),
                   configuration=obj(expression=s('sej'))))))
    slots = flat(var('steps'), 's', when(
        is_call,
        arr(shaped({'platform': TRANSFORM}, id=port('-request-port')), shaped({'platform': INVOCATION}, id=port('-port'))),
        arr(shaped({'platform': TRANSFORM}, id=port('-port')))))
    providers = concat(
        lit([{'id': PLATFORM, 'name': PLATFORM, 'role': 'platform', 'declared': True, 'fixture': False, 'via': None,
              'emblem': {'id': 'sk-node-platform'}}]),
        each(var('bound'), 'b', shaped({'role': 'capability', 'declared': True, 'fixture': False, 'via': None},
                                       id=var('b'), name=var('b'), emblem=obj(id=var('b')))))
    circuit = shaped(
        {'namespace': NAMESPACE, 'source': None, 'emblem': None, 'label': 'current', 'experience': None,
         'inquiries': [], 'mcp': False},
        name=cap, id=cap,
        words=shaped({'actor': None, 'columns': 'filled'}, intent=r('capability.intent'),
                     outcome=r('capability.outcome'), promise=r('capability.promise')),
        identity=shaped({'siblings': [], 'callers': [], 'product': True, 'domain': None, 'proposed': None,
                         'disposition': None}, family=cap),
        given=obj(contract=fmt('{cap}-request.v1', cap=cap), fields=var('given')),
        event=shaped({'state': 'DRAFT'}, id=fmt('{cap}-requested', cap=cap)),
        providers=providers, slots=slots, operations=operations,
        then=shaped({'named': []}, contract=fmt('{cap}-result.v1', cap=cap),
                    variants=each(var('outcomes'), 'o', obj(id=o('id'), classification=o('classification'),
                                                            when=o('when'))),
                    members=each(var('members'), 'm', obj(name=var('m')))))
    request_schema = shaped(
        {'type': 'object', 'additionalProperties': False},
        required=each(keep(var('given'), 'f', ref('required', 'f')), 'f', ref('name', 'f')),
        properties=object_of(each(var('given'), 'f', entry(ref('name', 'f'), merge(
            ref('schema', 'f'), obj(type=when(eq(ref('type', 'f'), lit('enum')), lit('string'), ref('type', 'f'))))))))
    result_schema = shaped(
        {'type': 'object', 'required': ['contractId', 'status']},
        properties=merge(object_of(each(var('members'), 'm', entry(var('m'), lit({})))),
                         obj(contractId=obj(const=fmt('{cap}-result.v1', cap=cap)),
                             status=obj(enum=each(var('outcomes'), 'o', o('id'))))))

    # What the person reads beside the circuit: each construct, each call bound, the blueprint and the parity.
    k = lambda path: ref(path, 'k')
    constructs = each(keep(items(r('constructs')), 'k', both(
        is_text(k('id'), ID), is_kind(k('lines'), 'array'), eq(length(k('lines')), lit(2)),
        {'op': 'every', 'from': k('lines'), 'as': 'n', 'where': whole(var('n'), LINE)},
        filled(k('text')), filled(k('says')), includes(lit(CONSTRUCT_KINDS), k('kind')), is_text(k('becomes.part'), PART))),
        'k', obj(id=k('id'), lines=k('lines'), text=k('text'), kind=k('kind'), says=k('says'),
                 becomes=merge(obj(part=k('becomes.part')),
                               when(some(var('steps'), 's', eq(s('id'), k('becomes.step'))),
                                    obj(step=k('becomes.step')), lit({})))))
    x = lambda path: ref(path, 'x')
    calls = each(var('calls'), 'c', merge(
        obj(step=c('step'), code=said(c('code'), c('step')), capability=c('capability'),
            words=unless_empty(keep(items(c('words')), 'w', filled(var('w'))), arr(c('capability'))),
            candidates=unless_empty(
                each(keep(items(c('candidates')), 'x', both(is_kind(var('x'), 'object'),
                                                            includes(var('weighed'), x('capability')),
                                                            whole(x('match'), MATCH), filled(x('gives')))),
                     'x', obj(capability=x('capability'), match=x('match'), gives=x('gives'),
                              lacks=when(is_kind(x('lacks'), 'string'), x('lacks'), lit('')))),
                arr(shaped({'match': 0, 'gives': 'The capability bound to this call.', 'lacks': ''},
                           capability=c('capability'))))),
        when(is_text(c('gives'), POINTER), obj(gives=c('gives')), lit({}))))
    feature = r('feature')
    specification = obj(
        capability=obj(id=cap, promise=r('capability.promise')),
        feature=when(both(is_kind(feature, 'object'), filled(r('feature.title')), is_kind(r('feature.narrative'), 'array'),
                          is_kind(r('feature.scenarios'), 'array')),
                     feature, shaped({'narrative': [], 'scenarios': []}, title=r('capability.title'))),
        scenarios=each(var('outcomes'), 'o', obj(
            id=lower(o('id')), event=obj(steps=each(var('steps'), 's', obj(name=s('id')))),
            then=obj(outcomes=arr(o('id'))))),
        providers=each(var('bound'), 'b', obj(id=var('b'))),
        experience=obj(outcomes=each(var('outcomes'), 'o', obj(outcome=o('id'), say=o('say')))))
    sej = object_of(each(var('steps'), 's', when(is_call, let(entry(key, c('request')), c=the_call),
                                                  entry(s('id'), s('sej')))))
    raises = r('parity.raises')
    return let(
        shaped({'contractId': 'agent-program.v1', 'observed': None},
               programId=cap, title=r('capability.title'), language=ref('language', 'L'),
               file=obj(name=root('file.name'), digest=root('file.digest')), code=ref('text', 'L'),
               entry=merge(obj(name=r('entry.name')), when(gt(length(entries(var('deps'))), lit(0)),
                                                           obj(deps=var('deps')), lit({}))),
               constructs=constructs, calls=calls, specification=specification,
               revisions=arr(obj(n=lit(1), note=fmt('Read from {name}.', name=root('file.name')), sej=sej)),
               parity=obj(returns=unless_empty(var('returns'), lit([{'code': 'status', 'circuit': 'status'}])),
                          raises=object_of(keep(entries(when(is_kind(raises, 'object'), raises, lit({}))), 'x',
                                                is_text(x('value'), 'admission|' + OUTCOME)))),
               examples=var('examples'), run=ref('0.id', 'examples'),
               built=shaped({'layout': []}, cap=cap, request=request_schema, result=result_schema,
                            revisions=obj(**{'1': shaped({'roles': [], 'runs': {}}, circuit=circuit)}))),
        weighed=each(items(ref('candidates', 'L')), 'x', x('capability')),
        read=keep(items(r('steps')), 's', both(is_text(s('id'), ID),
                                               either(both(eq(s('kind'), lit('work')), is_kind(s('sej.op'), 'string')),
                                                      is_call))),
        calls=keep(items(r('calls')), 'c', both(
            is_text(c('capability'), ID), includes(var('weighed'), c('capability')),
            is_kind(c('request.op'), 'string'), some(var('read'), 's', both(eq(s('id'), c('step')), is_call)))),
        # A call step the reading names no call for is left out.
        steps=keep(var('read'), 's', either(no(is_call), some(var('calls'), 'c', eq(c('step'), s('id'))))),
        bound=unique(each(var('calls'), 'c', c('capability'))),
        given=each(keep(items(r('given')), 'f', both(is_text(ref('name', 'f'), ENTRY))),
                   'f', obj(name=ref('name', 'f'),
                            type=when(includes(lit(TYPES), ref('type', 'f')), ref('type', 'f'), lit('string')),
                            required=eq(ref('required', 'f'), lit(True)),
                            schema=when(is_kind(ref('schema', 'f'), 'object'), ref('schema', 'f'), lit({})))),
        outcomes=keep(items(r('outcomes')), 'o', both(
            is_text(o('id'), OUTCOME), includes(lit(['success', 'failure']),
                                                                             o('classification')),
            filled(o('say')), is_kind(o('when'), 'object'))),
        examples=each(keep(items(r('examples')), 'e', both(
            is_text(ref('id', 'e'), ID), filled(ref('label', 'e')),
            is_kind(ref('args', 'e'), 'object'), is_kind(ref('given', 'e'), 'object'))),
            'e', obj(id=ref('id', 'e'), label=ref('label', 'e'), args=ref('args', 'e'), given=ref('given', 'e'))),
        returns=each(keep(items(r('parity.returns')), 'p', both(
            filled(ref('code', 'p')), is_text(ref('circuit', 'p'), MEMBER))),
            'p', merge(obj(code=ref('code', 'p'), circuit=ref('circuit', 'p')),
                       when(whole(ref('scale', 'p'), SCALE), obj(scale=ref('scale', 'p')), lit({})))),
        members=unique(keep(each(var('returns'), 'p', ref('circuit', 'p')), 'm', no(eq(var('m'), lit('status'))))),
        deps=object_of(keep(entries(when(is_kind(r('entry.deps'), 'object'), r('entry.deps'), lit({}))), 'x',
                            some(var('calls'), 'c', eq(c('step'), x('value'))))))


# The turn -----------------------------------------------------------------------------------------------------------
def about(kind, revision=None, **more):
    """What a line is about: a part of the program, by its kind, the program's id, revision and file digest. The
    conversation read gives it the run whose output holds the program."""
    return shaped({'kind': kind, 'revision': revision, 'program': None}, id=var('cap'),
                  digest=ref('file.digest', 'root'), **more)


def line(line_id, kind, words, object_value, **more):
    constants = {'at': 0, 'run': None, 'kind': kind}
    if isinstance(line_id, str):
        constants['lineId'] = line_id
    else:
        more['lineId'] = line_id
    if object_value is None:
        constants['object'] = None
    else:
        more['object'] = object_value
    return shaped(constants, words=words, **more)


def turn_lines():
    """The turn's lines about the program (`P`): the plan, the read, each construct mapped, each call bound, each
    step written as SEJ, the blueprint, the circuit and the finish."""
    p = lambda path: ref(path, 'P')
    root = lambda path: ref(path, 'root')
    k = lambda path: ref(path, 'k')
    circuit = lambda path: ref('built.revisions.1.circuit.' + path, 'P')
    work = keep(circuit('operations'), 'o', both(eq(ref('kind', 'o'), lit('transformation')),
                                                 is_kind(ref('for', 'o'), 'null')))
    return concat(
        arr(line('plan', 'say', fmt("I'll read what {entry} does, bind each call it makes outside itself to the "
                                    "closest capability in the catalogue, and write each step that works a value out "
                                    "as SEJ.", entry=p('entry.name')), None),
            line('read', 'did', fmt('Read {name} · {n} lines, {k} constructs in {entry}', name=root('file.name'),
                                    n=ref('lineCount', 'L'), k=length(p('constructs')), entry=p('entry.name')),
                 about('code')),
            line('mapped', 'group', fmt('Mapped {k} constructs to parts of the circuit', k=length(p('constructs'))),
                 None, members=each(p('constructs'), 'k', shaped(
                     {'run': None},
                     words=fmt('{where} · {says}', says=k('says'),
                               where=when(eq(k('lines.0'), k('lines.1')), fmt('Line {a}', a=k('lines.0')),
                                          fmt('Lines {a}–{b}', a=k('lines.0'), b=k('lines.1')))),
                     object=about('construct', construct=k('id')))))),
        each(p('calls'), 'c', line(
            fmt('call-{step}', step=ref('step', 'c')), 'did',
            fmt('Bound {step} to {capability} · {match}% match', step=ref('step', 'c'),
                capability=ref('capability', 'c'), match=ref('candidates.0.match', 'c')),
            about('call', step=ref('step', 'c')))),
        each(work, 'o', line(fmt('sej-{step}', step=ref('name', 'o')), 'did',
                             fmt('Wrote {step} as SEJ', step=ref('name', 'o')), about('sej', 1, step=ref('name', 'o')))),
        arr(line('blueprint', 'did', fmt('Wrote the blueprint for {cap} · {s} scenarios', cap=var('cap'),
                                         s=length(items(p('specification.feature.scenarios')))), about('blueprint')),
            line('built', 'did', fmt('Laid out {cap} · {f} fields, {s} steps, {o} outcomes', cap=var('cap'),
                                     f=length(circuit('given.fields')), s=length(circuit('operations')),
                                     o=length(circuit('then.variants'))), about('built', 1)),
            line('done', 'done', fmt('Read {name} into {cap}. Neither has run on its examples yet.',
                                     name=root('file.name'), cap=var('cap')), None,
                 finish=shaped({'checked': [], 'open': ['Run the code and the circuit on the same examples.']},
                               changed=arr(fmt('Read {cap} from {name}', cap=var('cap'), name=root('file.name')))))))


# The command --------------------------------------------------------------------------------------------------------
def read_code(read_sql):
    """read-code-into-circuit's graph. read_sql: the estate read `read-code-file`, as declared."""
    c = CODE
    g = Graph(c, "Read a code file the person attached into a capability circuit, as a turn of their conversation: "
                 "its constructs, each outside call bound to the closest catalogue capability, each step that works "
                 "a value out as SEJ, the blueprint and the circuit, without running the code.",
              c + '-request.v1', OCCURRENCE)
    root = lambda path: ref(path, 'root')
    m = lambda path: ref(path, 'm')
    sql = lambda statement, request: obj(
        executionTarget=lit('sql-database-reader'), executionNamespace=lit(NAMESPACE),
        executionScenario=lit('sql-database-reader'), inputType=lit('json'),
        dispatchRequest=shaped({'dataSource': 'sfx-estate-database', 'statement': statement, 'resultColumn': 'value'},
                               input=request))
    check = let(sql(packed(read_sql), obj(fault=var('fault'), content=when(is_kind(var('fault'), 'null'),
                                                                            root('file.content'), lit(None)))),
                fault=checks(root))
    asked = lambda request_id: shaped(
        {'executionTarget': 'ask-model', 'executionNamespace': NAMESPACE, 'executionScenario': 'ask-model',
         'inputType': 'json'},
        dispatchRequest=shaped(
            {'modelRole': c, 'modelProvider': MODEL_PROVIDER},
            requestId=fmt(request_id, message=root('messageId')),
            requestLineage=obj(status=m('status'), digest=m('digest'), lineCount=m('lineCount'), text=m('text'),
                               candidates=m('candidates'), language=var('language')),
            modelRequest=obj(
                interaction=obj(messages=arr(
                    shaped({'role': 'system'}, content=m('rules')),
                    shaped({'role': 'user'}, content=fmt(
                        'The file {name} ({language}), {n} lines:\n\n{numbered}\n\nThe candidates: the catalogue '
                        'capabilities whose names share the most words with this code, each with its promise:\n'
                        '{candidates}\n\nWhat the person asked: {asked}',
                        name=root('file.name'), language=var('language'), n=m('lineCount'),
                        numbered=m('numbered'), candidates={'op': 'json-stringify', 'value': m('candidates')},
                        asked=root('text'))))),
                responsePolicy=shaped({'format': 'json', 'maximumOutputTokens': 16000, 'temperature': 0},
                                      schema=m('schema')))))
    # A file that is not the one named, or not text, and a request that does not hold, are answered as found.
    echo = sql(ECHO, obj(status=said(m('status'), lit('UNREAD'))))
    # The model is asked with the file as the estate database measured it: once, and once more when its first answer
    # holds no reading (staging run 422ebce1: ask-model's normalize step failed after the provider answered).
    asking = lambda request_id: let(
        when(both(eq(m('status'), lit('READ')), eq(m('digest'), root('file.digest'))), asked(request_id), echo),
        m=parsed(ref('result.value')), language=language_of(root('file.name')))
    # What the answer reads of a model's answer, carried through the estate database's echo when it is not asked again.
    carried = obj(executionTarget=ref('executionTarget'), result=obj(
        disposition=ref('result.disposition'), value=ref('result.value'),
        normalizedResponse=obj(structuredValue=ref('result.normalizedResponse.structuredValue')),
        receipt=obj(requestLineage=ref('result.receipt.requestLineage'))))
    again = when(both(eq(ref('executionTarget'), lit('ask-model')), no(holds(None))), check,
                 sql(ECHO, obj(kept=carried)))
    kept = ref('kept', 'k')
    reask = let(when(is_kind(kept, 'object'), sql(ECHO, obj(kept=kept)), asking('read-code-{message}-again')),
                k=parsed(ref('result.value')))
    found = ref('status', 'e')
    evidence = lambda path: ref('result.' + path, 'X')
    reading = evidence('normalizedResponse.structuredValue')
    P = lambda path: ref(path, 'P')
    refusal = lambda code, detail=None: lit({'code': code, 'detail': detail})
    answer = let(
        when(is_kind(var('refusal'), 'null'),
             occurrence('KEPT', lit(None), messageId=root('messageId'), text=root('text'),
                        attach=obj(name=root('file.name'), digest=root('file.digest')), about=lit(None),
                        turn=shaped({'state': 'done'}, turnId=root('messageId'), lines=turn_lines()),
                        program=var('P'), **{'as': lit('turn')}),
             refused(ref('code', 'refusal'), ref('detail', 'refusal'))),
        # The model's answer, as carried when it was not asked again.
        k=parsed(ref('result.value')), X=when(is_kind(kept, 'object'), kept, carried),
        e=parsed(evidence('value')),
        R=reading, cap=lookup(reading, lit('capability.id')), L=evidence('receipt.requestLineage'),
        held=holds('X'),
        P=when(var('held'), program(), lit(None)),
        # What the command refuses, or null: what the estate database found, a reading the model did not give, or
        # a reading left without a call, a construct or an example.
        refusal=when(
            eq(ref('executionTarget', 'X'), lit('sql-database-reader')),
            when(eq(found, lit('READ')), refusal('AGENT_CODE_DIGEST_MISMATCH'),
                 when(is_text(found, 'AGENT_[A-Z_]+'), obj(code=lit('AGENT_CODE_INVALID'), detail=found),
                      obj(code=fmt('AGENT_CODE_{status}', status=said(found, lit('UNREAD'))), detail=lit(None)))),
            when(no(var('held')),
                 obj(code=lit('AGENT_CODE_UNREAD'), detail=said(evidence('disposition'), lit('MODEL_RESPONSE_UNREAD'))),
                 when(both(gt(length(P('calls')), lit(0)), gt(length(P('constructs')), lit(0)),
                           gt(length(P('examples')), lit(0))),
                      lit(None), refusal('AGENT_CODE_UNREAD', 'READING_INCOMPLETE')))))
    g.scenario(c, c + '-request.v1', OCCURRENCE, [
        g.sej(c, 'check', check),
        g.port(c, 'measure', INVOCATION, INVOKE),
        g.sej(c, 'ask', asking('read-code-{message}')),
        g.port(c, 'read', INVOCATION, INVOKE),
        g.sej(c, 'again', again),
        g.port(c, 'remeasure', INVOCATION, INVOKE),
        g.sej(c, 'reask', reask),
        g.port(c, 'reread', INVOCATION, INVOKE),
        g.sej(c, 'answer', answer),
    ], True)
    return g
