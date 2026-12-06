import { createHash } from 'node:crypto';
import { performance } from 'node:perf_hooks';

const stores = new Map();
const metadata = 'http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token';

async function get(url, headers) {
  const response = await fetch(url, { headers, redirect: 'error', signal: AbortSignal.timeout(5000) });
  if (!response.ok) {
    await response.body?.cancel();
    const transient = [408, 429].includes(response.status) || response.status >= 500;
    throw new Error(transient ? 'transient' : 'invalid');
  }
  return response;
}

async function load({ bucket, requested, held, reserved }) {
  let selecting = requested === null;
  try {
    const identity = await get(metadata, { 'Metadata-Flavor': 'Google' });
    if (identity.headers.get('Metadata-Flavor') !== 'Google') throw new Error('invalid');
    const { access_token: token } = await identity.json();
    if (!token) throw new Error('invalid');
    const base = 'https://storage.googleapis.com/storage/v1/b/' + encodeURIComponent(bucket) + '/o/';
    async function readObject(name) {
      const response = await get(base + encodeURIComponent(name) + '?alt=media',
        { Authorization: 'Bearer ' + token, 'Cache-Control': 'no-cache' });
      const generation = Number(response.headers.get('x-goog-generation'));
      if (!Number.isSafeInteger(generation) || generation < 1) throw new Error('invalid');
      const bytes = Buffer.from(await response.arrayBuffer());
      return { bytes, generation };
    }
    async function document(digest) {
      if (!/^sha256:[a-f0-9]{64}$/.test(digest)) throw new Error('invalid');
      const { bytes, generation } = await readObject('documents/sha256/' + digest.slice(7) + '.json');
      if ('sha256:' + createHash('sha256').update(bytes).digest('hex') !== digest) throw new Error('invalid');
      const text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
      return { text, generation, value: JSON.parse(text) };
    }
    let digest;
    if (selecting) {
      const pointer = await readObject('active.json');
      selecting = false;
      digest = JSON.parse(pointer.bytes).catalogDigest;
      const revision = held.find(key => key.split('@')[1] === digest);
      if (revision) return { revision };
    } else {
      digest = requested.split('@')[1];
    }
    const { value: manifest } = await document(digest);
    const revision = manifest.generation + '@' + digest;
    if (manifest.contractId !== 'host-catalog.v1' || !Number.isSafeInteger(manifest.generation)
        || manifest.generation < 1 || (requested !== null && requested !== revision)) throw new Error('invalid');
    const documents = Object.create(null);
    for (const entry of manifest.capabilities) {
      const { capabilityId, namespaceId, documentDigest } = entry;
      if (!capabilityId || reserved.includes(capabilityId) || Object.hasOwn(documents, capabilityId)
          || namespaceId !== 'sidefx:capabilities') throw new Error('invalid');
      const { text, generation, value } = await document(documentDigest);
      if (value.contractId !== 'sfx-api-host-capability.v1' || value.capabilityId !== capabilityId
          || value.namespaceId !== namespaceId) throw new Error('invalid');
      documents[capabilityId] = { publishedText: text, documentDigest, documentGeneration: generation };
    }
    return { revision, documents };
  } catch (error) {
    const transient = error.message === 'transient' || error.name === 'TimeoutError' || error.cause?.code;
    return { error: selecting && transient ? 'transient' : 'invalid' };
  }
}

class Cache {
  snapshots = new Map();
  active = null;
  attempted = -Infinity;
  confirmed = -Infinity;
  pending = Promise.resolve();

  select(config, requested, manifest) {
    const next = this.pending.then(() => this.resolve(config, requested, manifest));
    this.pending = next.catch(() => {});
    return next;
  }

  async resolve(config, requested, manifest) {
    if (requested === 'bootstrap') return null;
    if (this.snapshots.has(requested)) return this.snapshots.get(requested);
    const started = performance.now();
    if (requested !== null || started - this.attempted >= config.refreshSeconds * 1000) {
      const result = await load({ bucket: config.bucket, requested, held: [...this.snapshots.keys()],
        reserved: JSON.parse(manifest).capabilities.map(row => row.capabilityId) });
      if (!result.error) {
        if (result.documents) this.snapshots.set(result.revision, result);
        if (requested === null) {
          this.active = result.revision;
          this.confirmed = started;
        }
        while (this.snapshots.size > 32) {
          const discard = [...this.snapshots.keys()].find(key => key !== this.active && key !== result.revision);
          this.snapshots.delete(discard);
        }
      } else if (requested !== null) throw new Error('DECLARED_READ_REVISION_UNAVAILABLE');
      else if (result.error !== 'transient') this.active = null;
      if (requested === null) this.attempted = started;
    }
    if (requested !== null) return this.snapshots.get(requested);
    if (performance.now() - this.confirmed >= config.staleSeconds * 1000) return null;
    return this.snapshots.get(this.active);
  }
}

export async function read(value, context) {
  const config = context.configuration.binding.configuration;
  if (!stores.has(config.bucket)) stores.set(config.bucket, new Cache());
  const request = value.carry;
  const selection = request.input ?? {};
  const source = request.readId === 'host-catalog-revision' ? selection : request;
  const snapshot = await stores.get(config.bucket).select(config, source.authorityRevision ?? null, value.text);
  const document = snapshot && (selection.namespaceId ?? 'sidefx:capabilities') === 'sidefx:capabilities'
    && Object.hasOwn(snapshot.documents, selection.capabilityId)
    ? snapshot.documents[selection.capabilityId] : {};
  return { outcomeValue: { ...value, revision: snapshot?.revision ?? 'bootstrap', ...document } };
}
