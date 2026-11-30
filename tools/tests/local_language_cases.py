"""Send authenticated loopback HTTP admissions through the packaged host and SDA runtimes.

Arguments inside the image: SDA conformance runner fixture and the published Tests executable.
The fixture supplies session lookup, SQL registration rowsets and in-memory evidence storage.
"""
import importlib.util
import base64
import hashlib
import http.client
import http.server
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import uuid

base = Path('/opt/sfx')
spec = importlib.util.spec_from_file_location('serve', base / 'host/serve.py')
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)
config = json.loads((base / 'sfx-api.config.json').read_bytes())
bundle = base / 'authorities/host-bundle/capabilities'
here = Path(__file__).resolve().parent
prefix = 'probe-hosted-execution-'


def database_fixture(token):
    """Model the two SQL read results used by HTTP admission, and refuse other statements."""
    template = json.loads((bundle / (prefix + 'python.json')).read_bytes())
    doc = json.loads(json.dumps(template).replace(prefix + 'python', 'sql-database-reader'))
    literal = lambda value: {'op': 'literal', 'value': value}
    path = lambda key: {'op': 'path', 'path': key}
    obj = lambda **fields: {'op': 'object', 'fields': fields}
    equal = lambda a, b: {'op': 'equals', 'left': a, 'right': b}
    when = lambda test, yes, no: {'op': 'if', 'when': test, 'then': yes, 'else': no}
    digest = base64.b64encode(hashlib.sha256(hashlib.sha256(token).digest()).digest()).decode()
    principal = str(uuid.uuid4())
    caller = literal({'kind': 'user', 'principalId': principal, 'sessionId': str(uuid.uuid4()),
                      'sessionExpiresAt': '2099-01-01T00:00:00Z'})
    identity = obj(value=obj(request=path('input.request'), caller=when(equal(path('input.caller.sessionDigest'),
                   literal(digest)), caller, literal(None))))
    register = obj(value=obj(runId=path('input.idempotencyKey'), admittedAt=literal(serve.now()), replayed=literal(False),
                   operation=path('input.admission.operation'), namespace=literal('sidefx:capabilities'),
                   admission=path('input.admission')))
    graph = json.loads((bundle / 'admit-api-run-live.json').read_bytes())['graphSource']
    prep = next(b for b in graph['interfaceAuthority']['portBindings'] if b['portId'].endswith('-register-prepare'))
    sql = prep['configuration']['expression']['else']['fields']['dispatchRequest']['fields']['statement']
    answer = when(equal(path('statement'), literal('SET NOCOUNT ON; EXEC [identity].resolve_api_session @input = @input;')),
        identity, when(equal(path('statement'), sql), when(equal(path('input.principalId'), literal(principal)),
        register, {'op': 'refuse', 'code': 'EVIDENCE_SESSION_REQUIRED'}), {'op': 'refuse', 'code': 'UNEXPECTED_FIXTURE_SQL'}))
    binding = doc['graphSource']['interfaceAuthority']['portBindings'][-1]
    binding.update(platformCapabilityId='sda-authority-transformation-port.v1', configuration={'expression': answer})
    return doc


def prepare_rows(fixture, token):
    runner = fixture['runDeclaredGraph']
    overlay = runner['interfaceAuthority']['portBindings'][1]['configuration']['overlayBindings']
    overlay.append({'mechanicId': 'generic-capability-invocation.v1',
                    'providerProfileId': 'generic-capability-invocation-provider.v1',
                    'implementationRef': 'generic-capability-invocation-provider.v1',
                    'providerProfileDigest': 'sha256:' + '1' * 64})
    sql = database_fixture(token)
    projection = json.loads(json.dumps(sql).replace('sql-database-reader', 'read-observation-projection'))
    projection['graphSource']['interfaceAuthority']['portBindings'][-1]['configuration']['expression'] = {
        'op': 'object', 'fields': {'capabilityId': {'op': 'path', 'path': 'payload.capabilityId'}}}
    documents = [{'capabilityId': 'run-declared-graph', 'rootScenarioId': 'run-declared-graph',
                  'closure': [], 'graphSource': runner}, sql, projection]
    def result(*sets):
        return {'recordsets': list(sets), 'snapshotId': 'local-language-test',
                'projectionDigest': 'sha256:' + '0' * 64, 'viewDefinitionDigest': 'sha256:' + '1' * 64}
    reads = {'execution-delivery': {'': result([{'configuration': json.dumps(fixture['executionDelivery']),
              'provider_id': 'local'}], [{'default_target': 'local'}])}, 'mechanic-definitions': {'': result([])},
             'capability-authority': {}, 'capability-closure': {}}
    for doc in documents:
        name = doc['capabilityId']
        reads['capability-authority'][name] = result([{'scenario_id': doc['rootScenarioId'],
            'graph_source': json.dumps(doc['graphSource'])}])
        reads['capability-closure'][name] = result(doc['closure'])
    return {'reads': reads, 'ground': {'reads': [{'readId': key, 'sourceKind': 'tsql', 'statement': key}
                                                for key in reads]}}


def outcome(answer):
    if answer.get('disposition') != 'terminated':
        raise ValueError(str(answer.get('error') or answer)[:2000])
    return answer['outcome']['result']['outcome']


def check_cases(rows, executable, token):
    kernels = []
    serve.host = config

    def start(language):
        install = config['languages'][language]
        root = install['root']
        suffix = '' if language == 'csharp' else '.' + language
        authority = str(base / ('providers/host-provider-authority' + suffix + '.json'))
        if language == 'csharp':
            entry = [executable, 'local-read-session']
        else:
            entry = install['command'][:-1]
            if language == 'node':
                entry += ['--allow-fs-read=' + str(here), '--allow-fs-read=' + str(rows), str(here / 'language-session.mjs')]
            else:
                entry += [str(here / 'language_session.py')]
        kernel = serve.Kernel({**install, 'command': [*entry, root, str(rows), authority], 'answerTimeoutMs': 90000}, language)
        kernels.append(kernel)
        return kernel

    workers = {language: start(language) for language in config['languages']}
    request_kernel, event_kernel = start('csharp'), start('csharp')
    bridge = start('python')
    pool = queue.Queue()
    pool.put(bridge)
    serve.bridges = {'python': (pool, threading.BoundedSemaphore(1))}
    serve.kernels = queue.Queue()
    serve.kernels.put(request_kernel)
    serve.every = {'workers': list(workers.values())}
    serve.runs = serve.Runs()
    traces, completions = {}, {}

    # The fixture retains writes in memory. Event projection and the host's
    # completion, trace ordering and queue mechanics run as in production.
    def bookkeeping(capability, payload):
        if capability == 'project-api-run-events':
            return serve.invoke(event_kernel, capability, payload)
        if capability == 'append-api-run-trace':
            traces.setdefault(payload['runId'], []).extend(payload['events'])
            return {'status': 'APPENDED'}
        if capability == 'complete-api-run':
            completions[payload['runId']] = payload['delivery']
            return {'status': 'COMPLETED'}
        if capability == 'capture-estate-live-observation-facts':
            return {'status': 'CAPTURED'}
        raise ValueError(capability)

    serve.bookkeep = bookkeeping
    serve.channel = serve.Channel(None)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), serve.Facade)

    def submit(case, ref, credential):
        connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=120)
        try:
            connection.request('POST', '/sfx/v1/runs', json.dumps({'object': 'capability', 'operation': 'observe',
                'subject': prefix + case, 'input': {}}), {'Content-Type': 'application/json',
                'Idempotency-Key': ref, 'Authorization': 'Bearer ' + base64.b64encode(credential).decode()})
            reply = connection.getresponse()
            return reply.status, json.loads(reply.read())
        finally:
            connection.close()
    try:
        settings = [serve.invoke(worker, serve.SETTINGS, {}) for worker in workers.values()]
        assert all(serve.carried(item) and item == settings[0] for item in settings), 'per-language bundle admission'
        serve.settings = settings[0]
        for worker in workers.values():
            threading.Thread(target=serve.runs.work, args=(worker,), daemon=True).start()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        assert submit('csharp', str(uuid.uuid4()), os.urandom(32))[0] in (401, 403), 'wrong session admitted'
        for case in ('csharp', 'node', 'python', 'crossing', 'language-refusal'):
            name = prefix + case
            ref = str(uuid.uuid4())
            status, reply = submit(case, ref, token)
            if case == 'language-refusal':
                assert status == 422 and reply['error']['code'] == 'PROVIDER_LANGUAGE_UNAVAILABLE', (status, reply)
                assert len(reply['error']['providers']) == 2 and serve.runs.get(ref) is None, reply
                print('PASS incompatible providers refused before execution', flush=True)
                continue
            language = 'node' if case == 'crossing' else case
            assert status == 202 and reply['runId'] == ref, (status, reply)
            run = serve.runs.get(ref)
            assert run.plan['language'] == language
            with run.changed:
                finished = run.changed.wait_for(lambda: run.finished, 180)
                assert finished and run.ended, (name, run.broken, run.projecting, len(run.events), len(run.observed))
            worker = workers[language]
            if completions[ref].get('disposition') != 'terminated':
                raise AssertionError((run.plan['envelope'], completions[ref].get('error')))
            result = outcome(completions[ref])
            testimony = completions[ref]['outcome']['result']['cellTestimony']
            assert any(t.get('providerProfileId') == 'sfx-api-acceptance-' + language + '-only' for t in testimony), name
            events = traces[ref]
            started, = [e['payload'] for e in events if e['kind'] == 'run.started']
            assert started['language'] == language and started['kernelArtifactDigest'] == worker.kind['installDigest']
            crossing = [e['payload'] for e in events if e['kind'].startswith('crossing-')]
            expected = 'python' if case == 'crossing' else case
            assert result == {'language': expected, 'providerProfileId': 'sfx-api-acceptance-' + expected + '-only'}, result
            if case == 'crossing':
                assert [r['kind'] for r in crossing] == ['crossing-started', 'crossing-ended'], crossing
                for record in crossing:
                    assert (record['ref'], record['from'], record['to'], record['subject'], record['kernelArtifactDigest']) == (
                        ref, 'node', 'python', prefix + 'python', config['languages']['python']['installDigest']), record
                assert crossing[-1]['disposition'] == 'terminated'
            else:
                assert not crossing and run.plan['envelope']['request']['crossings'] == []
            print('PASS', case, ref, worker.kind['installDigest'], result, flush=True)
    finally:
        server.server_close()
        for kernel in kernels:
            kernel.stop()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        rows = Path(directory) / 'rows.json'
        token = os.urandom(32)
        rows.write_text(json.dumps(prepare_rows(json.loads(Path(sys.argv[1]).read_bytes()), token)), encoding='utf-8')
        check_cases(rows, sys.argv[2], token)
