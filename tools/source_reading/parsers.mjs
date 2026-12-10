// The parser providers of SLA SRC-01: each language's own parser, declared as a provider program in that language's
// kernel grammar (bind/invocation/arguments, positional, no loops), answering the parser's own syntax tree as data.
// Nothing here walks a tree: the walk is the derivation's, from the language's mapping authority.
//   node parsers.mjs <out dir>     writes <id>.entry.json and <id>.dependency.json for each parser
import { writeFileSync, mkdirSync } from 'node:fs';

const L = (value) => ({ op: 'literal', value });
const S = (path) => ({ op: 'path', from: 'scope', path });

// Node: the TypeScript compiler the Node kernel carries (languages/typescript/node_modules/typescript), which parses
// JavaScript and TypeScript. createSourceFile(name, text, { ESNext, JSDoc parsed never }, setParentNodes false,
// scriptKind) answers the SourceFile: without parent links, and without the JSDoc nodes the compiler links to their
// hosts whatever setParentNodes says, it has no cycles (a comment stays text the reading numbers, never a node). Its
// parse diagnostics name the SourceFile, so they are counted
// and cleared, and the members that are not the tree (the text again, a function) are cleared before it is answered.
export const NODE = {
  id: 'typescript-compiler-v1',
  language: 'node',
  meaning: 'Parse one JavaScript or TypeScript source text into its syntax tree with the TypeScript compiler the Node ' +
    'kernel carries (createSourceFile), answered as data: every node with its kind, position and children, and the ' +
    'number of parse errors. No source is executed.',
  source: { url: 'https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API', documentationVersion: '5.9' },
  runtime: { package: 'typescript', export: 'createSourceFile' },
  operation: {
    operationId: 'parse',
    meaning: 'Parse one source text into its syntax tree',
    parameters: [
      { name: 'name', source: 'input', path: 'name' },
      { name: 'source', source: 'input', path: 'source' },
      { name: 'scriptKind', source: 'input', path: 'scriptKind' },
    ],
    result: { from: 'tree' },
  },
  program: [
    { bind: 'tree', invocation: 'createSourceFile', arguments: [S('name'), S('source'), L({ languageVersion: 99, jsDocParsingMode: 1 }), L(false), S('scriptKind')] },
    { bind: 'diagnostics', invocation: 'tree.$computed.$read', selector: L('parseDiagnostics') },
    { bind: 'errorCount', invocation: 'diagnostics.$computed.$read', selector: L('length') },
    { invocation: 'tree.errorCount.$write', arguments: [S('errorCount')] },
    { invocation: 'tree.parseDiagnostics.$write', arguments: [L([])] },
    { invocation: 'tree.text.$write', arguments: [L(null)] },
    { invocation: 'tree.setExternalModuleIndicator.$write', arguments: [L(null)] },
    { invocation: 'tree.identifiers.$write', arguments: [L(null)] },
    { invocation: 'tree.pragmas.$write', arguments: [L(null)] },
  ],
};

// Python: CPython's ast module in the Python kernel. ast.parse(source, name) answers the tree; the standard library's
// JSON encoder writes it, each ast.AST node as [its type's name, its fields and positions] through
// operator.attrgetter, dispatched by functools.singledispatch, whose fallback, repr, writes any other value a
// constant holds (bytes, Ellipsis, complex) as its repr text. A source CPython cannot parse is a SyntaxError refusal.
export const PYTHON = {
  id: 'cpython-ast-v1',
  language: 'python',
  meaning: 'Parse one Python source text into its syntax tree with CPython\'s own ast module in the Python kernel, ' +
    'answered as data: every node as its type and its fields, with its positions. No source is executed.',
  source: { url: 'https://docs.python.org/3.12/library/ast.html', documentationVersion: '3.12' },
  runtime: { package: 'importlib', export: 'import_module' },
  operation: {
    operationId: 'parse',
    meaning: 'Parse one source text into its syntax tree',
    parameters: [
      { name: 'name', source: 'input', path: 'name' },
      { name: 'source', source: 'input', path: 'source' },
    ],
    result: { from: 'value', encoding: 'json-text' },
  },
  program: [
    { bind: 'ast', invocation: 'import_module', arguments: [L('ast')] },
    { bind: 'operator', invocation: 'import_module', arguments: [L('operator')] },
    { bind: 'functools', invocation: 'import_module', arguments: [L('functools')] },
    { bind: 'json', invocation: 'import_module', arguments: [L('json')] },
    { bind: 'builtins', invocation: 'import_module', arguments: [L('builtins')] },
    { bind: 'tree', invocation: 'ast.parse', arguments: [S('source'), S('name')] },
    { bind: 'written', invocation: 'functools.singledispatch', arguments: [S('builtins.repr')] },
    { bind: 'node', invocation: 'operator.attrgetter', arguments: [L('__class__.__name__'), L('__dict__')] },
    { invocation: 'written.register', arguments: [S('ast.AST'), S('node')] },
    { bind: 'encoder', invocation: 'json.JSONEncoder' },
    { invocation: 'encoder.default.$write', arguments: [S('written')] },
    { bind: 'value', invocation: 'encoder.encode', arguments: [S('tree')] },
  ],
};

export const entryOf = (p, providerDigest) => ({
  providerProfileId: p.id, language: p.language, module: p.runtime.package, export: p.runtime.export,
  effectClassification: 'observation', operations: [{ ...p.operation, program: p.program }],
  ...(providerDigest ? { sourceProviderDefinitionDigest: providerDigest } : {}),
});

export const dependencyOf = (p) => ({
  dependencyId: p.id, meaning: p.meaning, objectGraphClosure: 'object-graph.v1', source: p.source,
  runtimes: { [p.language]: p.runtime }, operations: [{ ...p.operation, programs: { [p.language]: p.program } }],
});

if (import.meta.url === (await import('node:url')).pathToFileURL(process.argv[1]).href && process.argv[2]) {
  const out = process.argv[2];
  mkdirSync(out, { recursive: true });
  for (const p of [NODE, PYTHON]) {
    writeFileSync(`${out}/${p.id}.entry.json`, JSON.stringify(entryOf(p), null, 1));
    writeFileSync(`${out}/${p.id}.dependency.json`, JSON.stringify(dependencyOf(p), null, 1));
  }
  console.log('wrote', out);
}
