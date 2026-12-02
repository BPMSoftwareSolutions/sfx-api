"""Run each language's declared capability through that language's kernel, outside the image.

probe-hosted-execution-<language> (authorities/host-bundle/capabilities) binds one provider profile,
sfx-api-acceptance-<language>-only, declared for that language alone with a program in that language. Each kernel boots
on the host's authority for its language and resolves the capability from the bundle's JSON through its declared-read
port, with the estate reads tools/test-hosted-languages.sh uses (local_language_cases.py). A kernel passes when it
answers its own provider and language.

The kernels need a tree shaped like the image's /opt/sfx, because the authorities name the bundle and host assemblies
relative to a kernel's root (../../authorities, ../../providers):

    <opt>/authorities                        this repository's authorities/
    <opt>/providers/host-provider-authority*.json, providers/hosted/Sfx.HostedProviders.dll and, for Java,
                   providers/hosted/java/{classes,brotli,identity} as deploy/Dockerfile builds them
    <opt>/kernel/<sda>                       an SDA checkout (Node and Python run from its source tree; C#'s session
                                             adapter is providers/hosted/tests built against SDA's C# kernel)
    <opt>/kernel/<java install>              SDA's installed Java kernel (KernelInstall), with sfx-kernel-host.json

    python3 tools/tests/run-declared-capabilities.py --sda <opt>/kernel/<sda> --csharp-session <Tests.dll> \\
        --java-install <opt>/kernel/<digest> [--languages csharp,node,python,java] [--python-path <dir>] \\
        [--dotnet dotnet] [--java java] [--node node]

--python-path is prepended to PYTHONPATH for the Python kernel, for example a stand-in pyodbc module when the ODBC
driver is not installed: the fixture session opens no database.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
LANGUAGES = ('csharp', 'node', 'python', 'java')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--sda', required=True, type=Path, help='an SDA checkout at <opt>/kernel/<name>')
    parser.add_argument('--csharp-session', type=Path, help="providers/hosted/tests' Tests.dll, built against SDA's C# kernel")
    parser.add_argument('--java-install', type=Path, help="an installed Java kernel at <opt>/kernel/<digest>")
    parser.add_argument('--languages', default=','.join(LANGUAGES))
    parser.add_argument('--python-path', type=Path)
    parser.add_argument('--dotnet', default='dotnet')
    parser.add_argument('--java', default='java')
    parser.add_argument('--node', default='node')
    arguments = parser.parse_args()
    sda = arguments.sda.absolute()
    opt = sda.parent.parent
    languages = [language for language in arguments.languages.split(',') if language]

    os.environ['SFX_BASE'] = str(REPO)
    spec = importlib.util.spec_from_file_location('cases', REPO / 'tools/tests/local_language_cases.py')
    cases = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cases)
    serve = cases.serve
    serve.host = cases.config

    def authority(language):
        return str(opt / 'providers' / ('host-provider-authority' + ('' if language == 'csharp' else '.' + language) + '.json'))

    fixture = json.loads((sda / 'conformance/declared-read-port/host-provider-bindings-in-delivery.v1.json').read_bytes())
    telemetry = json.loads((sda / 'conformance/corpus/kernel/observation-filter.v1.json').read_bytes())
    failed = 0
    with tempfile.TemporaryDirectory() as directory:
        rows = cases.prepare_rows(fixture, os.urandom(32), telemetry['authorities']['canonical'])
        rows_file = Path(directory) / 'rows.json'
        rows_file.write_text(json.dumps(rows), encoding='utf-8')
        for language in languages:
            root, environment = str(sda), None
            if language == 'csharp':
                command = [arguments.dotnet, str(arguments.csharp_session), 'local-read-session', str(sda), str(rows_file),
                           authority('csharp')]
            elif language == 'node':
                command = [arguments.node, str(REPO / 'tools/tests/language-session.mjs'), str(sda), str(rows_file),
                           authority('node')]
            elif language == 'python':
                command = [sys.executable, '-B', str(REPO / 'tools/tests/language_session.py'), str(sda), str(rows_file),
                           authority('python')]
                if arguments.python_path:
                    environment = {'PYTHONPATH': os.pathsep.join(
                        filter(None, [str(arguments.python_path), os.environ.get('PYTHONPATH')]))}
            else:
                root = str(arguments.java_install.absolute())
                install = {'root': root}
                command = [arguments.java, '-cp', root + '/languages/java/classes', 'scenario.kernel.kernel.bootstrap.KernelEntry',
                           '--resident-envelopes', '--config', str(cases.java_boot(rows, install, Path(directory))),
                           '--timeout', '90000']
            kind = {'root': root, 'command': command, 'answerTimeoutMs': 90000, **({'environment': environment} if environment else {})}
            kernel = serve.Kernel(kind, language)
            capability = 'probe-hosted-execution-' + language
            try:
                delivery = kernel.deliver({'deliveryType': 'sfx-command-delivery.v1', 'operation': 'invoke', 'request': {
                    'object': 'capability', 'verb': 'invoke', 'subject': capability, 'input': {}, 'inputType': 'json'}})
                answer = cases.outcome(delivery)
                expected = {'providerProfileId': 'sfx-api-acceptance-' + language + '-only', 'language': language}
                ok = isinstance(answer, dict) and {key: answer.get(key) for key in expected} == expected
                failed += not ok
                print('PASS' if ok else 'FAIL', language, capability, json.dumps(answer)[:300], flush=True)
            except Exception as error:
                failed += 1
                print('FAIL', language, capability, type(error).__name__, str(error)[:500], flush=True)
            finally:
                kernel.stop()
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
