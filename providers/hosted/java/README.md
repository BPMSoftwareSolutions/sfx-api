# Java estate-read provider (`sfx-sqlserver-read-provider.v1`)

This module lets SDA's Java kernel read the live estate. It answers the estate's declared reads
exactly as the C# kernel's built-in reads answer them. It is ADR-0016's conforming shape: engine code
on the host, with the database bound as data. SDA's request is
`scenario-driven-architecture/docs/request-java-host-provider-parity.md`.

## What it does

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

## Declaring it (Java provider authority)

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

The suite covers normalization, the read protocol and the change runner.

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
