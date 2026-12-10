// The mapping authorities of SLA SRC-03: per language, how its parser's syntax tree is read (the node form, its
// types, positions and leaf text) and which node types and child fields are each language-neutral observation:
// a function, a parameter, an import, a call, a return, a raise, a guard, a catch, a docstring example; which
// names the runtime provides; and how an import is named as a DEPENDENCY. The derivation (observe-source.sql) reads
// only these; a construct a language adds is a revision of its authority, never a change of the derivation.
// The questions a model is asked about a reading (SRC-05) are written beside them (questions.mjs).
//   node authorities.mjs <typescript package.json> <out dir>
import { writeFileSync, mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { questionsAuthority } from './questions.mjs';

// A parameter group is a path of one or two fields to a parameter list or one parameter, in order; rest marks one that
// gathers the rest, keyword one given only by name. A defaults list holds the defaults of the last parameters of its
// groups, in order (right), or one for each parameter by position, none where it has none (each).
const P = [{ path: ['parameters'] }];
const PY = {
  parameters: [{ path: ['args', 'posonlyargs'] }, { path: ['args', 'args'] }, { path: ['args', 'vararg'], rest: true },
    { path: ['args', 'kwonlyargs'], keyword: true }, { path: ['args', 'kwarg'], rest: true, keyword: true }],
  defaults: [{ path: ['args', 'defaults'], align: 'right', groups: [0, 1] }, { path: ['args', 'kw_defaults'], align: 'each', groups: [3] }],
};

export function nodeAuthority(ts) {
  const kinds = {};
  for (const [name, value] of Object.entries(ts.SyntaxKind)) {
    if (typeof value === 'number' && !(String(value) in kinds) && !/^(First|Last)/.test(name)) kinds[String(value)] = name;
  }
  return {
    authorityType: 'source-syntax-mappings.v1',
    authorityId: 'node-syntax-mappings.v1',
    authorityVersion: '1.0.0',
    language: 'node',
    meaning: 'How a JavaScript or TypeScript syntax tree from the TypeScript compiler is read into a source ' +
      'observation (source-observation.v1): its node form, the node types and child fields of each observed ' +
      'construct, the names the runtime provides, and how an import is named as a DEPENDENCY.',
    parser: { capability: 'parse-node-syntax', provider: 'typescript-compiler-v1', revision: `typescript@${ts.version}`,
      extensions: { js: 1, mjs: 1, cjs: 1, jsx: 2, ts: 3, mts: 3, cts: 3, tsx: 4 }, kindField: 'scriptKind' },
    form: {
      node: 'object', typeField: 'kind', types: kinds, fields: '$', positions: 'offset', start: 'pos', end: 'end',
      // What an offset may start on before its node besides white space: a line comment, a block comment, and a
      // first-line one at the file's start only.
      trivia: { line: ['//'], block: [['/*', '*/']], first: ['#!'] }, errorCount: 'errorCount',
      // The characters a name is made of, as a pattern class: a callee's root is its leading run of them.
      identifierCharacters: 'A-Za-z0-9_$',
      ignore: ['jsDoc', 'parent', 'original', 'emitNode', 'flowNode', 'endFlowNode', 'endOfFileToken', 'symbol',
        'localSymbol', 'locals', 'nextContainer', 'externalModuleIndicator', 'commonJsModuleIndicator'],
      leaf: { Identifier: 'escapedText', PrivateIdentifier: 'escapedText', StringLiteral: 'text', NumericLiteral: 'text',
        NoSubstitutionTemplateLiteral: 'text', BigIntLiteral: 'text', RegularExpressionLiteral: 'text' },
      identifier: ['Identifier', 'ThisKeyword', 'SuperKeyword'],
      keep: [],
    },
    observe: {
      // A name is the node's own child (child), its own leaf text (self), a field value (value), a literal, or a
      // child of its parent of a given type (parent, parentChild). A path is one field or a list of fields down.
      function: [
        { type: 'FunctionDeclaration', name: { child: 'name' }, parameters: P },
        { type: 'MethodDeclaration', name: { child: 'name' }, parameters: P },
        { type: 'Constructor', name: { literal: 'constructor' }, parameters: P },
        { type: 'ArrowFunction', name: { parent: 'VariableDeclaration', parentChild: 'name' }, parameters: P },
        { type: 'FunctionExpression', name: { child: 'name', parent: 'VariableDeclaration', parentChild: 'name' },
          parameters: P },
      ],
      // A parameter's type: its annotation's node type; else its default's node type, a constant word or a quote.
      parameter: { name: { child: 'name' }, default: 'initializer', annotation: 'type',
        types: { StringKeyword: 'string', NumberKeyword: 'number', BooleanKeyword: 'boolean', BigIntKeyword: 'integer', ArrayType: 'array',
          TupleType: 'array', TypeLiteral: 'object', ObjectKeyword: 'object' },
        defaults: { types: { StringLiteral: 'string', NoSubstitutionTemplateLiteral: 'string', TemplateExpression: 'string',
          TrueKeyword: 'boolean', FalseKeyword: 'boolean', ArrayLiteralExpression: 'array', ObjectLiteralExpression: 'object' },
          constants: { true: 'boolean', false: 'boolean' }, quotes: ["'", '"', '`'] } },
      // The names a function's own receiver is reached by.
      receivers: ['this', 'super'],
      export: { modifier: 'ExportKeyword', through: ['VariableDeclaration', 'VariableDeclarationList', 'VariableStatement'],
        specifier: 'ExportSpecifier' },
      async: { modifier: 'AsyncKeyword' },
      import: [
        { type: 'ImportDeclaration', module: { child: 'moduleSpecifier' },
          default: ['importClause', 'name'], named: ['importClause', 'namedBindings', 'elements'],
          namedLocal: 'name', namedImported: 'propertyName', namespace: ['importClause', 'namedBindings', 'name'] },
      ],
      require: 'require',
      // An identifier is a reference to a name, except as these fields of these node types: a member's, a declared
      // name's or a label's.
      reference: { exclude: [['PropertyAccessExpression', 'name'], ['PropertyAssignment', 'name'], ['MethodDeclaration', 'name'],
        ['FunctionDeclaration', 'name'], ['FunctionExpression', 'name'], ['ClassDeclaration', 'name'], ['ClassExpression', 'name'],
        ['VariableDeclaration', 'name'], ['Parameter', 'name'], ['BindingElement', 'name'], ['BindingElement', 'propertyName'],
        ['PropertyDeclaration', 'name'], ['PropertySignature', 'name'], ['MethodSignature', 'name'], ['GetAccessor', 'name'],
        ['SetAccessor', 'name'], ['ImportSpecifier', 'name'], ['ImportSpecifier', 'propertyName'], ['ImportClause', 'name'],
        ['NamespaceImport', 'name'], ['ExportSpecifier', 'propertyName'], ['EnumMember', 'name'], ['QualifiedName', 'right'],
        ['LabeledStatement', 'label'], ['BreakStatement', 'label'], ['ContinueStatement', 'label'], ['JsxAttribute', 'name'],
        ['MetaProperty', 'name']] },
      declaration: [
        { type: 'VariableDeclaration', name: 'name' }, { type: 'FunctionDeclaration', name: 'name' },
        { type: 'ClassDeclaration', name: 'name' }, { type: 'BindingElement', name: 'name' },
      ],
      call: [
        { type: 'CallExpression', callee: 'expression', arguments: 'arguments' },
        { type: 'NewExpression', callee: 'expression', arguments: 'arguments', new: true },
      ],
      return: [{ type: 'ReturnStatement', value: 'expression' }],
      raise: [{ type: 'ThrowStatement', value: 'expression' }],
      guard: [{ type: 'IfStatement', condition: 'expression', then: 'thenStatement' }],
      catch: [{ type: 'CatchClause' }],
      literal: ['StringLiteral', 'NoSubstitutionTemplateLiteral'],
      object: { type: 'ObjectLiteralExpression', member: 'properties', key: 'name' },
      example: [],
    },
    // The names a JavaScript runtime provides, by what reaching them does. A browser name has no Node kernel
    // provider; reading it says so.
    globals: {
      network: ['fetch', 'XMLHttpRequest', 'WebSocket', 'EventSource'],
      document: ['document', 'window', 'navigator', 'location', 'history', 'customElements', 'getComputedStyle',
        'matchMedia', 'requestAnimationFrame', 'cancelAnimationFrame', 'ResizeObserver', 'IntersectionObserver',
        'MutationObserver', 'HTMLElement', 'Element', 'Node', 'DOMParser', 'Event', 'CustomEvent'],
      storage: ['localStorage', 'sessionStorage', 'indexedDB'],
      timer: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'queueMicrotask', 'performance'],
      clock: ['Date'],
      random: ['crypto'],
      console: ['console'],
      process: ['process'],
      value: ['Object', 'Array', 'String', 'Number', 'Boolean', 'JSON', 'Math', 'Map', 'Set', 'WeakMap', 'WeakSet',
        'Promise', 'Symbol', 'Error', 'TypeError', 'RangeError', 'RegExp', 'URL', 'URLSearchParams', 'TextEncoder',
        'TextDecoder', 'AbortController', 'AbortSignal', 'Intl', 'structuredClone', 'parseInt', 'parseFloat',
        'isNaN', 'isFinite', 'encodeURIComponent', 'decodeURIComponent', 'Reflect', 'BigInt', 'globalThis',
        'atob', 'btoa', 'undefined', 'NaN', 'Infinity'],
    },
    dependencies: {
      local: { prefixes: ['./', '../', '/'], separator: '/', id: '{stem}' },
      builtin: { prefix: 'node:', id: 'node-{name}-v1' },
      package: { id: 'npm-{name}-v1' },
      global: { id: 'js-{kind}-v1' },
    },
  };
}

export const pythonAuthority = () => ({
  authorityType: 'source-syntax-mappings.v1',
  authorityId: 'python-syntax-mappings.v1',
  authorityVersion: '1.1.0',
  language: 'python',
  meaning: 'How a Python syntax tree from CPython\'s ast module is read into a source observation ' +
    '(source-observation.v1): its node form, the node types and child fields of each observed construct, the ' +
    'names the runtime provides, and how an import is named as a DEPENDENCY.',
  parser: { capability: 'parse-python-syntax', provider: 'cpython-ast-v1', revision: 'cpython-ast@3.12', extensions: { py: 0 } },
  form: {
    node: 'pair', fields: '$[1]', positions: 'line', start: 'lineno', startColumn: 'col_offset', end: 'end_lineno',
    endColumn: 'end_col_offset', ignore: ['ctx', 'type_ignores'], trivia: { line: ['#'], block: [], first: [] },
    identifierCharacters: 'A-Za-z0-9_',
    leaf: { Name: 'id', Attribute: 'attr', arg: 'arg', alias: 'name', keyword: 'arg', FunctionDef: 'name',
      AsyncFunctionDef: 'name', ClassDef: 'name', Constant: 'value', ImportFrom: 'module' },
    identifier: ['Name'],
    keep: ['alias', 'ImportFrom', 'Constant'],
  },
  observe: {
    function: [
      { type: 'FunctionDef', name: { self: true }, ...PY },
      { type: 'AsyncFunctionDef', name: { self: true }, ...PY, async: true },
      { type: 'Lambda', name: { parent: 'Assign', parentChild: 'targets' }, ...PY },
    ],
    // A parameter's annotation names its type: by the annotation's node type or its own name.
    parameter: { name: { self: true }, annotation: 'annotation',
      types: { str: 'string', int: 'integer', float: 'number', bool: 'boolean', list: 'array', tuple: 'array', set: 'array', dict: 'object' },
      defaults: { types: { List: 'array', Tuple: 'array', Set: 'array', Dict: 'object', JoinedStr: 'string' },
        constants: { True: 'boolean', False: 'boolean' }, quotes: ["'", '"'] } },
    // The names a function's own receiver is reached by.
    receivers: ['self', 'cls', 'super'],
    export: { topLevel: true, private: '_' },
    reference: { exclude: [] },
    // import a.b binds a, up to the first '.'; from ..a import b is at level 2, written as two '.' before a.
    import: [
      { type: 'Import', names: 'names', module: { value: 'name' }, local: 'asname', imported: 'name', localUntil: '.' },
      { type: 'ImportFrom', module: { self: true }, level: 'level', levelMark: '.', names: 'names', local: 'asname', imported: 'name' },
    ],
    declaration: [
      { type: 'Assign', name: 'targets' }, { type: 'AnnAssign', name: 'target' }, { type: 'For', name: 'target' },
      { type: 'FunctionDef', name: null }, { type: 'AsyncFunctionDef', name: null }, { type: 'ClassDef', name: null },
    ],
    // A keyword argument is a node of the keywords list: its name its own leaf, its value its value field.
    call: [{ type: 'Call', callee: 'func', arguments: 'args', keywords: 'keywords', keywordValue: 'value' }],
    return: [{ type: 'Return', value: 'value' }],
    raise: [{ type: 'Raise', value: 'exc' }],
    guard: [{ type: 'If', condition: 'test', then: 'body' }],
    catch: [{ type: 'ExceptHandler' }],
    literal: ['Constant'],
    object: { type: 'Dict', member: 'keys', key: null },
    example: [{ type: 'Assert', value: 'test' }],
    docstring: { prompt: '>>> ' },
  },
  globals: {
    file: ['open'],
    console: ['print', 'input'],
    process: ['exit', 'quit'],
    dynamic: ['eval', 'exec', 'compile', '__import__', 'getattr', 'setattr', 'delattr', 'globals', 'locals', 'vars'],
    value: ['len', 'range', 'enumerate', 'zip', 'map', 'filter', 'sorted', 'reversed', 'sum', 'min', 'max', 'abs',
      'round', 'int', 'float', 'str', 'bool', 'list', 'dict', 'set', 'tuple', 'frozenset', 'isinstance', 'issubclass',
      'type', 'any', 'all', 'iter', 'next', 'repr', 'hash', 'id', 'divmod', 'pow', 'chr', 'ord', 'format', 'super',
      'object', 'property', 'staticmethod', 'classmethod', 'hasattr', 'callable', 'bytes', 'bytearray', 'complex',
      'slice', 'Exception', 'ValueError', 'TypeError', 'KeyError', 'IndexError', 'RuntimeError', 'NotImplementedError',
      'AttributeError', 'ZeroDivisionError', 'StopIteration', 'self', 'cls', 'True', 'False', 'None'],
  },
  dependencies: {
    local: { prefixes: ['.'], separator: '.', id: '{stem}' },
    package: { id: 'cpython-{name}-v1' },
    global: { id: 'python-{kind}-v1' },
    // The DEPENDENCY the file's own entry is declared as, its operation the program below (SRC-04).
    code: { id: 'cpython-code-{capability}-v1' },
  },
  // The entry's body as the declared provider program the runtime kernel resolves (SRC-04): an instruction binds what
  // its invocation answers, its arguments positional; a module is imported by importlib.import_module, the provider's
  // export; the language's own mechanics are bound under the mark, which no Python name can start with. A construct
  // not named here (a branch, a loop, a comprehension, a starred argument) is not derived and is named so.
  program: {
    body: 'body',
    import: { package: 'importlib', export: 'import_module' },
    runtime: 'builtins',
    mark: '$',
    statements: [
      { type: 'Assign', role: 'bind', target: 'targets', value: 'value' },
      { type: 'AnnAssign', role: 'bind', target: 'target', value: 'value' },
      { type: 'Return', role: 'return', value: 'value' },
      { type: 'Expr', role: 'evaluate', value: 'value' },
      { type: 'Pass', role: 'skip' },
    ],
    expressions: [
      { type: 'Attribute', role: 'member', value: 'value' },
      { type: 'List', role: 'sequence', items: 'elts' },
      { type: 'Tuple', role: 'sequence', items: 'elts' },
      { type: 'Dict', role: 'mapping', keys: 'keys', values: 'values', make: 'dict' },
      { type: 'Subscript', role: 'index', value: 'value', index: 'slice', module: 'operator', make: 'getitem' },
      { type: 'BinOp', role: 'operation', left: 'left', right: 'right', operator: 'op', module: 'operator' },
      { type: 'UnaryOp', role: 'operation', left: 'operand', operator: 'op', module: 'operator' },
      { type: 'Compare', role: 'operation', left: 'left', right: 'comparators', operator: 'ops', module: 'operator' },
    ],
    operators: { Add: 'add', Sub: 'sub', Mult: 'mul', Div: 'truediv', FloorDiv: 'floordiv', Mod: 'mod', Pow: 'pow',
      MatMult: 'matmul', BitAnd: 'and_', BitOr: 'or_', BitXor: 'xor', LShift: 'lshift', RShift: 'rshift',
      USub: 'neg', UAdd: 'pos', Not: 'not_', Invert: 'invert',
      Eq: 'eq', NotEq: 'ne', Lt: 'lt', LtE: 'le', Gt: 'gt', GtE: 'ge', Is: 'is_', IsNot: 'is_not' },
    // A value held under a name (a receiver that is no name, a target given what is no call): getitem([value], 0).
    hold: { module: 'operator', function: 'getitem' },
    // How a value that is itself callable is called.
    call: '__call__',
    // A call with keywords: one fixed expression, compiled once, evaluated over a mapping of the callee, its arguments
    // and its keywords under the names the expression gives them.
    keywordCall: { expression: 'f(*a, **k)', file: '<keyword call>', mode: 'eval', compile: 'compile', evaluate: 'eval',
      make: 'dict', names: { callee: 'f', arguments: 'a', keywords: 'k' } },
    // What the entry returns, made JSON: json.dumps, asking anything JSON cannot carry for its tolist() (an array
    // library's arrays and scalars), then json.loads.
    value: { module: 'json', write: 'dumps', read: 'loads', otherwise: 'default',
      fallback: { module: 'operator', make: 'methodcaller', member: 'tolist' } },
  },
});

if (import.meta.url === (await import('node:url')).pathToFileURL(process.argv[1]).href) {
  const [tsPackage, out] = process.argv.slice(2);
  const ts = createRequire(tsPackage)('typescript');
  mkdirSync(out, { recursive: true });
  writeFileSync(`${out}/node-syntax-mappings.v1.json`, JSON.stringify(nodeAuthority(ts), null, 1));
  writeFileSync(`${out}/python-syntax-mappings.v1.json`, JSON.stringify(pythonAuthority(), null, 1));
  writeFileSync(`${out}/source-reading-questions.v1.json`, JSON.stringify(questionsAuthority(), null, 1));
  console.log('wrote', out, Object.keys(nodeAuthority(ts).form.types).length, 'node kinds');
}
