"""Run ordered preview fixtures in one resident process per installed language.

Run as the host user with the unlocked vault environment. Supply a JSON array
on stdin. Each item names an admitted authorityRevision, input and expected
outcome. Omit authorityRevision to exercise current pointer selection.
"""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path('/opt/sfx')
sys.path.insert(0, str(ROOT / 'host'))
import serve


def check(language, kernel, cases):
    pid = None
    subject = 'preview-ontology-concept-rename'
    for case in cases:
        request = dict(object='capability', verb='invoke', subject=subject,
                       namespace='sidefx:capabilities', input=case['input'], inputType='json')
        if 'authorityRevision' in case:
            request['authorityRevision'] = case['authorityRevision']
        delivery = kernel.deliver(dict(deliveryType='sfx-command-delivery.v1', operation='invoke',
                                       request=request), deadline=time.monotonic() + 120)
        outcome = delivery.get('outcome') or {}
        result = outcome.get('result') or {}
        if (delivery.get('disposition') != 'terminated' or result.get('disposition') != 'completed'
                or result.get('outcome') != case['expected']):
            raise ValueError(f'{language} preview outcome mismatch')
        pins = [row['snapshotId'] for row in outcome['evidence']['authorities']
                if row.get('capabilityId') == subject]
        if len(pins) != 1 or pins[0] != case.get('authorityRevision', pins[0]):
            raise ValueError(f'{language} execution pin mismatch')
        if pid is not None and pid != kernel.process.pid:
            raise ValueError(f'{language} worker restarted')
        pid = kernel.process.pid
        print(json.dumps(dict(language=language, pid=pid, revision=pins[0])), flush=True)


def main():
    cases = json.load(sys.stdin)
    if not cases:
        raise ValueError('Supply at least one preview fixture')
    serve.host = json.loads((ROOT / 'sfx-api.config.json').read_bytes())
    environments = serve.kernel_environments(serve.host, os.environ)
    workers = {kernel.language: kernel for kernel in serve.configured_kernels('workers', environments)}
    if set(workers) != set(serve.host['languages']):
        raise ValueError('Every installed language needs a worker')
    for language, kernel in workers.items():
        try:
            check(language, kernel, cases)
        finally:
            kernel.stop()


if __name__ == '__main__':
    main()
