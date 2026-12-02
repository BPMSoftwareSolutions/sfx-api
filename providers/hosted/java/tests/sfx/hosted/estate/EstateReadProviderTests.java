package sfx.hosted.estate;

import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Proxy;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.SQLException;
import java.sql.Statement;
import java.sql.Types;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.function.Consumer;
import scenario.kernel.adapters.JsonDocuments;
import scenario.kernel.platform.SemanticExecutionGraphScheduler;

/**
 * The estate-read provider against C#'s own outputs and a scripted estate.
 *
 * <p>Values and identities: every case of reference/normalization.reference.json,
 * which reference/csharp-reference produces from the C# kernel's
 * DatabaseReadSession, gives the same canonical text and digest here.
 *
 * <p>Protocol: a scripted estate behind JDBC proxies records every statement. One
 * delivery lifetime is one envelope (ARITHABORT once per connection, then the
 * applock and model pin, the ground read, the reuse row, the model definitions
 * and the impersonation), every read of that lifetime shares it, and the
 * lifetime's release reverts and rolls back. A second delivery reuses the
 * connection and the ground while the reuse key holds.
 *
 * <pre>
 * java -cp &lt;kernel classes&gt;:&lt;provider classes&gt;:&lt;test classes&gt; sfx.hosted.estate.EstateReadProviderTests tests/reference/normalization.reference.json
 * </pre>
 */
public final class EstateReadProviderTests {
    private static int tests;
    private static final List<String> failures = new ArrayList<>();

    private EstateReadProviderTests() {}

    @FunctionalInterface
    private interface Body {
        void run() throws Exception;
    }

    private static void run(String name, Body body) {
        tests++;
        try {
            body.run();
        } catch (Throwable failure) {
            failures.add(name + ": " + failure);
            System.out.println("FAIL " + name + ": " + failure);
        }
    }

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    private static void equal(Object expected, Object actual, String message) {
        if (!Objects.equals(expected, actual)) throw new AssertionError(message + ": expected " + expected + ", got " + actual);
    }

    public static void main(String[] args) throws Exception {
        @SuppressWarnings("unchecked")
        Map<String, Object> reference = (Map<String, Object>) JsonDocuments.parse(Files.readString(Path.of(args[0])));
        values(reference);
        protocol();
        changes();
        System.out.printf("ESTATE READ PROVIDER: tests %d, pass %d, fail %d%n", tests, tests - failures.size(), failures.size());
        if (!failures.isEmpty()) System.exit(1);
    }

    // ------------------------------------------------------------------ values against C#

    @SuppressWarnings("unchecked")
    private static void values(Map<String, Object> reference) {
        Map<String, Object> normalized = (Map<String, Object>) reference.get("normalized");
        Map<String, Object> cases = new LinkedHashMap<>();
        cases.put("null", null);
        cases.put("dbnull", null);
        cases.put("datetime", SqlValues.instant(LocalDateTime.of(2026, 1, 2, 3, 4, 5, 678_999_900)));
        cases.put("date", SqlValues.instant(LocalDate.of(2026, 12, 1).atStartOfDay()));
        cases.put("datetimeoffset", SqlValues.instant(OffsetDateTime.of(2026, 1, 2, 3, 4, 5, 678_000_000, ZoneOffset.ofHours(2))
            .withOffsetSameInstant(ZoneOffset.UTC).toLocalDateTime()));
        cases.put("varbinary", SqlValues.varbinary(new byte[] {0, 1, (byte) 254, (byte) 255}));
        cases.put("decimal-12.50", new BigDecimal("12.50").doubleValue());
        cases.put("decimal-0.1", new BigDecimal("0.1").doubleValue());
        cases.put("decimal-large", new BigDecimal("12345678901234567890.123").doubleValue());
        cases.put("decimal-tiny", new BigDecimal("0.0000001").doubleValue());
        cases.put("decimal-int", new BigDecimal("42").doubleValue());
        cases.put("decimal-1e16", new BigDecimal("10000000000000000").doubleValue());
        cases.put("decimal-neg", new BigDecimal("-0.005").doubleValue());
        cases.put("bit", true);
        cases.put("string", "quote\" backslash\\ newline\n tab\t cr\r bell\u0007 esc\u001b nul\u0000 eé han漢 emoji"
            + new String(Character.toChars(0x1F600)) + " ls" + (char) 0x2028 + " ps" + (char) 0x2029 + " <>&'+");
        cases.put("string-controls", "bs\b ff\f del\u007f nel\u0085 nbsp  repl� lone\ud800 end\u001f bom﻿ zw​");
        cases.put("guid", "0F8FAD5B-D9CB-469F-A165-70867728950E".toLowerCase(java.util.Locale.ROOT));
        cases.put("tinyint", "7");
        cases.put("smallint", "-12");
        cases.put("int", "123456");
        cases.put("bigint", "9007199254740993");
        cases.put("real-0.1", new SqlValues.Real(0.1f));
        cases.put("real-1e20", new SqlValues.Real(1e20f));
        cases.put("real-1.5", new SqlValues.Real(1.5f));
        cases.put("real-123456789", new SqlValues.Real(123456789f));
        cases.put("real-1e8", new SqlValues.Real(1e8f));
        cases.put("real-1e9", new SqlValues.Real(1e9f));
        cases.put("real-1e-5", new SqlValues.Real(1e-5f));
        cases.put("real-0.3333", new SqlValues.Real(1f / 3f));
        cases.put("float-0.1", 0.1);
        cases.put("float-1e15", 1e15);
        cases.put("float-1e14", 1e14);
        cases.put("float-123456789012345", 123456789012345.0);
        cases.put("float-1e-5", 1e-5);
        cases.put("float-1e-4", 1e-4);
        cases.put("float-123.456", 123.456);
        cases.put("float-1e300", 1e300);
        cases.put("float-neg", -2.5);
        cases.put("float-third", 1.0 / 3.0);
        cases.put("float-2^-1074", Double.MIN_VALUE);
        cases.put("float-1e16", 1e16);
        cases.put("float-1e17", 1e17);
        cases.put("float-12345678901234567", 12345678901234567.0);
        cases.put("float-9.5e16", 9.5e16);
        cases.put("float-1.25e-5", 1.25e-5);
        cases.put("float-0.00012", 0.00012);
        cases.put("float-negzero", -0.0);
        cases.put("float-1.7976931348623157e308", Double.MAX_VALUE);
        cases.put("time", SqlValues.timeSpan(LocalTime.of(1, 2, 3, 456_000_000)));
        cases.put("time-whole", SqlValues.timeSpan(LocalTime.of(13, 0)));
        run("every C# reference value is covered", () -> equal(normalized.keySet(), cases.keySet(), "cases"));
        for (Map.Entry<String, Object> entry : cases.entrySet()) {
            run("C# value: " + entry.getKey(), () -> {
                Map<String, Object> expected = (Map<String, Object>) normalized.get(entry.getKey());
                equal(expected.get("stable"), SqlValues.stable(entry.getValue()), "stable");
                equal(expected.get("hash"), SqlValues.hashValue(entry.getValue()), "hash");
            });
        }
        run("C# value: a row's canonical text and digest", () -> {
            Map<String, Object> inner = new LinkedHashMap<>();
            inner.put("y", 2);
            inner.put("x", 1.5);
            List<Object> items = new ArrayList<>();
            items.add(1);
            items.add(null);
            items.add("x");
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("z", "last");
            row.put("a", null);
            row.put("m", items);
            row.put("b", inner);
            Map<String, Object> expected = (Map<String, Object>) reference.get("row");
            equal(expected.get("stable"), SqlValues.stable(row), "stable");
            equal(expected.get("hash"), SqlValues.hashValue(row), "hash");
        });
        run("C# value: a statement's digest", () ->
            equal(reference.get("digestBytes"), SqlValues.digestBytes("SELECT 1".getBytes(StandardCharsets.UTF_8)), "digest"));
        run("a REAL reaches the kernel as the double its float digits name", () ->
            equal(0.1, SqlValues.forKernel(new SqlValues.Real(0.1f)), "kernel value"));
    }

    // ------------------------------------------------------------------ protocol against a scripted estate

    private static void protocol() {
        run("one delivery: one envelope, every read on its pin, the release reverts and rolls back", () -> {
            Estate estate = new Estate();
            EstateReadProvider.connector(configuration -> estate.connect());
            Lifetime lifetime = new Lifetime();
            Map<String, Object> answered = read(lifetime, "capability-authority", Map.of("capabilityId", "c"), null);
            read(lifetime, "capability-authority", Map.of("capabilityId", "d"), null);
            equal(List.of(
                "connect", "SET ARITHABORT ON;", "begin",
                "applock", "pin", "ground", "reuse", "definitions", "impersonate",
                "read:SELECT capability", "read:SELECT capability"), estate.log, "statements");
            equal("sha256:" + "a".repeat(64), answered.get("snapshotId"), "snapshotId");
            equal("sha256:" + "b".repeat(64), answered.get("projectionDigest"), "projectionDigest");
            equal(estate.viewDigest(), answered.get("viewDefinitionDigest"), "the model definitions' digest");
            equal(SqlValues.digestBytes("SELECT capability".getBytes(StandardCharsets.UTF_8)), answered.get("queryDigest"), "queryDigest");
            equal(SqlValues.hashValue(Map.of("capabilityId", "c")), answered.get("inputDigest"), "inputDigest");
            equal(2, answered.get("rowLimit"), "the request's row limit");
            equal(true, answered.get("truncated"), "three rows past a limit of two");
            equal("READ_QUERY_TRUNCATED", answered.get("disposition"), "disposition");
            equal(List.of(2, 0), answered.get("rowCounts"), "rowCounts");
            List<?> rows = (List<?>) ((List<?>) answered.get("recordsets")).get(0);
            Map<?, ?> first = (Map<?, ?>) rows.get(0);
            equal("7", first.get("id"), "an int is its decimal text");
            equal(12.5, first.get("amount"), "a decimal is a double");
            equal(0.1, first.get("ratio"), "a real is its float digits");
            equal("0f8fad5b-d9cb-469f-a165-70867728950e", first.get("guid"), "a uniqueidentifier is lower case");
            equal("2026-01-02T03:04:05.678Z", first.get("at"), "a datetime is UTC to the millisecond");
            equal(Map.of("sqlType", "varbinary", "base64", "AAH+/w=="), first.get("bytes"), "a varbinary");
            check(!first.containsKey("missing") || first.get("missing") == null, "a null stays null");
            List<Object> limited = new ArrayList<>();
            List<Object> expectedRows = new ArrayList<>();
            for (Object row : rows) expectedRows.add(row);
            limited.add(estate.normalizedRows(2));
            limited.add(List.of());
            equal(SqlValues.hashValue(limited), answered.get("resultObjectDigest"), "resultObjectDigest");
            lifetime.end();
            equal(List.of("revert", "rollback"), estate.log.subList(estate.log.size() - 2, estate.log.size()), "the release");
        });

        run("a second delivery reuses the connection and the ground while the reuse key holds", () -> {
            Estate estate = new Estate();
            EstateReadProvider.connector(configuration -> estate.connect());
            Lifetime first = new Lifetime();
            read(first, "capability-authority", Map.of("capabilityId", "c"), null);
            first.end();
            estate.log.clear();
            Lifetime second = new Lifetime();
            read(second, "capability-authority", Map.of("capabilityId", "c"), null);
            second.end();
            equal(List.of("begin", "applock", "pin", "reuse", "impersonate", "read:SELECT capability", "revert", "rollback"),
                estate.log, "no connect, no ground read, no definitions");
            estate.log.clear();
            estate.reuseKey = "k2";
            Lifetime third = new Lifetime();
            read(third, "capability-authority", Map.of("capabilityId", "c"), null);
            third.end();
            equal(List.of("begin", "applock", "pin", "reuse", "ground", "definitions", "impersonate", "read:SELECT capability",
                "revert", "rollback"), estate.log, "a changed reuse key reads the ground again");
        });

        run("two deliveries at once hold two connections", () -> {
            Estate estate = new Estate();
            EstateReadProvider.connector(configuration -> estate.connect());
            Lifetime one = new Lifetime();
            Lifetime two = new Lifetime();
            read(one, "capability-authority", Map.of("capabilityId", "c"), null);
            read(two, "capability-authority", Map.of("capabilityId", "c"), null);
            equal(2, estate.connections, "connections");
            one.end();
            two.end();
        });

        run("the declared reads' refusals are C#'s", () -> {
            Estate estate = new Estate();
            EstateReadProvider.connector(configuration -> estate.connect());
            Lifetime lifetime = new Lifetime();
            refused("DATA_ACCESS_READ_NOT_DECLARED:undeclared", () -> read(lifetime, "undeclared", null, null));
            refused("DATA_ACCESS_SOURCE_KIND_NOT_RESOLVED:json:json-read", () -> read(lifetime, "json-read", null, null));
            refused("DATABASE_READ_SESSION_MEMORY_ONLY", () -> read(lifetime, "capability-authority", null, Map.of("retainObjects", true)));
            refused("INVALID_QUERY_ROW_LIMIT", () -> read(lifetime, "capability-authority", null, Map.of("rowLimit", 0)));
            refused("DATA_ACCESS_RESULT_MAPPING_MISMATCH:mapped:3", () -> read(lifetime, "mapped", null, null));
            lifetime.end();
        });

        run("an impersonation without a cookie cannot begin an envelope, and the envelope rolls back", () -> {
            Estate estate = new Estate();
            estate.cookie = null;
            EstateReadProvider.connector(configuration -> estate.connect());
            Lifetime lifetime = new Lifetime();
            refused("SESSION_POLICY_IMPERSONATION_NOT_REVERTIBLE", () -> read(lifetime, "capability-authority", null, null));
            equal("rollback", estate.log.get(estate.log.size() - 1), "rolled back");
            equal(1, estate.closed, "uncertain session discarded");
            estate.cookie = new byte[] {1};
            Lifetime next = new Lifetime();
            read(next, "capability-authority", null, null);
            next.end();
            equal(2, estate.connections, "next delivery opened a new physical connection");
        });

        run("connection and setup failures release the delivery and its JDBC connection", () -> {
            Estate estate = new Estate();
            Lifetime lifetime = new Lifetime();
            var field = EstateReadProvider.class.getDeclaredField("ENVELOPES");
            field.setAccessible(true);
            Map<?, ?> held = (Map<?, ?>) field.get(null);
            EstateReadProvider.connector(config -> { throw new SQLException("offline"); });
            refused("DATABASE_CONNECTION_FAILED:SQLException", () -> read(lifetime, "capability-authority", null, null));
            check(!held.containsKey(lifetime), "connect failure detached");
            EstateReadProvider.connector(config -> estate.connect());
            estate.failSetup = true;
            refused("setup failure", () -> read(lifetime, "capability-authority", null, null));
            equal(1, estate.closed, "setup failure closed the physical connection");
            check(!held.containsKey(lifetime), "setup failure detached");
            estate.failSetup = false;
            read(lifetime, "capability-authority", null, null);
            lifetime.end();
            equal(2, estate.connections, "retry used a fresh connection");
        });
        run("a provider with no delivery lifetime refuses", () -> {
            EstateReadProvider.connector(configuration -> new Estate().connect());
            refused("ESTATE_READ_DELIVERY_LIFETIME_MISSING", () -> EstateReadProvider.create(Map.of())
                .execute(Map.of("readId", "capability-authority"), graph()));
        });

        run("an ADO.NET connection string becomes a JDBC URL and driver properties", () -> {
            java.util.Properties properties = new java.util.Properties();
            String url = EstateReadProvider.jdbcUrl(
                "Server=tcp:estate.example,1433;Initial Catalog=sfx;User ID=reader;Password=p;Encrypt=True;TrustServerCertificate=False",
                properties);
            equal("jdbc:sqlserver://estate.example:1433", url, "url");
            equal("sfx", properties.getProperty("databaseName"), "database");
            equal("reader", properties.getProperty("user"), "user");
            equal("True", properties.getProperty("encrypt"), "encrypt");
            EstateReadProvider.jdbcUrl("Server=local;Password=\" a;\"\"b= \";Initial Catalog='s;f''x';", properties);
            equal(" a;\"b= ", properties.getProperty("password"), "quoted password");
            equal("s;f'x", properties.getProperty("databaseName"), "quoted database");
            refused("INVALID_OR_MISSING_SQL_CONNECTION_CONFIGURATION",
                () -> EstateReadProvider.jdbcUrl("Server=local;Password='unfinished", properties));
        });
        EstateReadProvider.connector(null);
    }

    // ------------------------------------------------------------------ the declared-change runner (H3) against a scripted estate

    // SDA's declared-change conformance authority and envelope (DeclaredChangeConformanceSuite.java at c7e5ccf).
    private static final String CHANGE_AUTHORITY = """
        {
          "authorityId": "fixture-authority",
          "reads": [
            {"readId": "provider-admission", "sourceKind": "tsql", "classification": "observation", "statement": "SELECT 1"}
          ],
          "guardSuspensions": [
            {
              "guardSetId": "model-write-guards",
              "guards": [{"schema": "model", "table": "provider", "trigger": "guard_provider"}],
              "description": "fixture"
            }
          ],
          "changeContracts": {
            "provider-binding-change.v1": {
              "type": "object",
              "required": ["contractId", "providerId", "capabilityId", "preflight"],
              "additionalProperties": true,
              "properties": {
                "contractId": {"const": "provider-binding-change.v1"},
                "providerId": {"type": "string", "minLength": 1},
                "capabilityId": {"type": "string", "minLength": 1},
                "preflight": {"type": "object"}
              }
            },
            "provider-binding-admission.v1": {
              "type": "object",
              "required": ["providerId", "capabilityId"],
              "additionalProperties": true,
              "properties": {
                "providerId": {"type": "string", "minLength": 1},
                "capabilityId": {"type": "string", "minLength": 1}
              }
            },
            "provider-change-installed.v1": {
              "type": "array",
              "items": {
                "type": "array",
                "items": {"type": "object", "required": ["disposition"], "properties": {"disposition": {"const": "INSTALLED"}}}
              }
            },
            "provider-binding-admission-result.v1": {
              "type": "array",
              "items": {
                "type": "array",
                "items": {"type": "object", "required": ["disposition"], "properties": {"disposition": {"const": "ADMITTED"}}}
              }
            }
          },
          "changeOperations": [
            {
              "changeId": "install-provider-binding-change",
              "sourceKind": "tsql",
              "classification": "effect",
              "operation": {"kind": "procedure", "name": "model.install_provider_binding_change"},
              "parameters": [
                {"name": "document", "contract": "provider-binding-change.v1", "binding": "parameter", "encoding": "json"}
              ],
              "resultContract": "provider-change-installed.v1",
              "scope": {"transaction": "required", "isolation": "serializable"},
              "preconditions": [{"declaredGuardSuspension": "model-write-guards", "restoreRequired": true}]
            }
          ],
          "changeKinds": [
            {
              "changeKind": "provider-binding",
              "payloadContract": "provider-binding-change.v1",
              "admissionId": "provider-binding-admission",
              "install": {"changeId": "install-provider-binding-change", "parameterName": "document"},
              "verification": {
                "kind": "capability-invocation",
                "capabilityPath": "capabilityId",
                "inputPath": "preflight.input",
                "expectedPath": "preflight.expected",
                "dispositionPath": "route.resolvedDisposition"
              }
            }
          ],
          "changeAdmissions": [
            {
              "admissionId": "provider-binding-admission",
              "lifecycle": "ADMITTED",
              "changeKind": "provider-binding",
              "payloadContract": "provider-binding-change.v1",
              "payloadAdmissionContract": "provider-binding-admission.v1",
              "changeId": "install-provider-binding-change",
              "parameterName": "document",
              "readId": "provider-admission",
              "resultContract": "provider-binding-admission-result.v1",
              "privileges": {
                "executeProcedure": {"sourceKind": "tsql", "name": "model.install_provider_binding_change"},
                "suspendGuardSets": ["model-write-guards"]
              }
            }
          ]
        }
        """;

    private static final String CHANGE = """
        {
          "contractId": "declared-change.v1",
          "changeKind": "provider-binding",
          "payload": {
            "contractId": "provider-binding-change.v1",
            "providerId": "fixture/provider",
            "capabilityId": "fixture-capability",
            "route": {"resolvedDisposition": "RESOLVED"},
            "preflight": {"input": {"value": "O'Brien'; COMMIT; -- 雪"}, "expected": {"disposition": "RESOLVED"}}
          }
        }
        """;

    private static void changes() {
        run("a preflight change runs as C#'s runner runs it, on its own serializable transaction, and rolls back", () -> {
            Estate estate = changeEstate();
            Map<String, Object> receipt = ChangeRunner.execute(changeConfiguration("preflight"), change());
            equal(List.of("connect", "begin-serializable", "applock", "pin", "ground", "admission", "scope", "guard",
                "DISABLE TRIGGER [model].[guard_provider] ON [model].[provider];", "install", "scope", "guard",
                "ENABLE TRIGGER [model].[guard_provider] ON [model].[provider];", "guard", "rollback"), estate.log, "statements");
            equal("EXEC @return_value=[model].[install_provider_binding_change] @document=@document;", estate.installCall, "the installer call");
            equal("@return_value int OUTPUT,@document nvarchar(max)", estate.installDeclarations, "its declarations");
            equal(ChangeRunner.json(change().get("payload")), estate.installed, "its one parameter is the payload as JSON text");
            check(estate.installed.contains("O'Brien'; COMMIT; -- 雪"), "the payload's text reaches the installer as a value");
            equal(List.of("contractId", "changeId", "changeKind", "authorityDigest", "parametersDigest", "modelId", "mode",
                "disposition", "guardsRestored", "before", "result"), List.copyOf(receipt.keySet()), "C#'s receipt members");
            equal("declared-change-receipt.v1", receipt.get("contractId"), "contractId");
            equal("install-provider-binding-change", receipt.get("changeId"), "changeId");
            equal("provider-binding", receipt.get("changeKind"), "changeKind");
            equal("42", receipt.get("modelId"), "the pinned model as text");
            equal("preflight", receipt.get("mode"), "mode");
            equal("ROLLED_BACK", receipt.get("disposition"), "disposition");
            equal(1, receipt.get("guardsRestored"), "guards restored");
            equal("ADMITTED", ((Map<?, ?>) receipt.get("before")).get("disposition"), "the admitted before-state");
            equal(List.of(List.of(Map.of("disposition", "INSTALLED"))), receipt.get("result"), "the installer's recordsets");
            check(String.valueOf(receipt.get("authorityDigest")).startsWith("sha256:"), "authorityDigest");
            check(String.valueOf(receipt.get("parametersDigest")).startsWith("sha256:"), "parametersDigest");
            check(!estate.guardDisabled, "the guard is enabled again");
        });

        run("an install commits and is not rolled back", () -> {
            Estate estate = changeEstate();
            Map<String, Object> receipt = ChangeRunner.execute(changeConfiguration("install"), change());
            equal("COMMITTED", receipt.get("disposition"), "disposition");
            equal("commit", estate.log.get(estate.log.size() - 1), "committed last");
            check(!estate.log.contains("rollback"), "no rollback after the commit");
        });

        run("a change with no valid mode or envelope is refused before it connects", () -> {
            Estate estate = changeEstate();
            refused("DECLARED_CHANGE_RUNNER_MODE_INVALID", () -> ChangeRunner.execute(changeConfiguration("apply"), change()));
            Map<String, Object> extra = new LinkedHashMap<>(change());
            extra.put("unexpected", true);
            refused("DECLARED_CHANGE_ENVELOPE_INVALID", () -> ChangeRunner.execute(changeConfiguration("preflight"), extra));
            Map<String, Object> grants = new LinkedHashMap<>(change());
            grants.put("grantExecuteOn", List.of("model.ok", "not a name"));
            refused("DECLARED_CHANGE_GRANT_TARGET_INVALID:provider-binding",
                () -> ChangeRunner.execute(changeConfiguration("preflight"), grants));
            equal(0, estate.connections, "no connection");
        });

        run("a held admission installs nothing and rolls back", () -> {
            Estate estate = changeEstate();
            estate.admission = "HELD";
            refused("DECLARED_CHANGE_ADMISSION_HELD:provider-binding:NOT_READY",
                () -> ChangeRunner.execute(changeConfiguration("preflight"), change()));
            check(!estate.log.contains("install"), "nothing installed");
            equal("rollback", estate.log.get(estate.log.size() - 1), "rolled back");
        });

        run("an installer that returns non-zero is rejected, its guard restored and the change rolled back", () -> {
            Estate estate = changeEstate();
            estate.installerReturn = 1;
            refused("DECLARED_CHANGE_RESULT_REJECTED:install-provider-binding-change",
                () -> ChangeRunner.execute(changeConfiguration("install"), change()));
            check(estate.log.contains("ENABLE TRIGGER [model].[guard_provider] ON [model].[provider];"), "the guard re-enabled");
            check(!estate.log.contains("commit"), "not committed");
            equal("rollback", estate.log.get(estate.log.size() - 1), "rolled back");
        });

        run("an installer parameter is JSON text with its members in order and C#'s relaxed escaping", () ->
            equal("{\"b\":[1,true,null],\"a\":\"<>&'\u96ea\\n\",\"c\":{}}",
                ChangeRunner.json(JsonDocuments.parse("{\"b\":[1,true,null],\"a\":\"<>&'\u96ea\\n\",\"c\":{}}")), "json"));
        EstateReadProvider.connector(null);
    }

    private static Estate changeEstate() {
        Estate estate = new Estate();
        estate.authority = CHANGE_AUTHORITY;
        EstateReadProvider.connector(configuration -> estate.connect());
        return estate;
    }

    private static Map<String, Object> changeConfiguration(String mode) {
        return Map.of("mode", mode, "connectionEnvironment", "SFX_ESTATE_TEST", "requestTimeoutMs", 30000);
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> change() {
        return (Map<String, Object>) JsonDocuments.parse(CHANGE);
    }

    private static Map<String, Object> read(Lifetime lifetime, String readId, Object input, Map<String, Object> options) throws Exception {
        Map<String, Object> request = new LinkedHashMap<>();
        request.put("readId", readId);
        if (input != null) request.put("input", input);
        request.put("options", options == null ? Map.of("rowLimit", 2) : options);
        Map<String, Object> context = new LinkedHashMap<>();
        context.put(EstateReadProvider.LIFETIME, lifetime);
        @SuppressWarnings("unchecked")
        Map<String, Object> answered = (Map<String, Object>) EstateReadProvider.create(context).execute(request, graph()).outcomeValue();
        return answered;
    }

    private static SemanticExecutionGraphScheduler.ExecutionContext graph() {
        Map<String, Object> configuration = Map.of("binding", Map.of("configuration",
            Map.of("connectionEnvironment", "SFX_ESTATE_TEST", "queryRowLimit", 1000, "requestTimeoutMs", 30000)));
        return new SemanticExecutionGraphScheduler.ExecutionContext("graph", "cell", "cell:1", "root", "sfx-sqlserver-read-provider.v1",
            configuration, null, null, null);
    }

    private static void refused(String expected, Body body) {
        try {
            body.run();
        } catch (Exception refusal) {
            equal(expected, refusal.getMessage(), "refusal");
            return;
        }
        throw new AssertionError("expected " + expected);
    }

    /** A delivery lifetime as the kernel hands it: releases run once, last first. */
    private static final class Lifetime implements Consumer<AutoCloseable> {
        private final List<AutoCloseable> releases = new ArrayList<>();

        @Override
        public void accept(AutoCloseable release) {
            releases.add(release);
        }

        void end() throws Exception {
            for (int index = releases.size() - 1; index >= 0; index--) releases.get(index).close();
            releases.clear();
        }
    }

    // ------------------------------------------------------------------ the scripted estate

    /** One column of a scripted row: its label, JDBC type, SQL type name and driver value. */
    private record Column(String label, int type, String typeName, Object value) {}

    private static final class Estate {
        final List<String> log = new ArrayList<>();
        int connections;
        int closed;
        boolean failSetup;
        String reuseKey = "k1";
        byte[] cookie = {9, 9, 9};
        String admission = "ADMITTED";
        boolean guardDisabled;
        int installerReturn;
        String installCall;
        String installDeclarations;
        String installed;
        String authority = "{\"reads\":["
            + "{\"readId\":\"reuse-generation\",\"sourceKind\":\"tsql\",\"statement\":\"SELECT reuse\"},"
            + "{\"readId\":\"capability-authority\",\"sourceKind\":\"tsql\",\"statement\":\"SELECT capability\"},"
            + "{\"readId\":\"json-read\",\"sourceKind\":\"json\",\"statement\":\"x\"},"
            + "{\"readId\":\"mapped\",\"sourceKind\":\"tsql\",\"statement\":\"SELECT capability\",\"resultMapping\":{\"recordsets\":[{\"index\":3}]}}],"
            + "\"sessionPolicy\":{\"modelDefinitions\":{\"statement\":\"SELECT definitions\"},"
            + "\"impersonation\":{\"statement\":\"EXECUTE AS USER='reader' WITH COOKIE INTO @c; SELECT @c AS cookie;\"}}}";

        String viewDigest() {
            List<Object> definitions = new ArrayList<>();
            Map<String, Object> definition = new LinkedHashMap<>();
            definition.put("object_name", "analysis.v_view");
            definition.put("type", "V ");
            definition.put("definition", "CREATE VIEW analysis.v_view AS SELECT 1 AS \"one\"");
            definitions.add(definition);
            return SqlValues.digestBytes(SqlValues.stable(definitions).getBytes(StandardCharsets.UTF_8));
        }

        List<Map<String, Object>> normalizedRows(int limit) {
            List<Map<String, Object>> rows = new ArrayList<>();
            for (int index = 0; index < limit; index++) {
                Map<String, Object> row = new LinkedHashMap<>();
                row.put("id", Integer.toString(7 + index));
                row.put("amount", 12.5);
                row.put("ratio", new SqlValues.Real(0.1f));
                row.put("guid", "0f8fad5b-d9cb-469f-a165-70867728950e");
                row.put("at", "2026-01-02T03:04:05.678Z");
                row.put("bytes", SqlValues.varbinary(new byte[] {0, 1, (byte) 254, (byte) 255}));
                row.put("missing", null);
                rows.add(row);
            }
            return rows;
        }

        Connection connect() {
            connections++;
            log.add("connect");
            return proxy(Connection.class, (self, method, args) -> switch (method.getName()) {
                case "createStatement" -> statement(null);
                case "prepareStatement" -> statement((String) args[0]);
                case "prepareCall" -> statement((String) args[0]);
                case "setAutoCommit" -> {
                    log.add("autoCommit:" + args[0]);
                    yield null;
                }
                case "rollback" -> {
                    log.add("rollback");
                    yield null;
                }
                case "isClosed" -> false;
                case "close" -> { closed++; yield null; }
                default -> throw new UnsupportedOperationException(method.getName());
            });
        }

        private Statement statement(String prepared) {
            Map<Integer, Object> parameters = new LinkedHashMap<>();
            List<List<List<Column>>> results = new ArrayList<>();
            int[] cursor = {0};
            Class<?> type = prepared == null ? Statement.class
                : prepared.startsWith("{call") ? java.sql.CallableStatement.class : PreparedStatement.class;
            return (Statement) proxy(type, (self, method, args) -> switch (method.getName()) {
                case "setQueryTimeout", "close" -> null;
                case "setNString", "setString", "setLong", "setBytes" -> {
                    parameters.put((Integer) args[0], args[1]);
                    yield null;
                }
                case "setNull" -> {
                    parameters.put((Integer) args[0], null);
                    yield null;
                }
                case "execute" -> {
                    results.clear();
                    cursor[0] = 0;
                    results.addAll(answer(prepared != null ? prepared : (String) args[0], parameters));
                    yield !results.isEmpty();
                }
                case "executeQuery" -> {
                    List<List<List<Column>>> answered = answer((String) args[0], parameters);
                    yield resultSet(answered.get(0));
                }
                case "getResultSet" -> resultSet(results.get(cursor[0]));
                case "getMoreResults" -> {
                    cursor[0]++;
                    yield cursor[0] < results.size();
                }
                case "getUpdateCount" -> -1;
                case "registerOutParameter" -> null;
                case "getInt" -> installerReturn;
                case "wasNull" -> false;
                default -> throw new UnsupportedOperationException(method.getName());
            });
        }

        /** The estate's answer to one statement: its result sets, each a list of rows. */
        private List<List<List<Column>>> answer(String statement, Map<Integer, Object> parameters) throws SQLException {
            if (statement.equals(EstateConnection.BEGIN)) {
                log.add("begin");
                return List.of();
            }
            if (statement.equals(EstateConnection.BEGIN_SERIALIZABLE)) {
                log.add("begin-serializable");
                return List.of();
            }
            if (statement.equals(EstateConnection.ROLLBACK)) {
                log.add("rollback");
                return List.of();
            }
            if (statement.equals(EstateConnection.COMMIT)) {
                log.add("commit");
                return List.of();
            }
            if (statement.equals(ChangeRunner.SCOPE)) {
                log.add("scope");
                return List.of(List.of(List.of(new Column("transaction_count", Types.INTEGER, "int", 1),
                    new Column("transaction_state", Types.SMALLINT, "smallint", 1),
                    new Column("isolation_level", Types.SMALLINT, "smallint", 4))));
            }
            if (statement.equals(ChangeRunner.GUARD_CALL)) {
                log.add("guard");
                equal(ChangeRunner.GUARD, parameters.get(1), "the guard statement");
                equal(List.of("model", "provider", "guard_provider"), List.of(parameters.get(2), parameters.get(3), parameters.get(4)),
                    "the guard's schema, table and trigger");
                return List.of(List.of(List.of(new Column("object_id", Types.INTEGER, "int", 101),
                    new Column("parent_id", Types.INTEGER, "int", 100),
                    new Column("is_disabled", Types.BIT, "bit", guardDisabled),
                    new Column("definition_digest", Types.VARCHAR, "varchar", "AB".repeat(32)))));
            }
            if (statement.startsWith("DISABLE TRIGGER ") || statement.startsWith("ENABLE TRIGGER ")) {
                log.add(statement);
                guardDisabled = statement.startsWith("DISABLE");
                return List.of();
            }
            if (statement.equals(String.format(ChangeRunner.INSTALLER_CALL, ", ?"))) {
                log.add("install");
                installCall = (String) parameters.get(1);
                installDeclarations = (String) parameters.get(2);
                installed = (String) parameters.get(4);
                return List.of(List.of(List.of(new Column("disposition", Types.NVARCHAR, "nvarchar", "INSTALLED"))));
            }
            if (statement.equals(EstateConnection.SESSION_SETUP)) {
                if (failSetup) throw new SQLException("setup failure");
                log.add(statement);
                return List.of();
            }
            if (statement.equals(EstateConnection.PIN_APPLOCK)) {
                log.add("applock");
                return List.of();
            }
            if (statement.equals(EstateConnection.PIN_MODEL)) {
                log.add("pin");
                return List.of(List.of(List.of(new Column("estate_model_pk", Types.BIGINT, "bigint", 42L),
                    new Column("snapshot_id", Types.VARCHAR, "varchar", "sha256:" + "a".repeat(64)),
                    new Column("projection_id", Types.VARCHAR, "varchar", "sha256:" + "b".repeat(64)))));
            }
            if (statement.equals("SELECT definitions")) {
                log.add("definitions");
                return List.of(List.of(List.of(new Column("object_name", Types.NVARCHAR, "nvarchar", "analysis.v_view"),
                    new Column("type", Types.CHAR, "char", "V "),
                    new Column("definition", Types.NVARCHAR, "nvarchar", "CREATE VIEW analysis.v_view AS SELECT 1 AS \"one\""))));
            }
            if (statement.startsWith("EXECUTE AS")) {
                log.add("impersonate");
                return List.of(List.of(List.of(new Column("cookie", Types.VARBINARY, "varbinary", cookie))));
            }
            if (statement.equals(EstateConnection.REVERT)) {
                log.add("revert");
                check(java.util.Arrays.equals(cookie, (byte[]) parameters.get(1)), "reverted with the cookie");
                return List.of();
            }
            if (statement.equals(EstateConnection.PINNED_CALL)) {
                String declared = (String) parameters.get(1);
                equal(42L, parameters.get(3), "@estate_model_pk");
                if (declared.equals(EstateConnection.GROUND_READ)) {
                    log.add("ground");
                    byte[] bytes = authority.getBytes(StandardCharsets.UTF_8);
                    String digest = sha256(bytes);
                    return List.of(List.of(List.of(new Column("byte_length", Types.BIGINT, "bigint", (long) bytes.length),
                        new Column("content_digest", Types.VARCHAR, "varchar", digest),
                        new Column("content_bytes", Types.VARBINARY, "varbinary", bytes))));
                }
                if (declared.equals("SELECT 1")) {
                    log.add("admission");
                    check(parameters.get(6) == null, "a change pins no view definitions");
                    return List.of(List.of(List.of(new Column("disposition", Types.NVARCHAR, "nvarchar", admission),
                        new Column("reason", Types.NVARCHAR, "nvarchar", admission.equals("ADMITTED") ? null : "NOT_READY"),
                        new Column("providerId", Types.NVARCHAR, "nvarchar", "fixture/provider"),
                        new Column("capabilityId", Types.NVARCHAR, "nvarchar", "fixture-capability"))));
                }
                if (declared.equals("SELECT reuse")) {
                    log.add("reuse");
                    return List.of(List.of(List.of(new Column("reuse_key", Types.VARCHAR, "varchar", reuseKey),
                        new Column("declaration_generation", Types.INTEGER, "int", 3))));
                }
                if (declared.equals("SELECT capability")) {
                    log.add("read:" + declared);
                    check(parameters.get(6) instanceof String, "@view_definition_digest is pinned");
                    List<List<Column>> rows = new ArrayList<>();
                    for (int index = 0; index < 3; index++) {
                        rows.add(List.of(
                            new Column("id", Types.INTEGER, "int", 7 + index),
                            new Column("amount", Types.DECIMAL, "decimal", new BigDecimal("12.50")),
                            new Column("ratio", Types.REAL, "real", 0.1f),
                            new Column("guid", Types.CHAR, "uniqueidentifier", "0F8FAD5B-D9CB-469F-A165-70867728950E"),
                            new Column("at", Types.TIMESTAMP, "datetime2", LocalDateTime.of(2026, 1, 2, 3, 4, 5, 678_999_900)),
                            new Column("bytes", Types.VARBINARY, "varbinary", new byte[] {0, 1, (byte) 254, (byte) 255}),
                            new Column("missing", Types.NVARCHAR, "nvarchar", null)));
                    }
                    return List.of(rows, List.of());
                }
            }
            throw new IllegalStateException("UNSCRIPTED:" + statement);
        }

        private ResultSet resultSet(List<List<Column>> rows) {
            int[] row = {-1};
            Object[] last = {null};
            ResultSetMetaData metadata = proxy(ResultSetMetaData.class, (self, method, args) -> {
                List<Column> shape = rows.isEmpty() ? List.of() : rows.get(0);
                return switch (method.getName()) {
                    case "getColumnCount" -> shape.size();
                    case "getColumnLabel" -> shape.get((Integer) args[0] - 1).label();
                    case "getColumnType" -> shape.get((Integer) args[0] - 1).type();
                    case "getColumnTypeName" -> shape.get((Integer) args[0] - 1).typeName();
                    default -> throw new UnsupportedOperationException(method.getName());
                };
            });
            return proxy(ResultSet.class, (self, method, args) -> {
                switch (method.getName()) {
                    case "next":
                        row[0]++;
                        return row[0] < rows.size();
                    case "getMetaData":
                        return metadata;
                    case "close":
                        return null;
                    case "wasNull":
                        return last[0] == null;
                    case "findColumn": {
                        List<Column> columns = rows.get(row[0]);
                        for (int index = 0; index < columns.size(); index++) {
                            if (columns.get(index).label().equals(args[0])) return index + 1;
                        }
                        throw new SQLException("no column " + args[0]);
                    }
                    default:
                        break;
                }
                Object value = rows.get(row[0]).get((Integer) args[0] - 1).value();
                last[0] = value;
                return switch (method.getName()) {
                    case "getLong" -> value == null ? 0L : ((Number) value).longValue();
                    case "getInt" -> value == null ? 0 : ((Number) value).intValue();
                    case "getString" -> value == null ? null : value.toString();
                    case "getBoolean" -> value != null && (Boolean) value;
                    case "getBigDecimal" -> value;
                    case "getFloat" -> value == null ? 0f : ((Number) value).floatValue();
                    case "getDouble" -> value == null ? 0d : ((Number) value).doubleValue();
                    case "getBytes", "getObject" -> value;
                    default -> throw new UnsupportedOperationException(method.getName());
                };
            });
        }
    }

    private static String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (java.security.NoSuchAlgorithmException missing) {
            throw new IllegalStateException(missing);
        }
    }

    @SuppressWarnings("unchecked")
    private static <T> T proxy(Class<T> type, InvocationHandler handler) {
        return (T) Proxy.newProxyInstance(EstateReadProviderTests.class.getClassLoader(), new Class<?>[] {type}, handler);
    }

    static {
        // Base64 is referenced so the scripted estate's encoding matches the provider's.
        Base64.getEncoder();
    }
}
