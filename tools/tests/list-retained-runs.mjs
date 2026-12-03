// node tools/tests/list-retained-runs.mjs <SDA source root> <projected release root>
// Exercise the packaged list-retained-runs transformations and the frontdoor's
// resolution of its operation with the conformant Node evaluator. The pages
// below are inputs to the test, not a live database check.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';

const [source, release] = process.argv.slice(2);
const {evaluateExpression} = await import(pathToFileURL(resolve(source,
  'languages/typescript/runtimes/node/semantic-transformation-evaluator.mjs')));
const bundle = resolve(release, 'authorities/host-bundle');
const manifest = JSON.parse(readFileSync(resolve(bundle, 'manifest.json')));
const load = id => {
  const entry = manifest.capabilities.find(c => c.capabilityId === id);
  const bytes = readFileSync(resolve(bundle, entry.document));
  assert.equal(createHash('sha256').update(bytes).digest('base64'), entry.sha256Base64, id + ' matches its manifest digest');
  return JSON.parse(bytes).graphSource;
};

// The capability: prepare, the declared read, select.
const graph = load('list-retained-runs');
const ports = graph.interfaceAuthority.portBindings;
assert.deepEqual(graph.executionAuthorities[0].operations.map(o => ports.find(b => b.portId === o.portId)?.platformCapabilityId),
  ['sda-authority-transformation-port.v1', 'generic-capability-invocation.v1', 'sda-authority-transformation-port.v1']);
const schema = graph.contractAuthorities.contracts['list-retained-runs-request.v1'].schema;
assert.deepEqual([schema.additionalProperties, schema.required], [false, ['principalId']]);
for (const ok of ['2026-12-03T15:21:20.4644658Z', '2026-12-03T15:21:20Z', '2026-12-03T10:21:20.4644658-05:00'])
  assert.match(ok, new RegExp(schema.properties.before.pattern));
for (const bad of ['2026-12-03', 'yesterday', '2026-12-03T15:21:20.4644658'])
  assert.doesNotMatch(bad, new RegExp(schema.properties.before.pattern));
assert.match('200', new RegExp(schema.properties.limit.pattern));
assert.doesNotMatch('0', new RegExp(schema.properties.limit.pattern));
const apply = (step, input) => evaluateExpression(graph.semanticTransformations.find(t =>
  t.id === 'list-retained-runs-' + step).expression, {input});

const request = {principalId: '565de6d4-ebcd-408b-9359-04d21dc62183', capabilityId: 'request-capability-from-objective-v3', limit: '2'};
const read = apply('prepare', request);
assert.equal(read.executionTarget, 'sql-database-reader');
assert.equal(read.dispatchRequest.dataSource, 'sfx-identity-database');
assert.match(read.dispatchRequest.statement, /^SET NOCOUNT ON; EXEC evidence\.list_run_summaries @input = @input;$/);
assert.equal(read.dispatchRequest.resultColumn, 'value');
assert.deepEqual(read.dispatchRequest.input, request, 'the caller principal and the query reach the store unchanged');

const runs = [
  {runId: '9a0d4a0d-f2a4-474a-a568-360e0b41ce5d', capabilityId: 'request-capability-from-objective-v3', namespaceId: 'sidefx:capabilities',
    admittedAt: '2026-12-03T15:21:20.4644658Z', completedAt: '2026-12-03T15:21:40.6015194Z', state: 'completed', exitCode: 0, captureStatus: 'complete'},
  {runId: '319f2aaf-5bf2-4850-aafb-f6fa388d7e8f', capabilityId: 'request-capability-from-objective-v3', namespaceId: 'sidefx:capabilities',
    admittedAt: '2026-12-03T15:06:21.4655316Z', completedAt: null, state: null, exitCode: null, captureStatus: 'capturing'}];
const page = {runs, before: '2026-12-03T15:06:21.4655316Z'};
for (const value of [page, JSON.stringify(page), '﻿' + JSON.stringify(page)])
  assert.deepEqual(apply('select', {...read, result: {value}}), {contractId: 'retained-run-list.v1', status: 'READ', runs, before: page.before});
assert.deepEqual(apply('select', {...read, result: {value: {runs: [], before: null}}}),
  {contractId: 'retained-run-list.v1', status: 'READ', runs: [], before: null}, 'an empty page is a read, not a failure');
assert.equal(apply('select', {...read, result: {value: {runs, before: 7}}}).before, null);
const failure = {code: 'SQL_EXECUTION_FAILED', message: "Could not find stored procedure 'evidence.list_run_summaries'."};
assert.deepEqual(apply('select', {...read, result: failure}), failure, 'a store failure reaches the caller as it was');
for (const result of [{}, {value: 'not json'}, {value: {runs: 'x'}}, {value: null}])
  assert.deepEqual(apply('select', {...read, result}), {code: 'RUN_LIST_UNAVAILABLE', message: 'RUN_LIST_UNAVAILABLE'});

// The frontdoor: GET /sfx/v1/retained-runs resolves the list for a user, and a
// run by its ID still resolves read-retained-run.
const front = load('serve-api-request');
const stage = id => front.semanticTransformations.find(t => t.id === id).expression;
const resolution = (path, query = {}, caller = {kind: 'user', principalId: request.principalId}) => {
  const carried = evaluateExpression(stage('serve-carry-interface'), {input: {request: {method: 'GET', segments: path.split('/'), query, headers: {}, body: ''}, caller}});
  return evaluateExpression(stage('serve-resolve-request').bindings.hostedResolution, {input: carried});
};
const listed = resolution('/sfx/v1/retained-runs', {capabilityId: request.capabilityId, limit: '2', ignored: 'x'});
assert.deepEqual([listed.disposition, listed.operationId, listed.executionTarget], ['RESOLVED', 'list-retained-runs', 'list-retained-runs']);
assert.deepEqual(listed.dispatchRequest, request, 'only the declared query members are bound, with the caller principal');
assert.deepEqual(resolution('/sfx/v1/retained-runs').dispatchRequest, {principalId: request.principalId}, 'absent query members are omitted');
const one = resolution('/sfx/v1/retained-runs/' + runs[0].runId);
assert.deepEqual([one.operationId, one.executionTarget, one.dispatchRequest], ['read-retained-run', 'read-run-evidence', {principalId: request.principalId, runId: runs[0].runId}]);
assert.notEqual(resolution('/sfx/v1/retained-runs', {}, {kind: 'machine'}).operationId, 'list-retained-runs', 'a machine caller has no principal to list');
console.log('PASS packaged list-retained-runs: store read, page, empty page, failures, frontdoor resolution and caller');
