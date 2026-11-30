# Request to SDA: a nested invocation executed by a kernel of another language

Date: 2026-11-30. From: sfx-api. To: SDA.

Evidence:
- SDA source at `797bd83`, read. The working tree was clean.
- SDA `49ac589` (R3, R4) and docs/request-frontdoor-only-host.md section 7.
- sfx-api features/host-language-crossing.feature (proposed 2026-11-30 as features/sfx-api-host-language-bridge.feature).

Status: built on 2026-11-30 in SDA's working tree on `797bd83`, uncommitted, in the first shape below. Rules R5 and R6 (kernel/semantic-authority/execution/resident-delivery.semantic-authority.json), the built-in port `sda-kernel-host-invocation.v1`, the crossing in the request-named invocation, and the CLI invocation contract's `crossings` member, in C#, Node and Python; conformance/corpus/resident-delivery/host-invocations.v1.json (16 vectors), which all three replay. A crossing holds the delivery's pin while the crossed invocation executes, as an in-process nested invocation does, so R4's rule is unchanged.

## What the host needs

The owner's direction of 2026-11-30: "If one graph requires both a Node-only provider and a Python-only provider,
choosing a language once at the start cannot satisfy the whole graph. That case needs an explicit host-owned bridge at
the declared invocation boundary, preserving the run identity, result, and failure across the handoff. This keeps the
consumer's declaration intact." ADR-0019 4a allows it: the host "must route the invocation to a Node runtime or supply a
host-owned bridge" (docs/decisions/0019-the-profile-schema-is-the-architecture-boundary.md:156-157).

So when a run executing in one kernel reaches a nested capability that `select-api-run-language` assigned to another
language, the invocation must execute on a resident kernel of that language, and its result or failure must return to
the nested invocation unchanged. The host's facade holds every kernel and writes every envelope, so the host carries the
invocation. The bridge's own provider is bound at the invocation boundary by the host's provider authority, not written
into the consumer's capability.

## Why the host cannot do it today

A kernel's only channel to its host is its resident lines: envelopes in on stdin, and deliveries and R3's parts out on
stdout. A part is written for the host and needs no answer. R4's detached delivery runs as an envelope of the same
kernel. Nothing lets a delivery hand an invocation to its host and receive the answer.

A provider program could start a one-shot kernel of the other language as a child process. That pays a kernel start for
every crossing, against the host's service level "No request pays a kernel start once the host listens", and executes
outside the host's supervised, pinned kernels. The host does not propose it.

R4 holds that "Nothing holds a pin across a wait: a delivery that lasts is a chain of short envelopes, each with its own
session, transaction and pin." A delivery that blocks on its host for the other kernel's answer would hold its pin across
that wait.

## Requested

A built-in port through which a delivery's nested invocation is executed by the host on a kernel of a named language,
with:
1. the nested invocation's declared input, carried unchanged;
2. the run's identity: the root execution id and the delivery's observation ref, so the other kernel's observations
   belong to the same run;
3. the nested capability's result, or its failure with its code and message, returned as the nested invocation's own;
4. a bound: what remains of the delivery's own bound, after which the invocation fails with a named code;
5. conformance in C#, Node and Python, with a stand-in host that answers the handed-over invocation from another
   language's kernel.

Two shapes the host can carry. The choice is SDA's.
- **A host answer on the resident lines.** The kernel writes the invocation as a line for its host and keeps the step
  waiting. The host writes the other kernel's delivery back as a line the kernel can tell from an envelope. This keeps
  the graph whole, and the delivery holds its pin while it waits.
- **R4's detached delivery, executed by the host.** A detached delivery may name the language that executes it. The
  kernel writes it for its host instead of running it itself. The host runs it on that language's kernel and delivers its
  `then` delivery back to the first kernel, with the answer as input, under the same envelope id. This keeps R4's rule,
  and it needs the graph to continue at the step after the crossing.

## What waits on it

`sfx-api-host-language-bridge` and the cross-language acceptance case (T9 of hosted-execution-acceptance.v2). Until this
port exists, `select-api-run-language` refuses at admission every closure that needs a crossing, and T9 passes on that
refusal.
