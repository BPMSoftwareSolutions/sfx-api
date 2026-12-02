package sfx.hosted.json;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import scenario.kernel.adapters.JsonDocuments;

/**
 * JSON as the C# host modules hold it, over the Java kernel's value model (Map, List, String, Long or BigDecimal,
 * Boolean, null):
 * <ul>
 *   <li>{@link #parse} is {@code HostedAcceptance.Parse}, in its order: {@code JsonDocument.Parse} (depth 128, no
 *   comments or trailing commas) refuses text that is not JSON as {@code JsonException}, here {@link Malformed}; then a
 *   duplicate member name (after unescaping) is {@code InvalidDataException}, here {@link InvalidData}; then
 *   {@code JsonNode.Parse}, at its default depth of 64, refuses deeper nesting as {@code JsonException}. The modules
 *   catch the two differently. Numbers are read as the Java kernel reads them, keeping each one's spelling.</li>
 *   <li>{@link #write} is {@code JsonNode.ToJsonString()} with default options: members in their order, no whitespace,
 *   and strings escaped by {@code JavaScriptEncoder.Default}, which leaves only printable Basic Latin unescaped and
 *   escapes {@code " & ' + < > `} too; an unpaired surrogate is written as U+FFFD, as the encoder replaces it. A parsed
 *   number is written as it was spelled, as {@code JsonElement}'s raw value is.</li>
 *   <li>{@link #text} is the modules' {@code Text}: a string value, else empty.</li>
 * </ul>
 */
public final class Json {
    /** {@code JsonDocumentOptions.MaxDepth} of the first parse. */
    private static final int SYNTAX_DEPTH = 128;
    /** The default depth of {@code JsonNode.Parse}, the second parse. */
    private static final int NODE_DEPTH = 64;

    private Json() {}

    /** {@code InvalidDataException}: well-formed JSON that names one member twice. */
    public static final class InvalidData extends RuntimeException {
        public InvalidData(String message) {
            super(message);
        }
    }

    /** {@code JsonException}: text that is not one JSON document within the depth limit. */
    public static final class Malformed extends RuntimeException {
        public Malformed(String message) {
            super(message);
        }
    }

    // ------------------------------------------------------------------ reading values

    /** The string a value holds, else empty. */
    public static String text(Object value) {
        return value instanceof String text ? text : "";
    }

    /** A member of an object, else null. */
    public static Object get(Object value, String name) {
        return value instanceof Map<?, ?> map ? map.get(name) : null;
    }

    /**
     * {@code JsonValue.TryGetValue<int>}: a JSON integer literal within 32 bits, else null. As in C#, a number written
     * with a fraction or an exponent ({@code 2.0}, {@code 1e0}) is not an int, and a string never is. The kernel reads
     * only such numbers (and integers beyond 64 bits) as {@code BigDecimal}, so a {@code BigDecimal} is never an int.
     */
    public static Integer integer(Object value) {
        if (value instanceof Long || value instanceof Integer || value instanceof Short || value instanceof Byte) {
            long number = ((Number) value).longValue();
            return number >= Integer.MIN_VALUE && number <= Integer.MAX_VALUE ? (int) number : null;
        }
        return null;
    }

    /** A JSON number as a decimal, else null. */
    public static BigDecimal decimal(Object value) {
        if (value instanceof BigDecimal number) return number;
        if (value instanceof Long || value instanceof Integer || value instanceof Short || value instanceof Byte) {
            return BigDecimal.valueOf(((Number) value).longValue());
        }
        if (value instanceof Double || value instanceof Float) {
            double number = ((Number) value).doubleValue();
            return Double.isFinite(number) ? BigDecimal.valueOf(number) : null;
        }
        return null;
    }

    /** {@code JsonNode.DeepClone}. */
    @SuppressWarnings("unchecked")
    public static <T> T copy(T value) {
        if (value instanceof Map<?, ?> map) {
            Map<String, Object> copied = new LinkedHashMap<>();
            for (Map.Entry<?, ?> entry : map.entrySet()) copied.put(String.valueOf(entry.getKey()), copy(entry.getValue()));
            return (T) copied;
        }
        if (value instanceof List<?> list) {
            List<Object> copied = new ArrayList<>(list.size());
            for (Object item : list) copied.add(copy(item));
            return (T) copied;
        }
        return value;
    }

    /** {@code JsonNode.DeepEquals}: same JSON, numbers by value, members in any order. */
    public static boolean deepEquals(Object left, Object right) {
        if (left == null || right == null) return left == right;
        if (left instanceof Map<?, ?> a && right instanceof Map<?, ?> b) {
            if (a.size() != b.size()) return false;
            for (Map.Entry<?, ?> entry : a.entrySet()) {
                if (!b.containsKey(entry.getKey()) || !deepEquals(entry.getValue(), b.get(entry.getKey()))) return false;
            }
            return true;
        }
        if (left instanceof List<?> a && right instanceof List<?> b) {
            if (a.size() != b.size()) return false;
            for (int index = 0; index < a.size(); index++) if (!deepEquals(a.get(index), b.get(index))) return false;
            return true;
        }
        BigDecimal x = decimal(left), y = decimal(right);
        if (x != null && y != null) return x.compareTo(y) == 0;
        return left.equals(right);
    }

    /** A new object of the given members, in order: name, value, name, value. */
    public static Map<String, Object> object(Object... members) {
        Map<String, Object> object = new LinkedHashMap<>();
        for (int index = 0; index + 1 < members.length; index += 2) object.put((String) members[index], members[index + 1]);
        return object;
    }

    /** A new array of the given items. */
    public static List<Object> array(Object... items) {
        List<Object> array = new ArrayList<>(items.length);
        for (Object item : items) array.add(item);
        return array;
    }

    // ------------------------------------------------------------------ writing

    /** The declared provider's json-text parameter preserves an already encoded string. */
    public static String asJsonText(Object value) {
        return value == null || value instanceof String ? (String) value : JsonDocuments.compact(value, Json::quote);
    }

    /** {@code JsonNode.ToJsonString()} with default options. A null value is {@code null}. */
    public static String write(Object value) {
        StringBuilder text = new StringBuilder();
        write(value, text);
        return text.toString();
    }

    private static void write(Object value, StringBuilder text) {
        if (value == null) {
            text.append("null");
        } else if (value instanceof String string) {
            quote(string, text);
        } else if (value instanceof Boolean flag) {
            text.append(flag ? "true" : "false");
        } else if (value instanceof Number) {
            // The kernel's own number text: a parsed number keeps its spelling (1e-05, -0, 1.500).
            text.append(JsonDocuments.compact(value));
        } else if (value instanceof Map<?, ?> map) {
            text.append('{');
            boolean first = true;
            for (Map.Entry<?, ?> entry : map.entrySet()) {
                if (!first) text.append(',');
                first = false;
                quote(String.valueOf(entry.getKey()), text);
                text.append(':');
                write(entry.getValue(), text);
            }
            text.append('}');
        } else if (value instanceof List<?> list) {
            text.append('[');
            for (int index = 0; index < list.size(); index++) {
                if (index > 0) text.append(',');
                write(list.get(index), text);
            }
            text.append(']');
        } else {
            throw new IllegalArgumentException("not a JSON value: " + value.getClass().getName());
        }
    }

    /** A string as {@code JavaScriptEncoder.Default} writes it. */
    static void quote(String value, StringBuilder text) {
        text.append('"');
        for (int index = 0; index < value.length(); index++) {
            char c = value.charAt(index);
            switch (c) {
                case '\\' -> text.append("\\\\");
                case '\b' -> text.append("\\b");
                case '\f' -> text.append("\\f");
                case '\n' -> text.append("\\n");
                case '\r' -> text.append("\\r");
                case '\t' -> text.append("\\t");
                default -> {
                    if (Character.isSurrogate(c)) {
                        boolean paired = Character.isHighSurrogate(c) && index + 1 < value.length()
                            && Character.isLowSurrogate(value.charAt(index + 1));
                        if (paired) {
                            escape(c, text);
                            escape(value.charAt(++index), text);
                        } else {
                            escape('\uFFFD', text);
                        }
                    } else if (c < 0x20 || c > 0x7E || c == '"' || c == '&' || c == '\'' || c == '+' || c == '<'
                        || c == '>' || c == '`') {
                        escape(c, text);
                    } else {
                        text.append(c);
                    }
                }
            }
        }
        text.append('"');
    }

    private static void escape(char c, StringBuilder text) {
        text.append("\\u");
        String hex = Integer.toHexString(c).toUpperCase(java.util.Locale.ROOT);
        for (int pad = hex.length(); pad < 4; pad++) text.append('0');
        text.append(hex);
    }

    // ------------------------------------------------------------------ parsing

    /**
     * {@code HostedAcceptance.Parse}: one JSON document. Its syntax is checked first (depth at most 128), then member
     * names, then the depth {@code JsonNode.Parse} allows (64), so the refusal is the one C# raises first.
     */
    public static Object parse(String source) {
        if (source == null) throw new Malformed("JSON text is required");
        Parser parser = new Parser(source);
        parser.space();
        Object value = parser.value(0);
        parser.space();
        if (parser.index != source.length()) throw new Malformed("Unexpected trailing content");
        if (parser.duplicate) throw new InvalidData("Duplicate JSON key");
        if (parser.deepest > NODE_DEPTH) throw new Malformed("Maximum depth exceeded");
        return value;
    }

    private static final class Parser {
        private final String source;
        private int index;
        private boolean duplicate;
        private int deepest;

        Parser(String source) {
            this.source = source;
        }

        void space() {
            while (index < source.length()) {
                char c = source.charAt(index);
                if (c != ' ' && c != '\t' && c != '\n' && c != '\r') return;
                index++;
            }
        }

        Object value(int depth) {
            if (index >= source.length()) throw new Malformed("Unexpected end of JSON");
            char c = source.charAt(index);
            if (c == '{') return object(depth + 1);
            if (c == '[') return array(depth + 1);
            if (c == '"') return string();
            if (c == '-' || (c >= '0' && c <= '9')) return number();
            if (source.startsWith("true", index)) { index += 4; return Boolean.TRUE; }
            if (source.startsWith("false", index)) { index += 5; return Boolean.FALSE; }
            if (source.startsWith("null", index)) { index += 4; return null; }
            throw new Malformed("Unexpected character at " + index);
        }

        private Map<String, Object> object(int depth) {
            if (depth > SYNTAX_DEPTH) throw new Malformed("Maximum depth exceeded");
            deepest = Math.max(deepest, depth);
            index++;
            Map<String, Object> members = new LinkedHashMap<>();
            space();
            if (peek('}')) { index++; return members; }
            while (true) {
                space();
                if (!peek('"')) throw new Malformed("Expected a member name at " + index);
                String name = string();
                if (members.containsKey(name)) duplicate = true;
                space();
                expect(':');
                space();
                members.put(name, value(depth));
                space();
                if (peek(',')) { index++; continue; }
                expect('}');
                return members;
            }
        }

        private List<Object> array(int depth) {
            if (depth > SYNTAX_DEPTH) throw new Malformed("Maximum depth exceeded");
            deepest = Math.max(deepest, depth);
            index++;
            List<Object> items = new ArrayList<>();
            space();
            if (peek(']')) { index++; return items; }
            while (true) {
                space();
                items.add(value(depth));
                space();
                if (peek(',')) { index++; continue; }
                expect(']');
                return items;
            }
        }

        private String string() {
            index++;
            StringBuilder text = new StringBuilder();
            while (true) {
                if (index >= source.length()) throw new Malformed("Unterminated string");
                char c = source.charAt(index++);
                if (c == '"') return text.toString();
                if (c < 0x20) throw new Malformed("Control character in string");
                if (c != '\\') { text.append(c); continue; }
                if (index >= source.length()) throw new Malformed("Unterminated escape");
                char escaped = source.charAt(index++);
                switch (escaped) {
                    case '"' -> text.append('"');
                    case '\\' -> text.append('\\');
                    case '/' -> text.append('/');
                    case 'b' -> text.append('\b');
                    case 'f' -> text.append('\f');
                    case 'n' -> text.append('\n');
                    case 'r' -> text.append('\r');
                    case 't' -> text.append('\t');
                    case 'u' -> {
                        if (index + 4 > source.length()) throw new Malformed("Invalid unicode escape");
                        try {
                            text.append((char) Integer.parseInt(source.substring(index, index + 4), 16));
                        } catch (NumberFormatException invalid) {
                            throw new Malformed("Invalid unicode escape");
                        }
                        index += 4;
                    }
                    default -> throw new Malformed("Invalid escape");
                }
            }
        }

        private Object number() {
            int start = index;
            if (peek('-')) index++;
            if (peek('0')) {
                index++;
            } else if (index < source.length() && source.charAt(index) >= '1' && source.charAt(index) <= '9') {
                digits();
            } else {
                throw new Malformed("Invalid number");
            }
            if (peek('.')) {
                index++;
                if (!digits()) throw new Malformed("Invalid number");
            }
            if (peek('e') || peek('E')) {
                index++;
                if (peek('+') || peek('-')) index++;
                if (!digits()) throw new Malformed("Invalid number");
            }
            // The kernel's number for this token, so it is written back as it was spelled (see write).
            return JsonDocuments.parse(source.substring(start, index));
        }

        private boolean digits() {
            int start = index;
            while (index < source.length() && source.charAt(index) >= '0' && source.charAt(index) <= '9') index++;
            return index > start;
        }

        private boolean peek(char c) {
            return index < source.length() && source.charAt(index) == c;
        }

        private void expect(char c) {
            if (!peek(c)) throw new Malformed("Expected '" + c + "' at " + index);
            index++;
        }
    }
}
