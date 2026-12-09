# The owner's record, 2026-12-08.
#
# What this file is: the behaviour of the coding agent's conversations, the backend of sfx-platform's `/circuit/agent`,
# written as Gherkin. Its commands are host capabilities published to the host's catalog store, written in this repo as
# SEJ graph sources in the bundle's form (sfx-api-host-capability.v1) by tools/build-agent-catalog.py into
# catalog/agent, never declared into the estate. The sources are:
# - the sfx-website design coding-agent, README "Where conversations live, and what manages them": conversations live
#   in the identity database, kept with the person who has them; the API capability catalogue's commands manage them;
#   the app keeps nothing of a conversation but its own screen; a line references its run's evidence and never copies
#   it;
# - the owner, 2026-12-08: "don't make decisions based on what limitations you see today ... It is up to the back end
#   to support the front end. So there are no limits on what we can do.", and, asked who builds it, "I build it in
#   sfx-api" (the platform session builds it here), and later the same day: "When I say I needs something done, don't
#   keep coming back asking for every little approval" (it carries the work through, live publishes included);
# - sfx-platform docs/request-coding-agent-backends-2026-12-08.md, the nine commands the page calls, and its contracts
#   live-circuit/circuit/agent/contracts/{conversation,list,stream}.schema.json, the documents the reads answer;
# - list-retained-runs.feature and read-run-output.feature: a run's stored output is kept with the principal who
#   admitted it, and a principal reads only their own runs;
# - declarations/31-agent-conversations.identity-reads.sql, the statements the reads send to the identity database.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   occurrence             a completed run of one of the agent's run commands; its stored output, agent-occurrence.v1,
#                          is what it did to a conversation (evidence.run_completion.output_json), kept with the
#                          principal who admitted it (evidence.run.principal_id)
#   conversation           the caller's occurrences that name one conversationId, in the order their runs were admitted
#   pursuit                request-capability-from-objective-v3, the objective pursuit that works a turn

@project:sfx-api
@approved:2026-12-08
Feature: The coding agent's conversations are the caller's own runs of its commands, kept in the identity database
  As sfx-platform's coding agent page, in the browser and the desktop app
  I want the nine commands the design names, three read by route and six admitted on the person's word
  So that every device draws the same conversations, and each line rests on the run that did what it says

  Settled from the owner's directions and the design: a conversation is not a table of its own. Each run command answers
  one occurrence as its output, and the host stores that output with the run's completion, under the principal who
  admitted it, in the identity database. The reads fold a caller's occurrences back with the statements in
  declarations/31-agent-conversations.identity-reads.sql, sent through the declared sql-database-reader, which read
  only the caller's runs, so a caller reads only their own conversations, whatever conversationId a request names. No
  run command needs to know its caller, so admission carries nothing new; nothing in the image changes and nothing is
  installed in the identity database: the commands are published to the catalog.

  A first message names its conversation by its own messageId. A turn is worked to its finish inside the run of the
  message that started it, through the pursuit, and its lines are what the pursuit answered: each call it made, its
  reason when a line can carry it, the report it showed, a result short enough to say, and the finish; a pursuit that
  fails ends the turn with a finish that says why. Each line's run
  is the turn's run, filled in by the read, because the run's evidence is where the pursuit's own calls are retained.

  Rule: The reads answer by route, for the caller alone

    @status:proven
    @capability:list-agent-conversations
    Scenario: The caller's conversations, most recently changed first
      When a signed-in caller sends GET /sfx/v1/conversations
      Then it answers agent-conversation-list.v1 with each conversation the caller has sent a message in: its
        conversationId, its title (the newest arrangement's, else the first message's opening words), project, pin,
        archive, working and updatedAt, most recently changed first, at most 200
      And the answer holds sfx-platform's list.schema.json
      # Catalog generation 24, a signed-in user session, 2026-12-09T01:18:58Z: 200 in 1.6 s with the caller's three
      # conversations, newest first; sfx-platform's contract check found no departure. Generation 22 sent
      # `EXEC evidence.list_agent_conversations`, which the identity database does not hold, and answered 422
      # AGENT_CONVERSATIONS_UNAVAILABLE; generation 23 (activation run 225f702f-0976-54b3-c3ca-fa4fecf22b47) sends the
      # statement itself.

    @status:proven
    @capability:read-agent-conversation
    Scenario: One conversation whole
      When a signed-in caller sends GET /sfx/v1/conversations/{conversationId} for a conversation they sent a message in
      Then it answers agent-conversation.v1: the conversation's title, each turn in the order its message was admitted,
        started when its run was admitted, with the seconds its run worked, its message and file, and its lines, each
        line resting on the turn's run
      And the answer holds sfx-platform's conversation.schema.json
      # Catalog generation 24, 2026-12-09T01:18:59Z: GET /sfx/v1/conversations/c877a902-e26c-4107-81d1-f9be393cd771
      # answered 200 in 1.5 s: one turn started 01:15:12.258Z, 49.647 s, four lines (did, say, say, done), each resting
      # on run d1fdb5e1-4701-d394-0990-1f5433209fae; no contract departure.

    @status:proven
    @capability:read-agent-conversation
    Scenario: A conversation the caller has no message in is not found
      When a signed-in caller reads a conversationId they have sent no message in, another person's included
      Then it answers 404 with status NOT_FOUND and code AGENT_CONVERSATION_NOT_FOUND
      # Catalog generation 24, 2026-12-09T01:19:01Z: GET /sfx/v1/conversations/not-a-conversation-of-mine answered 404
      # {status NOT_FOUND, code AGENT_CONVERSATION_NOT_FOUND} in 1.3 s.

    @status:not-built
    @capability:follow-agent-conversations
    Scenario: One live stream of the caller's conversations
      When a signed-in caller opens GET /sfx/v1/conversation-events, with ?conversation=<id> and ?after=<id>
      Then it sends every occurrence of the open conversation and each change to the caller's others, each with a
        stable ID, after the last ID the screen had, and then `live`
      # Not built: the stream needs a facade directive beside stream-run and stream-estate (host/serve.py), so an image
      # release. Its route is its own because the publisher refuses GET /conversations/events, which
      # /conversations/{conversationId} would also match. Until it is published, the page follows each command's own
      # run to its end and reads the list and the conversation again.

  Rule: The run commands keep what the person did as an occurrence

    @status:proven
    @capability:send-agent-message
    Scenario: A message starts a turn, worked to its finish by the pursuit
      When a signed-in caller starts send-agent-message with {conversationId, messageId, text, attach, as, about}
      Then the run invokes the pursuit with {contractId: agent-objective-request.v1, payload: {objective: text}}
      And the run completes with agent-occurrence.v1, status KEPT: the conversationId (the messageId for a first
        message), the message, and the turn done with its lines
      And the run's output answers the conversationId, so the page moves to the new conversation's address
      # Catalog generation 24, sent from sfx-platform's page on sidefx-web-staging: run
      # d1fdb5e1-4701-d394-0990-1f5433209fae, "What's MSFT market price today?", admitted 2026-12-09T01:15:12Z,
      # completed KEPT in 49.6 s as conversation c877a902-e26c-4107-81d1-f9be393cd771 (FULFILLED, observedPrice 476.88);
      # the page moved to the conversation's address and read it again. Generation 22: run
      # 9e212413-3636-960f-9ad5-e20c1c0fcf57, the same message, KEPT in 45.9 s.

    @status:installed
    @capability:send-agent-message
    Scenario: A pursuit that fails keeps the message and ends the turn saying why
      When the pursuit a message starts answers {code, message} in place of objective-pursuit.v1
      Then the run completes KEPT with the message, and its turn's one line is a finish: "Not done: the objective
        pursuit failed: <message>", the code left open
      # Seen on generation 22: run a432d65c-fb30-e332-8597-c4d4cb7802ae, "Hello" (2026-12-08T23:51:48Z), whose pursuit
      # answered CELL_EXECUTION_FAILED "Lock request time out period exceeded.", was kept with the finish "No capability
      # answered nothing". Generation 24 holds the finish above; tools/tests/test_agent_catalog.py evaluates it.

    @status:proven
    @capability:send-agent-message
    Scenario Outline: A message that does not hold starts no pursuit
      When a signed-in caller starts send-agent-message with <message>
      Then the run completes with status REFUSED, code AGENT_MESSAGE_INVALID and detail <detail>, and nothing is invoked
      # Catalog generation 24: a messageId that is not an id, run 18978e32-d9ee-c01f-1ce4-e182bdbf9ae9; no text, run
      # fc43bab8-33b4-56e6-6772-65e890b10c19; as `later`, run c8ddf063-9a2d-759f-25e3-50b6b0ff27ac. Each completed
      # REFUSED, AGENT_MESSAGE_INVALID, with its detail.

      Examples:
        | message                               | detail                           |
        | a messageId that is not an id         | AGENT_MESSAGE_ID_INVALID         |
        | a conversationId that is not an id    | AGENT_CONVERSATION_ID_INVALID    |
        | no text, or more than 8000 characters | AGENT_MESSAGE_TEXT_INVALID       |
        | as other than turn, steer or queue    | AGENT_MESSAGE_AS_INVALID         |
        | a file not named by its SHA-256       | AGENT_MESSAGE_ATTACHMENT_INVALID |

    @status:proven
    @capability:keep-agent-attachment
    Scenario: A file is kept once its bytes are measured to be the file it names
      When a signed-in caller starts keep-agent-attachment with {name, digest, size, mediaType, content}
      Then the digest-agent-attachment statement measures the SHA-256 and size of the bytes the base64 content decodes to
      And the run completes KEPT with the file, its content included, when both are the ones named, else REFUSED with
        AGENT_ATTACHMENT_DIGEST_MISMATCH; a file over 512 KiB is refused AGENT_ATTACHMENT_INVALID, detail
        AGENT_ATTACHMENT_TOO_LARGE, before it is measured
      # Catalog generation 24: 12 bytes named by another digest, run 01d74eaa-9196-9e76-fdb7-6095bcd00d02, were measured
      # and REFUSED AGENT_ATTACHMENT_DIGEST_MISMATCH (a measurement that failed would answer AGENT_ATTACHMENT_UNREAD); a
      # file of 600000 bytes, run b81a844e-05be-f95e-c360-a82ee4b3807c, was REFUSED AGENT_ATTACHMENT_INVALID, detail
      # AGENT_ATTACHMENT_TOO_LARGE. The statement alone, through sql-database-reader run
      # 1ea013a3-34e0-43ac-58a9-cf3238296008, measured "hello agent\n" as sha256:f45f7870…f74a1, 12 bytes. No file has
      # been kept yet.

    @status:installed
    @capability:arrange-agent-conversation
    Scenario: A conversation is renamed, pinned, archived or moved to a project
      When a signed-in caller starts arrange-agent-conversation with a conversationId and any of title, pinned,
        archived and project
      Then the run completes KEPT with the changes given, and the list answers them from then on
      # Its fixtures held in generation 24's activation, run 2b9263fc-38f8-4d58-6724-da188e44d634. No caller has
      # arranged a conversation yet.

    @status:installed
    @capability:stop-agent-turn
    @capability:resume-agent-turn
    @capability:withdraw-agent-message
    Scenario: Stop, resume and withdraw are kept as the person's word
      When a signed-in caller starts stop-agent-turn or resume-agent-turn with {conversationId, turnId}, or
        withdraw-agent-message with {conversationId, messageId}
      Then the run completes KEPT with what was asked
      # Their fixtures held in generation 24's activation, run 2b9263fc-38f8-4d58-6724-da188e44d634.

  Rule: What the design asks of a turn that is not built yet

    @status:not-built
    Scenario: A turn takes a steer or a stop at its next checkpoint, and resumes from one
      Given a turn is worked inside its message's run, through one invocation of the pursuit
      Then a turn is never seen working, so a steer, a stop, a resume or a queued message has nothing to act on
      # Not built: the pursuit has no checkpoint, and a turn's progress is not readable until its run completes. Both
      # need the pursuit to work a turn in steps a run can observe, and the stream to carry them.
