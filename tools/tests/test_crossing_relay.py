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
