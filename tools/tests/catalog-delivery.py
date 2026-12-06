"""Exercise the declared catalog router on one C# local-read-session process."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
os.environ['SFX_BASE'] = str(ROOT)
import local_language_cases as cases


def store(root, data):
    digest = hashlib.sha256(data).hexdigest()
    path = root / 'documents/sha256' / (digest + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return 'sha256:' + digest


def exercise(root, kernel, tests):
    fixture = json.loads((kernel / 'conformance/declared-read-port/host-provider-bindings-in-delivery.v1.json').read_bytes())
    telemetry = cases.canonical_telemetry(kernel / 'conformance/corpus/kernel/observation-filter.v1.json')
    rows = cases.prepare_rows(fixture, os.urandom(32), telemetry)
    reads = rows['reads']['capability-authority']
    reads['preview-ontology-concept-rename'] = {**reads['run-declared-graph'], 'recordsets': [[]]}
    (root / 'rows.json').write_text(json.dumps(rows), encoding='utf-8')
    shutil.copytree(ROOT / 'authorities/host-bundle', root / 'authorities/host-bundle')
    providers = root / 'providers'
    providers.mkdir()
    for path in (ROOT / 'providers').glob('*.json'):
        shutil.copy(path, providers)
    (providers / 'hosted').mkdir()
    shutil.copy(tests.parent / 'Sfx.HostedProviders.dll', providers / 'hosted')
    authority = providers / 'host-provider-authority.json'
    config = json.loads(authority.read_bytes())
    port = next(p for p in config['schedulerProviders'] if p['providerProfileId'] == 'sfx-api-host-catalog-read')
    port.update(providerAssembly=str(tests), providerModule='CatalogFixture')
    authority.write_text(json.dumps(config), encoding='utf-8')

    name = 'preview-ontology-concept-rename'
    revisions = []
    vectors = []
    for number in (1, 2, 3):
        entries = []
        if number < 3:
            release = ROOT / 'catalog/preview' / f'release-{number}'
            digest = store(root, (release / 'capability.json').read_bytes())
            entries.append(dict(capabilityId=name, namespaceId='sidefx:capabilities', documentDigest=digest))
            vectors.append(json.loads((release / 'fixtures.json').read_bytes()))
        manifest = dict(contractId='host-catalog.v1', generation=number, capabilities=entries, operations=[])
        revisions.append(store(root, json.dumps(manifest).encode()))

    def activate(index, seconds):
        (root / 'active.json').write_text(json.dumps(dict(catalogDigest=revisions[index])))
        (root / 'seconds').write_text(str(seconds))

    command = ['dotnet', tests, 'local-read-session', kernel, root / 'rows.json', authority]
    with subprocess.Popen(command, cwd=kernel, env={**os.environ, 'SFX_TEST_CATALOG': str(root)},
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8') as process:
        def invoke(value, revision=None, subject=name):
            request = dict(object='capability', verb='invoke', subject=subject, input=value, inputType='json')
            if revision:
                request['authorityRevision'] = revision
            envelope = dict(deliveryType='sfx-command-delivery.v1', operation='invoke', request=request)
            print(json.dumps(envelope), file=process.stdin, flush=True)
            return json.loads(process.stdout.readline())

        try:
            for seconds, index in enumerate((0, 1, 0)):
                activate(index, seconds * 10)
                selection = invoke({'capabilityId': name}, subject='select-api-run-language')
                assert cases.outcome(selection)['language'] == 'csharp', selection
                fixture = vectors[index][0]
                nested = invoke({'executionTarget': name, 'executionNamespace': 'sidefx:capabilities',
                                 'inputType': 'json', 'dispatchRequest': fixture['input']},
                                subject='run-host-catalog-fixture')
                assert cases.outcome(nested) == fixture['expected'], cases.outcome(nested)
                for case in vectors[index]:
                    answer = invoke(case['input'])
                    assert cases.outcome(answer) == case['expected'], answer
                    authorities = answer['outcome']['evidence']['authorities']
                    pins = [row['snapshotId'] for row in authorities if row['capabilityId'] == name]
                    assert pins and all(pin.endswith('@' + revisions[index]) for pin in pins), pins
                for missing in ('conceptId', 'currentLabel', 'proposedLabel'):
                    value = dict(vectors[index][0]['input'])
                    del value[missing]
                    error = invoke(value)
                    assert error.get('disposition') == 'failed' and 'missing ' + missing in error['error'], error
            queued = vectors[1][0]
            assert cases.outcome(invoke(queued['input'], '2@' + revisions[1])) == queued['expected']
            activate(2, 30)
            retired = invoke(queued['input'])
            assert retired == {'disposition': 'failed', 'error': 'CAPABILITY_NOT_FOUND'}, retired
            refusal = invoke({'capabilityId': name}, subject='select-api-run-language')
            assert cases.outcome(refusal)['error']['code'] == 'CAPABILITY_NOT_DECLARED'
            print('One C# process served both releases, rollback, a queued revision and retirement.')
        finally:
            process.stdin.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sda', type=Path, required=True)
    parser.add_argument('--tests', type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        kernel = root / 'kernel/sda'
        kernel.parent.mkdir()
        if os.name == 'nt':
            subprocess.run(['powershell', '-NoProfile', '-Command',
                            'New-Item -ItemType Junction -Path $env:LINK_PATH -Target $env:SDA_SOURCE | Out-Null'],
                           env={**os.environ, 'LINK_PATH': str(kernel), 'SDA_SOURCE': str(args.sda.absolute())}, check=True)
        else:
            kernel.symlink_to(args.sda.absolute(), target_is_directory=True)
        exercise(root, kernel, args.tests.absolute())
