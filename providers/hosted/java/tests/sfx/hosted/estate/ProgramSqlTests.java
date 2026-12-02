package sfx.hosted.estate;

import java.lang.reflect.Proxy;
import java.math.BigDecimal;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/**
 * ProgramSql against what C# writes. Every expected text below is what .NET 10 printed for the value SqlDataReader
 * returns for that SQL type, through the interpreter's ToNode (JsonSerializer.SerializeToNode), and for byte[]
 * conversion through JsonSerializer.Deserialize&lt;byte[]&gt;.
 *
 * <pre>
 * java -cp &lt;kernel classes&gt;:&lt;provider classes&gt;:&lt;test classes&gt; sfx.hosted.estate.ProgramSqlTests
 * </pre>
 */
public final class ProgramSqlTests {
    private static int tests;
    private static final List<String> failures = new ArrayList<>();

    private ProgramSqlTests() {}

    private record Column(String name, String type, Object value) {}

    public static void main(String[] args) throws Exception {
        Object[][] cases = {
            {"uniqueidentifier", "6F9619FF-8B86-D011-B42D-00C04FC964FF", "6f9619ff-8b86-d011-b42d-00c04fc964ff"},
            {"datetime2", LocalDateTime.of(2026, 12, 2, 10, 5, 7), "2026-12-02T10:05:07"},
            {"datetime2", LocalDateTime.of(2026, 12, 2, 10, 5, 7, 100), "2026-12-02T10:05:07.0000001"},
            {"datetime", LocalDateTime.of(2026, 12, 2, 10, 5, 7, 120_000_000), "2026-12-02T10:05:07.12"},
            {"date", LocalDate.of(2026, 12, 2), "2026-12-02T00:00:00"},
            {"datetimeoffset", OffsetDateTime.of(2026, 12, 2, 10, 5, 7, 0, ZoneOffset.UTC), "2026-12-02T10:05:07+00:00"},
            {"datetimeoffset", OffsetDateTime.of(2026, 12, 2, 10, 5, 7, 120_000_000, ZoneOffset.ofHoursMinutes(5, 30)),
                "2026-12-02T10:05:07.12+05:30"},
            {"time", LocalTime.of(1, 2, 3), "01:02:03"},
            {"time", LocalTime.of(1, 2, 3, 500_000_000), "01:02:03.5000000"},
            {"decimal", new BigDecimal("12.50"), new BigDecimal("12.50")},
            {"bit", Boolean.TRUE, Boolean.TRUE},
            {"int", 7, 7L},
            {"bigint", 9_000_000_000L, 9_000_000_000L},
            {"varbinary", new byte[] {1, 2, (byte) 255}, "AQL/"},
            {"nvarchar", "AUTHENTICATED", "AUTHENTICATED"},
            {"nvarchar", null, Map.of()},
            {"uniqueidentifier", null, Map.of()},
        };
        for (Object[] c : cases) {
            String type = (String) c[0];
            run(type + " " + c[1] + " is written as C# writes it", () -> {
                ResultSet rows = rows(new Column("Value", type, c[1]));
                Object written = ProgramSql.value(rows, "value");
                check(Objects.equals(written, c[2]) || (written instanceof BigDecimal a && a.equals(c[2])),
                    "expected " + c[2] + ", got " + written);
            });
        }
        run("an unsupported type is refused, not guessed", () -> {
            try {
                ProgramSql.value(rows(new Column("v", "sql_variant", "x")), "v");
                check(false, "sql_variant accepted");
            } catch (IllegalStateException refused) {
                check(refused.getMessage().equals("PROGRAM_SQL_TYPE_UNSUPPORTED:sql_variant"), refused.getMessage());
            }
        });
        run("bytes pass through, and base64 is read as System.Text.Json reads it", () -> {
            byte[] raw = {1, 2, 3};
            check(ProgramSql.bytes(raw) == raw, "bytes copied");
            check(Arrays.equals(ProgramSql.bytes("AQI="), new byte[] {1, 2}), "padded base64");
            check(Arrays.equals(ProgramSql.bytes("AQ I="), new byte[] {1, 2}), "whitespace is skipped, as .NET skips it");
            for (Object refused : new Object[] {"AQI", "AQJ=", "AQ==A", null, 5L}) {
                try {
                    ProgramSql.bytes(refused);
                    check(false, "accepted " + refused);
                } catch (IllegalArgumentException expected) {
                    check(expected.getMessage().startsWith("JsonException"), String.valueOf(expected.getMessage()));
                }
            }
        });
        run("open goes through the opener with the declared driver, and refuses an empty string", () -> {
            List<String> opened = new ArrayList<>();
            ProgramSql.Opener saved = ProgramSql.opener;
            ProgramSql.opener = (text, driver) -> {
                opened.add(text + "|" + driver);
                return (Connection) Proxy.newProxyInstance(ProgramSqlTests.class.getClassLoader(), new Class<?>[] {Connection.class},
                    (proxy, method, arguments) -> null);
            };
            try {
                check(ProgramSql.open("Server=db;Database=x", "/opt/driver.jar") != null, "no connection");
                check(opened.equals(List.of("Server=db;Database=x|/opt/driver.jar")), opened.toString());
                try {
                    ProgramSql.open("", "/opt/driver.jar");
                    check(false, "empty string accepted");
                } catch (IllegalStateException refused) {
                    check(refused.getMessage().equals("INVALID_OR_MISSING_SQL_CONNECTION_CONFIGURATION"), refused.getMessage());
                }
            } finally {
                ProgramSql.opener = saved;
            }
        });
        run("a connection string's Connect Timeout becomes the login timeout", () -> {
            java.util.Properties properties = new java.util.Properties();
            String url = EstateReadProvider.jdbcUrl("Server=tcp:db,1433;Database=x;Connect Timeout=40", properties);
            check(url.equals("jdbc:sqlserver://db:1433"), url);
            check("40".equals(properties.getProperty("loginTimeout")), String.valueOf(properties));
        });
        System.out.println("PROGRAM SQL: tests " + tests + ", pass " + (tests - failures.size()) + ", fail " + failures.size());
        for (String failure : failures) System.out.println("  FAIL " + failure);
        if (!failures.isEmpty()) System.exit(1);
    }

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
        }
    }

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    /** One row: findColumn is case-insensitive, as mssql-jdbc's is. */
    private static ResultSet rows(Column... columns) {
        ResultSetMetaData meta = (ResultSetMetaData) Proxy.newProxyInstance(ProgramSqlTests.class.getClassLoader(),
            new Class<?>[] {ResultSetMetaData.class}, (proxy, method, arguments) -> switch (method.getName()) {
                case "getColumnTypeName" -> columns[(Integer) arguments[0] - 1].type();
                case "getColumnCount" -> columns.length;
                default -> throw new UnsupportedOperationException(method.getName());
            });
        return (ResultSet) Proxy.newProxyInstance(ProgramSqlTests.class.getClassLoader(), new Class<?>[] {ResultSet.class},
            (proxy, method, arguments) -> {
                switch (method.getName()) {
                    case "findColumn": {
                        for (int index = 0; index < columns.length; index++) {
                            if (columns[index].name().equalsIgnoreCase((String) arguments[0])) return index + 1;
                        }
                        throw new java.sql.SQLException("no column " + arguments[0]);
                    }
                    case "getMetaData":
                        return meta;
                    case "getObject": {
                        Object value = columns[(Integer) arguments[0] - 1].value();
                        if (arguments.length == 2) {
                            Class<?> wanted = (Class<?>) arguments[1];
                            if (value != null && !wanted.isInstance(value)) throw new java.sql.SQLException("not " + wanted);
                        }
                        return value;
                    }
                    case "getBigDecimal":
                        return columns[(Integer) arguments[0] - 1].value();
                    case "getBytes":
                        return columns[(Integer) arguments[0] - 1].value();
                    case "getString": {
                        Object value = columns[(Integer) arguments[0] - 1].value();
                        return value == null ? null : value.toString();
                    }
                    default:
                        throw new UnsupportedOperationException(method.getName());
                }
            });
    }
}
