// One declared change through apply-declared-change, with the installed CLI's saved session. Writes the request and
// the answer beside each other and prints the disposition.
//   node change.mjs <platform root> <out dir> <name> <changeKind> <payload.json>
import { readFileSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
const [root, out, name, kind, payloadFile] = process.argv.slice(2);
const payload = JSON.parse(readFileSync(payloadFile, 'utf8'));
const request = {
  contractId: 'declared-change.v1', changeKind: kind,
  payload: {
    contractId: `${kind}-change.v1`, ...payload,
    verificationCapabilityId: 'read-harness-authoring-state',
    preflight: { input: { changeKind: kind, includeDefinitions: true }, expected: { disposition: 'terminated' } },
    route: { resolvedDisposition: 'terminated' },
  },
};
writeFileSync(`${out}/${name}.request.json`, JSON.stringify(request, null, 1));
const r = spawnSync(process.execPath, [`${root}/clients/api/sfx-api.mjs`, 'capability', 'observe', 'apply-declared-change',
  '--input', `@${out}/${name}.request.json`, '--json', '--timeout', '400'], { encoding: 'utf8', timeout: 450000 });
const text = (r.stdout ?? '') + (r.stderr ?? '');
writeFileSync(`${out}/${name}.answer.txt`, text);
const run = text.match(/Run ([0-9a-f-]{36})/)?.[1];
let answer = null; try { answer = JSON.parse(text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1)); } catch {}
console.log(JSON.stringify({ name, kind, run, exit: r.status, disposition: answer?.disposition ?? answer?.status ?? null,
  answer: answer ? JSON.stringify(answer).slice(0, 900) : text.slice(0, 600) }, null, 1));
