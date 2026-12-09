# The owner's record, 2026-12-09.
#
# What this file is: the behaviour of the coding agent's code commands, the backend of "Code into a circuit" and "Code
# in colour" on sfx-platform's `/circuit/agent`, written as Gherkin. Like the conversation commands
# (coding-agent-conversations.feature), each is a host capability published to the host's catalog store, written in
# this repo as an SEJ graph source by tools/build-agent-catalog.py into catalog/agent, never declared into the estate
# and never a change to the host's code. The sources are:
# - the sfx-website design coding-agent, README "Code into a circuit" and "Code in colour", and its need of the same
#   name: the person attaches a file and the agent reads it into a circuit, binding each outside call to the closest
#   catalogue capability and writing each step that works a value out as SEJ;
# - sfx-platform docs/request-coding-agent-backends-2026-12-08.md, "Code into a circuit", and the page's contract
#   live-circuit/circuit/agent/contracts/program.schema.json (agent-program.v1), the program the turn's lines name;
# - the owner, 2026-12-09: "Build the two commands in sfx-api now. Don't wait", and "we never have to make code changes
#   to sfx-api host": the catalogue is evolvable, so each command is a catalog document and nothing else;
# - tools/agent_code.py, the command's graph, and declarations/33-agent-code.estate-reads.sql, the statement it sends
#   to the estate database.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog holds it (generation 29), and tools/tests/test_agent_code.py evaluates
#                          each step's SEJ on the answers staging's capabilities gave
#                          (tools/tests/evidence/read-code-into-circuit); no run on staging has taken that path yet
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   reading                what the model answered about the file, held to the schema the estate read answers
#   program                agent-program.v1: the file, its constructs, each outside call bound to a capability, the
#                          blueprint and the circuit in circuit maintenance's model, and the examples
#   occurrence             agent-occurrence.v1, as in coding-agent-conversations.feature

@project:sfx-api
@approved:2026-12-09
Feature: A code file the person attaches is read into a capability circuit, as a turn of their conversation
  As sfx-platform's coding agent page, in the browser and the desktop app
  I want a code file the person sends read into the circuit that does what it does, from declared parts
  So that the person sees their code as a circuit they can maintain, each part resting on the run that read it

  Settled from the owner's directions and the design: reading a file is a turn like any message. The person's word
  admits read-code-into-circuit with the message and the file; its run answers one occurrence whose turn tells the
  reading in lines and whose program is what was read. The conversation read folds it with the caller's other turns and
  gives each line about the program its run, from which the page reads the program. Nothing runs the person's code or
  the circuit here: what each returns on the examples is run-code-on-examples' to observe.

  A publication carries every command's whole document. So that this one stays small, the statement, the reading's
  rules and its schema travel as one statement compressed, which the estate database decodes, as sfx-platform's
  follow-agent-conversations/form.mjs packs its own.

  Published from sfx-platform's API catalogue in the desktop app as catalog generation 28@39f97063 (publish run
  b4226c53-77fb-07ab-bcc4-bfcef560585d, activate run ae05f741-20cb-9956-71bf-3e2ddfed7560, 2026-12-09):
  read-code-into-circuit declared with Declare the steps, and read-agent-conversation and list-agent-conversations
  revised with Revise its steps. Each document is byte for byte as tools/build-agent-catalog.py writes it. The
  publication was 467,507 characters, answered once staging revision 13 read each envelope line to its LF.

  The retry was published from the installed desktop app (0.2.3, built from platform 6db7010) as catalog generation
  29@1c555ccb (publish run 755f8651-96a1-df8b-a8b8-a7184c629310, activate run 31f57cd9-ca69-be32-611d-3a99f616935a,
  2026-12-09): read-code-into-circuit's steps revised with Revise its steps, byte for byte as built, and the other 43
  documents and 32 routes as in 28. The publication was 492,402 characters.

  Rule: The file is measured before anything is asked of it

    @status:proven
    @capability:read-code-into-circuit
    Scenario: The file goes to the estate database, with no request value in the statement
      When a signed-in caller starts read-code-into-circuit with {conversationId, messageId, text, file: {name, digest,
        content}}, content the file's bytes in base64
      Then the run sends read-code-file to sfx-estate-database through sql-database-reader, the file as its input
      And the estate database measures the bytes against the digest the person kept, numbers the lines, weighs the
        catalogue's capabilities against the code's words for at most 27 candidates, ask-model, http-exchange and
        sql-database-reader always among them, and answers the reading's rules and schema with them
      # Retained: sql-database-reader run d77624ce-0b2d-d4ca-725a-42574957184a on staging, 2026-12-09, the statement as
      # tools/agent_code.py packs it, earnings_quality.py: READ, 68 lines, its digest, and the candidates. Generation
      # 28: every run cited below sent it, and the file was read; in run 422ebce1 the read took 3.7 s.

    @status:installed
    @capability:read-code-into-circuit
    Scenario Outline: A request that does not hold sends its fault and no file, and is refused with it
      When a signed-in caller starts read-code-into-circuit with <request>
      Then the estate database is sent the fault and no content, nothing is asked of the model, and the run completes
        REFUSED with code AGENT_CODE_INVALID and detail <detail>

      Examples:
        | request                                                   | detail                        |
        | a messageId that is not an id                             | AGENT_MESSAGE_ID_INVALID      |
        | a conversationId that is not an id                        | AGENT_CONVERSATION_ID_INVALID |
        | no text, or more than 8000 characters                     | AGENT_MESSAGE_TEXT_INVALID    |
        | no file, a name with a path, or a digest not sha256       | AGENT_CODE_FILE_INVALID       |
        | a file not .js, .mjs, .cjs, .py, .cs or .java             | AGENT_CODE_LANGUAGE_UNREAD    |
        | no content, or content past a 512 KiB file                | AGENT_CODE_FILE_TOO_LARGE     |

    @status:installed
    @capability:read-code-into-circuit
    Scenario Outline: A file the estate database cannot read is refused as it was found
      When the estate database answers <found>
      Then nothing is asked of the model, and the run completes REFUSED with code <code>

      Examples:
        | found                                          | code                       |
        | NOT_BASE64                                     | AGENT_CODE_NOT_BASE64      |
        | NOT_TEXT, the bytes not UTF-8                  | AGENT_CODE_NOT_TEXT        |
        | READ, but bytes whose digest is another file's | AGENT_CODE_DIGEST_MISMATCH |

  Rule: The model reads the file, and the program is arranged from what it read

    @status:proven
    @capability:read-code-into-circuit
    Scenario: The model is asked with the numbered code and the candidates, under the rules and schema
      When the estate database read the file
      Then the run asks ask-model, as model role read-code-into-circuit on deepseek/deepseek-v4-pro, with the rules as
        its system message, the file's numbered lines, the candidates and the person's words, for one JSON object held
        to the schema
      # Retained: ask-model run bc679e4a-c5d7-4018-dd32-1097a25d8c12 on staging, 2026-12-09, earnings_quality.py:
      # MODEL_RESPONSE_OBTAINED in about 55 s, 4.8k tokens in and 5.2k out. deepseek/deepseek-flash, staging's
      # default, read the same file poorly; google/gemini-flash refused the request (PROVIDER_REQUEST_REJECTED).

    @status:proven
    @capability:read-code-into-circuit
    Scenario: The reading is kept as a turn whose lines name the program's parts
      When the model gives a reading with at least one call, one construct and one example
      Then the run completes KEPT with the message, the file's name and digest, the turn done, and the program
      And the turn's lines are the plan, the read, the constructs mapped, each call bound, each step written as SEJ,
        the blueprint, the circuit laid out, and the finish, each line about the part of the program it names
      And the program holds sfx-platform's program.schema.json, and its circuit is laid out as circuit maintenance
        lays out its own
      # Evaluated on the retained answers: 68 lines, 19 constructs, read-statements bound to
      # read-yahoo-financial-statements at 100%, ten steps written as SEJ, five scenarios, 3 fields, 12 steps and 5
      # outcomes; sfx-platform's contract check found no departure in the program or the conversation, and its circuit
      # drew as Maintenance draws it.
      # Generation 28, sent from sfx-platform's page with earnings_quality.py and "Read this into a circuit", 2026-12-09:
      # - the desktop app from platform a4c58f8: run 63b79616-810e-15ea-52fa-b9a9928a6903, KEPT as conversation
      #   ff199c5c-1925-47aa-9d83-35db0a1bf041, 90 s from Send to the finish: 20 constructs, read-statements bound to
      #   read-yahoo-financial-statements at 100%, ten steps as SEJ, 5 scenarios, 3 fields, 12 steps and 5 outcomes;
      # - sidefx-web-staging at a4c58f8: run 2a764770-5bc7-966e-f8c7-af74ffb8866a, KEPT as conversation
      #   db9165e2-9c5d-4eae-bb2a-10f50b2b2a12, 74 s from Send to the finish, 17 lines.
      # In both, the page read the program from the run's output, coloured the file as Python and drew its circuit.

    @status:installed
    @capability:read-code-into-circuit
    Scenario: A part of the reading that breaks the program's contract is left out, never guessed
      When the reading binds a call to a capability that was not among the candidates, or names a construct with lines
        outside the file, a kind the program does not know, or a part the circuit does not have
      Then that call, with its step, or that construct is left out of the program
      And a reading left without a call, a construct or an example completes REFUSED with code AGENT_CODE_UNREAD and
        detail READING_INCOMPLETE

    @status:proven
    @capability:read-agent-conversation
    Scenario: The conversation read folds the reading as a turn, each program line naming its run
      When a signed-in caller reads a conversation that holds a code reading
      Then its turn is drawn as any turn, without the program, and each line about the program carries the run it
        rests on as object.program
      # Generation 28: GET /sfx/v1/conversations/ff199c5c-1925-47aa-9d83-35db0a1bf041 answered 200 with the turn of run
      # 63b79616 and its 17 lines; the page read GET /runs/63b79616-…/output for the program, 200.

  Rule: The model is asked once more when its answer holds no reading

    Published as generation 29 (above). Generation 28's run 422ebce1-9928-a396-892b-7cf0bf8bcfbf is why: ask-model's
    provider exchange completed in 82 s, then its ask-model.normalize step failed, and the run answered no disposition:
    REFUSED, AGENT_CODE_UNREAD, detail MODEL_RESPONSE_UNREAD, in 139 s. The owner asked for the retry the same day.

    @status:proven
    @capability:read-code-into-circuit
    Scenario: A reading the model gave is kept without asking the model again
      When ask-model answers MODEL_RESPONSE_OBTAINED with a reading
      Then the model is asked once, and the file is not read again
      And what the answer reads of the model's answer is carried on through the estate database's echo
      # Generation 29, sent from the installed desktop app (0.2.3, built from platform 6db7010) with
      # earnings_quality.py, 2026-12-09: run 6e48fd54-18bb-5ac1-9470-1f0b645217de. Its nested invocations were
      # measure (sql-database-reader), read (ask-model, exchange 30.8 s), then remeasure and reread through the echo,
      # 0.27 s apart, with no second ask-model. KEPT as conversation b12599bb-38ac-469f-9dc9-ba962ae1eae3: 17 lines,
      # 68 lines read, 24 constructs, the file coloured as Python and its circuit drawn, nothing faded.

    @status:proven
    @capability:read-code-into-circuit
    Scenario: A model whose answer holds no reading is asked once more
      When ask-model answers no reading: no disposition, a disposition other than MODEL_RESPONSE_OBTAINED, or no
        reading object with a capability and an entry
      Then the file goes to the estate database again as it went the first time
      And the model is asked again as it was asked the first time, under request id read-code-<message id>-again
      # Generation 29, sidefx-web-staging, 2026-12-09: run a059cb59-97f0-ec1e-5b2d-2e0ec837af5e. read asked ask-model,
      # whose exchange completed in 75.4 s and whose normalize step failed. remeasure then sent the file to the estate
      # database, which answered READ, and reread asked ask-model again (exchange 74.6 s). The events keep the
      # invocations, not the request id.

    @status:installed
    @capability:read-code-into-circuit
    Scenario: A reading the model gives when asked again is kept as the first would have been
      When ask-model answers no reading, and a reading when asked again
      Then the run completes KEPT with the occurrence a first reading would have given

    @status:proven
    @capability:read-code-into-circuit
    Scenario: A model that gives no reading twice is refused, saying why the second time
      When ask-model answers no reading when asked, and none when asked again
      Then the model is not asked a third time
      And the run completes REFUSED with code AGENT_CODE_UNREAD and the second disposition as its detail, or
        MODEL_RESPONSE_UNREAD when it answered none
      # Run a059cb59 (above): normalize failed on both asks, no third ask-model was invoked, and the run completed
      # REFUSED, AGENT_CODE_UNREAD, detail MODEL_RESPONSE_UNREAD, in 176 s. The web page gave the message and the file
      # back. The events keep no reason for either failure.
      # Every code reading on staging so far, by its ask-model exchange: the exchanges that completed in 28-31 s were
      # normalized (2a764770 28.3 s, 63b79616 29.2 s, 6e48fd54 30.8 s), and those that took 75-82 s failed in normalize
      # (422ebce1 81.7 s; a059cb59 75.4 s and 74.6 s). The long answers fail; ask-model and its normalize statement are
      # the estate's.

    @status:installed
    @capability:read-code-into-circuit
    Scenario: A file not read is answered as found, and never sent to the model
      When the request does not hold, or the estate database reads the file as another or not as text
      Then neither the model nor the estate database's read is asked again, and the run is refused as it was found

  Rule: The circuit is run on the examples where the person's code is allowed to run

    @status:not-built
    @capability:run-code-on-examples
    Scenario: The code and the circuit are run on each example, and what each returned is compared
      When the person runs a program's examples
      Then each example's arguments are given to the code and the circuit, and the turn tells what each returned, the
        parity the program names, and the first member that differed
      # Not built: running the person's code needs a place where uploaded code may run, and nothing in the catalogue
      # runs a person's code. The owner has not yet chosen where it may run. The circuit's own side, its SEJ on the
      # examples, needs no such place.
