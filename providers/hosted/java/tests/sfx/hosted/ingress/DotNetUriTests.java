package sfx.hosted.ingress;

import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import scenario.kernel.adapters.JsonDocuments;

/**
 * DotNetUri against .NET's own System.Uri.
 *
 * <p>Answers: every case of reference/dotnet-uri.reference.json, which reference/dotnet-uri-reference produces from
 * .NET 10 under InvariantGlobalization, parses the same way here: the same {@code UriFormatException} message, or the
 * same LocalPath, GetComponents(Query, UriEscaped) and GetComponents(Query, Unescaped). The cases are the differential
 * fuzzer's pick: every reachable condition outcome of the port, the subtle behaviours, and a sample of distinct paths.
 *
 * <p>Data: the port's {@code char.IsLetter} table is .NET's.
 *
 * <p>Refusals: a string without the prefix, and any other component or format, are refused rather than guessed.
 *
 * <pre>
 * java -cp &lt;kernel classes&gt;:&lt;provider classes&gt;:&lt;test classes&gt; sfx.hosted.ingress.DotNetUriTests tests/reference/dotnet-uri.reference.json
 * </pre>
 */
public final class DotNetUriTests {
    private static int tests;
    private static final List<String> failures = new ArrayList<>();

    private DotNetUriTests() {}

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
        if (!Objects.equals(expected, actual)) {
            throw new AssertionError(message + ": expected " + printable(expected) + ", got " + printable(actual));
        }
    }

    public static void main(String[] args) throws Exception {
        @SuppressWarnings("unchecked")
        Map<String, Object> reference = (Map<String, Object>) JsonDocuments.parse(Files.readString(Path.of(args[0])));
        System.out.println("reference: " + reference.get("runtime") + ", invariantGlobalization " + reference.get("invariantGlobalization"));
        run("the reference runs under InvariantGlobalization", () -> equal(Boolean.TRUE, reference.get("invariantGlobalization"), "invariantGlobalization"));
        run("the reference's prefix is the port's", () -> equal(DotNetUri.PREFIX, reference.get("prefix"), "prefix"));
        run("char.IsLetter is .NET's", () -> equal(reference.get("letterRanges"), DotNetUri.LETTER_RANGES, "letterRanges"));
        answers(reference);
        refusals();
        System.out.printf("DOTNET URI: tests %d, pass %d, fail %d%n", tests, tests - failures.size(), failures.size());
        if (!failures.isEmpty()) System.exit(1);
    }

    // ------------------------------------------------------------------ answers against .NET

    @SuppressWarnings("unchecked")
    private static void answers(Map<String, Object> reference) {
        List<Map<String, Object>> cases = (List<Map<String, Object>>) reference.get("cases");
        run("the reference has its cases", () -> check(cases != null && cases.size() > 1000, "cases"));
        for (int i = 0; i < cases.size(); i++) {
            Map<String, Object> sample = cases.get(i);
            String target = (String) sample.get("target");
            long repeat = sample.containsKey("repeat") ? (Long) sample.get("repeat") : 1;
            String name = "case " + i + " " + printable(target) + (repeat == 1 ? "" : " x" + repeat);
            run(name, () -> {
                String input = DotNetUri.PREFIX + target.repeat((int) repeat);
                DotNetUri uri;
                try {
                    uri = DotNetUri.parse(input);
                } catch (DotNetUri.FormatException error) {
                    equal(sample.get("error"), error.getMessage(), "UriFormatException");
                    return;
                }
                check(!sample.containsKey("error"), "parsed, but .NET throws " + sample.get("error"));
                answer(sample.get("localPath"), uri.getLocalPath(), "LocalPath");
                answer(sample.get("queryEscaped"), uri.getComponents(DotNetUri.QUERY, DotNetUri.URI_ESCAPED), "Query UriEscaped");
                answer(sample.get("queryUnescaped"), uri.getComponents(DotNetUri.QUERY, DotNetUri.UNESCAPED), "Query Unescaped");
            });
        }
    }

    /** An answer is its text, or for a long one its length and the SHA-256 of its UTF-16LE code units. */
    private static void answer(Object expected, String actual, String what) throws Exception {
        if (expected instanceof String) {
            equal(expected, actual, what);
            return;
        }
        Map<?, ?> digest = (Map<?, ?>) expected;
        equal(digest.get("length"), (long) actual.length(), what + " length");
        byte[] utf16 = new byte[actual.length() * 2];
        for (int i = 0; i < actual.length(); i++) {
            utf16[2 * i] = (byte) actual.charAt(i);
            utf16[2 * i + 1] = (byte) (actual.charAt(i) >> 8);
        }
        equal(digest.get("sha256"), HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(utf16)), what + " SHA-256");
    }

    // ------------------------------------------------------------------ refusals

    private static void refusals() {
        for (String other : new String[] {"", "HTTP://sfx-api.local/", "https://sfx-api.local/", "http://sfx-api.loca", "http://other/"}) {
            run("refuses " + printable(other), () -> {
                try {
                    DotNetUri.parse(other);
                    throw new AssertionError("parsed");
                } catch (UnsupportedOperationException expected) {
                    // refused, not guessed
                }
            });
        }
        run("refuses null", () -> {
            try {
                DotNetUri.parse(null);
                throw new AssertionError("parsed");
            } catch (NullPointerException expected) {
                // as .NET's ArgumentNullException
            }
        });
        DotNetUri uri = DotNetUri.parse(DotNetUri.PREFIX + "/a?b");
        int[][] unsupported = {{0x10, 1}, {0x20, 3}, {0x20, 0}, {0x30, 1}, {0x40, 2}};
        for (int[] call : unsupported) {
            run("refuses GetComponents(" + call[0] + ", " + call[1] + ")", () -> {
                try {
                    uri.getComponents(call[0], call[1]);
                    throw new AssertionError("answered");
                } catch (UnsupportedOperationException expected) {
                    // refused, not guessed
                }
            });
        }
    }

    private static String printable(Object value) {
        if (!(value instanceof String)) return String.valueOf(value);
        String s = (String) value;
        StringBuilder out = new StringBuilder("\"");
        for (int i = 0; i < s.length() && i < 120; i++) {
            char c = s.charAt(i);
            if (c >= 0x20 && c < 0x7F && c != '"' && c != '\\') out.append(c);
            else out.append(String.format("\\u%04x", (int) c));
        }
        return out.append(s.length() > 120 ? "...\"" : "\"").toString();
    }
}
