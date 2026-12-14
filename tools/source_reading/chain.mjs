// A parser provider's estate chain, declared as cpython-statistics-v1's was (authoring SLA SRC-01, SRC-04): its
// DEPENDENCY, its port, its PROVIDER (profile sda-provider-profile.v2 over the dependency's definition digest), the
// provider's label and the run-declared-graph binding of its entry. Each step goes through apply-declared-change with
// the installed CLI's session, by change.mjs, and the next step takes the digests the last one answered.
// A provider already declared is revised: its newest definition digest (64 hex) is given, as the estate requires.
//   node chain.mjs <platform root> <change.mjs> <built dir> <provider id> <conformance capability> [from step] [provider digest]
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';

const [root, changeScript, built, id, conformance, fromArg, expected] = process.argv.slice(2);
const from = Number(fromArg ?? 1);
const dependency = JSON.parse(readFileSync(`${built}/${id}.dependency.json`, 'utf8'));
const entry = JSON.parse(readFileSync(`${built}/${id}.entry.json`, 'utf8'));
// The runner's entry, as the committed chains write it: each operation without its meaning.
entry.operations = entry.operations.map(({ meaning, ...rest }) => rest);
// The entry stands in run-declared-graph's binding, which every run on the estate reads whole. A program that size is held by the step that
// runs it (its configuration), and the entry keeps its digest: see sfx-platform tools/frontend-kernel/parser/held.mjs.
const LIMIT = 32 * 1024, weight = JSON.stringify(entry).length;
if (weight > LIMIT) throw new Error(`${id}: its entry is ${Math.ceil(weight / 1024)} KB, and every run reads it. Hold its program in the step that runs it; ${LIMIT / 1024} KB at most.`);
const language = entry.language;
const PORT = `${id}-port.v1`;
const operation = dependency.operations[0];
const out = `${built}/chain-${id}`;
spawnSync('cmd', ['/c', 'mkdir', out.replace(/\//g, '\\')]);

function step(n, name, kind, payload) {
  const file = `${out}/${n}-${name}`;
  writeFileSync(`${file}.payload.json`, JSON.stringify(payload));
  if (process.env.DRY) return { result: [[{ definition_digest: 'b9169bbb735637442f90914cd3461948f09b9181420e96bba161bb05db044154', after_digest: 'ffa7d914dce6f534cc6b270ab07c1c4cdd59c53de5aea0eb3e49c4112c429442' }]] };
  if (n < from && existsSync(`${file}.answer.txt`)) return JSON.parse(readFileSync(`${file}.answer.txt`, 'utf8').replace(/\n\[sfx-api\][\s\S]*$/, ''));
  const r = spawnSync(process.execPath, [changeScript, root, out, `${n}-${name}`, kind, `${file}.payload.json`], { encoding: 'utf8', timeout: 480000 });
  process.stdout.write(r.stdout + r.stderr);
  const text = readFileSync(`${file}.answer.txt`, 'utf8');
  const answer = JSON.parse(text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1));
  if (answer.disposition !== 'COMMITTED') throw new Error(`${name}: ${answer.disposition ?? text.slice(0, 400)}`);
  return answer;
}

const a1 = step(1, 'dependency', 'model-declare-semantic-object', {
  object_kind: 'DEPENDENCY', namespace_id: 'sidefx:dependencies', declared_id: id, semantics_json: dependency });
const dependencyDigest = 'sha256:' + a1.result[0][0].definition_digest;

step(2, 'port', 'model-declare-platform-capability', {
  capability_id: PORT,
  semantics_json: { projectionTarget: language, status: 'DECLARED', implementationRef: `sidefx:dependencies/${id}`,
    authority: { mode: 'capability', name: PORT, userStory: { actor: 'a capability author', intent: dependency.meaning,
      outcome: `${operation.meaning} in ${language} and identify the runtime.` } } } });

const profile = { profileType: 'sda-provider-profile.v2', profileId: id, providerId: id, mechanicIds: [PORT],
  implementationRef: `sidefx:dependencies/${id}`, effectClassification: 'observation', determinism: 'testimony-governed',
  conformanceRefs: [`sidefx:capabilities/${conformance}`], physicalPrimitiveProfiles: [], sourceAuthorityDigest: dependencyDigest };
profile.profileDigest = 'sha256:' + createHash('sha256').update(JSON.stringify(profile)).digest('hex');
const { providerProfileId, module, export: exported, effectClassification, operations } = entry;
const a3 = step(3, 'provider', 'model-declare-provider-identity', {
  provider_id: id, name: dependency.meaning, declaration_profile: 'sda-platform-capability-catalog.v1',
  ...(expected ? { expected_digest: expected.replace(/^sha256:/, '') } : {}),
  catalog_json: { providerId: id, name: dependency.meaning, declarationProfile: 'sda-platform-capability-catalog.v1',
    effectClassification: 'observation', profile,
    dependency: { objectKind: 'DEPENDENCY', namespace: 'sidefx:dependencies', id, definitionDigest: dependencyDigest,
      operationId: operation.operationId },
    providerProfiles: [{ providerProfileId, language, providerModule: module, providerExport: exported, effectClassification, operations }],
    capabilities: [{ capabilityId: PORT, kind: 'graph-profile', projectionTarget: language, status: 'DECLARED',
      implementationRef: `sidefx:dependencies/${id}#operations/${operation.operationId}/programs/${language}`,
      conformanceRef: `sidefx:capabilities/${conformance}` }] } });
const providerDigest = 'sha256:' + a3.result[0][0].after_digest;

step(4, 'label', 'model-set-definition-label', {
  namespace_id: 'sidefx:providers', declared_id: id, object_kind: 'PROVIDER', version_label: dependency.meaning });

step(5, 'runner', 'model-declare-port-provider-binding', {
  namespace_id: 'sidefx:capability:run-declared-graph', port_id: 'run-declared-graph-execute',
  provider_entry_json: { ...entry, sourceProviderDefinitionDigest: providerDigest },
  overlay_binding_json: { mechanicId: PORT, providerProfileId: id, providerProfileDigest: profile.profileDigest,
    implementationRef: `sidefx:dependencies/${id}` } });

console.log(JSON.stringify({ id, dependencyDigest, providerDigest, profileDigest: profile.profileDigest }));
