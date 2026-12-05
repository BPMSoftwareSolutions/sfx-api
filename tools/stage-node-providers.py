"""Stage the estate's Node provider dependencies outside the SDA install."""
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import urllib.request

VALIDATOR_URL = 'https://registry.npmjs.org/validator/-/validator-13.15.35.tgz'
VALIDATOR_SHA512 = 'TQ5pAGhd5whStmqWvYF4OjQROlmv9SMFVt37qoCBdqRffuuklWYQlCNnEs2ZaIBD1kZRNnikiZOS1eqgkar0iw=='


def stage(website, target):
    release_path = Path(__file__).resolve().parents[1] / 'providers/hosted/flight-foundation.release.json'
    release = json.loads(release_path.read_bytes())
    foundation = target / 'sfx-flight-foundation'
    for module in release['modules']:
        source = module['path']
        data = subprocess.check_output(['git', '-C', website, 'cat-file', 'blob', release['commit'] + ':' + source])
        if hashlib.sha256(data).hexdigest() != module['sha256']:
            raise ValueError(f'Flight foundation digest mismatch for {source}')
        destination = foundation / source
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    package = {'name': 'sfx-flight-foundation', 'version': '2.0.0', 'type': 'module',
               'exports': './' + release['entry']}
    (foundation / 'package.json').write_bytes(json.dumps(package).encode())

    with urllib.request.urlopen(VALIDATOR_URL, timeout=60) as response:
        archive = response.read()
    if hashlib.sha512(archive).digest() != base64.b64decode(VALIDATOR_SHA512, validate=True):
        raise ValueError('validator package integrity mismatch')
    with tarfile.open(fileobj=io.BytesIO(archive)) as package_tar:
        package_tar.extractall(target, filter='data')
    (target / 'package').rename(target / 'validator')


if __name__ == '__main__':
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
