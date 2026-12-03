// node tools/tests/run-state-timing.mjs <SDA source root> <projected release root>
// Exercise the packaged transformations with the conformant Node evaluator.
// The database rows below are inputs to the test, not a live database check.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';

const [source, release] = process.argv.slice(2);
const {evaluateExpression} = await import(pathToFileURL(resolve(source,
  'languages/typescript/runtimes/node/semantic-transformation-evaluator.mjs')));
const bundle = resolve(release, 'authorities/host-bundle');
const entry = JSON.parse(readFileSync(resolve(bundle, 'manifest.json'))).capabilities.find(c => c.capabilityId === 'read-run-state');
const bytes = readFileSync(resolve(bundle, entry.document));
assert.equal(createHash('sha256').update(bytes).digest('base64'), entry.sha256Base64);
const graph = JSON.parse(bytes).graphSource;
const ports = graph.interfaceAuthority.portBindings;
assert.deepEqual(graph.executionAuthorities[0].operations.map(o => ports.find(b => b.portId === o.portId)?.portId),
  ['prepare','read','timing','bounds','select'].map(s => 'read-run-state-' + s));
const apply = (step,input) => evaluateExpression(graph.semanticTransformations.find(t =>
  t.id === 'read-run-state-' + step).expression, {input});
const runId = '9a0d4a0d-f2a4-474a-a568-360e0b41ce5d';
const caller = {runId, principalId:'fixture-principal'};
const read = apply('prepare', caller);
assert.equal(read.executionTarget, 'read-run-evidence');
const run = {runId, state:'completed', startedAt:'2026-12-03T15:21:20.588Z', endedAt:'2026-12-03T15:21:35.551Z'};
const answer = {status:'READ', runId, run};
const times = {runId, admittedAt:'2026-12-03T15:21:20.4644658Z', completedAt:'2026-12-03T15:21:40.6015194Z'};
const timing = apply('timing', {...read, result:{...answer, output:'excluded'}});
assert.deepEqual(timing.dispatchRequest.input, caller);
assert.match(timing.dispatchRequest.statement, /EXEC evidence\.read_run_timing/);
for (const value of [times, JSON.stringify(times)])
  assert.deepEqual(apply('select', {...timing, result:{value}}), {...answer, run:{...run,...times}});
for (const result of [{}, {value:{}}, {value:{...times,runId:'other'}}, {value:'invalid'}])
  assert.deepEqual(apply('select', {...timing,result}), answer);
for (const result of [{status:'NOT_FOUND'}, {...answer,run:null}]) {
  const denied = apply('timing', {...read,result});
  assert.doesNotMatch(denied.dispatchRequest.statement,/evidence\./);
  assert.deepEqual(apply('select', {...denied,result:{value:times}}),result);
}
console.log('PASS packaged read-run-state timing, identity, refusal and missing data');
