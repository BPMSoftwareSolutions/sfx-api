"""Send authenticated loopback HTTP admissions through the packaged host and SDA runtimes.

Arguments inside the image: SDA conformance runner fixture, published Tests executable, SDA observation-filter corpus
and SDA's graph-execution-null-entering-input vector.
The fixture supplies session lookup, SQL registration rowsets and in-memory evidence storage.

The Java worker runs SDA's own entry on the host's Java authority. A Java kernel has no session to substitute, so the
step that would reach the estate (sfx-sqlserver-read-provider.v1) is bound instead to a declared fixture program that
answers the same rowsets. SFX_BASE replaces /opt/sfx, to run parts of this outside the image.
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

base = Path(os.environ.get('SFX_BASE', '/opt/sfx'))
spec = importlib.util.spec_from_file_location('serve', base / 'host/serve.py')
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)
config = json.loads((base / 'sfx-api.config.json').read_bytes())
bundle = base / 'authorities/host-bundle/capabilities'
here = Path(__file__).resolve().parent
prefix = 'probe-hosted-execution-'
ESTATE_READ = 'sfx-sqlserver-read-provider.v1'
NULL_ENTERING = 'null-entering-input'
# The command vocabulary the Java carrier reads for the facade's invoke and observe envelopes.
VOCABULARY = {'operations': {'invoke': {'object': 'capability', 'verb': 'invoke', 'subject': True, 'execution': 'invocation',
              'subjectField': 'capabilityId', 'input': 'optional', 'inputType': True},
              'observe': {'object': 'capability', 'verb': 'observe', 'subject': True, 'execution': 'invocation',
              'subjectField': 'capabilityId', 'input': 'required', 'inputType': True, 'observationAltitudes': True}},
              'defaultView': 'meaning', 'defaultFormat': 'text'}
# Answers one declared read from the rows file under readId|capabilityId|authorityId ("null" for an absent member).
# Its class is the kernel's own JsonDocuments, so the bare parse is its static method.
JAVA_FIXTURE_PROGRAM = [
    {'bind': 'stream', 'invocation': 'new java.io.FileInputStream',
     'arguments': [{'op': 'path', 'from': 'scope', 'path': 'rowsFile'}], 'release': {'invocation': 'stream.close'}},
    {'bind': 'bytes', 'invocation': 'stream.readAllBytes'},
    {'bind': 'text', 'invocation': 'new java.lang.String',
     'arguments': [{'op': 'path', 'from': 'scope', 'path': 'bytes'}, {'op': 'literal', 'value': 'UTF-8'}]},
    {'bind': 'rows', 'invocation': 'parse', 'arguments': [{'op': 'path', 'from': 'scope', 'path': 'text'}]},
    {'bind': 'answer', 'invocation': 'rows.$computed.$read', 'selector': {'op': 'join', 'separator': '|', 'value': {
        'op': 'array', 'items': [{'op': 'path', 'from': 'scope', 'path': 'request.' + member}
                                 for member in ('readId', 'input.capabilityId', 'input.authorityId')]}}},
]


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
    expression = prep['configuration']['expression']
    # The host catalog's operator gate and the governed change gate wrap the registration
    # (tools/catalog_declarations.py, admission).
    if expression.get('op') == 'let' and 'host-catalog-operator-gate' in expression.get('bindings', {}):
        expression = expression['value']['else']
    if expression.get('op') == 'let' and 'governed-change-refusal' in expression.get('bindings', {}):
        expression = expression['value']['else']
    sql = expression['else']['fields']['dispatchRequest']['fields']['statement']
    answer = when(equal(path('statement'), literal('SET NOCOUNT ON; EXEC [identity].resolve_api_session @input = @input;')),
        identity, when(equal(path('statement'), sql), when(equal(path('input.principalId'), literal(principal)),
        register, {'op': 'refuse', 'code': 'EVIDENCE_SESSION_REQUIRED'}), {'op': 'refuse', 'code': 'UNEXPECTED_FIXTURE_SQL'}))
    binding = doc['graphSource']['interfaceAuthority']['portBindings'][-1]
    binding.update(platformCapabilityId='sda-authority-transformation-port.v1', configuration={'expression': answer})
    return doc


def null_entering_fixture(vector):
    """SDA's look-up (conformance/execution-graph/fixtures/graph-execution-null-entering-input.sources.json) as a
    capability every worker resolves: the probe template with the vector's two transformation steps in its order, so
    the answer step is entered on the null the read step answers for an absent note."""
    template = json.loads((bundle / (prefix + 'python.json')).read_bytes())
    doc = json.loads(json.dumps(template).replace(prefix + 'python', NULL_ENTERING))
    sources = vector['sources']
    expressions = {binding['portId']: binding['configuration']['expression']
                   for binding in sources['interfaceAuthority']['portBindings']}
    steps = [(operation['operationId'].rsplit('.', 1)[1], expressions[operation['portId']])
             for operation in sources['executionAuthorities'][0]['operations']]
    graph = doc['graphSource']
    graph['executionAuthorities'][0]['operations'] = [
        {'operationId': NULL_ENTERING + '.' + name, 'kind': 'invoke-port', 'portId': NULL_ENTERING + '-' + name}
        for name, _ in steps]
    bindings = graph['interfaceAuthority']['portBindings']
    bindings[-1:] = [{'portId': NULL_ENTERING + '-' + name, 'platformCapabilityId': 'sda-authority-transformation-port.v1',
                      'configuration': {'expression': expression}} for name, expression in steps]
    return doc


def canonical_telemetry(path):
    corpus = json.loads(Path(path).read_bytes())
    # SDA renamed the observation-filter corpus member after the first hosted installs.
    configurations = corpus['configurations'] if 'configurations' in corpus else corpus['authorities']
    return configurations['canonical']


def prepare_rows(fixture, token, telemetry_authority, vector=None):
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
    telemetry = json.loads(json.dumps(sql).replace('sql-database-reader', 'read-observation-telemetry-authority'))
    telemetry['graphSource']['interfaceAuthority']['portBindings'][-1]['configuration']['expression'] = {
        'op': 'literal', 'value': telemetry_authority}
    documents = [{'capabilityId': 'run-declared-graph', 'rootScenarioId': 'run-declared-graph',
                  'closure': [], 'graphSource': runner}, sql, projection, telemetry]
    if vector is not None:
        documents.append(null_entering_fixture(vector))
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


def java_rows(rows, install):
    """The fixture's rowsets under the keys JAVA_FIXTURE_PROGRAM reads, with the reads a Java kernel sends through its
    port that the other kernels make on their own session: its carrier's vocabulary and CLI contract, and its resident
    generation. A read the fixture answers for any capability is keyed for each one the fixture holds."""
    identity = {'snapshotId': 'local-language-test', 'projectionDigest': 'sha256:' + '0' * 64,
                'viewDefinitionDigest': 'sha256:' + '1' * 64}

    def content(document):
        text = json.dumps(document, separators=(',', ':')).encode()
        return {'recordsets': [[{'content_bytes': {'base64': base64.b64encode(text).decode()}}]], **identity}

    reads = rows['reads']
    keyed = {}
    for read_id, answers in reads.items():
        for capability, answer in answers.items():
            keyed[read_id + '|' + (capability or 'null') + '|null'] = answer
            if capability == '':
                for held in reads['capability-authority']:
                    keyed.setdefault(read_id + '|' + held + '|null', answer)
    contract = json.loads((Path(install['root']) / 'kernel/contracts/cli/cli-invocation-contract.v1.json').read_bytes())
    keyed['provider-authority|null|sda-kernel-command-operations.v1'] = content(VOCABULARY)
    keyed['provider-authority|null|sda-kernel-cli-invocation-contract.v1'] = content(contract)
    keyed['reuse-generation|null|null'] = {'recordsets': [[{'reuse_key': 'local-language-test'}]], **identity}
    return keyed


def java_boot(rows, install, directory):
    """A boot configuration for a Java worker: the host's Java authority with its estate-read step answered by the
    fixture program from rows."""
    rows_file = directory / 'java-rows.json'
    rows_file.write_text(json.dumps(java_rows(rows, install)), encoding='utf-8')
    authority = json.loads((base / 'providers/host-provider-authority.java.json').read_bytes())
    mechanic, = [rule['mechanicId'] for rule in authority['overlayBindings'] if rule['providerProfileId'] == ESTATE_READ]
    authority['declaredProviders'] = [entry for entry in authority['declaredProviders']
                                      if entry['providerProfileId'] != ESTATE_READ]
    authority['declaredProviders'].append({
        'providerProfileId': ESTATE_READ, 'language': 'java', 'module': 'scenario.kernel.adapters.JsonDocuments',
        'effectClassification': 'observation', 'operations': [{
            'operationId': 'read', 'result': {'from': 'answer'}, 'program': JAVA_FIXTURE_PROGRAM, 'parameters': [
                {'name': 'request', 'source': 'input', 'path': ''},
                {'name': 'rowsFile', 'source': 'configuration', 'path': 'rowsFile'}]}]})
    steps = [binding for port in authority['eventPorts']
             if port['platformCapabilityId'] == 'sda-kernel-declared-read-port.v1'
             for binding in port['configuration']['graphSource']['interfaceAuthority']['portBindings']
             if binding.get('platformCapabilityId') == mechanic]
    assert len(steps) == 1, 'the Java declared-read graph has one estate-read step'
    steps[0]['configuration'] = {'rowsFile': str(rows_file)}
    authority_file = directory / 'java-authority.json'
    authority_file.write_text(json.dumps(authority), encoding='utf-8')
    boot = directory / 'java-boot.json'
    boot.write_text(json.dumps({'configurationType': 'sfx-database-memory-runtime.v1', 'sdaRoot': install['root'],
                                'providerAuthorityPath': str(authority_file)}), encoding='utf-8')
    return boot


def outcome(answer):
    if answer.get('disposition') != 'terminated':
        raise ValueError(str(answer.get('error') or answer)[:2000])
    return answer['outcome']['result']['outcome']


def check_cases(rows, executable, token, vector):
    kernels = []
    serve.host = config

    def start(language):
        install = config['languages'][language]
        root = install['root']
        suffix = '' if language == 'csharp' else '.' + language
        authority = str(base / ('providers/host-provider-authority' + suffix + '.json'))
        if language == 'java':
            boot = java_boot(json.loads(rows.read_bytes()), install, rows.parent)
            command = [*install['command'], '--resident-envelopes', '--config', str(boot), '--timeout', '90000']
            kernel = serve.Kernel({**install, 'command': command, 'answerTimeoutMs': 90000}, language)
            kernels.append(kernel)
            return kernel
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
        raise ValueError(capability)

    serve.bookkeep = bookkeeping
    # Facts capture has its own kernel and lane (host-facade.feature); the lane is read, not captured, here.
    serve.facts = serve.Facts(None)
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
        # Each fixture session refuses an envelope whose catalog revision lookup reads the estate
        # (answer-host-declared-read.feature). Java reads through its own provider, so its carried runner is the proof.
        for language in config['languages']:
            name = 'providers/host-provider-authority' + ('' if language == 'csharp' else '.' + language) + '.json'
            port, = [port for port in json.loads((base / name).read_bytes())['eventPorts']
                     if port['platformCapabilityId'] == 'sda-kernel-declared-read-port.v1']
            assert 'runnerGraphSource' in port['configuration'], (language, 'the authority carries no runner')
            print('PASS the catalog revision resolves with no estate read', language, flush=True)
        # A step entered on null computes from null on every worker, before any run thread shares it: the look-up's
        # answer step is re-entered, once its decomposition returns, on the null its read step answered.
        wrong = []
        for language, worker in workers.items():
            for execution in vector['executions']:
                delivery = worker.deliver(serve.command(NULL_ENTERING, execution['input']))
                result = (delivery.get('outcome') or {}).get('result') or {}
                if (result.get('disposition'), result.get('outcome')) != ('completed', execution['expectedOutcome']):
                    wrong.append((language, execution['label'], result.get('disposition'), result.get('outcome'),
                                  delivery.get('error')))
            if not any(item[0] == language for item in wrong):
                print('PASS a step entered on null computes from null', language, worker.kind['installDigest'], flush=True)
        for item in wrong:
            print('FAIL a step entered on null computes from null', *item, flush=True)
        assert not wrong, 'a step entered on null computes from null'
        for worker in workers.values():
            threading.Thread(target=serve.runs.work, args=(worker,), daemon=True).start()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        assert submit('csharp', str(uuid.uuid4()), os.urandom(32))[0] in (401, 403), 'wrong session admitted'
        for case in ('csharp', 'node', 'python', 'java', 'crossing', 'language-refusal'):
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
            assert any(queued is run for queued, _ in list(serve.facts.lane.queue)), (name, 'not queued for facts')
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
        # A run whose graph failed carries its failed cell's code and message (project-api-run-events.feature).
        failed = {'disposition': 'terminated', 'outcome': {'result': {'disposition': 'failed', 'outcomeVariant': 'FAILURE',
                  'outcome': {'code': 'CELL_EXECUTION_FAILED', 'message': 'TWO_OR_MORE_NUMBERS_REQUIRED'}}}}
        answer = serve.invoke(event_kernel, 'project-api-run-events', {
            'run': {'runId': str(uuid.uuid4()), 'admittedAt': serve.now(), 'capability': prefix + 'python'},
            'bounds': serve.settings['runs']['events'], 'held': 0,
            'observed': [{'kind': 'ended', 'at': serve.now(), 'delivery': failed, 'closing': None, 'dropped': 0}]})
        exited, = [each['event'] for each in answer['answers'] if each['event']['kind'] == 'run.exited']
        assert exited['payload']['failure'] == failed['outcome']['result']['outcome'], exited
        print('PASS a failed run carries its failed cell\'s code and message', exited['payload']['failure'], flush=True)
    finally:
        server.server_close()
        for kernel in kernels:
            kernel.stop()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        rows = Path(directory) / 'rows.json'
        token = os.urandom(32)
        telemetry = canonical_telemetry(sys.argv[3])
        vector = json.loads(Path(sys.argv[4]).read_bytes())
        rows.write_text(json.dumps(prepare_rows(json.loads(Path(sys.argv[1]).read_bytes()), token, telemetry, vector)),
                        encoding='utf-8')
        check_cases(rows, sys.argv[2], token, vector)
