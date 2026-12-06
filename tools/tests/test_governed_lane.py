"""The facade's governed lane (features/governed-estate-change.feature): a plan whose queue is governed waits for the
governed kernels of its language, any other plan for its language's workers, and a plan no lane carries is refused."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('serve', Path(__file__).resolve().parents[2] / 'host/serve.py')
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)


def plan(**fields):
    steps = {step: {'capabilityId': step, 'published': False} for step in ('events', 'trace', 'facts')}
    return {'runId': 'run-1', 'envelope': {'request': {}}, 'completion': {'capabilityId': 'c', 'published': False,
                                                                          'input': {}}, **steps, **fields}


@pytest.fixture
def host(monkeypatch):
    worker = serve.Kernel({}, 'csharp')
    node = serve.Kernel({}, 'node')
    governed = serve.Kernel({}, 'csharp', 'governed:csharp')
    monkeypatch.setattr(serve, 'host', {'languages': {'csharp': {}, 'node': {}}}, raising=False)
    monkeypatch.setattr(serve, 'every', {'workers': [worker, node], 'governed': [governed]}, raising=False)
    monkeypatch.setattr(serve, 'settings', {'runs': {'queue': {'waiting': 4, 'waitingByLanguage': {'csharp': 4, 'node': 4},
                                                              'delivery': {}}, 'retainedEnded': 4}}, raising=False)
    # A run's events are projected on a thread of its own; these cases read only what the facade noted.
    monkeypatch.setattr(serve.Run, 'project', lambda self: None)
    runs = serve.Runs()
    monkeypatch.setattr(serve, 'runs', runs, raising=False)
    return runs


def test_a_governed_plan_waits_for_a_governed_kernel_and_any_other_for_a_worker(host):
    assert host.admit(plan(runId='governed', language='csharp', queue='governed')) == 'queued'
    assert host.admit(plan(runId='ordinary', language='csharp', queue=None)) == 'queued'
    assert host.pending['governed:csharp'].get_nowait().run_id == 'governed'
    assert host.pending['csharp'].get_nowait().run_id == 'ordinary'
    assert host.pending['node'].empty()


def test_the_queue_is_noted_when_the_run_is_admitted(host):
    host.admit(plan(runId='governed', language='csharp', queue='governed'))
    admitted = host.get('governed').observed[0]
    assert admitted['kind'] == 'admitted' and admitted['queue'] == 'governed'


@pytest.mark.parametrize(('fields', 'carried'), [
    ({'language': 'csharp', 'queue': 'governed'}, True),
    ({'language': 'csharp'}, True),
    ({'language': 'node', 'queue': None}, True),
    ({'language': 'node', 'queue': 'governed'}, False),
    ({'language': 'csharp', 'queue': 'other'}, False),
    ({'language': 'python', 'queue': 'governed'}, False),
])
def test_a_plan_is_carried_only_when_a_lane_holds_it(host, fields, carried):
    assert serve.plan_carried(plan(**fields)) is carried


def test_a_host_without_languages_carries_no_governed_plan(host, monkeypatch):
    monkeypatch.setattr(serve, 'host', {}, raising=False)
    assert serve.plan_carried(plan(queue='governed')) is False
    assert serve.plan_carried(plan()) is True
