"""The API catalogue's engineering reads of SQL as host catalog capabilities (features/engineering-sql-reads.feature).

sfx-platform's API catalogue (`/circuit/api-catalogue`, docs/request-api-catalogue-engineering-2026-12-08.md there)
draws the estate's and the identity database's SQL objects from the reads its command table names
(live-circuit/circuit/api-catalogue/data/commands.json) and holds each answer to its contract
(contracts/engineering.schema.json). Each read sends one statement of
declarations/32-engineering-sql.reads.sql through the declared sql-database-reader, on sfx-estate-database or
sfx-identity-database. Nothing is installed in either database.

    python tools/build-engineering-catalog.py

writes catalog/engineering/<capability>/{capability.json, fixtures.json, operation.json}.
"""
import base64
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog_declarations import (  # noqa: E402
    INVOKE, NAMESPACE, Graph, both, eq, includes, is_kind, let, lit, lookup, matches, no, obj, ref, var, when)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'catalog' / 'engineering'
READS = ROOT / 'declarations' / '32-engineering-sql.reads.sql'
DATABASES = {'estate': 'sfx-estate-database', 'identity': 'sfx-identity-database'}
OBJECT = r'^[A-Za-z_][A-Za-z0-9_]{0,127}\.[A-Za-z_][A-Za-z0-9_]{0,127}$'
DIGEST = r'^[0-9a-f]{64}$'
CURSOR = r'^[0-9]{1,19}$'
# The statement a request that fails its own rules is sent instead of a read: it reads nothing, and its answer names
# the rule, so the capability refuses with it.
INVALID = "SET NOCOUNT ON;\nSELECT N'{\"status\":\"INVALID\"}' AS value;"


def statement(name):
    """The read a `-- read: <name>` line opens, to the next one, without its full-line comments."""
    reads, current = {}, None
    for line in READS.read_text(encoding='utf-8').splitlines():
        if line.startswith('-- read: '):
            current = reads.setdefault(line[len('-- read: '):].strip(), [])
        elif current is not None and line.strip() and not line.lstrip().startswith('--'):
            current.append(line)
    if not reads.get(name):
        raise ValueError('ENGINEERING_SQL_READ_MISSING: ' + name)
    return '\n'.join(reads[name])


def parse_json(value):
    return {'op': 'try-parse-json', 'value': value, 'stripBom': True}


def is_database(value):
    return includes(lit(list(DATABASES)), value)


def source_of(database):
    """The data source a database's reads go through: the identity database's own, else the estate's."""
    return when(eq(database, lit('identity')), lit(DATABASES['identity']), lit(DATABASES['estate']))


def reader(data_source, sent, request):
    """A read through the declared sql-database-reader, its one JSON column answered."""
    return obj(executionTarget=lit('sql-database-reader'), executionNamespace=lit(NAMESPACE),
               executionScenario=lit('sql-database-reader'), inputType=lit('json'),
               dispatchRequest=obj(dataSource=data_source, statement=sent, resultColumn=lit('value'), input=request))


def answered(path='result.value'):
    """The JSON a sql-database-reader answered: parsed when it is text, as it is otherwise."""
    value = ref(path)
    return when(is_kind(value, 'string'), lookup(parse_json(value), lit('value')), value)


def refusal(code):
    return obj(code=lit(code), message=lit(code))


def finish(graph):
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
        'input': inputs,
        'meaning': meaning, 'telemetry': telemetry,
        'segments': {str(i): s for i, s in enumerate(['', 'sfx', 'v1', *segments])}}


def three_step(c, responsibility, request_contract, answer_contract, prepare, answer):
    g = Graph(c, responsibility, request_contract, answer_contract)
    g.scenario(c, request_contract, answer_contract, [
        g.sej(c, 'prepare', prepare),
        g.port(c, 'read', 'generic-capability-invocation.v1', INVOKE),
        g.sej(c, 'answer', answer),
    ], True)
    return finish(g)


def unavailable(code):
    """What the read answers when the reader answered no JSON object: its failure, said as the read's own code."""
    return refusal(code)


# Reads --------------------------------------------------------------------------------------------------------------
def read_inventory():
    """GET /engineering/sql/{database}/objects: every object one database holds, as installed."""
    c = 'read-estate-sql-inventory'
    page = var('page')
    valid = is_database(ref('database'))
    document = three_step(
        c, "List every procedure, function, view, trigger and table the estate's or the identity database holds, as "
           "installed.",
        'read-estate-sql-inventory-request.v1', 'estate-sql-inventory.v1',
        reader(source_of(ref('database')), when(valid, lit(statement(c)), lit(INVALID)), obj()),
        let(when(eq(ref('status', 'page'), lit('INVALID')), refusal('ENGINEERING_SQL_DATABASE_INVALID'),
                 when(both(is_kind(page, 'object'), is_kind(ref('objects', 'page'), 'array')),
                      obj(contractId=lit('estate-sql-inventory.v1'), database=ref('database', 'root'),
                          name=ref('name', 'page'), readAt=ref('readAt', 'page'), objects=ref('objects', 'page')),
                      unavailable('ENGINEERING_SQL_UNAVAILABLE'))),
            page=answered()))
    return document, [], operation(
        c, '/engineering/sql/{database}/objects', ['engineering', 'sql', {'param': 'database'}, 'objects'],
        'estate-sql-inventory.v1',
        "Every procedure, function, view, trigger and table one database holds, as installed: its schema, name, type, "
        "length, the SHA-256 of its installed definition (the digest the estate's record keeps), when it last "
        "changed, how many objects it uses and is used by, and a table's column count. {database} is estate or "
        "identity; any other answers 422 ENGINEERING_SQL_DATABASE_INVALID.",
        'engineering.sql.inventory', {'database': '$path.database'})


def read_object():
    """GET /engineering/sql/{database}/objects/{object}: one object whole."""
    c = 'read-estate-sql-object'
    page = var('page')
    valid = both(is_database(ref('database')), is_kind(ref('object'), 'string'), matches(ref('object'), OBJECT))
    sent = when(valid, when(eq(ref('database'), lit('identity')), lit(statement('read-identity-sql-object')),
                            lit(statement(c))),
                lit(INVALID))
    found = obj(contractId=lit('estate-sql-object.v1'), database=ref('database', 'root'),
                object=ref('object', 'page'), type=ref('type', 'page'), digest=ref('digest', 'page'),
                source=ref('source', 'page'), columns=ref('columns', 'page'), uses=ref('uses', 'page'),
                usedBy=ref('usedBy', 'page'), runBy=ref('runBy', 'page'))
    document = three_step(
        c, "Read one SQL object of the estate's or the identity database whole: its installed definition and digest, "
           "a table's columns, what it uses and is used by, and the capability steps that run it.",
        'read-estate-sql-object-request.v1', 'estate-sql-object.v1',
        reader(source_of(ref('database')), sent, obj(object=ref('object'))),
        let(when(eq(ref('status', 'page'), lit('INVALID')), refusal('ENGINEERING_SQL_OBJECT_INVALID'),
                 when(eq(ref('status', 'page'), lit('NOT_FOUND')),
                      obj(contractId=lit('estate-sql-object.v1'), status=lit('NOT_FOUND'),
                          code=lit('ENGINEERING_SQL_OBJECT_NOT_FOUND'), database=ref('database', 'root'),
                          object=ref('object', 'root')),
                      when(both(is_kind(page, 'object'), is_kind(ref('object', 'page'), 'string')), found,
                           unavailable('ENGINEERING_SQL_UNAVAILABLE')))),
            page=answered()))
    return document, [], operation(
        c, '/engineering/sql/{database}/objects/{object}',
        ['engineering', 'sql', {'param': 'database'}, 'objects', {'param': 'object'}], 'estate-sql-object.v1',
        "One SQL object whole, named schema.name: its installed definition and the SHA-256 of its UTF-8 text, a "
        "table's columns, the objects it uses and is used by, and the capability steps whose port binding runs it "
        "(the estate's only). An object the database does not hold answers 404 ENGINEERING_SQL_OBJECT_NOT_FOUND; a "
        "database other than estate or identity, or a name not schema.name, answers 422 "
        "ENGINEERING_SQL_OBJECT_INVALID.",
        'engineering.sql.object', {'database': '$path.database', 'object': '$path.object'})


def read_record():
    """GET /engineering/sql/estate/changes: the estate's record of engineering changes, oldest first."""
    c = 'read-engineering-change-record'
    page = var('page')
    after = ref('after')
    valid = when(is_kind(after, 'string'), matches(after, CURSOR), lit(True))
    document = three_step(
        c, "Read the estate's record of engineering changes, oldest first, a page at a time.",
        'read-engineering-change-record-request.v1', 'engineering-change-record.v1',
        reader(lit(DATABASES['estate']), when(valid, lit(statement(c)), lit(INVALID)),
               obj(after=when(is_kind(after, 'string'), after, lit(None)))),
        let(when(eq(ref('status', 'page'), lit('INVALID')), refusal('ENGINEERING_CHANGE_CURSOR_INVALID'),
                 when(both(is_kind(page, 'object'), is_kind(ref('changes', 'page'), 'array')),
                      obj(contractId=lit('engineering-change-record.v1'), database=lit('estate'),
                          next=ref('next', 'page'), changes=ref('changes', 'page')),
                      unavailable('ENGINEERING_CHANGE_RECORD_UNAVAILABLE'))),
            page=answered()))
    return document, [], operation(
        c, '/engineering/sql/estate/changes', ['engineering', 'sql', 'estate', 'changes'],
        'engineering-change-record.v1',
        "The estate's record of engineering changes (model.engineering_change), oldest first, 1,000 changes a page: "
        "each change, when, its kind, mode, disposition and evidence, and every object it changed with the SHA-256 "
        "of the definition before and after. next is the cursor of the page after, sent back as ?after=<next>, or "
        "null on the last. A cursor that is not one answers 422 ENGINEERING_CHANGE_CURSOR_INVALID.",
        'engineering.sql.changes', {'after': '$query.after'})


def read_source():
    """GET /engineering/sql-sources/{digest}: a SQL source the estate's record retained, by its SHA-256."""
    c = 'read-retained-sql-source'
    page = var('page')
    valid = both(is_kind(ref('digest'), 'string'), matches(ref('digest'), DIGEST))
    document = three_step(
        c, "Read a SQL source the estate's record retained, by its SHA-256.",
        'read-retained-sql-source-request.v1', 'retained-sql-source.v1',
        reader(lit(DATABASES['estate']), when(valid, lit(statement(c)), lit(INVALID)), obj(digest=ref('digest'))),
        let(when(eq(ref('status', 'page'), lit('INVALID')), refusal('ENGINEERING_SQL_SOURCE_INVALID'),
                 when(eq(ref('status', 'page'), lit('NOT_FOUND')),
                      obj(contractId=lit('retained-sql-source.v1'), status=lit('NOT_FOUND'),
                          code=lit('ENGINEERING_SQL_SOURCE_NOT_FOUND'), digest=ref('digest', 'root')),
                      when(both(is_kind(page, 'object'), is_kind(ref('source', 'page'), 'string')),
                           obj(contractId=lit('retained-sql-source.v1'), digest=ref('digest', 'page'),
                               source=ref('source', 'page')),
                           unavailable('ENGINEERING_SQL_UNAVAILABLE')))),
            page=answered()))
    return document, [], operation(
        c, '/engineering/sql-sources/{digest}', ['engineering', 'sql-sources', {'param': 'digest'}],
        'retained-sql-source.v1',
        "A SQL source the estate's record retained, by its SHA-256 as lower-case hex: a change's source, or a "
        "definition before or after it, whose bytes the estate keeps and hash to the digest. Anything else answers "
        "404 ENGINEERING_SQL_SOURCE_NOT_FOUND; a digest that is not 64 lower-case hex answers 422 "
        "ENGINEERING_SQL_SOURCE_INVALID.",
        'engineering.sql.source', {'digest': '$path.digest'})


def build():
    return {'read-estate-sql-inventory': read_inventory(),
            'read-estate-sql-object': read_object(),
            'read-engineering-change-record': read_record(),
            'read-retained-sql-source': read_source()}


def write(documents):
    for name, built in documents.items():
        folder = OUT / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'capability.json').write_text(json.dumps(built[0], indent=1, ensure_ascii=False) + '\n',
                                                encoding='utf-8', newline='\n')
        (folder / 'fixtures.json').write_text(json.dumps(built[1], indent=1, ensure_ascii=False) + '\n',
                                              encoding='utf-8', newline='\n')
        (folder / 'operation.json').write_text(json.dumps(built[2], indent=2, ensure_ascii=False) + '\n',
                                               encoding='utf-8', newline='\n')


if __name__ == '__main__':
    write(build())
    print(json.dumps(sorted(build())))
