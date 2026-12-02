package sfx.hosted.content;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CancellationException;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.Function;
import java.util.function.LongSupplier;
import java.util.regex.Pattern;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ExecutionContext;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ProviderOutcome;
import sfx.hosted.json.Json;

/**
 * HTTP representation mechanics, ported behavior for behavior from {@code providers/hosted/ContentProjection.cs}.
 * Estate reads retain ownership authority; this provider cannot read a database, admit a run or publish content.
 *
 * <p>SDA's Java kernel calls each entry point as a declared provider's static export with the cell's input and the
 * cell's {@link ExecutionContext}. A JSON value is returned where C# returns {@code JsonNode}, a {@link ProviderOutcome}
 * where C# returns {@code GraphProviderOutcome}, and a thrown exception is a provider failure in both.
 *
 * <p>The .NET semantics the C# relies on are reproduced here rather than approximated by the JDK's nearest match:
 * {@code Guid.TryParseExact(s, "D")} ({@link #guid}), {@code int.TryParse} ({@link #parseDigits},
 * {@link #parseInteger}), .NET regular expressions (every pattern is compiled with {@link Pattern#UNIX_LINES} and
 * searched with {@code find}, so {@code $} also matches before one final {@code \n} and no other line terminator),
 * {@code Encoding.UTF8} ({@link #utf8}), {@code Uri.EscapeDataString} ({@link #escapeDataString}), and the
 * {@code JsonNode} indexer, which throws on a node that is not an object ({@link #at}).
 *
 * <p>Java has no cancellation token. C# registers the request's cancellation to drop its continuation; here only the
 * 195 s lifetime (swept every 15 s) and the stage sequence's completion remove it.
 */
public final class ContentProjection {
    private ContentProjection() {}

    // ------------------------------------------------------------------ request continuations

    // The generic nested-invocation carrier returns only its result. Keep this
    // scheduler clones root input for every cell. The HTTP host's random request
    // ID survives those copies; route bindings never accept it from the caller.
    // Bound concurrent state, lifetime and stage consumption independently.
    static final class Continuation {
        Object frame;
        final String principal;
        int stage = 1;
        final long until;

        Continuation(Object frame, String principal) {
            this.frame = Json.copy(frame);
            this.principal = principal;
            this.until = clock.getAsLong() + 195000;
        }
    }

    /** {@code Environment.TickCount64}: monotonic milliseconds. Tests may replace it. */
    static volatile LongSupplier clock = () -> System.nanoTime() / 1_000_000L;

    static final ConcurrentHashMap<String, Continuation> CONTINUATIONS = new ConcurrentHashMap<>();
    private static final ScheduledExecutorService EXPIRY =
        Executors.newSingleThreadScheduledExecutor(daemon("content-continuation-expiry"));

    static {
        EXPIRY.scheduleAtFixedRate(ContentProjection::sweep, 15, 15, TimeUnit.SECONDS);
    }

    /** The expiry timer's callback. */
    static void sweep() {
        for (Map.Entry<String, Continuation> pair : CONTINUATIONS.entrySet()) {
            if (clock.getAsLong() >= pair.getValue().until) remove(pair.getKey(), pair.getValue());
        }
    }

    /** {@code TryRemove(KeyValuePair)}: only while the key still maps to this very state. */
    static void remove(String key, Continuation state) {
        CONTINUATIONS.remove(key, state);
    }

    static String requestKey(ExecutionContext context) {
        Object root = context.rootInput();
        if (!text(opt(root, "executionPath")).equals("request")) return "";
        String id = guid(text(opt(root, "requestExecutionId")));
        return id == null ? "" : id;
    }

    /** C#'s {@code Continue}. */
    static Object resume(Object carrier, ExecutionContext context, int stage, Function<Object, Object> next) {
        String key = requestKey(context);
        Continuation state = key.isEmpty() ? null : CONTINUATIONS.get(key);
        if (state == null) return terminal(carrier, error("CONTENT_REQUEST_CONTEXT_MISSING", 502));
        synchronized (state) {
            if (state.stage != stage || !state.principal.equals(text(opt(context.rootInput(), "principalId")))
                || clock.getAsLong() >= state.until) {
                remove(key, state);
                return terminal(carrier, error("CONTENT_REQUEST_CONTEXT_EXPIRED", 502));
            }
            Map<String, Object> frame = asObject(Json.copy(state.frame));
            frame.put("result", Json.copy(at(carrier, "result")));
            state.stage++;
            if (next == null) {
                remove(key, state);
                return frame;
            }
            try {
                Object prepared = next.apply(frame);
                state.frame = Json.copy(prepared);
                return prepared;
            } catch (Throwable failure) {
                remove(key, state);
                throw failure;
            }
        }
    }

    // ------------------------------------------------------------------ JSON as C# indexes it

    /** {@code Text}: a string value, else empty. */
    static String text(Object value) {
        return Json.text(value);
    }

    /**
     * {@code node[name]}: the member, null when absent. As in C#, a null node fails (NullReferenceException) and so
     * does a node that is not an object ({@code AsObject} throws InvalidOperationException).
     */
    static Object at(Object node, String name) {
        if (node instanceof Map<?, ?> map) return map.get(name);
        if (node == null) throw new NullPointerException("JSON node is null; cannot read '" + name + "'");
        throw new IllegalStateException("The node must be of type 'JsonObject' to read '" + name + "'");
    }

    /** {@code node?[name]}. */
    static Object opt(Object node, String name) {
        return node == null ? null : at(node, name);
    }

    /** {@code AsObject()}. */
    @SuppressWarnings("unchecked")
    static Map<String, Object> asObject(Object node) {
        if (node instanceof Map<?, ?> map) return (Map<String, Object>) map;
        if (node == null) throw new NullPointerException("JSON node is null");
        throw new IllegalStateException("The node must be of type 'JsonObject'");
    }

    /** {@code AsArray()}. */
    @SuppressWarnings("unchecked")
    static List<Object> asArray(Object node) {
        if (node instanceof List<?> list) return (List<Object>) list;
        if (node == null) throw new NullPointerException("JSON node is null");
        throw new IllegalStateException("The node must be of type 'JsonArray'");
    }

    /** {@code is JsonValue}: a value that is neither an object, an array nor null. */
    static boolean isValue(Object node) {
        return node != null && !(node instanceof Map<?, ?>) && !(node instanceof List<?>);
    }

    /**
     * {@code TryGetValue<int>}: {@link Json#integer}, except that a {@link BigDecimal} is never an int. Both JSON
     * parsers (the kernel's and {@link Json#parse}) give an integer literal within 64 bits as a Long, so a BigDecimal
     * stands for a literal with a fraction or exponent ({@code 1e0}, {@code 1.0e1}) or beyond 64 bits, and C# reads none
     * of those as an int. {@link Json#integer} accepts a BigDecimal whose scale is 0, which {@code 1e0} has.
     */
    static Integer integer(Object value) {
        return value instanceof BigDecimal ? null : Json.integer(value);
    }

    /** {@code GetValue<int>()}: throws when the node is null or not an int. */
    static int intValue(Object node) {
        if (node == null) throw new NullPointerException("JSON node is null");
        Integer value = integer(node);
        if (value == null) throw new IllegalStateException("The JSON value is not an Int32");
        return value;
    }

    /** {@code ?.GetValue<int>()}. */
    static Integer intOrNull(Object node) {
        return node == null ? null : intValue(node);
    }

    /** {@code ?.GetValue<bool>()}. */
    static Boolean boolOrNull(Object node) {
        if (node == null) return null;
        if (node instanceof Boolean flag) return flag;
        throw new IllegalStateException("The JSON value is not a Boolean");
    }

    /**
     * {@code a?.ToJsonString() == b?.ToJsonString()}. C# writes a parsed number as its source text, so a literal with a
     * fraction or exponent (here a BigDecimal, see {@link #integer}) never reads the same as an integer literal (a Long),
     * although {@link Json#write} may give both the same digits ({@code 1.23e2} and {@code 123}).
     */
    static boolean sameJson(Object left, Object right) {
        if (left == null || right == null) return left == right;
        if (left instanceof BigDecimal != right instanceof BigDecimal
            && (left instanceof Number && right instanceof Number)) return false;
        return Json.write(left).equals(Json.write(right));
    }

    static boolean in(String value, String... options) {
        for (String option : options) if (option.equals(value)) return true;
        return false;
    }

    /** {@code string.Split(char)}: every part, empty ones included. */
    static List<String> split(String value, char separator) {
        List<String> parts = new ArrayList<>();
        int start = 0;
        for (int index = 0; index < value.length(); index++) {
            if (value.charAt(index) == separator) {
                parts.add(value.substring(start, index));
                start = index + 1;
            }
        }
        parts.add(value.substring(start));
        return parts;
    }

    // ------------------------------------------------------------------ .NET text primitives

    /** {@code char.IsWhiteSpace}. */
    static boolean isWhiteSpace(char c) {
        return c >= '\t' && c <= '\r' || c == ' ' || c == '\u0085' || c == ' ' || c == ' '
            || c >= ' ' && c <= ' ' || c == ' ' || c == ' ' || c == ' ' || c == ' '
            || c == '　';
    }

    private static int hexDigit(char c) {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    }

    /**
     * {@code Guid.TryParseExact(s, "D", out id) ? id.ToString("D") : null}. .NET trims {@code char.IsWhiteSpace} from
     * both ends, then needs 36 characters with hyphens at 8, 13, 18 and 23 and hex digits in either case elsewhere. When
     * a digit is not hex and the text holds {@code x}, {@code X} or {@code +}, .NET's compatibility parse lets each of
     * the first five groups (the last group's first four characters count as one) begin with {@code +} and/or
     * {@code 0x} within its fixed width; the last eight characters stay plain hex, then trailing NULs.
     */
    static String guid(String value) {
        int start = 0, end = value.length();
        while (start < end && isWhiteSpace(value.charAt(start))) start++;
        while (end > start && isWhiteSpace(value.charAt(end - 1))) end--;
        String s = value.substring(start, end);
        if (s.length() != 36 || s.charAt(8) != '-' || s.charAt(13) != '-' || s.charAt(18) != '-' || s.charAt(23) != '-') {
            return null;
        }
        boolean plain = true;
        for (int index = 0; index < 36 && plain; index++) {
            if (index != 8 && index != 13 && index != 18 && index != 23 && hexDigit(s.charAt(index)) < 0) plain = false;
        }
        long a, b, c, d, f, h;
        if (plain) {
            a = Long.parseLong(s.substring(0, 8), 16);
            b = Long.parseLong(s.substring(9, 13), 16);
            c = Long.parseLong(s.substring(14, 18), 16);
            d = Long.parseLong(s.substring(19, 23), 16);
            f = Long.parseLong(s.substring(24, 28), 16);
            h = Long.parseLong(s.substring(28, 36), 16);
        } else {
            if (s.indexOf('x') < 0 && s.indexOf('X') < 0 && s.indexOf('+') < 0) return null;
            if ((a = compatHex(s.substring(0, 8))) < 0 || (b = compatHex(s.substring(9, 13))) < 0
                || (c = compatHex(s.substring(14, 18))) < 0 || (d = compatHex(s.substring(19, 23))) < 0
                || (f = compatHex(s.substring(24, 28))) < 0 || (h = hexNumber(s.substring(28, 36))) < 0) return null;
        }
        return String.format(java.util.Locale.ROOT, "%08x-%04x-%04x-%04x-%04x%08x", a, b, c, d, f, h);
    }

    /** .NET's {@code Guid.TryParseHex}: optional {@code +}, then optional {@code 0x}/{@code 0X}, then hex digits. */
    private static long compatHex(String group) {
        int index = 0;
        if (!group.isEmpty()) {
            if (group.charAt(0) == '+') index++;
            if (group.length() - index > 1 && group.charAt(index) == '0' && (group.charAt(index + 1) | 0x20) == 'x') {
                index += 2;
            }
        }
        long value = 0;
        for (; index < group.length(); index++) {
            int digit = hexDigit(group.charAt(index));
            if (digit < 0) return -1;
            value = value * 16 + digit;
        }
        return value;
    }

    /** {@code NumberStyles.AllowHexSpecifier} into a uint: hex digits, then only trailing NULs. */
    private static long hexNumber(String group) {
        int index = 0;
        long value = 0;
        if (group.isEmpty() || hexDigit(group.charAt(0)) < 0) return -1;
        for (; index < group.length() && hexDigit(group.charAt(index)) >= 0; index++) value = value * 16 + hexDigit(group.charAt(index));
        for (; index < group.length(); index++) if (group.charAt(index) != '\0') return -1;
        return value;
    }

    /** .NET number parsing's {@code IsWhite}. */
    private static boolean isNumberWhite(char c) {
        return c == ' ' || c >= '\t' && c <= '\r';
    }

    /**
     * {@code int.TryParse(s, NumberStyles.None, CultureInfo.InvariantCulture, out n)}: ASCII digits only, no sign or
     * whitespace, null on overflow. As in .NET, trailing NUL characters are ignored.
     */
    static Integer parseDigits(String s) {
        return parseInt32(s, false);
    }

    /**
     * {@code int.TryParse(s, out n)} ({@code NumberStyles.Integer}): leading and trailing U+0009 to U+000D and U+0020,
     * one leading {@code +} or {@code -}, ASCII digits, null on overflow; trailing NULs are ignored. The signs are the
     * invariant culture's, as the host's culture gives them.
     */
    static Integer parseInteger(String s) {
        return parseInt32(s, true);
    }

    private static Integer parseInt32(String s, boolean integerStyle) {
        int index = 0, length = s.length();
        if (integerStyle) while (index < length && isNumberWhite(s.charAt(index))) index++;
        boolean negative = false;
        if (integerStyle && index < length && (s.charAt(index) == '-' || s.charAt(index) == '+')) {
            negative = s.charAt(index) == '-';
            index++;
        }
        if (index >= length || s.charAt(index) < '0' || s.charAt(index) > '9') return null;
        long value = 0;
        boolean overflow = false;
        for (; index < length && s.charAt(index) >= '0' && s.charAt(index) <= '9'; index++) {
            if (!overflow) {
                value = value * 10 + (s.charAt(index) - '0');
                if (value > 2147483648L) overflow = true;
            }
        }
        if (integerStyle) while (index < length && isNumberWhite(s.charAt(index))) index++;
        for (; index < length; index++) if (s.charAt(index) != '\0') return null;
        long signed = negative ? -value : value;
        if (overflow || signed > Integer.MAX_VALUE || signed < Integer.MIN_VALUE) return null;
        return (int) signed;
    }

    /** A .NET regular expression: {@code \n} is the only line terminator and {@code IsMatch} searches. */
    static Pattern regex(String pattern) {
        return Pattern.compile(pattern, Pattern.UNIX_LINES);
    }

    static boolean isMatch(Pattern pattern, String value) {
        return pattern.matcher(value).find();
    }

    private static final Pattern DIGEST = regex("^sha256:[a-f0-9]{64}$");
    private static final Pattern REFUSAL_CODE = regex("^CONTENT_[A-Z_]{1,70}$");

    static boolean digest(String value) {
        return isMatch(DIGEST, value);
    }

    /** Text with each unpaired surrogate replaced by U+FFFD, as .NET's replacement fallbacks encode it. */
    private static String wellFormed(String value) {
        StringBuilder fixed = null;
        for (int index = 0; index < value.length(); index++) {
            char c = value.charAt(index);
            boolean paired = Character.isHighSurrogate(c) && index + 1 < value.length()
                && Character.isLowSurrogate(value.charAt(index + 1));
            if (paired) {
                if (fixed != null) fixed.append(c).append(value.charAt(index + 1));
                index++;
            } else if (Character.isSurrogate(c)) {
                if (fixed == null) fixed = new StringBuilder(value.substring(0, index));
                fixed.append('�');
            } else if (fixed != null) {
                fixed.append(c);
            }
        }
        return fixed == null ? value : fixed.toString();
    }

    /** {@code Encoding.UTF8.GetBytes}: an unpaired surrogate is written as U+FFFD. */
    static byte[] utf8(String value) {
        return wellFormed(value).getBytes(StandardCharsets.UTF_8);
    }

    /**
     * {@code Uri.EscapeDataString}: the RFC 3986 unreserved characters stay, everything else is percent-encoded as
     * UTF-8 with uppercase hex (an unpaired surrogate as U+FFFD).
     */
    static String escapeDataString(String value) {
        StringBuilder escaped = new StringBuilder();
        for (byte b : utf8(value)) {
            int c = b & 0xFF;
            if (c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '-' || c == '.' || c == '_'
                || c == '~') {
                escaped.append((char) c);
            } else {
                escaped.append('%').append(Character.toUpperCase(Character.forDigit(c >> 4, 16)))
                    .append(Character.toUpperCase(Character.forDigit(c & 15, 16)));
            }
        }
        return escaped.toString();
    }

    static String hash(byte[] bytes) {
        try {
            return "sha256:" + HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException missing) {
            throw new IllegalStateException(missing);
        }
    }

    static String base64(byte[] bytes) {
        return Base64.getEncoder().encodeToString(bytes);
    }

    /**
     * {@code Convert.FromBase64String}, null where it throws FormatException. The JDK's decoder accepts a little that
     * .NET refuses (missing padding) and refuses a little that .NET accepts (whitespace), but every caller then requires
     * the length for the declared byte count and the canonical re-encoding, so the outcome is the same.
     */
    static byte[] fromBase64(String encoded) {
        try {
            return Base64.getDecoder().decode(encoded);
        } catch (IllegalArgumentException invalid) {
            return null;
        }
    }

    /**
     * The length of the UTF-8 sequence at {@code index}: positive for a well-formed sequence (Unicode Table 3-7),
     * 0 for a well-formed prefix the bytes before {@code end} cut short, and {@code -k} for an ill-formed maximal
     * subpart of {@code k} bytes, which .NET's decoders replace with one U+FFFD.
     */
    static int utf8Sequence(byte[] bytes, int index, int end) {
        int lead = bytes[index] & 0xFF;
        if (lead < 0x80) return 1;
        int trailing, low = 0x80, high = 0xBF;
        if (lead >= 0xC2 && lead <= 0xDF) {
            trailing = 1;
        } else if (lead >= 0xE0 && lead <= 0xEF) {
            trailing = 2;
            if (lead == 0xE0) low = 0xA0;
            if (lead == 0xED) high = 0x9F;
        } else if (lead >= 0xF0 && lead <= 0xF4) {
            trailing = 3;
            if (lead == 0xF0) low = 0x90;
            if (lead == 0xF4) high = 0x8F;
        } else {
            return -1;
        }
        for (int k = 1; k <= trailing; k++) {
            if (index + k >= end) return 0;
            int next = bytes[index + k] & 0xFF;
            if (next < (k == 1 ? low : 0x80) || next > (k == 1 ? high : 0xBF)) return -k;
        }
        return trailing + 1;
    }

    /** {@code new UTF8Encoding(false, true).GetString(bytes)} succeeds. */
    static boolean strictUtf8(byte[] bytes) {
        for (int index = 0; index < bytes.length; ) {
            int length = utf8Sequence(bytes, index, bytes.length);
            if (length <= 0) return false;
            index += length;
        }
        return true;
    }

    // ------------------------------------------------------------------ representations

    public static Map<String, Object> response(Object body) {
        return response(body, 200);
    }

    public static Map<String, Object> response(Object body, int status) {
        return Json.object(
            "contractId", "api-response.v1", "status", (long) status,
            "headers", Json.object(
                "content-type", "application/json; charset=utf-8", "cache-control", "no-store",
                "x-content-type-options", "nosniff", "x-robots-tag", "noindex, nofollow"),
            "body", body);
    }

    static Map<String, Object> error(String code, int status) {
        return response(Json.object("error", Json.object("code", code)), status);
    }

    static Map<String, Object> config(ExecutionContext context) {
        return asObject(at(at(context.configuration(), "binding"), "configuration"));
    }

    static Map<String, Object> dispatch(Object input, String capability, Object request) {
        Map<String, Object> next = asObject(Json.copy(input));
        next.remove("result");
        next.put("executionTarget", capability);
        next.put("executionNamespace", "sidefx:capabilities");
        next.put("executionScenario", capability);
        next.put("inputType", "json");
        next.put("dispatchRequest", Json.copy(request));
        return next;
    }

    static Map<String, Object> terminal(Object input, Object response) {
        Map<String, Object> next = dispatch(input, "answer-api-response", response);
        next.put("terminalResponse", Json.copy(response));
        return next;
    }

    static Map<String, Object> skip(Object input) {
        return dispatch(input, "answer-api-response", response(Json.object("contractId", "content-stage-skipped.v1")));
    }

    public static Map<String, Object> summary(Object source) {
        return summary(source, false);
    }

    public static Map<String, Object> summary(Object source, boolean retained) {
        return Json.object(
            "contractId", "content-summary.v1",
            "sourceReference", retained
                ? Json.object("kind", "retained-digest", "contentDigest", Json.copy(at(source, "contentDigest")))
                : Json.object("kind", "owned-artifact", "artifactId", Json.copy(at(source, "artifactId"))),
            "contentRevision", Json.copy(at(source, "contentDigest")), "contentDigest", Json.copy(at(source, "contentDigest")),
            "byteLength", Json.copy(at(source, "byteLength")), "filename", Json.copy(at(source, "filename")),
            "title", Json.copy(at(source, "filename")), "mediaType", "text/html", "encoding", "utf-8",
            "collectionId", Json.copy(at(source, "collectionId")), "updatedAt", Json.copy(at(source, "producedAt")),
            "producerCapabilityId", Json.copy(at(source, "capabilityId")), "producerRunId", Json.copy(at(source, "runId")));
    }

    // ------------------------------------------------------------------ stage 0: selection

    public static Object prepare(Object input, ExecutionContext context) {
        String operation = text(at(config(context), "operation"));
        Map<String, Object> frame;
        if (operation.equals("publish") || operation.equals("update")) {
            try {
                Map<String, Object> intent = PublicationProjection.intent(input, operation);
                Object reference = intent.get("sourceReference");
                Map<String, Object> selection = Json.object(
                    "principalId", Json.copy(at(input, "principalId")), "contentDigest", Json.copy(intent.get("contentDigest")),
                    "revision", Json.copy(intent.get("contentRevision")), "artifactId", Json.copy(at(reference, "artifactId")));
                frame = prepareRead(selection, text(at(reference, "kind")).equals("owned-artifact") ? "revision" : "resolve",
                    text(at(config(context), "sourceCapabilityId")));
                frame.put("publicationIntent", intent);
            } catch (PublicationProjection.InvalidIntent invalid) {
                frame = terminal(input, error("CONTENT_WRITE_INVALID", 400));
            }
        } else {
            frame = prepareRead(input, operation, text(at(config(context), "sourceCapabilityId")));
        }
        String key = requestKey(context);
        if (key.isEmpty() || !key.equals(text(at(input, "requestExecutionId")))) {
            return terminal(frame, error("CONTENT_REQUEST_CONTEXT_MISSING", 502));
        }
        if (CONTINUATIONS.size() >= 64) return terminal(frame, error("CONTENT_REQUEST_CAPACITY_EXCEEDED", 503));
        Continuation state = new Continuation(frame, text(at(input, "principalId")));
        if (CONTINUATIONS.putIfAbsent(key, state) != null) return terminal(frame, error("CONTENT_REQUEST_CONTEXT_REUSED", 502));
        // C# also registers the request's cancellation to remove this state. Java has no such hook: the 195 s
        // lifetime, the expiry sweep and the final stage remove it.
        return frame;
    }

    public static Map<String, Object> prepareRead(Object input, String operation) {
        return prepareRead(input, operation, "read-owned-html-source");
    }

    private static Map<String, Object> refuse(String operation, String code, int status) {
        return Json.object(
            "operation", operation, "executionTarget", "answer-api-response", "executionNamespace", "sidefx:capabilities",
            "executionScenario", "answer-api-response", "inputType", "json", "dispatchRequest", error(code, status));
    }

    public static Map<String, Object> prepareRead(Object input, String operation, String sourceCapabilityId) {
        String principal = guid(text(at(input, "principalId")));
        if (principal == null) return refuse(operation, "CALLER_REQUIRED", 401);
        if (!in(operation, "library", "revision", "resolve", "body", "retained-body", "asset", "retained-asset")) {
            return refuse(operation, "CONTENT_OPERATION_INVALID", 400);
        }
        Map<String, Object> request = Json.object("principalId", principal);
        for (String name : new String[] {"artifactId", "collectionId"}) {
            String value = text(at(input, name));
            if (value.isEmpty()) continue;
            String id = guid(value);
            if (id == null) return refuse(operation, "INVALID_CONTENT_SELECTION", 400);
            request.put(name, id);
        }
        String contentDigest = text(at(input, "contentDigest"));
        String revision = text(at(input, "revision"));
        if (!contentDigest.isEmpty() && !digest(contentDigest) || !revision.isEmpty() && !digest(revision)) {
            return refuse(operation, "INVALID_CONTENT_SELECTION", 400);
        }
        if (!contentDigest.isEmpty() && !revision.isEmpty() && !contentDigest.equals(revision)) {
            return refuse(operation, "CONTENT_REFERENCE_MISMATCH", 409);
        }
        if (!contentDigest.isEmpty() || !revision.isEmpty()) request.put("contentDigest", !contentDigest.isEmpty() ? contentDigest : revision);
        if (in(operation, "revision", "body", "asset") && request.get("artifactId") == null
            || in(operation, "resolve", "retained-body", "retained-asset") && contentDigest.isEmpty()) {
            return refuse(operation, "INVALID_CONTENT_SELECTION", 400);
        }
        if (in(operation, "body", "retained-body", "asset", "retained-asset") && revision.isEmpty()) {
            return refuse(operation, "INVALID_CONTENT_SELECTION", 400);
        }
        if (in(operation, "asset", "retained-asset")) {
            String path = text(at(input, "path"));
            if (path.length() < 1 || path.length() > 512
                || path.chars().anyMatch(c -> Character.isISOControl(c) || c == '\\' || c == '%' || c == '?' || c == '#')
                || split(path, '/').stream().anyMatch(part -> in(part, "", ".", ".."))) {
                return refuse(operation, "INVALID_CONTENT_SELECTION", 400);
            }
            request.put("assetPath", path);
        }
        int limit = 100;
        int offset = 0;
        String scope = hash(utf8(principal + "\n" + text(request.get("collectionId")))).substring(7, 23);
        if (operation.equals("library")) {
            if (!in(text(at(input, "mediaType")), "", "text/html")) return refuse(operation, "UNSUPPORTED_CONTENT_TYPE", 400);
            String count = text(at(input, "limit"));
            if (!count.isEmpty()) {
                Integer parsed = parseDigits(count);
                if (parsed == null || parsed < 1 || parsed > 100) return refuse(operation, "INVALID_CONTENT_SELECTION", 400);
                limit = parsed;
            }
            String cursor = text(at(input, "cursor"));
            if (!cursor.isEmpty()) {
                List<String> parts = split(cursor, '.');
                Integer parsed = null;
                if (parts.size() != 3 || !parts.get(0).equals("v1") || !parts.get(1).equals(scope)
                    || (parsed = parseDigits(parts.get(2))) == null || parsed < 0 || parsed > 100000) {
                    return refuse(operation, "CONTENT_CURSOR_INVALID", 400);
                }
                offset = parsed;
            }
        }
        request.put("limit", (long) (operation.equals("library") ? limit : 1));
        request.put("offset", (long) offset);
        request.put("includeBody", !operation.equals("library"));
        request.put("includeAssets", in(operation, "revision", "resolve", "asset", "retained-asset"));
        return Json.object(
            "operation", operation, "cursorScope", scope, "selection", Json.copy(request),
            "executionTarget", sourceCapabilityId, "executionNamespace", "sidefx:capabilities",
            "executionScenario", sourceCapabilityId, "inputType", "json", "dispatchRequest", request);
    }

    // ------------------------------------------------------------------ stage 1: producer receipts

    public static Object receipts(Object input, ExecutionContext context) {
        return resume(input, context, 1, frame -> prepareReceipts(frame, text(at(config(context), "receiptCapabilityId"))));
    }

    static Object prepareReceipts(Object input, String receiptCapabilityId) {
        Object owned = at(input, "result");
        if (text(opt(owned, "contractId")).equals("api-response.v1")) return terminal(input, owned);
        if (!text(opt(owned, "contractId")).equals("owned-html-source.v1") || !in(text(opt(owned, "status")), "READ", "NOT_FOUND")
            || !(opt(owned, "items") instanceof List<?> items)) {
            return terminal(input, error("CONTENT_SOURCE_UNAVAILABLE", 502));
        }
        Object selection = at(input, "selection");
        String operation = text(at(input, "operation"));
        Map<String, Object> next = asObject(Json.copy(input));
        next.put("ownedResult", Json.copy(owned));
        // A collection owns artifact addresses. Retained producer receipts have no collection membership.
        if (!text(at(selection, "collectionId")).isEmpty() || in(operation, "revision", "body", "asset")
            || !operation.equals("library") && items.size() != 0) {
            next.put("receiptsResult", Json.object(
                "contractId", "principal-html-receipts.v1", "status", "READ", "matchingCount", 0L, "items", Json.array()));
            return skip(next);
        }
        Map<String, Object> request = Json.object("principalId", Json.copy(at(selection, "principalId")), "limit", 1L, "offset", 0L);
        request.put("includeBody", !operation.equals("library"));
        if (operation.equals("library")) {
            int total = intValue(at(owned, "matchingCount"));
            int offset = intValue(at(selection, "offset"));
            request.put("offset", (long) Math.max(0, offset - total));
            request.put("limit", (long) Math.max(1, intValue(at(selection, "limit")) - items.size()));
        } else {
            request.put("contentDigest", Json.copy(at(selection, "contentDigest")));
        }
        return dispatch(next, receiptCapabilityId, request);
    }

    // ------------------------------------------------------------------ stage 2: retained body reference

    public static Object bodyReference(Object input, ExecutionContext context) {
        return resume(input, context, 2, frame -> prepareRetainedBody(frame, text(at(config(context), "retainedCapabilityId"))));
    }

    static Object prepareRetainedBody(Object input, String retainedCapabilityId) {
        Object terminal = at(input, "terminalResponse");
        if (terminal != null) return terminal(input, terminal);
        Object receipts = at(input, "receiptsResult");
        if (receipts == null) receipts = at(input, "result");
        if (!text(opt(receipts, "contractId")).equals("principal-html-receipts.v1") || !in(text(opt(receipts, "status")), "READ", "NOT_FOUND")
            || !(opt(receipts, "items") instanceof List<?> items)) {
            return terminal(input, error("CONTENT_RECEIPTS_UNAVAILABLE", 502));
        }
        Map<String, Object> next = asObject(Json.copy(input));
        next.put("receiptsResult", Json.copy(receipts));
        if (text(at(input, "operation")).equals("library")
            || opt(at(input, "ownedResult"), "items") instanceof List<?> owned && owned.size() != 0) {
            return skip(next);
        }
        if (!in(text(at(input, "operation")), "resolve", "retained-body", "retained-asset") || items.size() != 1) {
            return terminal(next, error("CONTENT_NOT_FOUND_OR_DENIED", 404));
        }
        Object receipt = items.get(0);
        Integer length = null;
        if (!digest(text(at(receipt, "contentDigest")))
            || !text(at(receipt, "contentDigest")).equals(text(opt(at(input, "selection"), "contentDigest")))
            || (length = integer(at(receipt, "byteLength"))) == null || length < 1 || length > 8388608) {
            return terminal(next, error("CONTENT_RECEIPT_INVALID", 502));
        }
        next.put("retainedReceipt", Json.copy(receipt));
        // Some producers retain the original HTML in the owned completion
        // receipt rather than the separate content-object store.
        if (isValue(at(receipt, "contentBase64"))) return skip(next);
        return dispatch(next, retainedCapabilityId, Json.object("contentDigest", Json.copy(at(receipt, "contentDigest"))));
    }

    // ------------------------------------------------------------------ stage 3: projection

    public static ProviderOutcome project(Object input, ExecutionContext context) {
        Object frame = resume(input, context, 3, null);
        try {
            return new ProviderOutcome(projectRead(frame, config(context)));
        } catch (AnalysisTimeout timeout) {
            return new ProviderOutcome(error("CONTENT_ANALYSIS_TIMEOUT", 503));
        } catch (Json.InvalidData integrity) {
            return new ProviderOutcome(error("CONTENT_INTEGRITY_FAILURE", 502));
        } catch (IOException unavailable) {
            return new ProviderOutcome(error("CONTENT_ANALYSIS_UNAVAILABLE", 503));
        }
    }

    public static ProviderOutcome preparePublication(Object input, ExecutionContext context) {
        Object frame = resume(input, context, 3, null);
        Object response;
        try {
            response = projectRead(frame, config(context));
        } catch (IOException | Json.InvalidData | AnalysisTimeout unavailable) {
            return new ProviderOutcome(terminal(frame, error("CONTENT_PACKAGE_UNAVAILABLE", 503)));
        }
        Integer status = intOrNull(at(response, "status"));
        if (status == null || status != 200 || !(at(frame, "publicationIntent") instanceof Map<?, ?> intent)) {
            return new ProviderOutcome(terminal(frame, response));
        }
        Object pack = at(response, "body");
        Object descriptor = at(pack, "descriptor");
        if (!text(at(descriptor, "dependencyStatus")).equals("COMPLETE")) {
            return new ProviderOutcome(terminal(frame, error("CONTENT_DEPENDENCIES_INCOMPLETE", 422)));
        }
        if (!text(at(descriptor, "contentDigest")).equals(text(intent.get("contentDigest")))
            || !text(opt(at(descriptor, "dependencyManifest"), "manifestDigest")).equals(text(intent.get("manifestDigest")))) {
            return new ProviderOutcome(terminal(frame, error("CONTENT_REVISION_CHANGED", 409)));
        }
        Map<String, Object> request = asObject(Json.copy(intent));
        request.put("intent", Json.copy(intent));
        request.put("principalId", Json.copy(at(at(frame, "selection"), "principalId")));
        request.put("package", Json.copy(pack));
        return new ProviderOutcome(dispatch(frame, text(at(config(context), "writerCapabilityId")), request));
    }

    static Object projectRead(Object input, Map<String, Object> configuration) throws IOException {
        Object terminal = at(input, "terminalResponse");
        if (terminal != null) return Json.copy(terminal);
        Object result = at(input, "ownedResult");
        if (result == null) result = at(input, "result");
        Object receipt = at(input, "retainedReceipt");
        if (receipt != null) {
            Map<String, Object> receiptSource = asObject(Json.copy(receipt));
            if (receiptSource.get("contentBase64") == null) {
                Object retained = at(input, "result");
                if (!text(opt(retained, "contractId")).equals("retained-artifact.v1") || !text(opt(retained, "status")).equals("READ")
                    || !text(opt(retained, "contentDigest")).equals(text(at(receipt, "contentDigest")))
                    || !sameJson(opt(retained, "byteLength"), at(receipt, "byteLength"))) {
                    return error("CONTENT_RETAINED_BYTES_UNAVAILABLE", 502);
                }
                receiptSource.put("contentBase64", Boolean.TRUE.equals(boolOrNull(at(retained, "isText")))
                    ? base64(utf8(text(at(retained, "text")))) : Json.copy(at(retained, "contentBase64")));
            }
            result = Json.object("contractId", "owned-html-source.v1", "status", "READ", "items", Json.array(receiptSource));
        }
        if (text(opt(result, "contractId")).equals("api-response.v1")) return Json.copy(result);
        if (!text(opt(result, "contractId")).equals("owned-html-source.v1")) return error("CONTENT_SOURCE_UNAVAILABLE", 502);
        if (text(at(result, "status")).equals("NOT_FOUND")) return error("CONTENT_NOT_FOUND_OR_DENIED", 404);
        if (!text(at(result, "status")).equals("READ") || !(at(result, "items") instanceof List<?> items)) {
            return error("CONTENT_SOURCE_UNAVAILABLE", 502);
        }
        String operation = text(at(input, "operation"));
        if (operation.equals("library")) {
            int offset = intValue(at(result, "offset"));
            int total = intValue(at(result, "matchingCount"));
            List<Object> summaries = Json.array();
            for (Object item : items) summaries.add(summary(item));
            Object receiptResult = at(input, "receiptsResult");
            if (opt(receiptResult, "items") instanceof List<?> retainedItems) {
                total += intValue(at(receiptResult, "matchingCount"));
                int limit = intValue(at(at(input, "selection"), "limit"));
                int take = Math.max(0, limit - summaries.size());
                for (int index = 0; index < retainedItems.size() && index < take; index++) {
                    summaries.add(summary(retainedItems.get(index), true));
                }
            }
            int reached = offset + summaries.size();
            return response(Json.object(
                "contractId", "content-library.v1", "items", summaries, "coverage", "partial",
                "nextCursor", reached < total ? "v1." + text(at(input, "cursorScope")) + "." + reached : null,
                "matchingCount", (long) total, "coverageDetail", Json.object(
                    "ownedArtifacts", "read",
                    "retainedDigests", receiptResult == null ? "required-service-work" : "completed-root-producer-runs",
                    "nestedProducerReceipts", "required-service-work",
                    "pagination", "owned-addresses-then-retained-receipts; current reads, no snapshot guarantee")));
        }
        if (items.size() != 1) return error("CONTENT_NOT_FOUND_OR_DENIED", 404);
        Object source = items.get(0);
        Object selection = at(input, "selection");
        if (selection == null) selection = at(input, "dispatchRequest");
        String selectedArtifact, selectedDigest;
        if (!(selection instanceof Map<?, ?>)
            || !(selectedArtifact = text(at(selection, "artifactId"))).isEmpty() && !selectedArtifact.equals(text(at(source, "artifactId")))
            || !(selectedDigest = text(opt(selection, "contentDigest"))).isEmpty() && !selectedDigest.equals(text(at(source, "contentDigest")))) {
            return error("CONTENT_REFERENCE_MISMATCH", 502);
        }
        String bodyError = text(at(source, "bodyError"));
        if (!bodyError.isEmpty()) return error(bodyError, bodyError.equals("CONTENT_LIMIT_EXCEEDED") ? 413 : 502);
        Integer length = integer(at(source, "byteLength"));
        if (length == null || length < 1 || length > 8388608) return error("CONTENT_LIMIT_EXCEEDED", 413);
        String encoded = text(at(source, "contentBase64"));
        if (encoded.length() != ((length + 2) / 3) * 4) return error("CONTENT_ENCODING_INVALID", 502);
        byte[] bytes = fromBase64(encoded);
        if (bytes == null) return error("CONTENT_ENCODING_INVALID", 502);
        if (!base64(bytes).equals(encoded)) return error("CONTENT_ENCODING_INVALID", 502);
        if (bytes.length != length || !hash(bytes).equals(text(at(source, "contentDigest")))) {
            return error("CONTENT_INTEGRITY_FAILURE", 502);
        }
        if (!strictUtf8(bytes)) return error("CONTENT_ENCODING_INVALID", 502);
        if (in(operation, "body", "retained-body")) {
            return response(Json.object(
                "contractId", "content-bytes.v1", "contentDigest", Json.copy(at(source, "contentDigest")), "byteLength", (long) bytes.length,
                "mediaType", "text/html", "encoding", "utf-8", "base64", base64(bytes)));
        }
        String assetError = text(at(source, "assetError"));
        if (!assetError.isEmpty()) return error(assetError, assetError.contains("LIMIT") ? 413 : 422);
        List<Object> assets = at(source, "assets") instanceof List<?> declared ? asArray(declared) : Json.array();
        Map<String, Object> analysisInput = Json.object(
            "filename", Json.copy(at(source, "filename")),
            "html", Json.object("contentDigest", Json.copy(at(source, "contentDigest")), "byteLength", (long) bytes.length, "base64", base64(bytes)),
            "assets", Json.copy(assets));
        Object analysis = analyze(analysisInput, configuration);
        if (text(at(analysis, "status")).equals("REFUSED") && isMatch(REFUSAL_CODE, text(at(analysis, "code")))) {
            return error(text(at(analysis, "code")), text(at(analysis, "code")).contains("LIMIT") ? 413 : 422);
        }
        if (!text(at(analysis, "contractId")).equals("content-package-analysis.v1") || !in(text(at(analysis, "status")), "COMPLETE", "INCOMPLETE")
            || !text(at(analysis, "contentDigest")).equals(hash(bytes))) {
            return error("CONTENT_ANALYSIS_UNAVAILABLE", 503);
        }
        List<Object> entries = asArray(at(at(analysis, "dependencyManifest"), "entries"));
        List<Object> included = Json.array();
        for (Object entry : entries) {
            Object asset = singleOrDefault(assets, x -> text(opt(x, "path")).equals(text(opt(entry, "path"))));
            if (asset == null) return error("CONTENT_DEPENDENCY_NOT_DECLARED", 404);
            Map<String, Object> carrier = assetBytes(asset);
            for (String field : new String[] {"contentDigest", "byteLength", "mediaType"}) {
                if (!sameJson(at(entry, field), carrier.get(field))) throw new Json.InvalidData("CONTENT_DEPENDENCY_MISMATCH");
            }
            included.add(Json.copy(asset));
        }
        if (in(operation, "asset", "retained-asset")) {
            if (!text(at(analysis, "status")).equals("COMPLETE")) return error("CONTENT_DEPENDENCIES_INCOMPLETE", 422);
            Object chosen = selection;
            Object asset = singleOrDefault(included, x -> text(opt(x, "path")).equals(text(opt(chosen, "assetPath"))));
            return asset == null ? error("CONTENT_DEPENDENCY_NOT_DECLARED", 404) : response(assetBytes(asset));
        }
        Map<String, Object> descriptor = summary(source, operation.equals("resolve"));
        descriptor.put("contractId", "content-revision.v1");
        descriptor.put("encodedFilename", escapeDataString(text(at(source, "filename"))));
        if (!text(at(analysis, "title")).isEmpty()) descriptor.put("title", Json.copy(at(analysis, "title")));
        descriptor.put("language", Json.copy(at(analysis, "language")));
        descriptor.put("dependencyManifest", Json.copy(at(analysis, "dependencyManifest")));
        descriptor.put("dependencyStatus", Json.copy(at(analysis, "status")));
        descriptor.put("unresolvedDependencies", Json.copy(at(analysis, "unresolved")));
        descriptor.put("navigationReferences", Json.copy(at(analysis, "navigation")));
        descriptor.put("assetScope", Json.copy(at(source, "assetScope")));
        Map<String, Object> profile = renderingProfile(source, analysis, configuration);
        for (Map.Entry<String, Object> entry : profile.entrySet()) descriptor.put(entry.getKey(), Json.copy(entry.getValue()));
        boolean ready = text(at(analysis, "status")).equals("COMPLETE");
        descriptor.put("availability", Json.object(
            "download", Json.object("available", true),
            "preview", Json.object("available", ready, "reason", ready ? null : "CONTENT_DEPENDENCIES_INCOMPLETE"),
            "publish", Json.object("available", ready, "reason", ready ? null : "CONTENT_DEPENDENCIES_INCOMPLETE")));
        if (at(input, "publicationIntent") instanceof Map<?, ?>) {
            return response(Json.object("descriptor", descriptor, "base64", base64(bytes), "assets", included));
        }
        return response(descriptor);
    }

    /**
     * {@code Enumerable.SingleOrDefault(predicate)}: the one matching element (which may itself be JSON null), null when
     * none matches, and InvalidOperationException's counterpart when a second element matches.
     */
    static Object singleOrDefault(List<Object> items, java.util.function.Predicate<Object> predicate) {
        for (int index = 0; index < items.size(); index++) {
            Object candidate = items.get(index);
            if (!predicate.test(candidate)) continue;
            for (int later = index + 1; later < items.size(); later++) {
                if (predicate.test(items.get(later))) throw new IllegalStateException("Sequence contains more than one matching element");
            }
            return candidate;
        }
        return null;
    }

    static Map<String, Object> assetBytes(Object asset) {
        Integer length = integer(at(asset, "byteLength"));
        if (length == null || length < 1 || length > 8388608) throw new Json.InvalidData("CONTENT_ASSET_LENGTH_INVALID");
        String encoded = text(at(asset, "base64"));
        byte[] bytes = fromBase64(encoded);
        if (bytes == null) throw new Json.InvalidData("CONTENT_ASSET_ENCODING_INVALID");
        if (encoded.length() != ((length + 2) / 3) * 4 || !base64(bytes).equals(encoded) || bytes.length != length
            || !hash(bytes).equals(text(at(asset, "contentDigest")))) {
            throw new Json.InvalidData("CONTENT_ASSET_INTEGRITY_FAILURE");
        }
        String media = text(at(asset, "mediaType"));
        if (!in(media, "text/css", "image/png", "image/jpeg", "image/webp", "image/gif", "image/svg+xml", "font/woff", "font/woff2",
            "audio/mpeg", "video/mp4")) {
            throw new Json.InvalidData("CONTENT_ASSET_TYPE_INVALID");
        }
        boolean textual = in(media, "text/css", "image/svg+xml");
        if (textual && !strictUtf8(bytes)) throw new Json.InvalidData("CONTENT_ASSET_ENCODING_INVALID");
        return Json.object(
            "contractId", "content-bytes.v1", "contentDigest", Json.copy(at(asset, "contentDigest")), "byteLength", (long) length,
            "mediaType", media, "encoding", textual ? "utf-8" : "binary", "base64", encoded);
    }

    static Map<String, Object> renderingProfile(Object source, Object analysis, Map<String, Object> configuration) {
        Object declared = configuration.get("interactiveProfile");
        List<Object> scripts = at(analysis, "executableInlineScriptDigests") instanceof List<?> observed ? asArray(observed) : Json.array();
        boolean interactive = declared instanceof Map<?, ?> && !positive(intOrNull(at(analysis, "externalScripts")))
            && text(at(source, "capabilityId")).equals(text(at(declared, "capabilityId")))
            && text(at(source, "rendererId")).equals(text(at(declared, "rendererId")))
            && digest(text(at(source, "rendererDigest"))) && text(at(source, "rendererDigest")).equals(text(at(declared, "rendererDigest")))
            && scripts.size() == 1 && digest(text(scripts.get(0))) && text(scripts.get(0)).equals(text(at(declared, "scriptDigest")));
        String articleVersion = opt(at(analysis, "dependencyManifest"), "entries") instanceof List<?> entries && entries.size() > 0 ? "2" : "1";
        return Json.object(
            "renderingProfileId", interactive ? text(at(declared, "profileId")) : "article",
            "renderingProfileVersion", interactive ? text(at(declared, "profileVersion")) : articleVersion,
            "renderingProfile", interactive ? "interactive-document.v1" : "static-article.v" + articleVersion,
            "interactionStatus", interactive ? "read-only-interactions"
                : scripts.size() == 0 && !positive(intOrNull(at(analysis, "externalScripts"))) ? "static" : "scripts-disabled",
            "scriptDigests", interactive ? Json.copy(scripts) : Json.array(),
            "rendererId", Json.copy(at(source, "rendererId")), "rendererDigest", Json.copy(at(source, "rendererDigest")));
    }

    /** {@code is > 0} on an {@code int?}. */
    private static boolean positive(Integer value) {
        return value != null && value > 0;
    }

    // ------------------------------------------------------------------ the package analyzer

    /** The analysis did not finish within its 30 s bound (C#'s OperationCanceledException from the linked bound). */
    static final class AnalysisTimeout extends RuntimeException {
        AnalysisTimeout() {
            super("CONTENT_ANALYSIS_TIMEOUT");
        }
    }

    /** The analyzer could not be started (C#'s Win32Exception from {@code Process.Start}): not an IOException. */
    static final class StartFailure extends RuntimeException {
        StartFailure(String fileName, Throwable cause) {
            super("An error occurred trying to start process '" + fileName + "'", cause);
        }
    }

    static final int ANALYSIS_OUTPUT_LIMIT = 2 * 1024 * 1024;
    static final long ANALYSIS_BOUND_NANOS = TimeUnit.SECONDS.toNanos(30);
    private static final ExecutorService IO = Executors.newCachedThreadPool(daemon("content-analysis-io"));

    /**
     * Runs {@code <python> -I -S -B <analyzer>} with an empty environment, writes the request as JSON to its standard
     * input and parses its standard output, all within 30 s. Standard output and standard error are each read
     * concurrently and refused past 2*1024*1024 characters; a reader that refuses stops draining its pipe, as in C#.
     * A non-zero exit is an IOException. Whatever happens, a process still running at the end is killed with its
     * descendants.
     */
    static Object analyze(Object request, Map<String, Object> configuration) throws IOException {
        long deadline = System.nanoTime() + ANALYSIS_BOUND_NANOS;
        String fileName = text(at(configuration, "python"));
        List<String> command = new ArrayList<>(List.of(fileName, "-I", "-S", "-B", text(at(configuration, "analyzer"))));
        Process child = start(fileName, command);
        try {
            Future<String> output = IO.submit(() -> readBounded(child.getInputStream(), StandardCharsets.UTF_8));
            Future<String> error = IO.submit(() -> readBounded(child.getErrorStream(), StandardCharsets.UTF_8));
            byte[] payload = Json.write(request).getBytes(StandardCharsets.UTF_8);
            Future<Void> written = IO.submit(() -> {
                try (OutputStream input = child.getOutputStream()) {
                    input.write(payload);
                    input.flush();
                }
                return null;
            });
            await(written, deadline);
            if (!child.waitFor(Math.max(0, deadline - System.nanoTime()), TimeUnit.NANOSECONDS)) throw new AnalysisTimeout();
            String received = await(output, deadline);
            await(error, deadline);
            if (child.exitValue() != 0) throw new IOException("CONTENT_ANALYSIS_EXIT_" + child.exitValue());
            return parseAnalysis(received);
        } catch (InterruptedException interrupted) {
            // C#'s caller cancellation: not the bound, so not mapped to a response.
            Thread.currentThread().interrupt();
            throw new CancellationException("content analysis interrupted");
        } finally {
            if (child.isAlive()) killTree(child);
        }
    }

    /**
     * {@code HostedAcceptance.Parse} as C# runs it: {@link Json#parse} (depth 128, duplicate names refused), and then
     * C#'s second parse, {@code JsonNode.Parse(text)} at its default maximum depth of 64, refuses anything deeper.
     */
    static Object parseAnalysis(String text) {
        Object value = Json.parse(text);
        if (depth(value) > 64) throw new Json.Malformed("The maximum configured depth of 64 has been exceeded");
        return value;
    }

    private static int depth(Object value) {
        int deepest = 0;
        if (value instanceof Map<?, ?> map) {
            for (Object member : map.values()) deepest = Math.max(deepest, depth(member));
            return deepest + 1;
        }
        if (value instanceof List<?> list) {
            for (Object item : list) deepest = Math.max(deepest, depth(item));
            return deepest + 1;
        }
        return 0;
    }

    private static <T> T await(Future<T> task, long deadline) throws IOException, InterruptedException {
        try {
            return task.get(Math.max(0, deadline - System.nanoTime()), TimeUnit.NANOSECONDS);
        } catch (TimeoutException late) {
            throw new AnalysisTimeout();
        } catch (ExecutionException failed) {
            Throwable cause = failed.getCause();
            if (cause instanceof IOException io) throw io;
            if (cause instanceof RuntimeException runtime) throw runtime;
            if (cause instanceof Error fatal) throw fatal;
            throw new IllegalStateException(cause);
        }
    }

    /** {@code Kill(entireProcessTree: true)}: the process and every descendant it has now. */
    private static void killTree(Process child) {
        List<ProcessHandle> descendants = child.descendants().toList();
        child.destroyForcibly();
        for (ProcessHandle descendant : descendants) descendant.destroyForcibly();
    }

    /** {@code Process.Start} with {@code UseShellExecute = false} on Unix, including .NET's program resolution. */
    private static Process start(String fileName, List<String> command) {
        if (fileName.isEmpty()) throw new IllegalStateException("Cannot start process because a file name has not been provided.");
        String resolved = resolvePath(fileName);
        if (resolved == null || Files.isDirectory(Path.of(resolved))) throw new StartFailure(fileName, null);
        command.set(0, resolved);
        ProcessBuilder builder = new ProcessBuilder(command);
        builder.environment().clear();
        try {
            return builder.start();
        } catch (IOException failure) {
            throw new StartFailure(fileName, failure);
        }
    }

    /**
     * .NET's {@code Process.ResolvePath} on Unix: a rooted name as given; otherwise the file beside the running
     * executable, then in the current directory, then the first executable one on this process's PATH.
     */
    static String resolvePath(String fileName) {
        if (fileName.startsWith("/")) return fileName;
        String processPath = ProcessHandle.current().info().command().orElse(null);
        if (processPath != null) {
            Path parent = Path.of(processPath).getParent();
            if (parent != null) {
                Path candidate = parent.resolve(fileName);
                if (Files.exists(candidate) && !Files.isDirectory(candidate)) return candidate.toString();
            }
        }
        Path current = Path.of(System.getProperty("user.dir")).resolve(fileName);
        if (Files.exists(current) && !Files.isDirectory(current)) return current.toString();
        String path = System.getenv("PATH");
        if (path != null) {
            for (String directory : split(path, ':')) {
                if (directory.isEmpty()) continue;
                Path candidate = Path.of(directory).resolve(fileName);
                if (Files.isExecutable(candidate) && !Files.isDirectory(candidate)) return candidate.toString();
            }
        }
        return null;
    }

    /**
     * One redirected output as the C# reads it: .NET's StreamReader (UTF-8 without BOM, but a byte order mark at the
     * start of the first read of two or more bytes selects its encoding and is skipped), replacing each ill-formed
     * maximal subpart with one U+FFFD, refused with IOException("CONTENT_ANALYSIS_LIMIT_EXCEEDED") once the text would
     * pass the limit. The refusing reader stops reading and leaves the pipe open.
     */
    static String readBounded(InputStream stream, Charset initial) throws IOException {
        StringBuilder text = new StringBuilder();
        Decoder decoder = Decoder.of(initial);
        boolean detect = true;
        byte[] chunk = new byte[4096];
        int count;
        while ((count = stream.read(chunk)) != -1) {
            int offset = 0;
            if (detect && count >= 2) {
                detect = false;
                int first = chunk[0] & 0xFF, second = chunk[1] & 0xFF;
                Charset selected = null;
                if (first == 0xFE && second == 0xFF) {
                    selected = StandardCharsets.UTF_16BE;
                    offset = 2;
                } else if (first == 0xFF && second == 0xFE) {
                    if (count < 4 || chunk[2] != 0 || chunk[3] != 0) {
                        selected = StandardCharsets.UTF_16LE;
                        offset = 2;
                    } else {
                        selected = Charset.forName("UTF-32LE");
                        offset = 4;
                    }
                } else if (count >= 3 && first == 0xEF && second == 0xBB && (chunk[2] & 0xFF) == 0xBF) {
                    selected = StandardCharsets.UTF_8;
                    offset = 3;
                } else if (count >= 4 && first == 0 && second == 0 && (chunk[2] & 0xFF) == 0xFE && (chunk[3] & 0xFF) == 0xFF) {
                    selected = Charset.forName("UTF-32BE");
                    offset = 4;
                } else if (count == 2) {
                    detect = true;
                }
                if (selected != null) decoder = Decoder.of(selected);
            }
            append(text, decoder.decode(chunk, offset, count - offset, false));
        }
        append(text, decoder.decode(chunk, 0, 0, true));
        return text.toString();
    }

    private static void append(StringBuilder text, String decoded) throws IOException {
        if (text.length() + decoded.length() > ANALYSIS_OUTPUT_LIMIT) throw new IOException("CONTENT_ANALYSIS_LIMIT_EXCEEDED");
        text.append(decoded);
    }

    /** A streaming decoder with .NET's replacement behavior. */
    private abstract static class Decoder {
        abstract String decode(byte[] bytes, int offset, int length, boolean end);

        static Decoder of(Charset charset) {
            if (charset.equals(StandardCharsets.UTF_16BE)) return new Utf16(true);
            if (charset.equals(StandardCharsets.UTF_16LE)) return new Utf16(false);
            if (charset.name().equals("UTF-32BE")) return new Utf32(true);
            if (charset.name().equals("UTF-32LE")) return new Utf32(false);
            return new Utf8();
        }

        /** UTF-8 replacing each ill-formed maximal subpart with one U+FFFD, as .NET's UTF8Encoding does. */
        private static final class Utf8 extends Decoder {
            private byte[] carry = new byte[0];

            @Override
            String decode(byte[] bytes, int offset, int length, boolean end) {
                byte[] work = new byte[carry.length + length];
                System.arraycopy(carry, 0, work, 0, carry.length);
                System.arraycopy(bytes, offset, work, carry.length, length);
                StringBuilder text = new StringBuilder();
                int index = 0, run = 0;
                while (index < work.length) {
                    int sequence = utf8Sequence(work, index, work.length);
                    if (sequence > 0) {
                        index += sequence;
                        continue;
                    }
                    text.append(new String(work, run, index - run, StandardCharsets.UTF_8));
                    run = index;
                    if (sequence == 0 && !end) break;
                    text.append('�');
                    index += sequence == 0 ? work.length - index : -sequence;
                    run = index;
                }
                if (index >= work.length) {
                    text.append(new String(work, run, work.length - run, StandardCharsets.UTF_8));
                    run = work.length;
                }
                carry = java.util.Arrays.copyOfRange(work, run, work.length);
                return text.toString();
            }
        }

        /**
         * UTF-16 as .NET's UnicodeEncoding decodes it with replacement: an unpaired surrogate is one U+FFFD and the
         * unit after an unpaired high surrogate is decoded on its own (the JDK's decoder swallows it).
         */
        private static final class Utf16 extends Decoder {
            private final boolean bigEndian;
            private int pendingByte = -1;
            private int high = -1;

            Utf16(boolean bigEndian) {
                this.bigEndian = bigEndian;
            }

            @Override
            String decode(byte[] bytes, int offset, int length, boolean end) {
                StringBuilder text = new StringBuilder();
                int index = offset, limit = offset + length;
                while (index < limit) {
                    if (pendingByte < 0) {
                        pendingByte = bytes[index++] & 0xFF;
                        continue;
                    }
                    int next = bytes[index++] & 0xFF;
                    char unit = (char) (bigEndian ? pendingByte << 8 | next : next << 8 | pendingByte);
                    pendingByte = -1;
                    if (high >= 0) {
                        if (Character.isLowSurrogate(unit)) {
                            text.append((char) high).append(unit);
                            high = -1;
                            continue;
                        }
                        text.append('�');
                        high = -1;
                    }
                    if (Character.isHighSurrogate(unit)) high = unit;
                    else text.append(Character.isLowSurrogate(unit) ? '�' : unit);
                }
                if (end) {
                    if (high >= 0) text.append('�');
                    if (pendingByte >= 0) text.append('�');
                    high = -1;
                    pendingByte = -1;
                }
                return text.toString();
            }
        }

        /** UTF-32 as .NET's UTF32Encoding decodes it with replacement: one U+FFFD per invalid unit or cut-off tail. */
        private static final class Utf32 extends Decoder {
            private final boolean bigEndian;
            private final byte[] unit = new byte[4];
            private int held;

            Utf32(boolean bigEndian) {
                this.bigEndian = bigEndian;
            }

            @Override
            String decode(byte[] bytes, int offset, int length, boolean end) {
                StringBuilder text = new StringBuilder();
                for (int index = offset; index < offset + length; index++) {
                    unit[held++] = bytes[index];
                    if (held < 4) continue;
                    held = 0;
                    long value = 0;
                    for (int k = 0; k < 4; k++) value = value << 8 | (unit[bigEndian ? k : 3 - k] & 0xFF);
                    if (value > 0x10FFFF || value >= 0xD800 && value <= 0xDFFF) text.append('�');
                    else text.appendCodePoint((int) value);
                }
                if (end && held > 0) {
                    text.append('�');
                    held = 0;
                }
                return text.toString();
            }
        }
    }

    private static ThreadFactory daemon(String name) {
        return runnable -> {
            Thread thread = new Thread(runnable, name);
            thread.setDaemon(true);
            return thread;
        };
    }
}
