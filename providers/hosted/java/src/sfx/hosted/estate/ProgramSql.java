package sfx.hosted.estate;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Locale;

/**
 * SQL Server as a declared operation program reaches it: the Java counterpart of what C#'s programs get from SqlClient
 * and from SDA's C# interpreter (DeclaredProviderResolver), for the programs of sfx-identity-login.
 * <ul>
 *   <li>{@link #open}: {@code new SqlConnection(connectionString)} then {@code Open}. The string is the ADO.NET one the
 *   vault releases (or a JDBC URL), converted as the estate-read provider converts it, and the login waits its
 *   Connect Timeout, else 15 seconds, as SqlClient's does.</li>
 *   <li>{@link #value}: {@code reader[column]} as C#'s interpreter writes it into a result: {@code ToNode}, that is
 *   {@code JsonSerializer.SerializeToNode} of the value SqlDataReader returns. SQL NULL is {@code DBNull}, which
 *   serializes as an empty object; a uniqueidentifier is a Guid, lowercase; dates and times are written as
 *   System.Text.Json writes DateTime, DateTimeOffset and TimeSpan; binary is base64.</li>
 *   <li>{@link #bytes}: a value given where C# assigns a {@code byte[]}: bytes as they are, or a string read as
 *   System.Text.Json reads base64 (padding required, whitespace skipped, the final character canonical).</li>
 * </ul>
 */
public final class ProgramSql {
    /** How a connection string becomes a connection; tests replace it. */
    @FunctionalInterface
    interface Opener {
        Connection open(String connectionString, String driverPath) throws Exception;
    }

    static volatile Opener opener = EstateReadProvider::connectString;

    private ProgramSql() {}

    /** {@code new SqlConnection(connectionString)} and {@code Open}: one fresh connection, closed by the program. */
    public static Connection open(String connectionString, String driverPath) throws Exception {
        if (connectionString == null || connectionString.isEmpty()) {
            throw new IllegalStateException("INVALID_OR_MISSING_SQL_CONNECTION_CONFIGURATION");
        }
        return opener.open(connectionString, driverPath);
    }

    /** {@code reader[column]} as C#'s interpreter writes it into a result. */
    public static Object value(ResultSet rows, String column) throws SQLException {
        int index = rows.findColumn(column);
        Object raw = rows.getObject(index);
        if (raw == null) return new LinkedHashMap<String, Object>();
        String type = rows.getMetaData().getColumnTypeName(index).toLowerCase(Locale.ROOT);
        switch (type) {
            case "uniqueidentifier":
                return String.valueOf(raw).toLowerCase(Locale.ROOT);
            case "datetime", "datetime2", "smalldatetime":
                return dateTime(rows.getObject(index, LocalDateTime.class));
            case "date":
                return dateTime(rows.getObject(index, LocalDate.class).atStartOfDay());
            case "datetimeoffset": {
                OffsetDateTime value = rows.getObject(index, OffsetDateTime.class);
                return dateTime(value.toLocalDateTime()) + offset(value.getOffset().getTotalSeconds());
            }
            case "time":
                return timeSpan(rows.getObject(index, LocalTime.class));
            case "decimal", "numeric", "money", "smallmoney":
                return rows.getBigDecimal(index);
            case "float":
                return ((Number) raw).doubleValue();
            case "real":
                return ((Number) raw).floatValue();
            case "int", "bigint", "smallint", "tinyint":
                return ((Number) raw).longValue();
            case "bit":
                return raw instanceof Boolean flag ? flag : ((Number) raw).intValue() != 0;
            case "binary", "varbinary", "image", "timestamp", "rowversion":
                return Base64.getEncoder().encodeToString(rows.getBytes(index));
            case "char", "varchar", "text", "nchar", "nvarchar", "ntext", "xml", "sysname":
                return rows.getString(index);
            default:
                throw new IllegalStateException("PROGRAM_SQL_TYPE_UNSUPPORTED:" + type);
        }
    }

    /** A value C# assigns to a {@code byte[]}: bytes, or base64 text as System.Text.Json reads it. */
    public static byte[] bytes(Object value) {
        if (value instanceof byte[] bytes) return bytes;
        if (!(value instanceof String text)) {
            throw new IllegalArgumentException("JsonException: the value cannot be converted to System.Byte[]");
        }
        StringBuilder compact = new StringBuilder(text.length());
        for (int index = 0; index < text.length(); index++) {
            char c = text.charAt(index);
            if (c != ' ' && c != '\t' && c != '\r' && c != '\n') compact.append(c);
        }
        String encoded = compact.toString();
        byte[] decoded;
        try {
            if (encoded.length() % 4 != 0) throw new IllegalArgumentException("unpadded");
            decoded = Base64.getDecoder().decode(encoded);
        } catch (IllegalArgumentException invalid) {
            throw new IllegalArgumentException("JsonException: the JSON value is not in a supported Base64 format");
        }
        if (!Base64.getEncoder().encodeToString(decoded).equals(encoded)) {
            throw new IllegalArgumentException("JsonException: the JSON value is not in a supported Base64 format");
        }
        return decoded;
    }

    /** System.Text.Json's DateTime: seconds, then the 100 ns fraction without trailing zeros. */
    static String dateTime(LocalDateTime value) {
        StringBuilder text = new StringBuilder(String.format(Locale.ROOT, "%04d-%02d-%02dT%02d:%02d:%02d",
            value.getYear(), value.getMonthValue(), value.getDayOfMonth(), value.getHour(), value.getMinute(), value.getSecond()));
        int ticks = value.getNano() / 100;
        if (ticks != 0) {
            String fraction = String.format(Locale.ROOT, "%07d", ticks);
            int end = fraction.length();
            while (fraction.charAt(end - 1) == '0') end--;
            text.append('.').append(fraction, 0, end);
        }
        return text.toString();
    }

    /** DateTimeOffset's offset: +HH:MM or -HH:MM, never Z. */
    static String offset(int seconds) {
        int minutes = Math.abs(seconds) / 60;
        return String.format(Locale.ROOT, "%c%02d:%02d", seconds < 0 ? '-' : '+', minutes / 60, minutes % 60);
    }

    /** TimeSpan's constant ("c") format: hh:mm:ss, and seven fraction digits when there is a fraction. */
    static String timeSpan(LocalTime value) {
        String text = String.format(Locale.ROOT, "%02d:%02d:%02d", value.getHour(), value.getMinute(), value.getSecond());
        int ticks = value.getNano() / 100;
        return ticks == 0 ? text : text + String.format(Locale.ROOT, ".%07d", ticks);
    }
}
