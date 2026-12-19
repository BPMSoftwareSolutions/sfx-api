"""What a publication's steps cost on the C# engine, by what it sends: one change, change sets, and the whole form.

It takes this repository's own declarations, the largest first, over a parent of a hundred capabilities.
Run it alone: python tools/tests/measure-change-set.py. Only the store's answers are local, so the times leave out the
kernel's start, its reads and writes, and what it hands from step to step.
"""
import copy
import json
import os
from pathlib import Path
import statistics
import sys

os.environ['SEJ_ENGINE'] = 'csharp'
sys.path.insert(0, str(Path(__file__).parent))
import csharp_engine  # noqa: E402
import test_catalog_change as one  # noqa: E402
import test_catalog_change_set as many  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REPEATS = 3


def declarations():
    for path in [*(ROOT / 'catalog').glob('*/*/capability.json'), *(ROOT / 'authorities/host-bundle/capabilities').glob('*.json')]:
        document = json.loads(path.read_bytes())
        fixtures = path.parent / 'fixtures.json'
        yield document, json.loads(fixtures.read_bytes()) if fixtures.exists() else []


def entry(document, fixtures):
    return {'capabilityId': document['capabilityId'], 'namespaceId': one.cd.NAMESPACE,
            'documentDigest': many.stored(document), 'fixtures': fixtures}


def publish(command, parent):
    csharp_engine.milliseconds.clear()
    state = one.examine(command, parent)
    assert state['failures'] == [], state['failures'][:3]
    examined = len(csharp_engine.milliseconds)
    composed = one.transform('compose', {**state, 'written': many.wrote(state)})
    [manifest] = composed['manifestWrite']['documents']
    selected = one.transform('select-prepare', {**composed, 'candidateDocuments': [],
                                                'manifestWritten': [{'digest': 'child', 'status': 'WRITTEN'}]})
    result = one.transform('verify-receipt', {**one.transform('verify-judge', [], one.transform('select-plan', [], selected)),
                                              'activated': None})
    assert result['status'] == 'PUBLISHED'
    times = list(csharp_engine.milliseconds)
    return manifest, times[examined - 1], sum(times)


held = [(d, [f for f in fx if isinstance(f.get('expected'), dict)]) for d, fx in declarations()]
unique = sorted({d['capabilityId']: (d, fx) for d, fx in held}.values(), key=lambda x: -len(json.dumps(x)))
print(f'{len(unique)} declarations, {sum(len(json.dumps(d)) for d, _ in unique) / 1e6:.2f} MB of documents, '
      f'{sum(len(json.dumps(f)) for _, f in unique) / 1e6:.2f} MB of fixtures')


def grown(total):
    """The parent as long as staging's: the repository's declarations under as many names as that takes."""
    rows = []
    while len(rows) < total:
        d, fx = unique[len(rows) % len(unique)]
        rows.append({**entry(d, fx), 'capabilityId': f'held-{len(rows)}'})
    return {**many.PARENT_SET, 'capabilities': rows, 'operations': []}


parent = grown(100)
print(f'parent: {len(parent["capabilities"])} capabilities, manifest {len(json.dumps(parent)) / 1e6:.2f} MB')
for n in (1, 3, 10, 24):
    changes = []
    for i in range(n):
        d, fx = unique[i % len(unique)]
        name = f'new-{i}'
        d = copy.deepcopy(d)
        d['capabilityId'] = d['graphSource']['capabilityId'] = name
        changes.append({'action': 'add', 'capability': name, 'document': many.sent(d),
                        'fixtures': {'add': [many.fixture(f) for f in {json.dumps(x, sort_keys=True): x for x in fx}.values()], 'drop': []}})
    command = many.request(*changes)
    runs = [publish(command, parent) for _ in range(REPEATS)]
    assert len(runs[0][0]['capabilities']) == 100 + n
    print(f'set of {n:2}: sends {len(json.dumps(command)) / 1e6:5.2f} MB, examine {statistics.median(r[1] for r in runs):7.0f} ms, '
          f'all steps {statistics.median(r[2] for r in runs):7.0f} ms')
whole = []
while sum(len(json.dumps(x)) for x in whole) < 6.19e6:
    d, fx = unique[len(whole) % len(unique)]
    whole.append({'document': d, 'fixtures': fx})
full = {'operation': 'publish', 'previousCatalogDigest': many.PARENT, 'capabilities': whole, 'operations': []}
runs = [publish(full, parent) for _ in range(REPEATS)]
print(f'whole form: sends {len(json.dumps(full)) / 1e6:5.2f} MB, examine {statistics.median(r[1] for r in runs):7.0f} ms, '
      f'all steps {statistics.median(r[2] for r in runs):7.0f} ms')
