# The owner's record, 2026-12-10.
#
# What this file is: the behaviour of the coding agent's code commands, the backend of "Code into a circuit" on
# sfx-platform's `/circuit/agent`, written as Gherkin. Like the conversation commands
# (coding-agent-conversations.feature), each is a host capability published to the host's catalog store, written in
# this repo as an SEJ graph source by tools/build-agent-catalog.py into catalog/agent, and never a change to the host's
# code. The sources are:
# - the sfx-website design coding-agent, README "Code into a circuit": the person attaches a file and the agent reads it
#   into a circuit, binding each outside call to a capability;
# - sfx-platform docs/sla/authoring-sla.md, "Source into declarations", SRC-01 to SRC-07, and the open debt
#   AUT-DEBT-CODE-READING-001 this repairs: source is parsed in its own language, its structure derived by that
#   language's mapping authority, and a model answers only typed questions about words;
# - the owner, 2026-12-09 and 2026-12-10: "The catalogue is evolvable. Not fixed." and "make sure it's not bespoke. We
#   need the right foundational invariants implemented across the languages";
# - sfx-platform live-circuit/circuit/agent/contracts/program.schema.json (agent-program.v1), the program the turn's
#   lines name;
# - tools/agent_code.py (the two commands' graphs), declarations/33-agent-code.estate-reads.sql (read-code-file and
#   observe-source, the statements sent to the estate database), and tools/source_reading (the parser providers, the
#   mapping authorities, the questions, and the scripts that declare them).
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog holds it, and tools/tests/test_agent_code.py evaluates each step's SEJ on
#                          the answers staging gave (tools/tests/evidence/read-code-into-circuit); no run on staging
#                          has taken that path yet
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   reading                what observe-source derived from the file's syntax tree: the entry, what it is given, its
#                          steps, the calls they make, each call's binding, the constructs and the outcomes, each with
#                          its provenance
#   mapping authority      <language>-syntax-mappings.v1, an AUTHORITY in sidefx:authorities: how that language's
#                          parser's tree is read (node form, positions, comments, names) and which node types and
#                          fields are each language-neutral construct
#   words                  what name-source-reading's model answered to source-reading-questions.v1, keyed by the
#                          reading's ids
#   program                agent-program.v1: the file, its constructs, each outside call bound to a capability, the
#                          blueprint and the circuit, and the examples
#   occurrence             agent-occurrence.v1, as in coding-agent-conversations.feature

@project:sfx-api
@approved:2026-12-10
Feature: A code file the person attaches is read into a capability circuit by its own language's mechanics
  As sfx-platform's coding agent page, in the browser and the desktop app
  I want a code file the person sends parsed in its own language and derived into the circuit that does what it does
  So that the person sees their code as a circuit whose every part says how it was made, and a model only names it

  Settled from the owner's directions and the authoring SLA: reading a file is a turn like any message. The person's
  word admits read-code-into-circuit with the message and the file. Its steps are check, measure (read-code-file),
  parse (the language's parser command, a crossing to that language's kernel worker), observe (observe-source), name
  (name-source-reading) and answer. One derivation serves every language: observe-source holds no language's syntax,
  and reads everything a language decides from that language's mapping authority in the estate. A language, a
  construct or a library a language adds is a revision of its authority, never a change to the derivation.

  Published from sfx-platform's API catalogue with Revise its steps, each document byte for byte as built:
  - generation 34@5c7f683a (publish run 9451261d-a468-fc7e-b0f8-98bfb27bc3de, activate run
    6a5d7f66-be8c-f7ca-e654-26191bb61e89, 2026-12-10): name-source-reading added, read-code-into-circuit revised to
    the derived chain;
  - 35@8cfe9961 (9a69a116-7b9b-4028-5485-33c9460f2605, 0a8264a5-f8d9-5810-ca8d-6b81cbe6da48): observe-source with no
    language literal. Its first run on staging, d0edeee4-6b22-5743-6c40-a1496ecef924, failed in observe-source on a
    collation conflict between the estate's Latin1_General_100_BIN2 ids and the database default
    SQL_Latin1_General_CP1_CI_AS (sql-database-reader run f8aed095-3962-f3a9-3a2d-544c78502c07 kept the message);
  - 36@c55bbe02 (2751c676-cba7-665f-45ea-8f2f55c7209b, 8337f74a-d610-61b5-ddac-d458225305cf): the dependency id
    compared in the estate's collation;
  - 37@a0a55a99 (3db4ad1b-0314-f181-00cf-74a36b030994, 9b954efb-96b9-abe4-132f-3dcd73e24bb5): function nodes found by
    key before their text is joined. In a database at staging's collations this took the read from 91 s, idle on a
    memory grant, to 1.4 s;
  - 38@4612cda8 (98aa3b28-cac4-2123-4169-c9af281167b6, 641706ee-5db0-e6d6-2816-2731ddde85a3): a call on the function's
    own receiver bound as receiver.

  Before generation 34 (generations 28 to 33) the command sent the whole file to ask-model and took the model's
  reading as the program: constructs, bindings, steps and blueprint. That was AUT-DEBT-CODE-READING-001. Its record is
  this file at sfx-api fd905aa.

  Rule: The file is measured, and its language's parser and authority named, before anything is parsed

    @status:proven
    @capability:read-code-into-circuit
    Scenario: The file goes to the estate database, with no request value in the statement
      When a signed-in caller starts read-code-into-circuit with {conversationId, messageId, text, file: {name, digest,
        content}}, content the file's bytes in base64
      Then the run sends read-code-file to sfx-estate-database through sql-database-reader, the file as its input
      And the estate database decodes the bytes as UTF-8, measures them against the digest, numbers the lines, reads
        the language's mapping authority, and answers the parser command, its revision and its request from it
      # Retained: sql-database-reader run 62d02b43-a344-85ac-1eaf-68db067d90ad on staging, 2026-12-10,
      # earnings_quality.py: READ, 68 lines, its digest, parser parse-python-syntax at cpython-ast@3.12.

    @status:installed
    @capability:read-code-into-circuit
    Scenario Outline: A request that does not hold sends its fault and no file, and is refused with it
      When a signed-in caller starts read-code-into-circuit with <request>
      Then the estate database is sent the fault and no content, nothing is parsed or asked, and the run completes
        REFUSED with code AGENT_CODE_INVALID and detail <detail>

      Examples:
        | request                                                                 | detail                        |
        | a messageId that is not an id                                           | AGENT_MESSAGE_ID_INVALID      |
        | a conversationId that is not an id                                      | AGENT_CONVERSATION_ID_INVALID |
        | no text, or more than 8000 characters                                   | AGENT_MESSAGE_TEXT_INVALID    |
        | no file, a name with a path, or a digest not sha256                     | AGENT_CODE_FILE_INVALID       |
        | a file not .js, .mjs, .cjs, .jsx, .ts, .mts, .cts, .tsx, .py, .cs, .java | AGENT_CODE_LANGUAGE_UNREAD    |
        | no content, or content past a 512 KiB file                              | AGENT_CODE_FILE_TOO_LARGE     |

    @status:installed
    @capability:read-code-into-circuit
    Scenario Outline: A file the estate database cannot read is refused as it was found
      When the estate database answers <found>
      Then nothing is parsed or asked, and the run completes REFUSED with code <code>

      Examples:
        | found                                                     | code                             |
        | NOT_BASE64                                                | AGENT_CODE_NOT_BASE64            |
        | NOT_TEXT, the bytes not UTF-8                             | AGENT_CODE_NOT_TEXT              |
        | READ, but bytes whose digest is another file's            | AGENT_CODE_DIGEST_MISMATCH       |
        | MAPPINGS_NOT_DECLARED: .cs and .java, until their authorities are declared | AGENT_CODE_MAPPINGS_NOT_DECLARED |

  Rule: The file is parsed in its own language, by a declared parser, and nothing runs it (SRC-01)

    @status:proven
    @capability:read-code-into-circuit
    Scenario: JavaScript and TypeScript are parsed by the TypeScript compiler in the Node kernel
      When the file is .js, .mjs, .cjs, .jsx, .ts, .mts, .cts or .tsx
      Then the run invokes parse-node-syntax with the file's name, text and script kind, a crossing to the Node kernel
      And typescript-compiler-v1 answers the tree of createSourceFile, with no parent links and no JSDoc nodes, so it
        has no cycles, and its parse error count
      # typescript-compiler-v1 was revised on 2026-12-10 to parse no JSDoc (jsDocParsingMode 1). A /** */ comment had
      # given the tree a JSDoc node linked to its host, which no JSON could write. Runs: dependency
      # bb073e7a-23a1-1ba6-a1be-24423aecea50, port b3fbe39e-80b6-8471-7b3f-439644314e6e, provider
      # 9f48affa-a5da-e6a7-03c6-f2019e57b4c2, label c5033bcd-afba-1cfd-bc77-318c2c60939a, binding
      # 9190b7b7-4560-8fe9-58ea-b8c3dc2f587d. parse-node-syntax then parsed probe.mjs, which opens with a shebang, a
      # block comment and a JSDoc comment: run a1147c9e-c134-50a4-2a5d-b82b03fdd77c, no errors.

    @status:proven
    @capability:read-code-into-circuit
    Scenario: Python is parsed by CPython's ast module in the Python kernel
      When the file is .py
      Then the run invokes parse-python-syntax with the file's name and text, a crossing to the Python kernel
      And cpython-ast-v1 answers each node as its type and fields, with positions, written by the standard library's
        JSON encoder
      # Retained: parse-python-syntax.json.gz, earnings_quality.py's tree as staging answered it.

  Rule: The reading is derived from the tree by the language's mapping authority, one derivation for every language

    @status:proven
    @capability:read-code-into-circuit
    Scenario: The tree goes with the file to observe-source, which reads the language only from its authority
      When the parser answered the tree
      Then the run sends observe-source to sfx-estate-database with the file, its language and the tree
      And the estate database reads <language>-syntax-mappings.v1 and source-reading-questions.v1 from
        sidefx:authorities, and derives the entry, the values it is given with their types, its steps and calls, each
        call's binding, the constructs, the guards, the outcomes and the examples the source holds
      And observe-source holds no literal of any language: comments, receiver names, identifier characters, import
        level marks, module prefixes and separators, default-value types and constant words are each the authority's
      # Authorities declared 2026-12-10: node-syntax-mappings.v1 run 6f9ae005-6f14-a461-5f96-82efd5cc30fc,
      # python-syntax-mappings.v1 run 2d067bfd-c3f7-7220-b867-18ab1ecac0f2, source-reading-questions.v1 1.1.0 run
      # 939a56df-623e-a450-16ba-b46c06cba74c. Retained: sql-database-reader run b5b4e562-a228-74e6-675f-af5d6483ce0b,
      # earnings_quality.py: OBSERVED, 14 constructs, 2 calls. tools/tests/test_agent_code.py holds the statement to no
      # language literal.

    @status:proven
    @capability:read-code-into-circuit
    Scenario: A call no capability covers is bound to a dependency the reading declares
      When a call's root is an import, a runtime name or a module of the file, and the estate holds no DEPENDENCY of
        the id the authority names it by
      Then the call is bound with status DECLARE to that id: a local module by its stem, a runtime module or package
        by the authority's pattern, a runtime name by what reaching it does
      And a call whose DEPENDENCY the estate holds is bound with status REUSE
      # The catalogue is evolvable: no call is dropped for want of a capability. circuit-runtime.js (run 1775cdaf
      # below): 33 calls, each DECLARE: 12 local modules, js-document-v1, js-network-v1, js-timer-v1 and js-clock-v1.

    @status:proven
    @capability:read-code-into-circuit
    Scenario Outline: The same mechanics read each language from its own authority
      When the person sends <file>
      Then the reading holds <derived>
      # Runs, generation 36: circuit-runtime.js 1775cdaf-0440-aceb-896b-5157d2f7c894 (84 s), earnings_quality.py
      # 8351644c-f8cc-ac3f-5641-e88af2ce8476 (65 s), probe.mjs c53b147c-c567-cb9c-eca5-9a424f1624c2 (50 s), probe.py
      # 31914de3-4b77-347f-a3ee-3142e511051a (55 s). The probes are in tools/tests/evidence/read-code-into-circuit.

      Examples:
        | file                | derived                                                                                          |
        | circuit-runtime.js  | createCircuitRuntime given shell; 76 constructs; 33 calls bound                                  |
        | earnings_quality.py | earnings_quality given ticker, strong_at, weak_below; 14 constructs; urlopen and json.load       |
        | probe.mjs           | readThings on line 9, past a shebang and comments; its defaults typed; node:fs builtin, ./x.mjs local |
        | probe.py            | import os.path binds os; from .. import sibling is local sibling; from ..pkg.mod is local mod    |

  Rule: A model names what the source leaves to words, and only that (SRC-05)

    @status:proven
    @capability:name-source-reading
    Scenario: The model is asked the declared typed questions about the reading's ids
      When observe-source derived a reading
      Then name-source-reading asks ask-model, as model role read-code-into-circuit on deepseek/deepseek-v4-pro, with
        source-reading-questions.v1's rules, the numbered file and the reading's ids, for one JSON object held to its
        schema: the capability's title, promise, intent and outcome, words for each given value, step, outcome and
        construct, examples whose arguments are JSON values, and a feature
      And the answer replaces only the derived words under the ids it answers about; it adds, removes or reshapes
        nothing
      # Retained: ask-model run 95998d41-190f-5b7f-6e12-55d512c54e53, earnings_quality.py, MODEL_RESPONSE_OBTAINED.
      # probe.mjs's first answer wrote undefined as an argument, which is not JSON (ask-model run
      # ce122d4c-eab1-2820-4996-b60af8221997, RESPONSE_FORMAT_NOT_SATISFIED). The questions' 1.1.0 rule leaves such an
      # argument out, and the same reading was then answered (run 4516537d-4016-cb5c-671c-180b19beb2e8).

    @status:proven
    @capability:read-code-into-circuit
    Scenario: A model that gives no words leaves the derived reading whole, and says why
      When ask-model answers no words, or words that do not hold to the schema
      Then the run still completes KEPT with the derived program, its words derived
      And the program's provenance names the disposition as unanswered
      # Run c53b147c (probe.mjs, above): KEPT, 17 constructs and 2 calls, unanswered RESPONSE_FORMAT_NOT_SATISFIED.

  Rule: The program says how each of its parts was made (SRC-06)

    @status:proven
    @capability:read-code-into-circuit
    Scenario: The reading is kept as a turn whose lines name the program's parts
      When the reading was derived and named
      Then the run completes KEPT with the message, the file's name and digest, the turn done, and the program
      And each construct and call carries its provenance: derived from its node, type and span by the parser's
        revision and the mapping authority's id and version; its words derived or inferred
      And the program's provenance names the parser, the authority and its digest, and the questions, model role,
        provider and request the words came from
      And the program holds sfx-platform's program.schema.json, and its circuit is laid out as circuit maintenance lays
        out its own
      # Run 1775cdaf (generation 36), circuit-runtime.js: KEPT in 84 s, 39 lines; derived by typescript@5.9.3 and
      # node-syntax-mappings.v1 1.0.0, inferred by source-reading-questions.v1 on deepseek/deepseek-v4-pro. The
      # platform's contract check found 0 problems, and maintenance's engine drew 175 groups.
      # Generation 38, circuit-runtime.js sent from sfx-platform's coding agent page with "Read this into a circuit",
      # 2026-12-10: sidefx-web-staging at platform 9aa6327, run 7b508616-8342-6f33-bbfd-e87afba4293a, and the desktop
      # app from the same commit, run 469030b0-f4ef-3018-0181-51fda1d1b363. Each turn told 39 lines, coloured the file
      # as JavaScript, drew the circuit (1 field, 66 steps, 2 outcomes) with nothing faded, and left open the 16
      # dependencies to declare.

    @status:installed
    @capability:read-code-into-circuit
    Scenario Outline: A reading that cannot be derived is refused as observe-source found it
      When observe-source answers <status>
      Then nothing is asked of the model, and the run completes REFUSED with code AGENT_CODE_<status>

      Examples:
        | status                |
        | MAPPINGS_NOT_DECLARED |
        | TEXT_UNREAD           |
        | SYNTAX_UNREAD         |

    @status:proven
    @capability:read-agent-conversation
    Scenario: The conversation read folds the reading as a turn, each program line naming its run
      When a signed-in caller reads a conversation that holds a code reading
      Then its turn is drawn as any turn, without the program, and each line about the program carries the run it
        rests on as object.program
      # Generation 28: GET /sfx/v1/conversations/ff199c5c-1925-47aa-9d83-35db0a1bf041 answered 200 with the turn of run
      # 63b79616 and its 17 lines; the page read GET /runs/63b79616-…/output for the program, 200.

  Rule: The circuit is run on the examples where the person's code is allowed to run

    @status:not-built
    @capability:run-code-on-examples
    Scenario: The code and the circuit are run on each example, and what each returned is compared
      When the person runs a program's examples
      Then each example's arguments are given to the code and the circuit, and the turn tells what each returned, the
        parity the program names, and the first member that differed
      # Not built: running the person's code needs a place where uploaded code may run, and nothing in the catalogue
      # runs a person's code. The owner has not yet chosen where it may run.
