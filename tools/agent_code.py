"""read-code-into-circuit: a code file the person attached, read into a capability circuit (sfx-platform
docs/request-coding-agent-backends-2026-12-08.md, "Code into a circuit"; the sfx-website design coding-agent, README
"Code into a circuit" and its need of the same name), by its own language's mechanics (sfx-platform
docs/sla/authoring-sla.md, Source into declarations, SRC-01 to SRC-07).

The person's word admits it, from the coding agent's composer, with the message and the file. It is a turn of the
conversation, kept as the caller's own run as every agent command is: its output is an agent-occurrence.v1 whose turn
tells the reading in lines, each line about the program naming it, and whose `program` is the program itself,
agent-program.v1 (sfx-platform live-circuit/circuit/agent/contracts/program.schema.json). The conversation read gives
each program line its run as `object.program`, and the page reads the program from that run's output.

Nothing in this file knows a language. The file is parsed by the parser its language's mapping authority declares
(sidefx:authorities/<language>-syntax-mappings.v1, tools/source_reading), and its structure is derived from that
syntax tree by the one derivation every language shares (declarations/33-agent-code.estate-reads.sql
`observe-source`), which reads the same authority. A model is asked only what the source leaves to words
(source-reading-questions.v1), by name-source-reading, and its words are read only under the ids the derivation gave.

Its steps, each a declared port:
  check    the request held, and the file sent to the estate database: `read-code-file` measures its bytes against the
           digest the person kept, reads them as text, and answers the parser its language's authority declares; a
           request that does not hold sends its fault instead, which the read answers as its status;
  measure  sql-database-reader on sfx-estate-database;
  parse    the file's text sent to its language's parser command (parse-node-syntax, parse-python-syntax), which runs on
           a kernel of that language; a file not read is carried on through the estate database's echo;
  parsed   the parser command (or the echo);
  observe  the syntax tree, with the file, sent to the estate database: `observe-source` derives the reading from it
           by the language's authority, each element with its provenance (SRC-06);
  observed sql-database-reader on sfx-estate-database (or the echo);
  name     the reading sent to name-source-reading, which asks the model the typed questions and answers the reading
           with the words given, or its derived words where none were given;
  named    name-source-reading (or the echo);
  answer   the occurrence: the program arranged from the reading, its circuit in circuit maintenance's model (the parts
           js/layout.js lays out), and the turn's lines. Only a file not read, not parsed or not observed is refused.
Nothing here runs the code or the circuit: what each returns on the examples is run-code-on-examples' to observe.

A publication carries every command's whole document, so the statements travel compressed, as sfx-platform
docs/coding-agent/follow-agent-conversations/form.mjs packs its own, and the steps repeat no expression: each constant
part of what they answer is one literal.
"""
import base64
import gzip
import json
import re

from catalog_declarations import (
    INVOKE, NAMESPACE, Graph, arr, both, concat, each, either, entries, eq, first, flat, fmt, gt, includes, is_kind,
    items, keep, length, let, lit, lookup, lower, matches, merge, no, obj, ref, some, text, unique, var, when)

CODE = 'read-code-into-circuit'
NAMING = 'name-source-reading'
NAMED = 'source-reading-named.v1'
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
LANGUAGES = [('node', r'[\s\S]*\.(mjs|cjs|js|jsx|ts|mts|cts|tsx)'), ('python', r'[\s\S]*\.py'),
             ('csharp', r'[\s\S]*\.cs'), ('java', r'[\s\S]*\.java')]
CONSTRUCT_KINDS = ['signature', 'parameter', 'default', 'guard', 'call', 'prompt', 'schema', 'secret', 'catch',
                   'branch', 'condition', 'lookup', 'arithmetic', 'rounding', 'return', 'raise']
TYPES = ['string', 'integer', 'number', 'boolean', 'object', 'array', 'enum']
PLATFORM = 'ScenarioKernel.NodePlatform'
TRANSFORM = 'sda-authority-transformation-port.v1'
INVOCATION = 'generic-capability-invocation.v1'
INVOKED = {**INVOKE, 'providerId': PLATFORM}
ECHO = 'SELECT @input AS value;'
# What the reading carries to the model and to the answer of the observation observe-source answered: never its tree.
CARRIED = ['status', 'language', 'file', 'text', 'lineCount', 'numbered', 'questions', 'parser', 'mappings', 'entry', 'bindings',
           'unresolved', 'reading']


# The estate statement -----------------------------------------------------------------------------------------------
def minified(sql):
    """A statement without its full-line comments and its spare white space: outside its literals (the even pieces
    between single quotes) each run of white space becomes one space, and none is kept beside punctuation."""
    kept = '\n'.join(line for line in sql.replace('\r\n', '\n').split('\n') if not line.lstrip().startswith('--'))
    return "'".join(piece if i % 2 else re.sub(r' ?([,()=;<>+*/]) ?', r'\1', re.sub(r'\s+', ' ', piece))
                    for i, piece in enumerate(kept.split("'"))).strip()


def packed(sql):
    """The read compressed: the estate database decodes its UTF-16LE bytes and runs them with @input bound as a
    separate parameter. No request value is part of the SQL."""
    z = base64.b64encode(gzip.compress(minified(sql).encode('utf-16-le'), 9, mtime=0)).decode()
    return (f"DECLARE @z varchar(max)='{z}';DECLARE @s nvarchar(max)=CONVERT(nvarchar(max),DECOMPRESS(CAST('' AS xml)"
            f".value('xs:base64Binary(sql:variable(\"@z\"))','varbinary(max)')));"
            "EXEC sys.sp_executesql @s,N'@input nvarchar(max)',@input=@input;")


def sql(statement, request):
    """A read of the estate database through the declared sql-database-reader, its one JSON column answered."""
    return obj(executionTarget=lit('sql-database-reader'), executionNamespace=lit(NAMESPACE),
               executionScenario=lit('sql-database-reader'), inputType=lit('json'),
               dispatchRequest=shaped({'dataSource': 'sfx-estate-database', 'statement': statement,
                                       'resultColumn': 'value'}, input=request))


def invocation(target, request):
    """A declared command invoked by its id, which a kernel of its own language runs when it is not this one's."""
    return obj(executionTarget=target, executionNamespace=lit(NAMESPACE), executionScenario=target,
               inputType=lit('json'), dispatchRequest=request)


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


def an_object(value):
    return when(is_kind(value, 'object'), value, lit({}))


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


def refused(code, detail):
    return occurrence('REFUSED', code if isinstance(code, dict) else lit(code), detail=detail,
                      messageId=when(is_text(ref('messageId', 'root'), MESSAGE), ref('messageId', 'root'), lit(None)))


# The words ----------------------------------------------------------------------------------------------------------
def name_reading():
    """name-source-reading's graph: the typed questions a reading of source leaves open (SRC-05), declared in the
    estate as source-reading-questions.v1 and carried in the observation, asked of a model; answered as the reading
    with the words the model gave, each keyed by an id the reading holds. When no questions are declared, or the model
    gives no words, the reading is answered with none, so the reading never rests on the model."""
    c = NAMING
    g = Graph(c, "Name what a reading of source its language's mechanics derived leaves to words: ask a model the "
                 "declared typed questions about it, and answer the reading with the words given, keyed by the ids it "
                 "holds, never its structure.", c + '-request.v1', NAMED)
    root = lambda path: ref(path, 'root')
    o = lambda path: ref('observation.' + path, 'root')
    k = lambda path: ref(path, 'k')
    # What the model reads of the reading: the ids it answers about, with the words derived for each.
    reading = obj(
        entry=o('reading.entry.name'),
        given=each(items(o('reading.given')), 'k', obj(name=k('name'), type=k('type'), says=k('schema.description'))),
        steps=each(items(o('reading.steps')), 'k', obj(id=k('id'), says=k('says'), lines=k('lines'))),
        outcomes=each(items(o('reading.outcomes')), 'k', obj(id=k('id'), classification=k('classification'),
                                                             says=k('say'))),
        constructs=each(items(o('reading.constructs')), 'k', obj(id=k('id'), kind=k('kind'), lines=k('lines'),
                                                                 says=k('says'))))
    asked = shaped(
        {'executionTarget': 'ask-model', 'executionNamespace': NAMESPACE, 'executionScenario': 'ask-model',
         'inputType': 'json'},
        dispatchRequest=shaped(
            {'modelProvider': MODEL_PROVIDER},
            modelRole=root('modelRole'), requestId=root('requestId'),
            requestLineage=obj(digest=o('file.digest'), questions=o('questions.authorityId')),
            modelRequest=obj(
                interaction=obj(messages=arr(
                    shaped({'role': 'system'}, content=o('questions.rules')),
                    shaped({'role': 'user'}, content=fmt(
                        'The file {name} ({language}), {n} lines:\n\n{numbered}\n\nThe reading derived from its syntax, '
                        'whose structure is fixed:\n{reading}\n\nWhat the person asked: {asked}',
                        name=o('file.name'), language=o('language'), n=o('lineCount'), numbered=o('numbered'),
                        reading={'op': 'json-stringify', 'value': reading}, asked=said(root('asked'), lit('')))))),
                responsePolicy=shaped({'format': 'json', 'maximumOutputTokens': 8000, 'temperature': 0},
                                      schema=o('questions.schema')))))
    ask = when(both(is_kind(o('questions'), 'object'), filled(o('questions.rules')),
                    is_kind(o('questions.schema'), 'object'), is_text(root('modelRole'), ID),
                    is_text(root('requestId'), MESSAGE)),
               asked, sql(ECHO, lit({'unasked': True})))
    answered = ref('result.normalizedResponse.structuredValue')
    answer = let(
        shaped({'contractId': NAMED, 'status': 'NAMED'},
               observation=root('observation'), words=when(var('held'), answered, lit({})),
               inferred=when(var('held'), obj(questions=o('questions.authorityId'),
                                              version=o('questions.authorityVersion'), modelRole=root('modelRole'),
                                              modelProvider=lit(MODEL_PROVIDER), requestId=root('requestId')),
                             lit(None)),
               unanswered=when(var('held'), lit(None),
                               when(eq(ref('executionTarget'), lit('ask-model')),
                                    said(ref('result.disposition'), lit('MODEL_RESPONSE_UNREAD')),
                                    lit('QUESTIONS_NOT_DECLARED')))),
        held=both(eq(ref('executionTarget'), lit('ask-model')),
                  eq(ref('result.disposition'), lit('MODEL_RESPONSE_OBTAINED')), is_kind(answered, 'object')))
    g.scenario(c, c + '-request.v1', NAMED, [
        g.sej(c, 'ask', ask),
        g.port(c, 'asked', INVOCATION, INVOKE),
        g.sej(c, 'answer', answer),
    ], True)
    return g


# The program --------------------------------------------------------------------------------------------------------
def program():
    """agent-program.v1 from the derived reading (`D`), the observation it is part of (`O`), the words the model gave
    for it (`N.words`), its capability id (`cap`) and the request. Every structural element is the derivation's; a word
    the model gave replaces only the derived words under the same id, and says so in its element's provenance."""
    root = lambda path: ref(path, 'root')
    d = lambda path: ref(path, 'D')
    O = lambda path: ref(path, 'O')
    s, c, o = (lambda path, name=name: ref(path, name) for name in ('s', 'c', 'o'))
    cap = var('cap')
    is_call = eq(s('kind'), lit('call'))
    key = fmt('{step}-request', step=s('id'))
    port = lambda suffix: fmt('{cap}-{step}' + suffix, cap=cap, step=s('id'))
    the_call = first(var('calls'), 'c', eq(c('step'), s('id')))
    word = lambda group, of: lookup(var(group), of)
    how = lambda group, of: when(filled(word(group, of)), lit('inferred'), lit('derived'))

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
        each(var('bound'), 'b', shaped({'role': 'capability', 'fixture': False, 'via': None},
                                       id=var('b'), name=var('b'), emblem=obj(id=var('b')),
                                       declared=no(some(var('calls'), 'c', both(
                                           eq(c('capability'), var('b')), eq(c('binding.status'), lit('DECLARE'))))))))
    circuit = shaped(
        {'namespace': NAMESPACE, 'source': None, 'emblem': None, 'label': 'current', 'experience': None,
         'inquiries': [], 'mcp': False},
        name=cap, id=cap,
        words=shaped({'actor': None, 'columns': 'filled'}, intent=var('intent'), outcome=var('outcome'),
                     promise=var('promise')),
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
    constructs = each(keep(items(d('constructs')), 'k', both(
        is_text(k('id'), ID), is_kind(k('lines'), 'array'), eq(length(k('lines')), lit(2)),
        {'op': 'every', 'from': k('lines'), 'as': 'n', 'where': whole(var('n'), LINE)},
        filled(k('text')), filled(k('says')), includes(lit(CONSTRUCT_KINDS), k('kind')), is_text(k('becomes.part'), PART))),
        'k', obj(id=k('id'), lines=k('lines'), text=k('text'), kind=k('kind'),
                 says=said(word('Wk', k('id')), k('says')),
                 becomes=merge(obj(part=k('becomes.part')),
                               when(some(var('steps'), 's', eq(s('id'), k('becomes.step'))),
                                    obj(step=k('becomes.step')), lit({}))),
                 provenance=merge(an_object(k('provenance')), obj(words=how('Wk', k('id'))))))
    x = lambda path: ref(path, 'x')
    calls = each(var('calls'), 'c', merge(
        obj(step=c('step'), code=said(c('code'), c('step')), capability=c('capability'),
            words=unless_empty(keep(items(c('words')), 'w', filled(var('w'))), arr(c('capability'))),
            candidates=unless_empty(
                each(keep(items(c('candidates')), 'x', both(is_kind(var('x'), 'object'), is_text(x('capability'), ID),
                                                            whole(x('match'), MATCH), filled(x('gives')))),
                     'x', obj(capability=x('capability'), match=x('match'), gives=x('gives'),
                              lacks=when(is_kind(x('lacks'), 'string'), x('lacks'), lit('')))),
                arr(shaped({'match': 100, 'gives': 'The capability bound to this call.', 'lacks': ''},
                           capability=c('capability')))),
            binding=an_object(c('binding')),
            provenance=merge(an_object(c('provenance')), obj(words=how('Ws', c('step'))))),
        when(is_text(c('gives'), POINTER), obj(gives=c('gives')), lit({}))))
    feature = ref('feature', 'W')
    specification = obj(
        capability=obj(id=cap, promise=var('promise')),
        feature=when(both(is_kind(feature, 'object'), filled(ref('feature.title', 'W')),
                          is_kind(ref('feature.narrative', 'W'), 'array'),
                          is_kind(ref('feature.scenarios', 'W'), 'array')),
                     feature, shaped({'narrative': [], 'scenarios': []}, title=var('title'))),
        scenarios=each(var('outcomes'), 'o', obj(
            id=lower(o('id')), event=obj(steps=each(var('steps'), 's', obj(name=s('id')))),
            then=obj(outcomes=arr(o('id'))))),
        providers=each(var('bound'), 'b', obj(id=var('b'))),
        experience=obj(outcomes=each(var('outcomes'), 'o', obj(outcome=o('id'), say=o('say')))))
    sej = object_of(each(var('steps'), 's', when(is_call, let(entry(key, c('request')), c=the_call),
                                                  entry(s('id'), s('sej')))))
    raises = d('parity.raises')
    # What the reading declares (SRC-04): the entry as a DEPENDENCY whose operation is its body as a declared provider
    # program, and the DEPENDENCY each module that program imports is; carried whole when the derivation answered it.
    declares = when(both(is_kind(d('program'), 'object'), is_kind(d('program.status'), 'string')),
                    obj(declares=d('program')), lit({}))
    return let(
        merge(shaped({'contractId': 'agent-program.v1', 'observed': None},
               programId=cap, title=var('title'), language=O('language'),
               file=obj(name=root('file.name'), digest=root('file.digest')), code=O('text'),
               entry=merge(obj(name=d('entry.name')), when(gt(length(entries(var('deps'))), lit(0)),
                                                           obj(deps=var('deps')), lit({}))),
               constructs=constructs, calls=calls, specification=specification,
               revisions=arr(obj(n=lit(1), note=fmt('Read from {name}.', name=root('file.name')), sej=sej)),
               parity=obj(returns=unless_empty(var('returns'), lit([{'code': 'status', 'circuit': 'status'}])),
                          raises=object_of(keep(entries(an_object(raises)), 'x',
                                                is_text(x('value'), 'admission|' + OUTCOME)))),
               examples=var('examples'), run=when(gt(length(var('examples')), lit(0)), ref('0.id', 'examples'), lit(None)),
               provenance=obj(derived=obj(parser=O('parser.revision'), mappings=O('mappings.id'),
                                          version=O('mappings.version'), digest=O('mappings.digest')),
                              inferred=ref('inferred', 'N'), unanswered=ref('unanswered', 'N')),
               built=shaped({'layout': []}, cap=cap, request=request_schema, result=result_schema,
                            revisions=obj(**{'1': shaped({'roles': [], 'runs': {}}, circuit=circuit)}))),
              declares),
        W=an_object(ref('words', 'N')),
        Wc=an_object(ref('capability', 'W')), Wg=an_object(ref('given', 'W')), Ws=an_object(ref('steps', 'W')),
        Wo=an_object(ref('outcomes', 'W')), Wk=an_object(ref('constructs', 'W')),
        title=said(ref('title', 'Wc'), d('entry.name')),
        promise=said(ref('promise', 'Wc'), fmt('What {entry} in {name} answers.', entry=d('entry.name'),
                                                name=root('file.name'))),
        intent=said(ref('intent', 'Wc'), fmt('{entry} as {name} writes it, read from its syntax.',
                                              entry=d('entry.name'), name=root('file.name'))),
        read=each(keep(items(d('steps')), 's', both(is_text(s('id'), ID),
                                                    either(both(eq(s('kind'), lit('work')), is_kind(s('sej.op'), 'string')),
                                                           is_call))),
                  's', merge(var('s'), obj(says=said(word('Ws', s('id')), s('says'))))),
        calls=keep(items(d('calls')), 'c', both(
            is_text(c('capability'), ID), is_kind(c('request.op'), 'string'),
            some(var('read'), 's', both(eq(s('id'), c('step')), is_call)))),
        # A call step the reading names no call for is left out.
        steps=keep(var('read'), 's', either(no(is_call), some(var('calls'), 'c', eq(c('step'), s('id'))))),
        bound=unique(each(var('calls'), 'c', c('capability'))),
        given=each(keep(items(d('given')), 'f', is_text(ref('name', 'f'), ENTRY)),
                   'f', obj(name=ref('name', 'f'),
                            type=when(includes(lit(TYPES), ref('type', 'f')), ref('type', 'f'), lit('string')),
                            required=eq(ref('required', 'f'), lit(True)),
                            schema=merge(an_object(ref('schema', 'f')), obj(description=said(
                                word('Wg', ref('name', 'f')), said(ref('schema.description', 'f'), ref('name', 'f'))))))),
        outcomes=each(keep(items(d('outcomes')), 'o', both(
            is_text(o('id'), OUTCOME), includes(lit(['success', 'failure']), o('classification')),
            is_kind(o('when'), 'object'))),
            'o', obj(id=o('id'), classification=o('classification'), when=o('when'),
                     say=said(word('Wo', o('id')), said(o('say'), o('id'))))),
        outcome=said(ref('outcome', 'Wc'), fmt('Ends in one of its {n} outcomes.', n=length(var('outcomes')))),
        # Examples are the model's (SRC-05, acceptance examples): called by the names the reading gives, or left out.
        examples=each(keep(items(ref('examples', 'W')), 'e', both(
            is_text(ref('id', 'e'), ID), filled(ref('label', 'e')), is_kind(ref('args', 'e'), 'object'),
            {'op': 'every', 'from': entries(an_object(ref('args', 'e'))), 'as': 'a',
             'where': some(var('given'), 'f', eq(ref('name', 'f'), ref('key', 'a')))})),
            'e', obj(id=ref('id', 'e'), label=ref('label', 'e'), args=ref('args', 'e'), given=ref('args', 'e'))),
        returns=each(keep(items(d('parity.returns')), 'p', both(
            filled(ref('code', 'p')), is_text(ref('circuit', 'p'), MEMBER))),
            'p', merge(obj(code=ref('code', 'p'), circuit=ref('circuit', 'p')),
                       when(whole(ref('scale', 'p'), SCALE), obj(scale=ref('scale', 'p')), lit({})))),
        members=unique(keep(each(var('returns'), 'p', ref('circuit', 'p')), 'm', no(eq(var('m'), lit('status'))))),
        deps=object_of(keep(entries(an_object(d('entry.deps'))), 'x',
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
    declared = keep(p('calls'), 'c', eq(ref('binding.status', 'c'), lit('DECLARE')))
    return concat(
        arr(line('plan', 'say', fmt("I'll parse {name} with its own language's parser, derive what {entry} does from "
                                    "its syntax by the {language} mappings, bind each call it makes outside itself to "
                                    "the dependency that declares it, and ask only for the words.",
                                    name=root('file.name'), entry=p('entry.name'), language=p('language')), None),
            line('read', 'did', fmt('Read {name} · {n} lines, {k} constructs in {entry}', name=root('file.name'),
                                    n=ref('lineCount', 'O'), k=length(p('constructs')), entry=p('entry.name')),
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
            fmt('Bound {step} to {capability} · {how}', step=ref('step', 'c'), capability=ref('capability', 'c'),
                how=when(eq(ref('binding.status', 'c'), lit('DECLARE')), lit('declared from this reading'),
                         lit('declared'))),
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
                 finish=shaped({'checked': []},
                               changed=arr(fmt('Read {cap} from {name}', cap=var('cap'), name=root('file.name'))),
                               open=concat(
                                   when(gt(length(declared), lit(0)),
                                        arr(fmt('Declare the {n} dependencies its calls name that the estate does not '
                                                'hold yet.', n=length(unique(each(declared, 'c',
                                                                                   ref('capability', 'c')))))),
                                        lit([])),
                                   lit(['Run the code and the circuit on the same examples.']))))))


# The command --------------------------------------------------------------------------------------------------------
def read_code(read_sql, observe_sql):
    """read-code-into-circuit's graph. read_sql and observe_sql: the estate reads `read-code-file` and
    `observe-source`, as declared."""
    c = CODE
    g = Graph(c, "Read a code file the person attached into a capability circuit, as a turn of their conversation: "
                 "parsed by its own language's parser, its structure derived from that syntax by its language's "
                 "mapping authority, each outside call bound to the dependency that declares it, and only its words "
                 "asked of a model, without running the code.",
              c + '-request.v1', OCCURRENCE)
    root = lambda path: ref(path, 'root')
    m = lambda path: ref(path, 'm')
    O = lambda path: ref(path, 'O')
    named = lambda name: when(is_kind(var('fault'), 'null'), name, lit(None))
    check = let(sql(packed(read_sql), obj(fault=var('fault'), content=named(root('file.content')),
                                          name=named(root('file.name')), language=named(language_of(root('file.name'))))),
                fault=checks(root))
    # What is found when the file is not read, parsed or observed is carried on through the estate database's echo.
    echo = lambda found: sql(ECHO, obj(found=found))
    parse = let(
        when(is_kind(var('found'), 'null'),
             invocation(m('parser.capability'), merge(obj(name=root('file.name'), source=m('text')),
                                                      an_object(m('parser.request')))),
             echo(var('found'))),
        m=parsed(ref('result.value')),
        found=when(eq(m('status'), lit('READ')),
                   when(no(eq(m('digest'), root('file.digest'))), lit('DIGEST_MISMATCH'),
                        when(is_text(m('parser.capability'), ID), lit(None), lit('MAPPINGS_NOT_DECLARED'))),
                   said(m('status'), lit('UNREAD'))))
    observe = when(eq(ref('executionTarget'), lit('sql-database-reader')),
                   echo(said(ref('found', 'e'), lit('UNREAD'))),
                   sql(packed(observe_sql), obj(language=language_of(root('file.name')), name=root('file.name'),
                                                digest=root('file.digest'), content=root('file.content'),
                                                syntax=ref('result.tree'))))
    observe = let(observe, e=parsed(ref('result.value')))
    name = let(
        when(both(eq(O('status'), lit('OBSERVED')), is_text(O('entry.name'), ENTRY)),
             invocation(lit(NAMING), obj(observation=obj(**{member: O(member) for member in CARRIED}),
                                         asked=root('text'), modelRole=lit(CODE),
                                         requestId=fmt('read-code-{message}', message=root('messageId')))),
             echo(said(O('found'), when(eq(O('status'), lit('OBSERVED')), lit('NO_ENTRY'),
                                         said(O('status'), lit('UNREAD')))))),
        O=parsed(ref('result.value')))
    N = lambda path: ref(path, 'N')
    found = ref('found', 'e')
    answer = let(
        when(is_kind(var('refusal'), 'null'),
             occurrence('KEPT', lit(None), messageId=root('messageId'), text=root('text'),
                        attach=obj(name=root('file.name'), digest=root('file.digest')), about=lit(None),
                        turn=shaped({'state': 'done'}, turnId=root('messageId'), lines=turn_lines()),
                        program=var('P'), **{'as': lit('turn')}),
             refused(ref('code', 'refusal'), ref('detail', 'refusal'))),
        named=both(eq(ref('executionTarget'), lit(NAMING)), eq(ref('result.status'), lit('NAMED')),
                   eq(ref('result.observation.status'), lit('OBSERVED')),
                   is_kind(ref('result.observation.reading'), 'object')),
        N=ref('result'), O=N('observation'), D=N('observation.reading'),
        cap=N('observation.reading.capability.id'),
        e=when(eq(ref('executionTarget'), lit('sql-database-reader')), parsed(ref('result.value')), lit({})),
        P=when(var('named'), program(), lit(None)),
        # What the command refuses, or null: what was found of the file when it was not read, parsed or observed, or
        # a reading whose naming did not answer.
        refusal=when(
            var('named'),
            when(both(is_text(var('cap'), ID), gt(length(ref('constructs', 'P')), lit(0))), lit(None),
                 lit({'code': 'AGENT_CODE_UNREAD', 'detail': 'READING_INCOMPLETE'})),
            when(eq(ref('executionTarget'), lit(NAMING)),
                 lit({'code': 'AGENT_CODE_UNREAD', 'detail': 'READING_UNNAMED'}),
                 when(is_text(found, 'AGENT_[A-Z_]+'), obj(code=lit('AGENT_CODE_INVALID'), detail=found),
                      obj(code=fmt('AGENT_CODE_{status}', status=said(found, lit('UNREAD'))), detail=lit(None))))))
    g.scenario(c, c + '-request.v1', OCCURRENCE, [
        g.sej(c, 'check', check),
        g.port(c, 'measure', INVOCATION, INVOKE),
        g.sej(c, 'parse', parse),
        g.port(c, 'parsed', INVOCATION, INVOKE),
        g.sej(c, 'observe', observe),
        g.port(c, 'observed', INVOCATION, INVOKE),
        g.sej(c, 'name', name),
        g.port(c, 'named', INVOCATION, INVOKE),
        g.sej(c, 'answer', answer),
    ], True)
    return g
