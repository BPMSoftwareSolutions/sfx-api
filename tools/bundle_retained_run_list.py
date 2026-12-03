"""Add list-retained-runs and its interface operation to a host bundle.

The hosted build (build-hosted-release.py) calls list_capability and
add_operation. Run as a script against a checkout or an image's /opt/sfx tree
to release the list as a forward layer over an exact deployed image
(deploy/retained-run-list.Dockerfile): it checks every packaged document
against the manifest, writes only list-retained-runs and serve-api-request,
and repins the manifest. Replay leaves the same bytes.
"""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path

OPERATION = {
    'operationId': 'list-retained-runs', 'method': 'GET', 'path': '/retained-runs', 'callers': ['user'],
    'resolves': {'kind': 'capability', 'capabilityId': 'list-retained-runs'},
    'input': {'principalId': '$caller.principalId', 'capabilityId': '$query.capabilityId',
              'before': '$query.before', 'limit': '$query.limit'},
    # Four segments, so /retained-runs/{runId} still resolves read-retained-run.
    'segments': {'0': '', '1': 'sfx', '2': 'v1', '3': 'retained-runs'},
    'meaning': 'List the runs of the caller the run store retains, newest first, of every capability or of the one '
               'named: run, capability, namespace, admission, completion, state and capture. A page holds limit runs '
               '(50, at most 200); before, the admission of its last run when an earlier one exists, reads the next.'}
# Keywords the deployed kernel's contract admission already applies (pattern: serve-http-request-request.v1).
REQUEST = {'type': 'object', 'additionalProperties': False, 'required': ['principalId'],
           'properties': {'principalId': {'type': 'string'}, 'capabilityId': {'type': 'string'},
                          'before': {'type': 'string', 'pattern': r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,7})?(Z|[+-]\d\d:\d\d)$'},
                          'limit': {'type': 'string', 'pattern': r'^[1-9][0-9]{0,2}$'}}}


def list_capability(read_run_state, transformations):
    """The list on read-run-state's prepare, declared read and select ports."""
    doc = json.loads(json.dumps(read_run_state).replace('read-run-state', 'list-retained-runs'))
    graph = doc['graphSource']
    graph['semanticTransformations'] = copy.deepcopy(transformations)
    graph['executionAuthorities'][0]['operations'] = [
        {'operationId': 'list-retained-runs.' + step, 'kind': 'invoke-port', 'portId': 'list-retained-runs-' + step}
        for step in ('prepare', 'read', 'select')]
    ports = graph['interfaceAuthority']['portBindings']
    ports[:] = [port for port in ports if port['portId'] not in ('list-retained-runs-timing', 'list-retained-runs-bounds')]
    kinds = {port['portId']: port['platformCapabilityId'] for port in ports}
    if kinds.get('list-retained-runs-read') != 'generic-capability-invocation.v1':
        raise ValueError('read-run-state no longer reads through generic capability invocation')
    graph['contractAuthorities']['contracts']['list-retained-runs-request.v1']['schema'] = copy.deepcopy(REQUEST)
    doc['closure'][0]['responsibility'] = "the kernel lists the caller's retained runs from the identity database, newest first"
    return doc


def add_operation(operations):
    """Place the operation before read-retained-run, replacing an earlier copy."""
    operations[:] = [o for o in operations if o['operationId'] != OPERATION['operationId']]
    at = next(i for i, o in enumerate(operations) if o['operationId'] == 'read-retained-run')
    operations.insert(at, copy.deepcopy(OPERATION))


def closure_digest(doc):
    graph = json.dumps(doc['graphSource'], ensure_ascii=False, separators=(',', ':')).encode()
    digest = base64.b64encode(hashlib.sha256(graph).digest()).decode()
    for entry in doc['closure']:
        entry['scenario_definition_digest'] = digest


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def sha(data):
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def apply(root, sej):
    bundle = root / 'authorities/host-bundle'
    manifest_path = bundle / 'manifest.json'
    authority_path = root / 'providers/host-provider-authority.json'
    manifest = json.loads(manifest_path.read_bytes())
    before = sha(manifest_path.read_bytes())
    entries = {c['capabilityId']: c for c in manifest['capabilities']}
    for item in manifest['capabilities']:
        data = (bundle / item['document']).read_bytes()
        if item['sha256Base64'] not in {sha(data), sha(data.replace(b'\r\n', b'\n'))}:
            raise ValueError('Packaged document differs from its manifest: ' + item['capabilityId'])
    read = lambda name: json.loads((bundle / entries[name]['document']).read_bytes())

    listed = list_capability(read('read-run-state'), json.loads(Path(sej).read_bytes())['transformations'])
    closure_digest(listed)
    front = read('serve-api-request')
    transforms = {t['id']: t for t in front['graphSource']['semanticTransformations']}
    add_operation(transforms['serve-carry-interface']['expression']['fields']['result']['fields']['value']
                  ['fields']['interface']['value']['operations'])
    closure_digest(front)

    written = {}
    for doc in (listed, front):
        name = doc['capabilityId']
        document = entries[name]['document'] if name in entries else 'capabilities/' + name + '.json'
        data = encode(doc)
        (bundle / document).write_bytes(data)
        written[name] = {'capabilityId': name, 'namespaceId': 'sidefx:capabilities', 'document': document, 'sha256Base64': sha(data)}
    manifest['capabilities'] = sorted([written.get(c['capabilityId'], c) for c in manifest['capabilities']] +
                                      [w for n, w in written.items() if n not in entries], key=lambda c: c['document'])
    encoded = encode(manifest)
    manifest_path.write_bytes(encoded)
    pin = sha(encoded)

    authority = json.loads(authority_path.read_bytes())
    found = []

    def repin(value):
        if isinstance(value, dict):
            if value.get('op') == 'literal' and isinstance(value.get('value'), str) and value['value'].startswith('sha256-base64:'):
                found.append(value['value']); value['value'] = 'sha256-base64:' + pin
            if value.get('op') == 'object' and value.get('fields', {}).get('path', {}).get('value') == '../../authorities/host-bundle/manifest.json':
                found.append(value['fields']['sha256Base64'].get('value')); value['fields']['sha256Base64'] = {'op': 'literal', 'value': pin}
            for child in value.values():
                repin(child)
        elif isinstance(value, list):
            for child in value:
                repin(child)

    repin(authority)
    if not found or any(f not in (before, 'sha256-base64:' + before) for f in found):
        raise ValueError('The provider authority does not pin the manifest it was released with')
    authority_path.write_bytes(encode(authority))
    return {'written': sorted(written), 'capabilities': len(manifest['capabilities']), 'manifestSha256Base64': pin,
            'replacedPin': before}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--sej', type=Path, default=Path(__file__).resolve().parents[1] / 'sej/list-retained-runs.sej.json')
    args = parser.parse_args()
    print(json.dumps(apply(args.root, args.sej)))
