# Canonical feature of capture-estate-live-observation-facts, proposed for the owner's review, 2026-11-02.
# Tags, terms and the owner's direction are in features/README.md.
# Sources: declarations/22-capture-estate-live-observation-facts.dsl; host/serve.py at a57ebba, read from the code and
# not run; estate-live-observation.feature and estate-live-observation-declared.feature (approved 2026-11-01).

@project:sfx-api
@capability:capture-estate-live-observation-facts
@provider:apply-declared-change
@status:proposed-for-review
Feature: A finished run's facts are captured into the estate
  As the owner of the estate
  I want every finished run's facts captured where the estate's activity is read
  So that Retained shows the runs this host executes, as it showed the legacy host's

  Rule: The facts of every completed run are captured

    @approved:2026-11-01
    @status:proven
    Scenario: A finished execution's facts are captured
      When a run is completed
      Then the facade calls capture-estate-live-observation-facts with the execution and its events
      And it reports the answer when it is not CAPTURED
      # Word for word from estate-live-observation-declared.feature. At a57ebba host/serve.py never invoked it. From
      # revision 7 on GKE staging (2026-12-06, image sha256:814aa3ac...) the facade queues each completed run for the
      # facts capture kernel, which calls it for each trace chunk and writes to the host log a chunk not answered
      # CAPTURED (host/serve.py Facts; host-facade.feature, "A run's post-run work never holds a worker").

    @approved:2026-11-01
    @status:proven
    Scenario: A finished run appears in Retained
      When a run completes
      Then its admission, and its return or failure, appear in the estate activity for its interval
      # Word for word from estate-live-observation.feature. The activity reader reads model.execution_fact. On revision
      # 7, read-estate-execution-activity run b5046f38-a984-00de-ada8-e70e039a28fc answered every run of acceptance
      # attempt 4c2253c8-aab1-4bba-ab4d-ab901112769b as RETURNED, coverage complete through 05:55:30Z
      # (deploy/gke/README.md).

  Rule: A long run's facts are captured within the bookkeeping bound

    @status:proven
    Scenario: A run whose events one capture cannot answer within the bound is captured chunk by chunk
      Given a completed run whose retained trace holds more events than one capture answers within its kernel's
        55 s bound
      When the facade captures the run's facts
      Then it calls capture-estate-live-observation-facts once for each chunk of the run's retained trace, in cursor
        order, with the execution and that chunk's events
      And a chunk with no fact-bearing event answers CAPTURED with no facts, declared by the capability, not refused
      And the run's facts are the facts one capture of all its events would have made, each keeping its event id as its
        evidence reference
      # Proposed 2026-12-05 for direction 23 ("Let's address the remaining limitations"). On staging, the facts capture of
      # verifier run fd225889-d204-0dee-1b9b-ae00aca87054 (1,422 events) answered KERNEL_TIMEOUT on the drawing reader
      # (deploy/gke/README.md). Each fact is made from one event (this capability's prepare step filters and maps events
      # one by one), so chunking keeps the facts. host/serve.py's finish() already writes the trace in these chunks.
      # Until then an empty capture was refused ESTATE_FACTS_NONE, which the facade reported as a failure.
      # The owner approved it on 2026-12-06 ("approved, do all four in that order", fix 3). The capability's ingest is
      # now a for-each fold over at most one ingestion, empty when no event bears a fact, and its answer is CAPTURED
      # with the facts counted (authorities/host-bundle/capabilities/capture-estate-live-observation-facts.json). On
      # revision 7 the facts capture kernel captured the publisher's catalog read, run
      # a4c9e5f4-d215-0c2f-dc0b-01b0a7cbdda6 with 1,066 events (about 1.5 MB, three chunks within the declared 512 KiB),
      # which the activity reader answered as RETURNED; on
      # revision 5 three such runs answered KERNEL_TIMEOUT. SDA 032fb666 also made one capture linear in its events
      # (a 1,082-event capture fell from 79 s to 1.4 s on the C# kernel).
