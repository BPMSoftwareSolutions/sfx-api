"""Prove a language's kernel credential reaches only that language's kernels, and the host refuses to start without it.

    python3 -B tools/tests/test_kernel_environment.py
"""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('serve', Path(__file__).resolve().parents[2] / 'host/serve.py')
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)

MAPPING = {'java': {'DB_CONNECTION_STRING': 'SFX_ESTATE_CONNECTION_STRING'}}


def config(languages):
    return {'kernelEnvironment': MAPPING, 'languages': dict.fromkeys(languages, {})}


class KernelEnvironmentTest(unittest.TestCase):
    def test_only_the_named_language_gets_the_credential_and_the_host_keeps_none(self):
        environ = {'SFX_ESTATE_CONNECTION_STRING': 'Server=estate', 'PATH': '/bin'}
        environments = serve.kernel_environments(config(['csharp', 'java']), environ)
        self.assertEqual(environments, {'java': {'DB_CONNECTION_STRING': 'Server=estate'}})
        self.assertEqual(environ, {'PATH': '/bin'})

    def test_a_running_language_without_its_credential_stops_the_host(self):
        for environ in ({}, {'SFX_ESTATE_CONNECTION_STRING': ''}):
            with self.subTest(environ=environ), self.assertRaises(SystemExit) as stopped:
                serve.kernel_environments(config(['csharp', 'java']), environ)
            self.assertIn('SFX_ESTATE_CONNECTION_STRING', str(stopped.exception.code))

    def test_a_language_the_host_does_not_run_needs_nothing_and_still_takes_the_variable(self):
        environ = {'SFX_ESTATE_CONNECTION_STRING': 'Server=estate'}
        self.assertEqual(serve.kernel_environments(config(['csharp']), environ), {})
        self.assertEqual(environ, {})
        self.assertEqual(serve.kernel_environments({'languages': {'csharp': {}}}, {}), {})

    def test_a_started_kernel_sees_its_own_environment_and_no_other(self):
        serve.host = {'kernel': {'root': None}}
        printing = [sys.executable, '-c', 'import os; print(os.environ.get("DB_CONNECTION_STRING", "absent"), flush=True)']
        with tempfile.TemporaryDirectory() as root:
            seen = {}
            for name, kind in (('java', {'environment': {'DB_CONNECTION_STRING': 'Server=estate'}}), ('csharp', {})):
                kernel = serve.Kernel({'command': printing, 'root': root, **kind}, name)
                kernel.start()
                try:
                    seen[name] = kernel.lines.get(timeout=30).decode().strip()
                finally:
                    kernel.stop()
        self.assertEqual(seen, {'java': 'Server=estate', 'csharp': 'absent'})


if __name__ == '__main__':
    unittest.main()
