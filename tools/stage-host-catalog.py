"""Partition the generated declarations and pin the bootstrap in every staged kernel.

The content operations keep their declared segments: the frontdoor joins only a published operation that declares them.
"""
import base64
import hashlib
import json
from pathlib import Path
import sys

import catalog_declarations as cd


def read(path):
    return json.loads(path.read_bytes())


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def pin(data):
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def stage(repo, target):
    source = repo / 'authorities/host-bundle'
    bundle = target / 'authorities/host-bundle'
    manifest = read(source / 'manifest.json')
    before = pin((source / 'manifest.json').read_bytes())
    content = read(repo / 'sej/content-api.v1.json')
    published = {row['operationId'] for row in content['operations']} | {'read-api-estate-scopes'}
    documents = {}
    for entry in manifest['capabilities']:
        data = (source / entry['document']).read_bytes()
        if pin(data) != entry['sha256Base64']:
            raise ValueError(entry['document'])
        documents[entry['capabilityId']] = json.loads(data)

    front = documents['serve-api-request']['graphSource']
    carry = next(t for t in front['semanticTransformations'] if t['id'] == 'serve-carry-interface')
    routes = carry['expression']['fields']['result']['fields']['value']['fields']['interface']['value']['operations']
    operations = [op for op in routes if op['resolves'].get('capabilityId') in published]
    routes[:] = [op for op in routes if op not in operations]
    candidate = {
        'operation': 'publish',
        'capabilities': [{'document': documents[name], 'fixtures': []} for name in sorted(published)],
        'operations': operations,
    }
    manifest['capabilities'] = [entry for entry in manifest['capabilities'] if entry['capabilityId'] not in published]
    # The publisher refuses a catalog that shadows the image's own capabilities or routes, and admits an anonymous
    # route only when the image does; the frontdoor joins a published anonymous route on the same condition.
    public = [op for op in operations if 'anonymous' in op['callers']]
    cd.fill_bootstrap(documents['publish-host-capabilities'], set(documents) - published, routes, public)
    cd.interface(documents['serve-api-request'], public)

    (bundle / 'capabilities').mkdir(parents=True)
    for entry in manifest['capabilities']:
        name = entry['capabilityId']
        data = (source / entry['document']).read_bytes()
        if name in ('serve-api-request', 'publish-host-capabilities'):
            document = documents[name]
            graph = json.dumps(document['graphSource'], ensure_ascii=False, separators=(',', ':')).encode()
            for row in document['closure']:
                if row['owning_capability_id'] == name:
                    row['scenario_definition_digest'] = pin(graph)
            data = encode(document)
            entry['sha256Base64'] = pin(data)
        (bundle / entry['document']).write_bytes(data)
    data = encode(manifest)
    (bundle / 'manifest.json').write_bytes(data)
    for path in (target / 'providers').glob('host-provider-authority*.json'):
        authority = path.read_bytes()
        if before.encode() not in authority:
            raise ValueError(f'Missing bootstrap pin in {path}')
        path.write_bytes(authority.replace(before.encode(), pin(data).encode()))
    output = target.with_name(target.name + '-catalog.json')
    with output.open('xb') as stream:
        stream.write(encode(candidate))
    print(f'Catalog publication input outside the image: {output}')


if __name__ == '__main__':
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
