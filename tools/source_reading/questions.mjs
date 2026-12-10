// The typed questions of authoring SLA SRC-05: what a model is asked about a reading of source that its language's
// mechanics derived (observe-source, declarations/33-agent-code.estate-reads.sql). Only what the source leaves to words
// is asked: names and meaning in the person's words, and acceptance examples. Every answer is keyed by an id the
// derivation gave, so no answer can add, remove or reshape the reading: an answer about an id the reading does not hold
// is never read (name-source-reading, tools/agent_code.py). Declared in the estate as
// sidefx:authorities/source-reading-questions.v1; a question added is a forward revision of it.
//   imported by authorities.mjs, which writes it beside the mapping authorities

const S = { type: 'string', minLength: 1 };
const words = { type: 'object', additionalProperties: S };
const record = (required, properties) => ({ type: 'object', required, properties });

export const RULES = `You name what a reading of one source file leaves to words. The reading was derived from the \
file's syntax tree by its language's mapping authority, and its structure is fixed: its entry, the values it is given, \
its steps, the calls they make, the constructs read and the outcomes it ends in, each under its id. Answer with one JSON \
object that holds to the schema given, in plain words a person reads. Never add, remove, rename or reorder anything the \
reading holds: answer only about the ids it gives.

The file comes with its lines numbered from 1, as "N| text", and the reading after it.

- capability: title, a short name of what the code does, in title case; promise, in plain words what the person gets; \
intent, what it does; outcome, the outcomes it ends in.
- given: for each value the reading names as given, by that name, what it is, in one sentence.
- steps: for each step id, what that step does, in one sentence.
- outcomes: for each outcome id, what the person is told when the code ends that way, in one sentence.
- constructs: for a construct id whose words say less than its lines do, what those lines do, in one sentence; leave \
out the rest.
- examples: up to six calls of the entry that each reach a different outcome, with real values the outside services \
know (a real ticker, a real city). args are what the entry is called with, by the names the reading gives, each a \
JSON value; leave out an argument whose value JSON cannot write (undefined, a function, a class instance), so its \
default holds; leave the list empty when no value a caller could send can be known from the file.
- feature: the blueprint as a Gherkin feature: its title, its narrative (As a, I want, So that), and one scenario per \
outcome, each step starting Given, When, Then or And.`;

export const SCHEMA = record(['capability', 'given', 'steps', 'outcomes', 'feature'], {
  capability: record(['title', 'promise', 'intent', 'outcome'], { title: S, promise: S, intent: S, outcome: S }),
  given: words,
  steps: words,
  outcomes: words,
  constructs: words,
  examples: { type: 'array', maxItems: 6, items: record(['id', 'label', 'args'], {
    id: { type: 'string', pattern: '^[a-z][a-z0-9-]{0,79}$' }, label: S, args: { type: 'object' } }) },
  feature: record(['title', 'narrative', 'scenarios'], {
    title: S, narrative: { type: 'array', items: S },
    scenarios: { type: 'array', minItems: 1, items: record(['title', 'steps'], {
      title: S, steps: { type: 'array', minItems: 3, items: S } }) } }),
});

export function questionsAuthority() {
  return {
    authorityType: 'source-reading-questions.v1',
    authorityId: 'source-reading-questions.v1',
    authorityVersion: '1.1.0',
    meaning: 'The typed questions a model is asked about a reading of source its language\'s mechanics derived ' +
      '(authoring SLA SRC-05): names and meaning in the person\'s words and acceptance examples, each keyed by an id ' +
      'the reading gives. The structure is never asked.',
    rules: RULES,
    schema: SCHEMA,
  };
}
