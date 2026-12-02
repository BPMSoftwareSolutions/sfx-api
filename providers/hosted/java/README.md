# Java host providers

This module gives SDA's Java kernel what the C# kernel reaches through its own code and through
`Sfx.HostedProviders.dll`. The owner's bar is parity with C#, delivered by host providers; SDA's record is
`scenario-driven-architecture/docs/request-java-host-provider-parity.md`. It holds:

- **The estate-read provider** (`sfx-sqlserver-read-provider.v1`, below). It answers the estate's declared reads
  exactly as the C# kernel's built-in reads answer them. It is ADR-0016's conforming shape: engine code on the host,
  with the database bound as data.
- **The two other host-bound ports**: the declared-change runner (H3) and the trusted channel (H2).
- **Java ports of the ten C# host modules**, declared in the Java authority in place of the C# entries.
- **The helpers the Java declared programs call** where the JDK has no counterpart of a .NET call.

## The estate-read provider

The host binds it in the Java provider authority where the C# graph uses `sda-kernel-built-in-read.v1`:
the session branch of `answer-host-declared-read`. The Java kernel has no built-in read step, and a
Java graph that binds one is refused (`SEMANTIC_EXECUTION_GRAPH_OVERLAY_BINDING_MISSING`). The cell's
input is a `declared-read-request.v1` and its outcome a `declared-read-result.v1`.

Each delivery is one envelope. SDA hands every provider of the configured capability's graph the
delivery's lifetime (declared-read port rule D18), and the provider keys its envelope on it. This
mirrors C#'s `SqlResidentSessionGround` and `DatabaseResidentSession`:

- **Per connection.** `SET ARITHABORT ON` runs once. The connection is private (no driver pooling) and
  is reused by later deliveries.
- **Per envelope.**
  1. Begin a transaction and take the shared `sidefx:model-write` applock and the model pin. The transaction is an
     explicit `BEGIN TRANSACTION`, as C#'s `SqlTransaction` begins it. The connection stays in auto-commit: the
     driver's auto-commit off is `implicit_transactions`, under which `EXEC sp_getapplock @LockOwner='Transaction'`
     starts no transaction and is refused. The envelope ends with `IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION`.
  2. Reuse the cached authority and view digest while the estate's `reuse-generation` row keeps its
     `reuse_key`.
  3. If the key changed, run the kernel ground's fixed read (digest-checked), the session policy's
     model definitions (digested as `viewDefinitionDigest`) and the declared impersonation, keeping
     its cookie.
- **Per read.** Each read runs the authority's declared `tsql` statement through `sp_executesql` with
  `@input`, `@estate_model_pk`, `@snapshot_id`, `@projection_id` and `@view_definition_digest`. It
  answers C#'s result envelope: identity fields, `queryDigest`, `resultDigest`, `resultObjectDigest`,
  `rowLimit`, `truncated`, `rowCounts`, `disposition`, `recordsets` and `inputDigest`. Refusals keep
  C#'s codes.
- **At the lifetime's end.** Revert with the cookie, then roll back. A connection that cannot revert
  is closed, not reused.
- **Values and digests.** These are C#'s, byte for byte (`SqlValues`). `tests/reference/` pins the
  outputs the C# kernel's `DatabaseReadSession` produces, and `tests/reference/csharp-reference`
  regenerates them.

## The other host-bound ports

The same module answers the two host-bound kernel ports whose work C# does in its own code:
- **`sfx.hosted.estate.ChangeRunner.execute`**, the declared-change runner (H3, `DeclaredChangeRunner.cs` and
  `SqlDeclaredChangeSession`):
  1. It checks the envelope before it connects.
  2. It opens one fresh connection, begins a serializable transaction, takes the shared pin and reads the kernel
     ground's authority. It does not impersonate.
  3. SDA's Java declared-change law prepares, admits and executes the change on that transaction, with C#'s
     statements: the scope check, guard reads and toggles, the server instant, grant targets and `GRANT EXECUTE`.
     The installer is called by parameter name with its return value, and its parameter is the payload as JSON text.
  4. `install` commits and `preflight` rolls back. The receipt is C#'s.

  The binding is in `providers/host-declared-change-runner.json`.
- **`sfx.hosted.channel.TrustedChannel.material`**, the trusted channel (H2). It reads
  `SDA_TRUSTED_INVOCATION_CHANNEL_KEY` and `SDA_TRUSTED_INVOCATION_KEY_ID`, as C#'s
  `VerificationFromEnvironment` does. The binding is in `providers/host-trusted-channel.json`.

## The C# host modules, ported

`tools/derive-language-authorities.py` (`HOSTED_PORTS`) declares each Java port in the Java authority, in place of the
C# entry, with the same provider profile and overlay rule:

| C# (`providers/hosted/*.cs`) | Java (`src/sfx/hosted/...`) | Profiles |
| --- | --- | --- |
| `ContentProjection.Prepare`, `Receipts`, `BodyReference`, `Project`, `PreparePublication` | `content/ContentProjection.prepare`, `receipts`, `bodyReference`, `project`, `preparePublication` | `sfx-api-content-selection`, `-receipts`, `-retained-reference`, `-projection`, `-package` |
| `PublicationProjection.Prepare`, `Answer` | `content/PublicationProjection.prepare`, `answer` | `sfx-api-publication-selection`, `-answer` |
| `HostedAcceptance.Ingress`, `Accept`, `Read`, `Retain` | `acceptance/HostedAcceptance.ingress`, `accept`, `read`, `retain` | `sfx-api-ingress-resolve.v2`, `sfx-api-host-http-request`, `sfx-api-host-acceptance-record` |

They mirror C# branch for branch, with the same codes, member order and JSON bytes. Where the JDK differs, the port
does what .NET does:
- **Regular expressions:** only `\n` ends a line (`UNIX_LINES`).
- **Parsing:** `Guid` and `int` parse as .NET does, and base64 is checked canonically.
- **UTF-8:** decoding is strict where C# is strict.
- **Escaping:** URI components are escaped as `Uri.EscapeDataString` does.
- **The coordinator lock** is a real `flock`, taken by a helper process, because .NET's `FileShare.None` is `flock` on
  Linux and Java's own file locks do not exclude it. So C# and Java request kernels sharing one record directory
  still exclude each other.

Two capability documents embed a provider entry their port resolves. The release build (`tools/build-hosted-release.py`)
gives each a sibling for every other language:
- the ingress binding's `parsers.<language>` beside `parser`;
- the acceptance binding's `recordBinding.providers.<language>` beside `provider`.

A Java kernel resolves only its own entry, and refuses `PROVIDER_LANGUAGE_UNAVAILABLE` when there is none.

What Java cannot do as C# does:
- Java's provider context has no cancellation token. Content continuations end at their 195 s lifetime or their last
  stage, and an interrupt stands in for cancellation during acceptance.
- .NET suspends a process tree before it kills it. Java lists the tree first, then kills it.

## The program helpers

The Java declared programs call host code only where the JDK has no counterpart of a .NET call:
- **`sfx.hosted.json.Json`** writes JSON as C#'s `ToJsonString()` does: `JavaScriptEncoder.Default` escaping and each
  number's original spelling. It also reads JSON as `HostedAcceptance.Parse` does: the same refusals, in the same
  order, at the same depths.
- **`sfx.hosted.estate.ProgramSql`** connects from the connection string the vault releases. It writes a reader's
  values as C#'s interpreter does: SQL NULL as `{}`, a lowercase Guid, .NET date and time forms, and base64 for
  binary. It reads a byte array from base64 as System.Text.Json does.
- **`sfx.hosted.ingress.DotNetUri`** is the part of .NET's `System.Uri` that the ingress parser's program uses.

The programs of `sfx-identity-login` derive Argon2id with BouncyCastle, where C# loads Konscious. Their assembly is
`identity/identity-login.jar`, an empty jar whose manifest names `bcprov-jdk18on-1.87.jar` and `../classes/`. The image
fetches BouncyCastle and checks its SHA-256 (`deploy/Dockerfile`).

## Declaring the estate-read provider (Java provider authority)

```json
"overlayBindings": [
  { "mechanicId": "<the session branch's platform capability>", "providerProfileId": "sfx-sqlserver-read-provider.v1",
    "providerProfileDigest": "sha256:<digest>", "implementationRef": "host:sfx-sqlserver-read-provider" }
],
"declaredProviders": [
  { "providerProfileId": "sfx-sqlserver-read-provider.v1", "language": "java",
    "providerModule": "sfx.hosted.estate.EstateReadProvider", "providerExport": "create", "factory": true,
    "providerAssembly": "<the provider's jar or class directory>" }
]
```

The session branch's port binding configuration:

- `connectionEnvironment`: the environment variable holding a JDBC URL or an ADO.NET connection
  string. An ADO.NET string is converted, so both kernels can share one credential.
- `driverPath`: the mssql-jdbc jar.
- `queryRowLimit` and `requestTimeoutMs`.

The configured binding at the declared-read port must also carry `runnerGraphSource` (rule D13).

## Build and test

```sh
KERNEL=<SDA>/languages/java/target/kernel-classes     # or the installed Java kernel's classes
javac --release 17 -cp "$KERNEL" -d out $(find src tests -name '*.java')
java -ea -cp "$KERNEL:out" sfx.hosted.estate.EstateReadProviderTests tests/reference/normalization.reference.json
```

Each suite is a `main` that exits non-zero on a failure. Their classpath also needs SDA's `JsonDocuments` with source
number tokens (`JsonDocuments.compact(Object, BiConsumer)`):
- `sfx.hosted.content.ContentProjectionTests [python3]`
- `sfx.hosted.acceptance.HostedAcceptanceTests <sfx-api root>`
- `sfx.hosted.estate.ProgramSqlTests`

The estate suite covers normalization, the read protocol and the change runner.

- **C#'s values and digests.** All 49 reference values, a row and a statement digest match.
- **The read protocol, against a scripted estate behind JDBC proxies.** Covered:
  - one explicit transaction per delivery;
  - reuse while the reuse key holds, and a new ground when it changes;
  - two concurrent deliveries on two connections;
  - connection and setup failures, including retry on a fresh connection;
  - disposal of an impersonated connection when the cookie is missing;
  - ADO.NET credentials with quoted semicolons, escaped quotes and surrounding whitespace.
- **The change runner, on SDA's own declared-change fixture.** Covered:
  - a preflight change's statements in C#'s order, its installer call and its receipt;
  - an install that commits;
  - refusals before connecting;
  - a held admission;
  - an installer that returns non-zero, with its guard restored;
  - the installer parameter's JSON.

They do not prove live acceptance, including that the explicit transactions behave as above on a real server. That needs this provider in the hosted image (the mssql-jdbc jar
and the connection credential) and the same delivery run through a C# kernel and a Java kernel
against the estate.

## Trace encoder parity

The Java `encode-chunk` declaration uses brotli4j 1.24.0's one-shot encoder with quality 4,
window 22 and generic mode. The staged host needs a Java kernel with source number tokens in
`JsonDocuments.compact`. The host supplies .NET string escaping for structured event arrays and
passes pre-encoded event text through verbatim. The hosted v2 profile also returns that text
as `nativeEvents` for indexing.

To compare the staged Java provider with the C# resolver's reference outputs, run this from
`providers/hosted/java` with JDK 17. Set `SFX_ROOT` to the image's `/opt/sfx` tree and
`KERNEL_ROOT` to its staged Java kernel directory. The test loads the provider assembly and
the three Brotli JARs through the deployed authority.

```sh
javac --release 17 -cp "$KERNEL_ROOT/languages/java/classes" -d out tests/sfx/hosted/trace/TraceEncoderTests.java
java -cp "$KERNEL_ROOT/languages/java/classes:out" sfx.hosted.trace.TraceEncoderTests \
    "$SFX_ROOT/providers/host-provider-authority.java.json" "$KERNEL_ROOT" tests/reference/trace-encoder.reference.json
```
