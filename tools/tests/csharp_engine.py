"""SEJ evaluated on the C# kernel's engine, through csharp-evaluator/ (build it first: dotnet build -c Release)."""
import atexit
import json
from pathlib import Path
import subprocess

PROGRAM = Path(__file__).parent / 'csharp-evaluator/bin/Release/net10.0/evaluator.dll'
_process = None
milliseconds = []


def evaluate(expression, scope):
    global _process
    if _process is None:
        _process = subprocess.Popen(['dotnet', str(PROGRAM)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        atexit.register(_process.kill)
    call = {'expression': expression, 'input': scope.get('input'), 'root': scope.get('root')}
    _process.stdin.write(json.dumps(call).encode() + b'\n')
    _process.stdin.flush()
    answer = json.loads(_process.stdout.readline())
    if 'error' in answer:
        raise ValueError(answer['error'])
    milliseconds.append(answer['ms'])
    return answer.get('value')
