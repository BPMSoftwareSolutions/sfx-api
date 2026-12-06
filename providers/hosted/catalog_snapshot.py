"""Cold Cloud Storage reads for the Java and Python catalog bindings.

Each kernel retains its own verified snapshots. A cold read receives the revisions
already held by that kernel, so a pointer refresh transfers only the pointer.
"""
import hashlib
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('HOST_CATALOG_DOCUMENT_CORRUPT')
    return result


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(bucket, requested, held, reserved):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    metadata = urllib.request.Request(
        'http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token',
        headers={'Metadata-Flavor': 'Google'})
    with client.open(metadata, timeout=5) as response:
        if response.headers.get('Metadata-Flavor') != 'Google':
            raise ValueError('HOST_CATALOG_IDENTITY_INVALID')
        token = json.load(response)['access_token']
    base = 'https://storage.googleapis.com/storage/v1/b/' + urllib.parse.quote(bucket, safe='') + '/o/'

    def read(name):
        url = base + urllib.parse.quote(name, safe='') + '?alt=media'
        request = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token, 'Cache-Control': 'no-cache'})
        with client.open(request, timeout=5) as response:
            generation = int(response.headers['x-goog-generation'])
            if generation < 1:
                raise ValueError('HOST_CATALOG_GENERATION_INVALID')
            return response.read(), generation

    def document(digest):
        if not re.fullmatch('sha256:[a-f0-9]{64}', digest):
            raise ValueError('HOST_CATALOG_DIGEST_INVALID')
        raw, generation = read('documents/sha256/' + digest[7:] + '.json')
        if 'sha256:' + hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('HOST_CATALOG_DOCUMENT_CORRUPT')
        text = raw.decode('utf-8')
        return json.loads(text, object_pairs_hook=unique), text, generation

    pointer = None
    if requested is None:
        raw, pointer = read('active.json')
        digest = json.loads(raw, object_pairs_hook=unique)['catalogDigest']
        for revision in held:
            if revision.split('@')[1] == digest:
                return dict(revision=revision, pointerGeneration=pointer)
    else:
        digest = requested.split('@')[1]
    # Once a pointer was observed, a failed document read must invalidate
    # the previous selection, even if the failure was transient.
    def required_document(key):
        try:
            return document(key)
        except OSError as error:
            raise ValueError('HOST_CATALOG_DOCUMENT_MISSING') from error

    manifest, _, _ = required_document(digest)
    generation = manifest['generation']
    if manifest['contractId'] != 'host-catalog.v1' or type(generation) is not int or generation < 1:
        raise ValueError('HOST_CATALOG_INVALID')
    revision = str(generation) + '@' + digest
    if requested is not None and requested != revision:
        raise ValueError('HOST_CATALOG_GENERATION_INVALID')
    documents = {}
    for entry in manifest['capabilities']:
        name = entry['capabilityId']
        if name in reserved:
            raise ValueError('HOST_CATALOG_SHADOWS_BOOTSTRAP')
        if not name or name in documents or entry['namespaceId'] != 'sidefx:capabilities':
            raise ValueError('HOST_CATALOG_INVALID')
        doc, text, number = required_document(entry['documentDigest'])
        if (doc['contractId'] != 'sfx-api-host-capability.v1' or doc['capabilityId'] != name
                or doc['namespaceId'] != entry['namespaceId']):
            raise ValueError('HOST_CATALOG_INVALID')
        documents[name] = dict(publishedText=text, documentDigest=entry['documentDigest'], documentGeneration=number)
    return dict(revision=revision, pointerGeneration=pointer, documents=documents,
                operations=manifest['operations'])


def load(request):
    try:
        return fetch(**request)
    except urllib.error.HTTPError as error:
        return {'error': 'transient' if error.code in (408, 429) or error.code >= 500 else 'invalid'}
    except OSError:
        return {'error': 'transient'}
    except (ValueError, KeyError, IndexError, TypeError):
        return {'error': 'invalid'}


class Cache:
    def __init__(self):
        self.lock = threading.Lock()
        self.snapshots = {}
        self.active = None
        self.attempted = self.confirmed = float('-inf')

    def select(self, config, requested, manifest):
        with self.lock:
            now = time.monotonic()
            if requested == 'bootstrap':
                return None
            if requested in self.snapshots:
                return self.snapshots[requested]
            if requested is not None or now - self.attempted >= config['refreshSeconds']:
                result = load(dict(bucket=config['bucket'], requested=requested, held=list(self.snapshots),
                                   reserved=[row['capabilityId'] for row in json.loads(manifest)['capabilities']]))
                if 'error' not in result:
                    revision = result['revision']
                    if 'documents' in result:
                        self.snapshots[revision] = result
                    if requested is None:
                        self.active = revision
                        self.confirmed = now
                    while len(self.snapshots) > 32:
                        del self.snapshots[next(k for k in self.snapshots if k not in (revision, self.active))]
                elif requested is not None:
                    raise RuntimeError('DECLARED_READ_REVISION_UNAVAILABLE')
                elif result['error'] != 'transient':
                    self.active = None
                if requested is None:
                    self.attempted = now
            if requested is not None:
                return self.snapshots[requested]
            if time.monotonic() - self.confirmed >= config['staleSeconds']:
                return None
            return self.snapshots.get(self.active)


_stores = {}


def read(value, context):
    config = context.configuration['binding']['configuration']
    cache = _stores.setdefault(config['bucket'], Cache())
    request = value['carry']
    selection = request.get('input') or {}
    source = selection if request['readId'] == 'host-catalog-revision' else request
    snapshot = cache.select(config, source.get('authorityRevision'), value['text'])
    answer = dict(value, revision='bootstrap')
    if snapshot:
        answer['revision'] = snapshot['revision']
        if selection.get('namespaceId', 'sidefx:capabilities') == 'sidefx:capabilities':
            answer.update(snapshot['documents'].get(selection.get('capabilityId'), {}))
    return {'outcomeValue': answer}


if __name__ == '__main__':
    json.dump(load(json.load(sys.stdin)), sys.stdout)
