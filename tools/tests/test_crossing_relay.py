"""Failure and contention cases on the facade's real duplex pipes."""
import importlib.util
from pathlib import Path
import queue
import sys
import threading
import time

import pytest

spec = importlib.util.spec_from_file_location('serve', Path(__file__).resolve().parents[2] / 'host/serve.py')
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)
envelope = {'deliveryType': 'sfx-command-delivery.v1', 'operation': 'invoke', 'request': {'subject': 'probe'}}


@pytest.mark.parametrize(('reply', 'expected'), [
    ('print("[]", flush=True)', 'KERNEL_ANSWER_INVALID'),
    ('sys.exit(0)', 'KERNEL_EXITED'),
    ('time.sleep(10)', 'KERNEL_TIMEOUT'),
    ('print(json.dumps({"disposition":"failed","errorCode":"NESTED","error":{"code":"NESTED","message":"from child"}}), flush=True)', 'NESTED'),
])
def test_child_failure_reaches_caller_once(reply, expected, monkeypatch):
    root = str(Path(__file__).parent)
    def kernel(program):
        return serve.Kernel({'root': root, 'command': [sys.executable, '-u', '-c', program], 'answerTimeoutMs': 2000})
    child = kernel('import sys,json,time\nsys.stdin.readline()\n' + reply)
    parent = kernel('''import sys,json
request = json.loads(sys.stdin.readline())
print(json.dumps({'invocation': {'sequence': 1, 'language': 'python', 'envelope': request}}), flush=True)
answer = json.loads(sys.stdin.readline())['invocationAnswer']
assert answer['sequence'] == 1
print(json.dumps(answer['delivery']), flush=True)
''')
    child.kind['answerTimeoutMs'] = 300
    pool = queue.Queue()
    pool.put(child)
    monkeypatch.setattr(serve, 'bridges', {'python': (pool, threading.BoundedSemaphore(1))}, raising=False)
    try:
        result = parent.deliver(envelope)
        assert result['errorCode'] == expected
        if expected == 'NESTED':
            assert result['error'] == {'code': 'NESTED', 'message': 'from child'}
        assert pool.get_nowait() is child
    finally:
        child.stop()
        parent.stop()


def test_nested_crossing_cannot_wait_on_occupied_bridge(monkeypatch):
    pool = queue.Queue()
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(serve, 'bridges', {'python': (pool, slots)}, raising=False)
    result = serve.relay({'language': 'python', 'envelope': envelope}, None, time.monotonic() + 30, ('node',))
    assert result['errorCode'] == 'BRIDGE_QUEUE_FULL'
    assert slots.acquire(blocking=False)


def test_crossing_uses_estate_operation_key_without_changing_the_request(monkeypatch):
    class Bridge:
        expected = {}
        def deliver(self, message, deadline, path):
            assert message['operation'] == 'invoke'
            assert message['request'] is request
            return {'disposition': 'terminated'}

        def capture(self, message, deadline):
            pass

    request = {'object': 'capability', 'verb': 'invoke', 'subject': 'child', 'crossings': []}
    source = {'operation': 'capability invoke', 'request': request}
    pool = queue.Queue()
    pool.put(Bridge())
    monkeypatch.setattr(serve, 'bridges', {'python': (pool, threading.BoundedSemaphore(1))}, raising=False)
    answer = serve.relay({'language': 'python', 'envelope': source}, None, time.monotonic() + 30, ('node',))
    assert answer['disposition'] == 'terminated'
    assert source['operation'] == 'capability invoke'


def test_java_uses_one_vault_source_and_keeps_it_private(monkeypatch):
    config = {'languages': {'java': {}, 'node': {}},
              'kernelEnvironment': {'java': {'DB_CONNECTION_STRING': 'SFX_ESTATE_CONNECTION_STRING'}}}
    monkeypatch.setattr(serve, 'java_estate_from_vault', lambda _: 'fixture')
    env = {'SFX_JAVA_ESTATE_FROM_VAULT': '1'}
    assert serve.kernel_environments(config, env) == {'java': {'DB_CONNECTION_STRING': 'fixture'}}
    assert env == {}
    with pytest.raises(SystemExit):
        serve.kernel_environments(config, {'SFX_JAVA_ESTATE_FROM_VAULT': '1', 'SFX_ESTATE_CONNECTION_STRING': 'other'})
