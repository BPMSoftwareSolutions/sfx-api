"""Exercise the declared catalog router on one C# local-read-session process."""
import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from statistics import median
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
os.environ['SFX_BASE'] = str(ROOT)
import local_language_cases as cases
from catalog_bytes import stored_bytes


def store(root, data):
    digest = hashlib.sha256(data).hexdigest()
    path = root / 'documents/sha256' / (digest + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return 'sha256:' + digest


def selection_rows(fixture, documents):
    # The minimal conformance runner lacks the estate's provider registration
    # rows. For compile-only comparisons read declared profile data, never code.
    config = fixture['runDeclaredGraph']['interfaceAuthority']['portBindings'][1]['configuration']
    bindings = config['overlayBindings']
    seen = {row['mechanicId'] for row in bindings} | {'generic-capability-invocation.v1'}
    for doc in documents:
        for port in json.loads(doc['text'])['graphSource']['interfaceAuthority']['portBindings']:
            mechanic = port['platformCapabilityId']
            binding = port.get('configuration', {})
            provider = binding.get('estateProvider')
            if mechanic in seen:
                continue
            if provider:
                languages = [cap['projectionTarget'] for cap in provider['capabilities']
                             if cap['capabilityId'] == mechanic and cap['status'] == 'ADMITTED']
            elif binding.get('providerId') and mechanic == binding['providerId'] + '-port.v1' and doc.get('fixtureLanguage'):
                # An observed fixture crossing supplies one supported language
                # for a declared dependency. Never load its program or artifacts.
                provider = {'providerId': binding['providerId'], 'language': doc['fixtureLanguage']}
                languages = [doc['fixtureLanguage']]
            else:
                continue
            if not languages:
                continue
            seen.add(mechanic)
            profile = provider['providerId']
            digest = hashlib.sha256(stored_bytes(provider)).hexdigest()
            bindings.append(dict(mechanicId=mechanic, providerProfileId=profile,
                                 providerProfileDigest='sha256:' + digest, implementationRef=profile))
            config.setdefault('providers', []).extend(dict(providerProfileId=profile, language=lang)
                                                      for lang in languages)


def exercise(root, kernel, tests, pairs=0, selection_catalog=False, fixture_catalog=False):
    fixture = json.loads((kernel / 'conformance/declared-read-port/host-provider-bindings-in-delivery.v1.json').read_bytes())
    documents = json.load(sys.stdin) if selection_catalog or fixture_catalog else None
    if selection_catalog:
        assert documents
        selection_rows(fixture, documents)
    telemetry = cases.canonical_telemetry(kernel / 'conformance/corpus/kernel/observation-filter.v1.json')
    rows = cases.prepare_rows(fixture, os.urandom(32), telemetry)
    reads = rows['reads']['capability-authority']
    reads['preview-ontology-concept-rename'] = {**reads['run-declared-graph'], 'recordsets': [[]]}
    (root / 'rows.json').write_text(json.dumps(rows), encoding='utf-8')
    providers = root / 'providers'
    providers.mkdir()
    for path in (ROOT / 'providers').glob('*.json'):
        shutil.copy(path, providers)
    if pairs or selection_catalog:
        # Apply the ordinary partition in the isolated test data. The source
        # bundle still includes the 18 commands served from the catalogue.
        sys.path.insert(0, str(ROOT / 'tools'))
        with contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(str(ROOT / 'tools/stage-host-catalog.py'))['stage'](ROOT, root)
    else:
        shutil.copytree(ROOT / 'authorities/host-bundle', root / 'authorities/host-bundle')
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
            if pairs or selection_catalog:
                activate(0, 0)
                measure_pairs(root, invoke, pairs, documents, fixture_catalog)
                return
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


def measure_pairs(root, invoke, repeats, selection_catalog, fixture_catalog):
    # The active generation lacks both commands and the helper. Every request
    # must resolve in the candidate. Only individual calls use the wrapper.
    pair = 'verify-host-catalog-pair'
    wrapper = 'run-host-catalog-fixture'
    ns = 'sidefx:capabilities'
    entries, samples = [], {}
    import catalog_declarations as cd
    if fixture_catalog:
        # Only execute reviewed leaves. The comparison uses the actual inputs
        # and expected observations, never provider or store access from stdin.
        windows = []
        previous_ordinal = 0
        for row in selection_catalog:
            data = row['text'].encode()
            doc = json.loads(data)
            name = doc['capabilityId']
            digest = 'sha256:' + hashlib.sha256(data).hexdigest()
            if name not in cd.INDEPENDENT or digest != cd.INDEPENDENT[name] or name in samples:
                raise ValueError('Unreviewed command revision')
            graph = doc['graphSource']
            [authority] = graph['executionAuthorities']
            [operation] = authority['operations']
            [port] = [p for p in graph['interfaceAuthority']['portBindings'] if p['portId'] == operation['portId']]
            if operation['kind'] != 'invoke-port' or port['platformCapabilityId'] != 'sda-authority-transformation-port.v1':
                raise ValueError('Expected one transformation')
            samples[name] = row['fixtures']
            entries.append(dict(capabilityId=name, namespaceId=ns, documentDigest=store(root, data), fixtures=samples[name]))
            for index, case in enumerate(samples[name]):
                if cd.PROFILES[name]['fixtures'][index] != cd.LOCAL_CASE or len(stored_bytes(case)) > 2048:
                    raise ValueError('Expected a small independent case')
                ordinal = row['firstOrdinal'] + index
                if ordinal <= previous_ordinal:
                    raise ValueError('Repeated or reversed fixture ordinal')
                if not windows or previous_ordinal + 1 != ordinal:
                    windows.append([])
                windows[-1].append((ordinal, name, case))
                previous_ordinal = ordinal
    elif selection_catalog:
        # Compact, digest-checked declarations only. Compile, never run, the
        # supplied commands. Use the local helper as the sole new command.
        for doc in selection_catalog:
            digest = store(root, doc['text'].encode())
            name = json.loads(doc['text'])['capabilityId']
            assert doc['digest'] == digest and name != pair
            entries.append(dict(capabilityId=name, namespaceId=ns, documentDigest=digest, fixtures=[]))
    local = [('maintenance', pair)]
    if fixture_catalog or not selection_catalog:
        local.append(('maintenance', cd.DEPENDENCIES))
    if not selection_catalog:
        local.extend([('agent', name) for name in ['resume-agent-turn', 'stop-agent-turn', 'withdraw-agent-message']])
    for area, name in local:
        directory = ROOT / 'catalog' / area / name
        data = stored_bytes(json.loads((directory / 'capability.json').read_bytes()))
        samples[name] = json.loads((directory / 'fixtures.json').read_bytes())
        entries.append(dict(capabilityId=name, namespaceId=ns, documentDigest=store(root, data), fixtures=samples[name]))
    manifest = dict(contractId='host-catalog.v1', generation=4, capabilities=entries, operations=[])
    revision = '4@' + store(root, json.dumps(manifest).encode())

    def job(name, value):
        return dict(executionTarget=name, executionNamespace=ns, inputType='json', dispatchRequest=value)

    def run(request, subject=wrapper):
        response = invoke(request, revision, subject)
        result = cases.outcome(response)
        authorities = response['outcome']['evidence']['authorities']
        assert any(row['capabilityId'] == subject for row in authorities)
        for row in authorities:
            if row['capabilityId'] in samples:
                assert row['snapshotId'] == revision
        return result

    def paired(mode, items):
        result = run(dict(candidateRevision=revision, mode=mode, items=items), pair)
        if result.get('contractId') != 'host-catalog-pair-result.v1':
            raise AssertionError(str(result)[:220])
        return result['answers']

    if cd.DEPENDENCIES in samples:
        dependency = samples[cd.DEPENDENCIES][0]
        assert run(job(cd.DEPENDENCIES, dependency['input'])) == dependency['expected']
        print('dependency read matched', flush=True)
    if fixture_catalog:
        groups = [window[i:i+2] for window in windows for i in range(len(window) % 2, len(window), 2)]
        print('paired ordinals', [[o for o, _, _ in group] for group in groups], flush=True)
        assert groups
        times = {'serial': [], 'previous': [], 'expanded': []}
        previous = {'resume-agent-turn', 'stop-agent-turn', 'withdraw-agent-message'}
        for trial in range(repeats + 1):
            totals = dict.fromkeys(times, 0)
            for i, group in enumerate(groups):
                items = [job(n, f['input']) for _, n, f in group]
                expected = [dict(outcome=f['expected']) for _, _, f in group]
                order = list(times)
                k = (trial + i) % len(order)
                for path in order[k:] + order[:k]:
                    grouped = path == 'expanded' or (path == 'previous' and all(n in previous for _, n, _ in group))
                    start = perf_counter()
                    result = paired('fixture', items) if grouped else [dict(outcome=run(item)) for item in items]
                    totals[path] += perf_counter() - start
                    assert result == expected, (path, i)
            if trial:
                for key, duration in totals.items():
                    times[key].append(round(duration, 3))
                print('matched seconds', trial, {k: v[-1] for k, v in times.items()}, flush=True)
        print('median seconds', {k: median(v) for k, v in times.items()}, flush=True)
        return
    if selection_catalog:
        jobs = [job('select-api-run-language', dict(capabilityId=e['capabilityId'], namespaceId=ns)) for e in entries]
        assert len(jobs) >= 2
        # Warm both paths. Reverse order every two commands so the second
        # path doesn't always benefit from any first-read caching.
        assert paired('select', jobs[:2]) == [dict(outcome=run(item)) for item in jobs[:2]]
        totals = dict(serial=0, pair=0)
        selected, failed = 0, []
        for i in range(0, len(jobs), 2):
            items = jobs[i:i+2]
            results = {}
            durations = {}
            for path in (['serial', 'pair'] if i % 4 else ['pair', 'serial']):
                start = perf_counter()
                try:
                    results[path] = (paired('select', items) if path == 'pair' and len(items) == 2
                                     else [dict(outcome=run(item)) for item in items])
                except (ValueError, AssertionError):
                    results[path] = []
                durations[path] = perf_counter() - start
            if not all(len(result) == len(items) and all(item.get('outcome', {}).get('language') for item in result)
                       for result in results.values()):
                failed.append(i + 1)
                continue
            assert results['serial'] == results['pair'], ('selection mismatch', i)
            selected += len(items)
            for path, duration in durations.items():
                totals[path] += duration
        print('selection', len(jobs), 'attempted,', selected, 'matched, failed windows', failed, 'matched seconds',
              {key: round(value, 3) for key, value in totals.items()})
        assert selected == len(jobs)
        return

    names = ['stop-agent-turn', 'withdraw-agent-message']
    for mode in ['select', 'fixture']:
        if mode == 'select':
            items = [job('select-api-run-language', dict(capabilityId=n, namespaceId=ns)) for n in names]
            expected = [dict(outcome=dict(language='csharp', crossings=[]))] * 2
        else:
            items = [job(n, samples[n][0]['input']) for n in names]
            expected = [dict(outcome=samples[n][0]['expected']) for n in names]
        (root / 'wait-for-both').touch()
        assert paired(mode, items) == expected
        assert not (root / 'gate-failed').exists(), 'a branch ended before the second arrived'
        (root / 'both-arrived').unlink()
        print(mode, 'both reads in flight', flush=True)
        times = {'serial': [], 'pair': []}
        for i in range(repeats + 1):
            for path in (['serial', 'pair'] if i % 2 else ['pair', 'serial']):
                start = perf_counter()
                actual = paired(mode, items) if path == 'pair' else [dict(outcome=run(item)) for item in items]
                elapsed = (perf_counter() - start) * 1000
                assert actual == expected, (mode, path, str(actual)[:280])
                if i:
                    times[path].append(elapsed)
        print(mode, 'median ms', {name: round(median(values), 2) for name, values in times.items()},
              'samples ms', {name: list(map(round, values)) for name, values in times.items()}, flush=True)
    # The three adjacent pairs in generation 75 are within one command.
    # Check isolation for two different inputs to the same declaration,
    # including its negative case. Refusals are never evidence of success.
    durations = dict(serial=0, pair=0)
    for i, name in enumerate(['resume-agent-turn', 'stop-agent-turn', 'withdraw-agent-message']):
        examples = samples[name]
        assert len(examples) == 2 and [ex['expected']['status'] for ex in examples] == ['KEPT', 'REFUSED']
        jobs = [job(name, ex['input']) for ex in examples]
        expected = [dict(outcome=ex['expected']) for ex in examples]
        for path in (['serial', 'pair'] if i % 2 else ['pair', 'serial']):
            start = perf_counter()
            actual = paired('fixture', jobs) if path == 'pair' else [dict(outcome=run(item)) for item in jobs]
            durations[path] += perf_counter() - start
            assert actual == expected, (name, path)
    print('same-command fixtures, 3 successes and 3 expected refusals, seconds',
          {name: round(value, 3) for name, value in durations.items()}, flush=True)
    assert run(job(pair, samples[pair][0]['input'])) == samples[pair][0]['expected']
    assert run(job(pair, dict(mode='fixture', items=[job('unexpected', {})] * 2)))['code'] == 'HOST_CATALOG_PAIR_INVALID'
    assert run(dict(candidateRevision='stale', mode='fixture', items=items), pair)['code'] == 'HOST_CATALOG_PAIR_INVALID'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sda', type=Path, required=True)
    parser.add_argument('--tests', type=Path, required=True)
    parser.add_argument('--pairs', type=int, default=0, help='Compare independent checks for this many pairs of samples')
    parser.add_argument('--selection-catalog', action='store_true',
                        help='Compare selection only on {text, digest, fixtureLanguage?} declarations from stdin')
    parser.add_argument('--fixture-catalog', action='store_true',
                        help='Compare reviewed {text, firstOrdinal, fixtures} leaves from stdin with --pairs N')
    args = parser.parse_args()
    if args.fixture_catalog and (args.selection_catalog or args.pairs < 1):
        parser.error('--fixture-catalog requires --pairs N and excludes --selection-catalog')
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / 'delivery'
        kernel = root / 'kernel/sda'
        kernel.parent.mkdir(parents=True)
        if os.name == 'nt':
            subprocess.run(['powershell', '-NoProfile', '-Command',
                            'New-Item -ItemType Junction -Path $env:LINK_PATH -Target $env:SDA_SOURCE | Out-Null'],
                           env={**os.environ, 'LINK_PATH': str(kernel), 'SDA_SOURCE': str(args.sda.absolute())}, check=True)
        else:
            kernel.symlink_to(args.sda.absolute(), target_is_directory=True)
        exercise(root, kernel, args.tests.absolute(), args.pairs, args.selection_catalog, args.fixture_catalog)
