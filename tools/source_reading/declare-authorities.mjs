// Declares the source-reading authorities authorities.mjs writes (each language's syntax mappings, and the typed
// questions) as AUTHORITY objects in sidefx:authorities, each through apply-declared-change with the installed CLI's
// session (change.mjs). A revision is the same call with the revised file: the estate keeps each definition.
//   node declare-authorities.mjs <platform root> <authorities dir> <out dir> [authority id ...]
import { readdirSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const [root, dir, out, ...only] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const change = fileURLToPath(new URL('./change.mjs', import.meta.url));
for (const file of readdirSync(dir).filter((f) => f.endsWith('.json')).sort()) {
  const id = file.slice(0, -'.json'.length);
  if (only.length && !only.includes(id)) continue;
  const semantics = JSON.parse(readFileSync(`${dir}/${file}`, 'utf8'));
  writeFileSync(`${out}/${id}.payload.json`, JSON.stringify({
    object_kind: 'AUTHORITY', namespace_id: 'sidefx:authorities', declared_id: id, semantics_json: semantics }));
  const r = spawnSync(process.execPath, [change, root, out, id, 'model-declare-semantic-object', `${out}/${id}.payload.json`],
    { encoding: 'utf8', timeout: 480000 });
  process.stdout.write(r.stdout + r.stderr);
}
