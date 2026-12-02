package sfx.hosted.estate;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.ResultSet;
import java.sql.SQLException;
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
import java.util.TreeMap;

/**
 * The estate read's values and identities, equal to the C# kernel's built-in
 * reads (SDA languages/csharp/src/ScenarioKernel/bootstrap/DatabaseReadSession.cs:
 * NormalizeSql, Stable, HashValue, DigestBytes). A SQL value becomes the JSON
 * value C# makes of SqlClient's value; Stable is C#'s canonical text (sorted
 * keys, null members omitted, System.Text.Json number formatting and its
 * relaxed escaping), so every digest equals the one a C# kernel reports for the
 * same rows. tests/reference/normalization.reference.json pins C#'s outputs.
 */
public final class SqlValues {
    /** mssql-jdbc's microsoft.sql.Types.DATETIMEOFFSET and SQL_VARIANT. */
    static final int DATETIMEOFFSET = -155;
    static final int SQL_VARIANT = -156;

    private SqlValues() {}

    /** A REAL column's value: C# keeps it single-precision, which System.Text.Json writes with float digits. */
    public record Real(float value) {}

    // ------------------------------------------------------------------ normalization (NormalizeSql)

    /** One column of the current row, as NormalizeSql makes SqlClient's value of the same column. */
    public static Object column(ResultSet rows, int index, int type, String typeName) throws SQLException {
        switch (type) {
            case Types.BIT, Types.BOOLEAN -> {
                boolean value = rows.getBoolean(index);
                return rows.wasNull() ? null : value;
            }
            case Types.TINYINT, Types.SMALLINT, Types.INTEGER, Types.BIGINT -> {
                long value = rows.getLong(index);
                return rows.wasNull() ? null : Long.toString(value);
            }
            case Types.DECIMAL, Types.NUMERIC -> {
                BigDecimal value = rows.getBigDecimal(index);
                return value == null ? null : value.doubleValue();
            }
            case Types.REAL -> {
                float value = rows.getFloat(index);
                return rows.wasNull() ? null : new Real(value);
            }
            case Types.FLOAT, Types.DOUBLE -> {
                double value = rows.getDouble(index);
                return rows.wasNull() ? null : value;
            }
            case Types.BINARY, Types.VARBINARY, Types.LONGVARBINARY, Types.BLOB -> {
                byte[] value = rows.getBytes(index);
                return value == null ? null : varbinary(value);
            }
            case Types.DATE -> {
                LocalDate value = rows.getObject(index, LocalDate.class);
                return value == null ? null : instant(value.atStartOfDay());
            }
            case Types.TIMESTAMP -> {
                LocalDateTime value = rows.getObject(index, LocalDateTime.class);
                return value == null ? null : instant(value);
            }
            case Types.TIMESTAMP_WITH_TIMEZONE, DATETIMEOFFSET -> {
                OffsetDateTime value = rows.getObject(index, OffsetDateTime.class);
                return value == null ? null : instant(value.withOffsetSameInstant(ZoneOffset.UTC).toLocalDateTime());
            }
            case Types.TIME -> {
                LocalTime value = rows.getObject(index, LocalTime.class);
                return value == null ? null : timeSpan(value);
            }
            case SQL_VARIANT -> {
                return value(rows.getObject(index));
            }
            default -> {
                String value = rows.getString(index);
                if (value == null) return null;
                // SqlClient returns a Guid, which C# writes in lower case.
                return "uniqueidentifier".equalsIgnoreCase(typeName) ? value.toLowerCase(java.util.Locale.ROOT) : value;
            }
        }
    }

    /** A value of a column whose type is only known at run time (sql_variant), by its Java class. */
    public static Object value(Object value) {
        if (value == null) return null;
        if (value instanceof Boolean || value instanceof String) return value;
        if (value instanceof Byte || value instanceof Short || value instanceof Integer || value instanceof Long) {
            return value.toString();
        }
        if (value instanceof BigDecimal decimal) return decimal.doubleValue();
        if (value instanceof Float real) return new Real(real);
        if (value instanceof Double number) return number;
        if (value instanceof byte[] bytes) return varbinary(bytes);
        if (value instanceof java.sql.Timestamp timestamp) return instant(timestamp.toLocalDateTime());
        if (value instanceof java.sql.Date date) return instant(date.toLocalDate().atStartOfDay());
        if (value instanceof java.sql.Time time) return timeSpan(time.toLocalTime());
        if (value instanceof LocalDateTime local) return instant(local);
        if (value instanceof OffsetDateTime offset) return instant(offset.withOffsetSameInstant(ZoneOffset.UTC).toLocalDateTime());
        if (value instanceof java.util.UUID uuid) return uuid.toString();
        return value.toString();
    }

    static Map<String, Object> varbinary(byte[] value) {
        Map<String, Object> encoded = new LinkedHashMap<>();
        encoded.put("sqlType", "varbinary");
        encoded.put("base64", Base64.getEncoder().encodeToString(value));
        return encoded;
    }

    /** C#'s DateTime as UTC, "yyyy-MM-dd'T'HH:mm:ss.fff'Z'": the fraction is truncated to milliseconds. */
    static String instant(LocalDateTime value) {
        return String.format(java.util.Locale.ROOT, "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ", value.getYear(), value.getMonthValue(),
            value.getDayOfMonth(), value.getHour(), value.getMinute(), value.getSecond(), value.getNano() / 1_000_000);
    }

    /** C#'s TimeSpan.ToString(): hh:mm:ss, with seven fraction digits when there is a fraction. */
    static String timeSpan(LocalTime value) {
        String whole = String.format(java.util.Locale.ROOT, "%02d:%02d:%02d", value.getHour(), value.getMinute(), value.getSecond());
        int ticks = value.getNano() / 100;
        return ticks == 0 ? whole : whole + "." + String.format(java.util.Locale.ROOT, "%07d", ticks);
    }

    /** A normalized value for the kernel: a REAL becomes the double its float digits name. */
    public static Object forKernel(Object value) {
        if (value instanceof Real real) return Double.parseDouble(real(real.value()));
        if (value instanceof Map<?, ?> map) {
            Map<String, Object> copy = new LinkedHashMap<>();
            for (Map.Entry<?, ?> entry : map.entrySet()) copy.put(String.valueOf(entry.getKey()), forKernel(entry.getValue()));
            return copy;
        }
        if (value instanceof List<?> items) {
            List<Object> copy = new ArrayList<>(items.size());
            for (Object item : items) copy.add(forKernel(item));
            return copy;
        }
        return value;
    }

    // ------------------------------------------------------------------ identity (Stable, HashValue, DigestBytes)

    public static String digestBytes(byte[] value) {
        try {
            return "sha256:" + HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(value));
        } catch (NoSuchAlgorithmException missing) {
            throw new IllegalStateException(missing);
        }
    }

    public static String hashValue(Object value) {
        return digestBytes(stable(value).getBytes(StandardCharsets.UTF_8));
    }

    /** C#'s Stable: sorted keys (ordinal), null members omitted, nulls kept in arrays. */
    public static String stable(Object value) {
        StringBuilder text = new StringBuilder();
        stable(value, text);
        return text.toString();
    }

    private static void stable(Object value, StringBuilder text) {
        if (value == null) {
            text.append("null");
        } else if (value instanceof Map<?, ?> map) {
            TreeMap<String, Object> sorted = new TreeMap<>();
            for (Map.Entry<?, ?> entry : map.entrySet()) {
                if (entry.getValue() != null) sorted.put(String.valueOf(entry.getKey()), entry.getValue());
            }
            text.append('{');
            boolean first = true;
            for (Map.Entry<String, Object> entry : sorted.entrySet()) {
                if (!first) text.append(',');
                first = false;
                quote(entry.getKey(), text);
                text.append(':');
                stable(entry.getValue(), text);
            }
            text.append('}');
        } else if (value instanceof List<?> items) {
            text.append('[');
            for (int index = 0; index < items.size(); index++) {
                if (index > 0) text.append(',');
                stable(items.get(index), text);
            }
            text.append(']');
        } else if (value instanceof String string) {
            quote(string, text);
        } else if (value instanceof Boolean flag) {
            text.append(flag ? "true" : "false");
        } else if (value instanceof Real real) {
            text.append(real(real.value()));
        } else if (value instanceof Float real) {
            text.append(real(real));
        } else if (value instanceof Double number) {
            text.append(number(number));
        } else if (value instanceof BigDecimal decimal) {
            text.append(decimal.toString());
        } else if (value instanceof Number number) {
            text.append(number.longValue());
        } else {
            quote(value.toString(), text);
        }
    }

    /** System.Text.Json's double: shortest round-trip digits, fixed for exponents -5 < e < 17. */
    public static String number(double value) {
        return format(value, false);
    }

    /** System.Text.Json's float: shortest round-trip float digits, fixed for exponents -5 < e < 9. */
    public static String real(float value) {
        return format(value, true);
    }

    private static String format(double value, boolean single) {
        if (Double.isNaN(value) || Double.isInfinite(value)) throw new IllegalStateException("ESTATE_READ_NUMBER_NOT_FINITE");
        if (value == 0) return (1 / value) < 0 ? "-0" : "0";
        String scientific = null;
        for (int precision = 1; precision <= (single ? 9 : 17); precision++) {
            String candidate = String.format(java.util.Locale.ROOT, "%." + (precision - 1) + "e", value);
            boolean exact = single ? Float.parseFloat(candidate) == (float) value : Double.parseDouble(candidate) == value;
            if (exact) {
                scientific = candidate;
                break;
            }
        }
        if (scientific == null) throw new IllegalStateException("ESTATE_READ_NUMBER_NOT_ROUND_TRIPPED");
        boolean negative = scientific.startsWith("-");
        String unsigned = negative ? scientific.substring(1) : scientific;
        int mark = unsigned.indexOf('e');
        String digits = unsigned.substring(0, mark).replace(".", "");
        int exponent = Integer.parseInt(unsigned.substring(mark + 1));
        digits = digits.replaceAll("0+$", "");
        if (digits.isEmpty()) digits = "0";
        StringBuilder text = new StringBuilder(negative ? "-" : "");
        if (exponent > -5 && exponent < (single ? 9 : 17)) {
            if (exponent < 0) {
                text.append("0.").append("0".repeat(-exponent - 1)).append(digits);
            } else if (digits.length() <= exponent + 1) {
                text.append(digits).append("0".repeat(exponent + 1 - digits.length()));
            } else {
                text.append(digits, 0, exponent + 1).append('.').append(digits.substring(exponent + 1));
            }
        } else {
            text.append(digits.charAt(0));
            if (digits.length() > 1) text.append('.').append(digits.substring(1));
            text.append('E').append(exponent < 0 ? '-' : '+');
            int magnitude = Math.abs(exponent);
            if (magnitude < 10) text.append('0');
            text.append(magnitude);
        }
        return text.toString();
    }

    /** System.Text.Json's string with JavaScriptEncoder.UnsafeRelaxedJsonEscaping. */
    static void quote(String value, StringBuilder text) {
        text.append('"');
        for (int index = 0; index < value.length(); index++) {
            char c = value.charAt(index);
            switch (c) {
                case '"' -> text.append("\\\"");
                case '\\' -> text.append("\\\\");
                case '\b' -> text.append("\\b");
                case '\f' -> text.append("\\f");
                case '\n' -> text.append("\\n");
                case '\r' -> text.append("\\r");
                case '\t' -> text.append("\\t");
                default -> {
                    if (Character.isHighSurrogate(c) && index + 1 < value.length() && Character.isLowSurrogate(value.charAt(index + 1))) {
                        escape(c, text);
                        escape(value.charAt(++index), text);
                    } else if (Character.isSurrogate(c)) {
                        escape('�', text);
                    } else if (forbidden(c)) {
                        escape(c, text);
                    } else {
                        text.append(c);
                    }
                }
            }
        }
        text.append('"');
    }

    private static boolean forbidden(char c) {
        if (c < 0x20 || c == 0xFEFF) return true;
        int type = Character.getType(c);
        return type == Character.CONTROL || type == Character.PRIVATE_USE || type == Character.UNASSIGNED
            || type == Character.LINE_SEPARATOR || type == Character.PARAGRAPH_SEPARATOR
            || (type == Character.SPACE_SEPARATOR && c != ' ');
    }

    private static void escape(char c, StringBuilder text) {
        text.append(String.format(java.util.Locale.ROOT, "\\u%04X", (int) c));
    }
}
