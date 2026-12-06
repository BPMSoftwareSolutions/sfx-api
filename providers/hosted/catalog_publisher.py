"""One-call OAuth exchange for the catalog writer. stdout is a private pipe to the provider."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import urllib.parse
import urllib.request
import uuid

TOKEN_ENDPOINT = 'https://oauth2.googleapis.com/token'


def encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def segment(value):
    return encode(json.dumps(value, separators=(',', ':')).encode())


def bind(reference):
    from scenario_kernel.kernel.bootstrap.credential_realization import create_platform_credential_store_realization
    from scenario_kernel.kernel.bootstrap.credential_store import apply_credential

    endpoint = 'sha256:' + hashlib.sha256(TOKEN_ENDPOINT.encode()).hexdigest()
    capability = 'publish-host-capabilities'
    scope = 'host-catalog-write'
    context = SimpleNamespace(credential_store_realization=create_platform_credential_store_realization(),
                              credential_bindings={})
    config = {
        'storeLocator': str(Path.home() / '.local/share/sfx/host-catalog-vault'),
        'allowedReferenceNames': [reference],
        'referencePolicy': [{
            'referenceName': reference, 'requestingCapabilityIds': [capability],
            'endpointAuthorityDigests': [endpoint], 'effectScopes': [scope],
            'injectionRule': {'id': 'google-service-account-assertion', 'headerName': 'authorization'}
        }]
    }
    receipt = apply_credential(config, {
        'credentialReference': reference, 'invocationIdentity': str(uuid.uuid4()),
        'requestingCapabilityId': capability, 'endpointAuthorityDigest': endpoint, 'effectScope': scope
    }, context)
    if receipt['disposition'] != 'CREDENTIAL_BOUND':
        raise RuntimeError('HOST_CATALOG_PUBLISHER_UNAVAILABLE')
    return json.loads(context.credential_bindings.pop(receipt['opaqueBindingId'])['credential'])


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def exchange(reference):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    key = bind(reference)
    now = int(time.time())
    header = segment({'alg': 'RS256', 'typ': 'JWT', 'kid': key['private_key_id']})
    claims = segment({'iss': key['client_email'], 'aud': TOKEN_ENDPOINT, 'iat': now, 'exp': now + 300,
                      'scope': 'https://www.googleapis.com/auth/devstorage.read_write'})
    unsigned = header + '.' + claims
    signer = serialization.load_pem_private_key(key['private_key'].encode(), password=None)
    signature = signer.sign(unsigned.encode(), padding.PKCS1v15(), hashes.SHA256())
    body = urllib.parse.urlencode({'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
                                  'assertion': unsigned + '.' + encode(signature)}).encode()
    with urllib.request.build_opener(NoRedirect).open(TOKEN_ENDPOINT, body, timeout=10) as response:
        return json.load(response)['access_token']


if __name__ == '__main__':
    try:
        root = Path.cwd() / 'languages/python'
        sys.path[:0] = [str(root / 'src'), str(root / 'site-packages')]
        if sys.stdout.isatty():
            raise RuntimeError()
        sys.stdout.write(exchange(sys.argv[1]))
    except Exception:
        sys.exit('HOST_CATALOG_PUBLISHER_UNAVAILABLE')
