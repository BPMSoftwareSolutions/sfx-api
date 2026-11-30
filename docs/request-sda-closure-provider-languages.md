# Request to SDA: the providers a capability's plan binds, read before it executes

Date: 2026-11-30. From: sfx-api. To: SDA.

Evidence:
- SDA source at `797bd83`, read. The working tree was clean.
- sfx-api at `19145ad`, the commit the image on sfx-api-test (`call-chain-20261109-v2`) was built from, with the
  proposed features named below.

Status: built on 2026-11-30 in SDA's working tree on `797bd83`, uncommitted. Rule Q1 (kernel/semantic-authority/execution/provider-requirements.semantic-authority.json), the built-in port `sda-kernel-provider-requirements.v1` in C#, Node and Python, and conformance/corpus/provider-requirements/provider-requirements.v1.json, which all three replay.

## What the host needs

The owner's direction of 2026-11-30 gives the host a C#, a Node and a Python kernel, and routes each run to a kernel that
holds every provider the run needs (sfx-api features/README.md, direction 12). ADR-0019 4a puts that choice on the host:
"The host/consumer platform selects the target language for the invocation and supplies the matching provider module or
assembly" (docs/decisions/0019-the-profile-schema-is-the-architecture-boundary.md:153-155).

The host makes the choice in a declared capability, `select-api-run-language`, which run admission invokes before it
registers a run (sfx-api features/select-api-run-language.feature). It runs on a C# request kernel. For the admitted
capability it needs, for each capability of the closure:
- the provider profiles that capability's own realized plan binds; and
- for each profile the consumer declares, the languages it has entries for.

With those, it answers the run's language, or refuses `PROVIDER_LANGUAGE_UNAVAILABLE` before any run exists.

## Why the host cannot read it today

Which profile a step binds is decided when the kernel realizes the plan:
- `SemanticExecutionGraphExecutionProvider.cs:57-58` merges the declared providers and resolves the plan;
- `:62-70` collects the required profiles from `plan.realizationOverlay.providerBindings`;
- `RealizeOverlay` (`:140`) builds the overlay from the configuration's `overlayBindings` and the registry's rules.

A host graph could read `capability-authority`, `capability-closure` and the overlay rules and realize the overlay
itself, but that repeats kernel semantics outside the kernel, and the two would drift. The declared reads the boot
data-access authority offers name capabilities and definitions, not a realized plan's bindings
(`kernel/schemas/declared-read-request.v1.schema.json`).

## Requested

1. **A declared read that answers a capability's provider requirements.** For a named capability and each capability of
   its closure: the `providerProfileId` of every binding its realized plan holds, and, for each profile the delivery's
   configuration declares, the `language` of each declared entry. It is computed by the same realization the kernel
   executes, in the delivery's own session, generation and pin, and served by the declaration cache like the other
   declared reads (D11, D16). It executes nothing.
2. **The same read through the declared-read port.** A capability of the host's bundle is answered from the bundle under
   the pin, as `answer-host-declared-read` answers the other reads of an owned capability (D9 to D14).
3. **Conformance in C#, Node and Python.** One fixture closure with a capability bound to a csharp-only profile, one to a
   python-only profile, and one nested capability bound to a profile with node and python entries. All three kernels
   answer the same requirements.

The host supplies the languages of its own providers itself. SDA's registry merge refuses a profile declared twice
(`MechanicRegistry.cs:61-90` and its Python and Node equivalents), so each kernel language boots with its own host
authority, and the C# request kernel sees only the C# entry of a host provider. The three authorities are written by
sfx-api `tools/derive-language-authorities.py`, and a table of the host's providers' languages derived from them is owed
with `select-api-run-language`. Nothing is asked of SDA for that.

## What waits on it

`select-api-run-language` and the run admission that uses it. Until this read exists, the host keeps executing every run
in C#, and a closure that needs another language fails `PROVIDER_LANGUAGE_UNAVAILABLE` when its worker reaches the
provider, as today.
