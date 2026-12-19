"""Project the host catalog's publisher, and only it, into the pinned host bundle.

A change to publish-host-capabilities is limited to its declaration and the integrity pins made from it
(sfx-platform docs/sla/product-contract.md, API catalogue change granularity). This writes its document, its row of the
bundle manifest and that manifest's pin in each provider authority, and nothing else. No build, deployment or credentials.
"""
import base64
import hashlib
import json
from pathlib import Path

import catalog_declarations as cd

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'authorities/host-bundle'


def pin(data):
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def project():
    target = BUNDLE / f'capabilities/{cd.PUBLISHER}.json'
    current = json.loads(target.read_bytes())
    [store] = [p['configuration'] for p in current['graphSource']['interfaceAuthority']['portBindings']
               if p['portId'] == cd.PUBLISHER + '-store']
    document = cd.publisher(store)
    graph = json.dumps(document['graphSource'], ensure_ascii=False, separators=(',', ':')).encode()
    for row in document['closure']:
        row['scenario_definition_digest'] = pin(graph)
    data = encode(document)
    manifest_path = BUNDLE / 'manifest.json'
    before = manifest_path.read_bytes()
    manifest = json.loads(before)
    [row] = [x for x in manifest['capabilities'] if x['capabilityId'] == cd.PUBLISHER]
    row['sha256Base64'] = pin(data)
    after = encode(manifest)
    authorities = {path: path.read_bytes() for path in (ROOT / 'providers').glob('host-provider-authority*.json')}
    for path, held in authorities.items():
        if pin(before).encode() not in held:
            raise ValueError(f'{path.name} does not pin the bundle as it stands')
    target.write_bytes(data)
    manifest_path.write_bytes(after)
    for path, held in authorities.items():
        path.write_bytes(held.replace(pin(before).encode(), pin(after).encode()))
    print(json.dumps({'publisher': len(data), 'bundle': pin(after)}))


if __name__ == '__main__':
    project()
