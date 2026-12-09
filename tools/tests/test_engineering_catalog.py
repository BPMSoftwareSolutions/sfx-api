"""The API catalogue's engineering reads of SQL (features/engineering-sql-reads.feature), each step's SEJ evaluated by
SDA's Python transformation evaluator in the order its graph declares, the declared sql-database-reader answered as
staging answered it on 2026-12-09. The documents are the ones tools/build-engineering-catalog.py writes to
catalog/engineering; a document that departs from the generator fails here first.

    SDA=<scenario-driven-architecture checkout> python -m pytest tools/tests/test_engineering_catalog.py

SDA defaults to the checkout beside this repository. ENGINEERING_ANSWERS=<folder> answers each read with the reader's
whole answer kept there (ans-<case>.json, as the CLI printed it) instead of the excerpts below. ENGINEERING_SAMPLES=
<folder> writes each read's answer there, to hold it to sfx-platform's own contract
(live-circuit/circuit/api-catalogue/contracts/engineering.schema.json).
"""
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

spec = importlib.util.spec_from_file_location('build_engineering_catalog', REPO / 'tools/build-engineering-catalog.py')
built = importlib.util.module_from_spec(spec)
spec.loader.exec_module(built)
DOCUMENTS = built.build()
ANSWERS = os.environ.get('ENGINEERING_ANSWERS')
SAMPLES = os.environ.get('ENGINEERING_SAMPLES')


def document(capability):
    return DOCUMENTS[capability][0]


def port(capability, operation_id):
    graph = document(capability)['graphSource']
    operation = next(o for a in graph['executionAuthorities'] for o in a['operations']
                     if o['operationId'] == operation_id)
    binding = next(p for p in graph['interfaceAuthority']['portBindings'] if p['portId'] == operation['portId'])
    return binding['configuration'].get('expression', binding['configuration'])


def sej(capability, operation_id, value, root):
    return evaluate(port(capability, operation_id), {'input': value, 'root': root})


def declared(name):
    """The statement a `-- read: <name>` line opens in the declaration, as the reader is sent it."""
    lines, reading = [], False
    for line in (REPO / 'declarations/32-engineering-sql.reads.sql').read_text(encoding='utf-8').splitlines():
        if line.startswith('-- read: '):
            reading = line == '-- read: ' + name
        elif reading and line.strip() and not line.lstrip().startswith('--'):
            lines.append(line)
    return '\n'.join(lines)


def reader(value, as_text=False):
    """The declared reader's answer at the dispatch's result, its value as JSON text when the kernel keeps it so."""
    return {'contractId': 'sql-database-reader-result.v1', 'status': 'READ',
            'value': json.dumps(value) if as_text else value}


def kept(case, excerpt):
    """The reader's whole staging answer for a case when ENGINEERING_ANSWERS names where they are kept."""
    if not ANSWERS:
        return excerpt
    answer = json.loads((Path(ANSWERS) / f'ans-{case}.json').read_text(encoding='utf-8'))
    return json.loads(answer['value']) if isinstance(answer['value'], str) else answer['value']


def read(capability, request, value, as_text=False):
    prepared = sej(capability, capability + '.prepare', request, request)
    assert prepared['executionTarget'] == 'sql-database-reader'
    return prepared, sej(capability, capability + '.answer', {**prepared, 'result': reader(value, as_text)}, request)


def sample(name, answer):
    if SAMPLES:
        Path(SAMPLES).mkdir(parents=True, exist_ok=True)
        (Path(SAMPLES) / f'{name}.json').write_text(json.dumps(answer, ensure_ascii=False), encoding='utf-8')


INVENTORY = {'name': 'sidefx', 'readAt': '2026-12-09T04:00:04.1393968Z', 'objects': [
    {'schema': 'analysis', 'name': 'capability_relevance', 'type': 'FN', 'length': 2830,
     'digest': '28c6568fb0b76fbe987e97f1f7ae629866c72ae1a0213a057b3d0c1d8cea6697', 'modified': '2026-09-19T17:09:28.450Z',
     'uses': 1, 'usedBy': 0, 'columns': None},
    {'schema': 'model', 'name': 'engineering_change', 'type': 'U', 'length': None, 'digest': None,
     'modified': '2026-10-22T13:11:56.740Z', 'uses': 0, 'usedBy': 3, 'columns': 18}]}
OBJECT = {'object': 'analysis.finance_position_analysis_step', 'type': 'P',
          'digest': 'ca806746aaaeab7ef759cad7e93d3c82e2d755519b42edeb00866f94fc8fe7fc',
          'source': 'CREATE PROCEDURE analysis.finance_position_analysis_step\n @input nvarchar(max)', 'columns': None,
          'uses': ['analysis.fv_dispatch_output', 'analysis.fv_finance_position', 'analysis.fv_scenario_draws'],
          'usedBy': [], 'runBy': [
              {'capability': 'analyze-financial-position', 'operation': 'analyze-financial-position.prepare'},
              {'capability': 'analyze-financial-position', 'operation': 'analyze-financial-position.analyze'}]}
RECORD = {'next': None, 'changes': [{
    'changeId': '82f8b7cd-4162-4dff-8bbb-64b84059fe9c', 'at': '2026-10-22T13:11:56.740Z', 'kind': 'owner-sql',
    'mode': 'commit', 'disposition': 'APPLIED', 'evidence': 'owner',
    'note': 'Owner applied the engineering change ledger.',
    'objects': [{'object': 'model.engineering_change', 'type': 'TABLE', 'before': None, 'after': None}]}]}
SOURCE = {'digest': '0ec8f3321695722ca89df183c1f4ecc528042da1267ab2e630c19bc2be7a5134',
          'source': "IF COALESCE(HASHBYTES('SHA2_256',OBJECT_DEFINITION(OBJECT_ID(N'analysis.finance_position_analysis_step'))),0x)<>0x THROW 51000,N'PREDECESSOR_CHANGED',1;"}


@pytest.mark.parametrize('name', ['read-estate-sql-inventory', 'read-estate-sql-object', 'read-identity-sql-object',
                                  'read-engineering-change-record', 'read-retained-sql-source'])
def test_each_read_is_a_statement_that_changes_nothing(name):
    statement = declared(name)
    assert statement.startswith('SET NOCOUNT ON;')
    words = statement.upper()
    for writes in ('CREATE ', 'ALTER ', 'GRANT ', 'DROP ', 'EXEC ', 'INSERT INTO ', 'UPDATE ', 'MERGE ', 'DELETE FROM '):
        # The record's page keeps its own table variable; nothing else is written.
        if writes in ('INSERT INTO ', 'DELETE FROM ') and name == 'read-engineering-change-record':
            assert words.count(writes) == words.count(writes + '@CHANGES'), writes
            continue
        assert writes not in words, writes
    assert statement.rstrip().endswith('AS value;')


@pytest.mark.parametrize('database,source', [('estate', 'sfx-estate-database'), ('identity', 'sfx-identity-database')])
def test_the_inventory_reads_the_database_it_names(database, source):
    prepared, answer = read('read-estate-sql-inventory', {'database': database},
                            kept('inv-' + database, INVENTORY), as_text=True)
    request = prepared['dispatchRequest']
    assert request['dataSource'] == source and request['statement'] == declared('read-estate-sql-inventory')
    assert answer['contractId'] == 'estate-sql-inventory.v1' and answer['database'] == database
    assert set(answer) == {'contractId', 'database', 'name', 'readAt', 'objects'}
    sample('inventory-' + database, answer)


def test_the_inventory_refuses_any_other_database_before_it_reads():
    prepared, answer = read('read-estate-sql-inventory', {'database': 'master'}, {'status': 'INVALID'})
    assert prepared['dispatchRequest']['statement'] == built.INVALID
    assert answer == {'code': 'ENGINEERING_SQL_DATABASE_INVALID', 'message': 'ENGINEERING_SQL_DATABASE_INVALID'}


def test_an_estate_object_is_read_whole_with_the_steps_that_run_it():
    request = {'database': 'estate', 'object': 'analysis.finance_position_analysis_step'}
    prepared, answer = read('read-estate-sql-object', request, kept('obj-estate', OBJECT), as_text=True)
    assert prepared['dispatchRequest']['statement'] == declared('read-estate-sql-object')
    assert prepared['dispatchRequest']['input'] == {'object': 'analysis.finance_position_analysis_step'}
    assert answer['contractId'] == 'estate-sql-object.v1' and answer['database'] == 'estate'
    assert [s['operation'] for s in answer['runBy']] == ['analyze-financial-position.prepare',
                                                        'analyze-financial-position.analyze']
    assert set(answer) == {'contractId', 'database', 'object', 'type', 'digest', 'source', 'columns', 'uses',
                           'usedBy', 'runBy'}
    sample('object-estate', answer)


def test_an_identity_object_is_read_from_the_identity_database_with_no_steps():
    request = {'database': 'identity', 'object': 'evidence.run'}
    table = {**OBJECT, 'object': 'evidence.run', 'type': 'U', 'digest': None, 'source': None, 'runBy': [],
             'columns': [{'name': 'run_id', 'type': 'varchar(128)', 'nullable': False}]}
    prepared, answer = read('read-estate-sql-object', request, kept('obj-identity', table))
    assert prepared['dispatchRequest']['dataSource'] == 'sfx-identity-database'
    assert prepared['dispatchRequest']['statement'] == declared('read-identity-sql-object')
    assert answer['database'] == 'identity' and answer['runBy'] == [] and answer['columns']
    sample('object-identity', answer)


def test_an_object_the_database_does_not_hold_is_not_found():
    request = {'database': 'estate', 'object': 'analysis.no_such_object'}
    _, answer = read('read-estate-sql-object', request, {'status': 'NOT_FOUND'})
    assert answer == {'contractId': 'estate-sql-object.v1', 'status': 'NOT_FOUND',
                      'code': 'ENGINEERING_SQL_OBJECT_NOT_FOUND', 'database': 'estate',
                      'object': 'analysis.no_such_object'}


@pytest.mark.parametrize('request_', [{'database': 'estate', 'object': 'analysis'},
                                      {'database': 'estate', 'object': 'a.b.c'},
                                      {'database': 'estate', 'object': "x.y'; DROP TABLE t; --"},
                                      {'database': 'master', 'object': 'dbo.t'}])
def test_an_object_named_otherwise_is_refused_before_it_reads(request_):
    prepared, answer = read('read-estate-sql-object', request_, {'status': 'INVALID'})
    assert prepared['dispatchRequest']['statement'] == built.INVALID
    assert answer['code'] == 'ENGINEERING_SQL_OBJECT_INVALID'


def test_the_record_is_read_a_page_at_a_time():
    prepared, answer = read('read-engineering-change-record', {'after': '248'}, kept('rec1', RECORD), as_text=True)
    assert prepared['dispatchRequest']['dataSource'] == 'sfx-estate-database'
    assert prepared['dispatchRequest']['input'] == {'after': '248'}
    assert answer['contractId'] == 'engineering-change-record.v1' and answer['database'] == 'estate'
    assert set(answer) == {'contractId', 'database', 'next', 'changes'}
    sample('record', answer)


def test_the_record_starts_from_its_first_change_without_a_cursor_and_refuses_a_cursor_that_is_not_one():
    prepared, _ = read('read-engineering-change-record', {}, RECORD)
    assert prepared['dispatchRequest']['input'] == {'after': None}
    assert prepared['dispatchRequest']['statement'] == declared('read-engineering-change-record')
    prepared, answer = read('read-engineering-change-record', {'after': 'x;1'}, {'status': 'INVALID'})
    assert prepared['dispatchRequest']['statement'] == built.INVALID
    assert answer['code'] == 'ENGINEERING_CHANGE_CURSOR_INVALID'


def test_a_retained_source_is_read_by_its_digest_and_anything_else_is_not_found():
    request = {'digest': SOURCE['digest']}
    _, answer = read('read-retained-sql-source', request, kept('src', SOURCE), as_text=True)
    assert answer == {'contractId': 'retained-sql-source.v1', **kept('src', SOURCE)}
    sample('source', answer)
    _, answer = read('read-retained-sql-source', {'digest': '0' * 64}, {'status': 'NOT_FOUND'})
    assert answer['code'] == 'ENGINEERING_SQL_SOURCE_NOT_FOUND'
    prepared, answer = read('read-retained-sql-source', {'digest': 'ABC'}, {'status': 'INVALID'})
    assert prepared['dispatchRequest']['statement'] == built.INVALID
    assert answer['code'] == 'ENGINEERING_SQL_SOURCE_INVALID'


def test_a_reader_that_fails_is_said_as_the_reads_own_code():
    for capability, request in (('read-estate-sql-inventory', {'database': 'estate'}),
                                ('read-estate-sql-object', {'database': 'estate', 'object': 'a.b'}),
                                ('read-retained-sql-source', {'digest': 'a' * 64})):
        prepared = sej(capability, capability + '.prepare', request, request)
        answer = sej(capability, capability + '.answer',
                     {**prepared, 'result': {'code': 'CELL_EXECUTION_FAILED', 'message': 'Execution Timeout Expired.'}},
                     request)
        assert answer['code'] == 'ENGINEERING_SQL_UNAVAILABLE', capability


def test_the_documents_are_the_ones_the_generator_writes():
    for name, (capability, fixtures, operation) in DOCUMENTS.items():
        folder = REPO / 'catalog/engineering' / name
        assert json.loads((folder / 'capability.json').read_text(encoding='utf-8')) == capability
        assert json.loads((folder / 'fixtures.json').read_text(encoding='utf-8')) == fixtures
        assert json.loads((folder / 'operation.json').read_text(encoding='utf-8')) == operation


def test_the_routes_are_the_ones_the_platform_calls():
    routes = {name: (op['method'], op['path']) for name, (_, _, op) in DOCUMENTS.items()}
    assert routes == {
        'read-estate-sql-inventory': ('GET', '/engineering/sql/{database}/objects'),
        'read-estate-sql-object': ('GET', '/engineering/sql/{database}/objects/{object}'),
        'read-engineering-change-record': ('GET', '/engineering/sql/estate/changes'),
        'read-retained-sql-source': ('GET', '/engineering/sql-sources/{digest}')}
