package sfx.hosted.content;

import java.io.IOException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ExecutionContext;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ProviderOutcome;
import sfx.hosted.json.Json;

/**
 * ContentProjection and PublicationProjection against the C# ContentTests
 * ({@code providers/content/tests/Program.cs}) and the .NET semantics the C#
 * relies on.
 *
 * <p>Ported: every check of the C# ContentTests, in its order. C#'s
 * "cancelled request releases its continuation" has no Java counterpart (there
 * is no cancellation token); the expiry that releases it here is checked
 * instead.
 *
 * <p>Added: the cases the port had to decide — GUID, integer and regular
 * expression parsing as .NET does it, Base64 and UTF-8 strictness, URI escaping,
 * JSON-text comparisons, {@code GetValue<int>} and {@code SingleOrDefault}
 * throwing, the indexer on non-objects, member order, the continuation's
 * capacity, lifetime and stage rules, the publication flow, and the analyzer
 * process (environment, flags, standard input, output limits, exit status,
 * malformed and deep output, the 30 s bound and the killed process tree), run
 * against stub analyzers this test writes to a temporary directory.
 *
 * <pre>
 * java -ea -cp &lt;kernel classes&gt;:&lt;provider classes&gt;:&lt;test classes&gt; sfx.hosted.content.ContentProjectionTests [python3]
 * </pre>
 */
public final class ContentProjectionTests {
    private static int tests;
    private static final List<String> failures = new ArrayList<>();

    private static final String PRINCIPAL = "565de6d4-ebcd-408b-9359-04d21dc62183";
    private static final String ARTIFACT = "7a5e9ac6-8bcf-400c-a4f5-07314982d054";
    private static final String COLLECTION = "11111111-2222-4333-8444-555555555555";
    private static final byte[] BYTES = "<!doctype html><title>Résumé</title><p>Café</p>".getBytes(StandardCharsets.UTF_8);
    private static final String DIGEST = ContentProjection.hash(BYTES);
    private static final String ZERO = "sha256:" + "0".repeat(64);

    private static String python;
    private static Path stubs;

    private ContentProjectionTests() {}

    @FunctionalInterface
    private interface Body {
        void run() throws Exception;
    }

    private static synchronized void record(String name, Throwable failure) {
        tests++;
        if (failure == null) return;
        failures.add(name + ": " + failure);
        System.out.println("FAIL " + name + ": " + failure);
    }

    private static void run(String name, Body body) {
        Throwable failure = null;
        try {
            body.run();
        } catch (Throwable thrown) {
            failure = thrown;
        }
        record(name, failure);
    }

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    private static void equal(Object expected, Object actual, String message) {
        if (!Objects.equals(expected, actual)) throw new AssertionError(message + ": expected " + expected + ", got " + actual);
    }

    private static <T extends Throwable> T fails(Class<T> type, Body body, String message) {
        try {
            body.run();
        } catch (Throwable thrown) {
            if (type.isInstance(thrown)) return type.cast(thrown);
            throw new AssertionError(message + ": expected " + type.getSimpleName() + ", got " + thrown, thrown);
        }
        throw new AssertionError(message + ": expected " + type.getSimpleName() + ", nothing was thrown");
    }

    public static void main(String[] args) throws Exception {
        python = args.length > 0 ? args[0] : findPython();
        stubs = Files.createTempDirectory("content-analyzer-stubs");
        writeStubs();
        ported();
        selection();
        projection();
        continuations();
        publication();
        analyzer();
        bounded();
        System.out.printf("CONTENT PROJECTION: tests %d, pass %d, fail %d%n", tests, tests - failures.size(), failures.size());
        System.exit(failures.isEmpty() ? 0 : 1);
    }

    // ------------------------------------------------------------------ fixtures

    private static Map<String, Object> obj(Object... members) {
        return Json.object(members);
    }

    private static List<Object> arr(Object... items) {
        return Json.array(items);
    }

    private static Object get(Object node, String... path) {
        for (String key : path) node = node instanceof Map<?, ?> map ? map.get(key) : null;
        return node;
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> map(Object node) {
        return (Map<String, Object>) node;
    }

    @SuppressWarnings("unchecked")
    private static List<Object> list(Object node) {
        return (List<Object>) node;
    }

    /** The C# test's {@code Text}: a string, empty for null, and a failure for anything else. */
    private static String text(Object node) {
        if (node == null) return "";
        if (node instanceof String value) return value;
        throw new AssertionError("not a string: " + node);
    }

    private static long status(Object response) {
        return ((Number) get(response, "status")).longValue();
    }

    private static String code(Object response) {
        Object error = get(response, "body", "error");
        return error instanceof Map<?, ?> ? text(get(error, "code")) : text(error);
    }

    private static String base64(byte[] bytes) {
        return Base64.getEncoder().encodeToString(bytes);
    }

    private static Map<String, Object> prepareRead(String operation, String... fields) {
        Map<String, Object> input = obj("principalId", PRINCIPAL);
        for (int index = 0; index + 1 < fields.length; index += 2) input.put(fields[index], fields[index + 1]);
        return ContentProjection.prepareRead(input, operation);
    }

    private static Map<String, Object> source() {
        return obj("artifactId", ARTIFACT, "contentDigest", DIGEST, "byteLength", (long) BYTES.length, "filename", "page.html",
            "contentBase64", base64(BYTES));
    }

    private static Map<String, Object> owned(String status, Object... items) {
        return obj("contractId", "owned-html-source.v1", "status", status, "items", arr(items));
    }

    private static Map<String, Object> receipts(String status, Object... items) {
        return obj("contractId", "principal-html-receipts.v1", "status", status, "items", arr(items));
    }

    private static ExecutionContext context(Map<String, Object> configuration, Object root) {
        return new ExecutionContext("g", "c", "cell", "root", "content", obj("binding", obj("configuration", configuration)), null,
            Json.copy(root), null);
    }

    private static Map<String, Object> carrier(Object result) {
        return obj("executionTarget", "child", "disposition", "terminated", "result", Json.copy(result));
    }

    private static Map<String, Object> config(String operation, Object... more) {
        Map<String, Object> config = obj("operation", operation, "sourceCapabilityId", "read-owned-html-source",
            "receiptCapabilityId", "receipt-reader", "retainedCapabilityId", "retained-byte-reader", "writerCapabilityId", "content-writer");
        for (int index = 0; index + 1 < more.length; index += 2) config.put((String) more[index], more[index + 1]);
        return config;
    }

    private static Map<String, Object> root(String requestId) {
        return obj("principalId", PRINCIPAL, "artifactId", ARTIFACT, "revision", DIGEST, "requestExecutionId", requestId,
            "executionPath", "request");
    }

    private static Map<String, Object> analyzerConfig(String stub, Object... more) {
        Map<String, Object> config = config("revision", "python", python, "analyzer", stubs.resolve(stub).toString());
        for (int index = 0; index + 1 < more.length; index += 2) config.put((String) more[index], more[index + 1]);
        return config;
    }

    private static void requirePython() {
        if (python == null) throw new AssertionError("no python3 found; pass its path as the first argument");
    }

    private static String findPython() {
        for (String candidate : List.of("/usr/local/bin/python3", "/usr/bin/python3")) {
            if (Files.isExecutable(Path.of(candidate))) return candidate;
        }
        return null;
    }

    // ------------------------------------------------------------------ the C# ContentTests

    private static void ported() {
        run("library selection binds the principal and a bounded page", () -> {
            Map<String, Object> list = prepareRead("library", "limit", "10");
            equal("read-owned-html-source", text(list.get("executionTarget")), "source reader");
            equal(PRINCIPAL, text(get(list, "dispatchRequest", "principalId")), "principal binding");
            equal(10L, get(list, "dispatchRequest", "limit"), "bounded page");
            equal(false, get(list, "dispatchRequest", "includeBody"), "library omits bodies");
        });
        run("an invalid selection never queries another principal", () -> {
            for (String count : List.of("0", "101", "1e2", "-1")) {
                Map<String, Object> refused = prepareRead("library", "limit", count);
                equal("answer-api-response", text(refused.get("executionTarget")), "invalid selection never queries another principal: " + count);
                equal(400L, get(refused, "dispatchRequest", "status"), "explicit bad selection: " + count);
            }
        });
        run("projection carries the exact bytes and refuses a mismatched source", () -> {
            Map<String, Object> body = prepareRead("body", "artifactId", ARTIFACT, "revision", DIGEST);
            body.put("result", owned("READ", source()));
            Object projected = ContentProjection.projectRead(body, new LinkedHashMap<>());
            check(status(projected) == 200 && text(get(projected, "body", "contractId")).equals("content-bytes.v1"), "JSON byte carrier");
            equal(base64(BYTES), text(get(projected, "body", "base64")), "exact bytes");
            Map<String, Object> item = map(list(get(body, "result", "items")).get(0));
            item.put("artifactId", "00000000-0000-0000-0000-000000000001");
            projected = ContentProjection.projectRead(body, new LinkedHashMap<>());
            equal("CONTENT_REFERENCE_MISMATCH", code(projected), "source must match selected address even when its own hash is valid");
            item.put("artifactId", ARTIFACT);
            item.put("contentBase64", base64(BYTES) + "\n");
            projected = ContentProjection.projectRead(body, new LinkedHashMap<>());
            equal("CONTENT_ENCODING_INVALID", code(projected), "canonical bounded carrier");
            item.put("contentBase64", base64(BYTES));
            item.put("contentDigest", ZERO);
            projected = ContentProjection.projectRead(body, new LinkedHashMap<>());
            equal(502L, status(projected), "digest mismatch");
            body.put("result", owned("NOT_FOUND"));
            projected = ContentProjection.projectRead(body, new LinkedHashMap<>());
            equal(404L, status(projected), "no metadata for denied source");
        });
        run("a library page is partial and its cursor is scoped to the principal", () -> {
            Map<String, Object> list = prepareRead("library", "limit", "10");
            list.put("result", obj("contractId", "owned-html-source.v1", "status", "READ", "offset", 0L, "matchingCount", 2L, "items", arr(source())));
            Object projected = ContentProjection.projectRead(list, new LinkedHashMap<>());
            equal("partial", text(get(projected, "body", "coverage")), "unimplemented digest inventory is not complete");
            String cursor = text(get(projected, "body", "nextCursor"));
            equal(1L, get(prepareRead("library", "cursor", cursor), "dispatchRequest", "offset"), "cursor continuation");
            Map<String, Object> other = ContentProjection.prepareRead(obj("principalId", "00000000-0000-0000-0000-000000000001", "cursor", cursor), "library");
            equal("answer-api-response", text(other.get("executionTarget")), "cursor scope");
        });
        run("a digest-only reference requires the principal's receipt evidence", () -> {
            Map<String, Object> retained = prepareRead("retained-body", "contentDigest", DIGEST, "revision", DIGEST);
            retained.put("result", owned("NOT_FOUND"));
            Map<String, Object> receiptRead = map(ContentProjection.prepareReceipts(retained, "receipt-reader"));
            equal("receipt-reader", text(receiptRead.get("executionTarget")), "digest-only references require principal evidence");
            equal(PRINCIPAL, text(get(receiptRead, "dispatchRequest", "principalId")), "receipt reader receives the bound principal");
            receiptRead.put("result", receipts("NOT_FOUND"));
            Object denied = ContentProjection.prepareRetainedBody(receiptRead, "retained-byte-reader");
            check(text(get(denied, "executionTarget")).equals("answer-api-response") && status(get(denied, "terminalResponse")) == 404,
                "no global bytes lookup without ownership evidence");
            Map<String, Object> receiptMetadata = source();
            receiptMetadata.remove("contentBase64");
            receiptRead.put("result", receipts("READ", receiptMetadata));
            Map<String, Object> retainedRead = map(ContentProjection.prepareRetainedBody(receiptRead, "retained-byte-reader"));
            equal("retained-byte-reader", text(retainedRead.get("executionTarget")), "authorized retained lookup");
            retainedRead.put("result", obj("contractId", "retained-artifact.v1", "status", "READ", "contentDigest", DIGEST,
                "byteLength", (long) BYTES.length, "isText", true, "text", new String(BYTES, StandardCharsets.UTF_8)));
            Object projected = ContentProjection.projectRead(retainedRead, new LinkedHashMap<>());
            equal(base64(BYTES), text(get(projected, "body", "base64")), "digest receipt reconstructs exact UTF-8 original");
            map(retainedRead.get("result")).put("text", "changed");
            projected = ContentProjection.projectRead(retainedRead, new LinkedHashMap<>());
            equal(502L, status(projected), "retained body must match receipt length and hash");
            map(list(get(receiptRead, "result", "items")).get(0)).put("contentBase64", base64(BYTES));
            Object embedded = ContentProjection.prepareRetainedBody(receiptRead, "retained-byte-reader");
            equal("answer-api-response", text(get(embedded, "executionTarget")), "original retained in owned receipt requires no global lookup");
            projected = ContentProjection.projectRead(embedded, new LinkedHashMap<>());
            equal(base64(BYTES), text(get(projected, "body", "base64")), "owned producer receipt preserves exact original bytes");
        });
        run("a missing artifact cannot be replaced by an unrelated digest receipt", () -> {
            Map<String, Object> crossing = prepareRead("body", "artifactId", ARTIFACT, "revision", DIGEST);
            crossing.put("result", owned("NOT_FOUND"));
            Map<String, Object> noFallback = map(ContentProjection.prepareReceipts(crossing, "receipt-reader"));
            noFallback.put("result", ContentProjection.response(new LinkedHashMap<>()));
            Object answered = ContentProjection.prepareRetainedBody(noFallback, "retained-byte-reader");
            equal(404L, status(get(answered, "terminalResponse")), "missing artifact cannot be replaced by an unrelated digest receipt");
        });
        run("the native stage sequence keeps one request's context", () -> {
            ContentProjection.CONTINUATIONS.clear();
            // Match the real generic-invocation carrier: it drops all request fields.
            Map<String, Object> root = root(UUID.randomUUID().toString());
            Map<String, Object> config = config("body");
            ContentProjection.prepare(Json.copy(root), context(config, root));
            Map<String, Object> sourceResult = owned("READ", source());
            Map<String, Object> foreignRoot = Json.copy(root);
            foreignRoot.put("requestExecutionId", UUID.randomUUID().toString());
            Object cross = ContentProjection.receipts(carrier(sourceResult), context(config, foreignRoot));
            equal("CONTENT_REQUEST_CONTEXT_MISSING", code(get(cross, "terminalResponse")), "equal selectors cannot acquire another HTTP request's context");
            Object first = ContentProjection.receipts(carrier(sourceResult), context(config, root));
            equal(ARTIFACT, text(get(first, "selection", "artifactId")), "request selection survives the actual nested carrier shape");
            Object second = ContentProjection.bodyReference(carrier(get(first, "dispatchRequest")), context(config, root));
            ProviderOutcome result = ContentProjection.project(carrier(get(second, "dispatchRequest")), context(config, root));
            equal(base64(BYTES), text(get(result.outcomeValue(), "body", "base64")), "complete native stage sequence preserves exact original bytes");
            equal("completed", result.disposition(), "a completed outcome");
            ProviderOutcome replay = ContentProjection.project(carrier(get(second, "dispatchRequest")), context(config, root));
            equal("CONTENT_REQUEST_CONTEXT_MISSING", code(replay.outcomeValue()), "completed request continuation cannot be replayed");
        });
        run("an expired request releases its continuation (C#: a cancelled one)", () -> {
            ContentProjection.CONTINUATIONS.clear();
            Map<String, Object> root = root(UUID.randomUUID().toString());
            Map<String, Object> config = config("body");
            long base = System.nanoTime() / 1_000_000L;
            try {
                ContentProjection.clock = () -> base;
                ContentProjection.prepare(Json.copy(root), context(config, root));
                ContentProjection.clock = () -> base + 194_999;
                ContentProjection.sweep();
                equal(1, ContentProjection.CONTINUATIONS.size(), "alive until its 195 s lifetime");
                ContentProjection.clock = () -> base + 195_000;
                ContentProjection.sweep();
                equal(0, ContentProjection.CONTINUATIONS.size(), "the expiry sweep removes it");
                Object cross = ContentProjection.receipts(carrier(owned("READ", source())), context(config, root));
                equal("CONTENT_REQUEST_CONTEXT_MISSING", code(get(cross, "terminalResponse")), "expired request releases its continuation");
                ContentProjection.clock = () -> base;
                root.put("requestExecutionId", UUID.randomUUID().toString());
                ContentProjection.prepare(Json.copy(root), context(config, root));
                ContentProjection.clock = () -> base + 195_000;
                cross = ContentProjection.receipts(carrier(owned("READ", source())), context(config, root));
                equal("CONTENT_REQUEST_CONTEXT_EXPIRED", code(get(cross, "terminalResponse")), "a stage after the lifetime is refused");
                equal(0, ContentProjection.CONTINUATIONS.size(), "and releases the continuation");
            } finally {
                ContentProjection.clock = () -> System.nanoTime() / 1_000_000L;
            }
        });
        run("only an approved producer, renderer and exact script qualify the interactive profile", () -> {
            Map<String, Object> declaredProfile = obj("profileId", "interactive-document", "profileVersion", "1", "capabilityId", "producer",
                "rendererId", "fixed-renderer", "rendererDigest", DIGEST, "scriptDigest", DIGEST);
            Map<String, Object> profileConfig = obj("interactiveProfile", declaredProfile);
            Map<String, Object> provenance = obj("capabilityId", "producer", "rendererId", "fixed-renderer", "rendererDigest", DIGEST);
            Map<String, Object> observed = obj("executableInlineScriptDigests", arr(DIGEST));
            equal("interactive-document", text(ContentProjection.renderingProfile(provenance, observed, profileConfig).get("renderingProfileId")),
                "approved producer, renderer and exact executable script qualify the interactive profile");
            provenance.put("rendererId", "unreviewed");
            equal("scripts-disabled", text(ContentProjection.renderingProfile(provenance, observed, profileConfig).get("interactionStatus")),
                "observed script hashes alone grant no permission");
            provenance.put("rendererId", "fixed-renderer");
            list(observed.get("executableInlineScriptDigests")).add(ZERO);
            equal("article", text(ContentProjection.renderingProfile(provenance, observed, profileConfig).get("renderingProfileId")),
                "an additional executable script cannot inherit the approved profile");
        });
        run("publication intent binds the actor and canonical paths; the public answer minimizes metadata", () -> {
            Map<String, Object> writeInput = obj("principalId", PRINCIPAL, "requestBody", obj(
                "idempotencyKey", "content-test-request-0001", "siteId", "provider-registry", "normalizedPath", "articles/first-page", "audience", "public",
                "sourceReference", obj("kind", "retained-digest", "contentDigest", DIGEST),
                "contentRevision", DIGEST, "contentDigest", DIGEST, "manifestDigest", DIGEST));
            Map<String, Object> writeIntent = PublicationProjection.intent(writeInput, "publish");
            check(text(writeIntent.get("action")).equals("publish") && writeIntent.get("principalId") == null,
                "actor comes from the authenticated route, not client intent");
            map(writeInput.get("requestBody")).put("principalId", ARTIFACT);
            fails(PublicationProjection.InvalidIntent.class, () -> PublicationProjection.intent(writeInput, "publish"), "client actor accepted");
            map(writeInput.get("requestBody")).remove("principalId");
            for (String badPath : List.of("../draft", "/root", "a//b", "a/../b", "a%2fb", "A", "draft/", "a/.hidden")) {
                check(!PublicationProjection.path(badPath), "publication path rejects ambiguous alias: " + badPath);
            }
            map(writeInput.get("requestBody")).put("contentRevision", ZERO);
            fails(PublicationProjection.InvalidIntent.class, () -> PublicationProjection.intent(writeInput, "publish"), "revision mismatch accepted");
            Object publicResponse = PublicationProjection.answer(carrier(obj("contractId", "published-content.v1", "status", "READ", "descriptor", obj(
                "title", "Public title", "contentDigest", DIGEST, "producerRunId", "private-run", "sourceReference", obj("artifactId", ARTIFACT)))),
                context(config("body"), null));
            check(text(get(publicResponse, "body", "descriptor", "title")).equals("Public title")
                && get(publicResponse, "body", "descriptor", "producerRunId") == null && get(publicResponse, "body", "descriptor", "sourceReference") == null,
                "public representation excludes private source and execution identifiers");
        });
    }

    // ------------------------------------------------------------------ selection: .NET parsing as the C# relies on it

    private static void selection() {
        run("Guid.TryParseExact(\"D\"): either case, trimmed, normalized to lowercase", () -> {
            equal(PRINCIPAL, get(ContentProjection.prepareRead(obj("principalId", PRINCIPAL.toUpperCase()), "library"), "dispatchRequest", "principalId"),
                "an upper-case principal is bound in lower case");
            equal(PRINCIPAL, ContentProjection.guid(" \u3000" + PRINCIPAL + "\u2028\u00A0"), ".NET trims char.IsWhiteSpace");
            equal(null, ContentProjection.guid("\u001C" + PRINCIPAL), "U+001C is Java whitespace, not .NET's");
            equal(null, ContentProjection.guid("\u200B" + PRINCIPAL), "a zero-width space is not whitespace");
            equal(null, ContentProjection.guid("{" + PRINCIPAL + "}"), "only the D form");
            equal(null, ContentProjection.guid(PRINCIPAL.replace("-", "")), "hyphens required");
            equal("00012345-0001-0012-0123-000112345678", ContentProjection.guid("+0x12345-+0x1-0x12-+123-+0x112345678"),
                ".NET's compatibility parse of + and 0x within each group's width");
            equal(null, ContentProjection.guid("12345678-1234-1234-1234-1234+0x12345"), "the last eight digits stay plain hex");
            equal("02345678-1234-1234-1234-123401234567", ContentProjection.guid("+2345678-1234-1234-1234-12341234567\u0000"),
                "a trailing NUL in the compatibility parse");
            equal(null, ContentProjection.guid("\uFF10" + PRINCIPAL.substring(1)), "ASCII hex only");
            Map<String, Object> refused = ContentProjection.prepareRead(obj("principalId", PRINCIPAL, "artifactId", "x" + ARTIFACT.substring(1)), "revision");
            equal("INVALID_CONTENT_SELECTION", code(get(refused, "dispatchRequest")), "an artifact that is not a GUID");
            Map<String, Object> selected = ContentProjection.prepareRead(obj("principalId", PRINCIPAL, "artifactId", " " + ARTIFACT.toUpperCase(),
                "revision", DIGEST), "revision");
            equal(ARTIFACT, get(selected, "dispatchRequest", "artifactId"), "the artifact is normalized as well");
        });
        run("PublicationProjection keeps the caller's GUID text", () -> {
            Object read = PublicationProjection.prepare(obj("principalId", PRINCIPAL.toUpperCase(), "publicationId", " " + ARTIFACT),
                context(obj("operation", "publication", "readerCapabilityId", "publication-reader"), null));
            equal(PRINCIPAL.toUpperCase(), get(read, "dispatchRequest", "principalId"), "copied, not normalized");
            equal(" " + ARTIFACT, get(read, "dispatchRequest", "publicationId"), "accepted with its whitespace and copied");
        });
        run("int.TryParse(NumberStyles.None): ASCII digits, no sign or space, trailing NULs ignored", () -> {
            equal(7, ContentProjection.parseDigits("007"), "leading zeros");
            equal(10, ContentProjection.parseDigits("10\u0000\u0000"), "trailing NULs");
            equal(null, ContentProjection.parseDigits("10\u0000 "), "a space after the NULs");
            equal(null, ContentProjection.parseDigits(" 10"), "no leading space");
            equal(null, ContentProjection.parseDigits("+10"), "no sign");
            equal(null, ContentProjection.parseDigits("\u0661"), "no Arabic-Indic digit");
            equal(null, ContentProjection.parseDigits("2147483648"), "overflow");
            equal(Integer.MAX_VALUE, ContentProjection.parseDigits("00000000002147483647"), "the largest int");
            equal(10L, get(prepareRead("library", "limit", "10\u0000"), "dispatchRequest", "limit"), "a NUL-terminated page size");
            equal(100L, get(ContentProjection.prepareRead(obj("principalId", PRINCIPAL, "limit", 10L), "library"), "dispatchRequest", "limit"),
                "a numeric limit is not text, so the default holds");
            String scope = text(prepareRead("library").get("cursorScope"));
            equal(1L, get(prepareRead("library", "cursor", "v1." + scope + ".00001"), "dispatchRequest", "offset"), "a zero-padded offset");
            for (String offset : List.of("+1", "-1", "100001", "1.0", "", "1 ")) {
                equal("CONTENT_CURSOR_INVALID", code(get(prepareRead("library", "cursor", "v1." + scope + "." + offset), "dispatchRequest")), "cursor offset " + offset);
            }
            equal("CONTENT_CURSOR_INVALID", code(get(prepareRead("library", "cursor", "v1." + scope + ".1.2"), "dispatchRequest")), "three parts");
            equal("CONTENT_CURSOR_INVALID", code(get(prepareRead("library", "cursor", "v1." + scope + "."), "dispatchRequest")), "an empty last part");
        });
        run("int.TryParse(NumberStyles.Integer): .NET white space, one sign, trailing NULs", () -> {
            equal(5, ContentProjection.parseInteger(" 5 "), "surrounding spaces");
            equal(7, ContentProjection.parseInteger("\t7\n"), "tab and line feed");
            equal(5, ContentProjection.parseInteger("+5"), "plus");
            equal(0, ContentProjection.parseInteger("-0"), "negative zero");
            equal(5, ContentProjection.parseInteger("5 \u0000"), "space then NUL");
            equal(null, ContentProjection.parseInteger("5\u0000 "), "NUL then space");
            equal(null, ContentProjection.parseInteger("\u00A05"), "no-break space is not number white space");
            equal(null, ContentProjection.parseInteger("\u001C5"), "U+001C is not number white space");
            equal(null, ContentProjection.parseInteger("- 5"), "space after the sign");
            equal(Integer.MIN_VALUE, ContentProjection.parseInteger("-2147483648"), "the smallest int");
            equal(null, ContentProjection.parseInteger("2147483648"), "overflow");
            Map<String, Object> publication = obj("operation", "history", "readerCapabilityId", "publication-reader");
            Object read = PublicationProjection.prepare(obj("principalId", PRINCIPAL, "publicationId", ARTIFACT, "offset", " 5 ", "limit", "+7"),
                context(publication, null));
            equal(5L, get(read, "dispatchRequest", "offset"), "offset parsed");
            equal(7L, get(read, "dispatchRequest", "limit"), "limit parsed");
            read = PublicationProjection.prepare(obj("principalId", PRINCIPAL, "publicationId", ARTIFACT, "offset", 5L), context(publication, null));
            check(!map(get(read, "dispatchRequest")).containsKey("offset"), "a numeric offset is not text and is ignored");
            read = PublicationProjection.prepare(obj("principalId", PRINCIPAL, "publicationId", ARTIFACT, "limit", "0"), context(publication, null));
            equal("INVALID_CONTENT_SELECTION", text(get(read, "dispatchRequest", "body", "error")), "a zero limit");
        });
        run(".NET regular expressions: $ also before one final \\n, and \\n is the only line terminator", () -> {
            Map<String, Object> read = prepareRead("revision", "artifactId", ARTIFACT, "revision", DIGEST + "\n");
            equal(DIGEST + "\n", get(read, "dispatchRequest", "contentDigest"), "a digest with a final line feed is a digest to .NET");
            for (String ending : List.of("\r", "\r\n", "\u2028", "\u0085", "\n\n")) {
                equal("INVALID_CONTENT_SELECTION", code(get(prepareRead("revision", "artifactId", ARTIFACT, "revision", DIGEST + ending), "dispatchRequest")),
                    "not a digest: " + ending.codePoints().mapToObj(Integer::toHexString).toList());
            }
            check(PublicationProjection.path("articles/first\n"), "a normalized path may end with one line feed");
            check(!PublicationProjection.path("articles/first\r"), "but not a carriage return");
            check(PublicationProjection.digest(DIGEST + "\n") && !PublicationProjection.digest(DIGEST.toUpperCase()), "lower-case hex only");
            Object read2 = PublicationProjection.prepare(obj("principalId", PRINCIPAL, "idempotencyKey", "a".repeat(16) + "\n"),
                context(obj("operation", "request", "readerCapabilityId", "r"), null));
            equal("a".repeat(16) + "\n", get(read2, "dispatchRequest", "idempotencyKey"), "an idempotency key with a final line feed");
        });
        run("asset paths: char.IsControl is C0, DEL and C1", () -> {
            Map<String, Object> ok = prepareRead("asset", "artifactId", ARTIFACT, "revision", DIGEST, "path", "a\u00A0b/c.css");
            equal("a\u00A0b/c.css", get(ok, "dispatchRequest", "assetPath"), "no-break space is not a control");
            for (String path : List.of("a\u0085b", "a\u007Fb", "a\u0000b", "a\\b", "a%20", "a?b", "a#b", "a//b", "./a", "a/..", "", "a".repeat(513))) {
                equal("INVALID_CONTENT_SELECTION", code(get(prepareRead("asset", "artifactId", ARTIFACT, "revision", DIGEST, "path", path), "dispatchRequest")),
                    "asset path " + path.length() + " " + path.codePoints().limit(4).mapToObj(Integer::toHexString).toList());
            }
            equal("a".repeat(512), get(prepareRead("asset", "artifactId", ARTIFACT, "revision", DIGEST, "path", "a".repeat(512)), "dispatchRequest", "assetPath"),
                "512 characters");
        });
        run("the cursor scope is SHA-256 hex characters 0 to 15 of principal, newline, collection", () -> {
            String scope = text(ContentProjection.prepareRead(obj("principalId", PRINCIPAL, "collectionId", COLLECTION), "library").get("cursorScope"));
            equal(ContentProjection.hash((PRINCIPAL + "\n" + COLLECTION).getBytes(StandardCharsets.UTF_8)).substring(7, 23), scope, "scope");
            equal(16, scope.length(), "sixteen characters");
        });
        run("selection member order is C#'s", () -> {
            Map<String, Object> read = ContentProjection.prepareRead(obj("principalId", PRINCIPAL, "collectionId", COLLECTION, "artifactId", ARTIFACT,
                "revision", DIGEST, "path", "a.css"), "asset");
            equal(List.of("operation", "cursorScope", "selection", "executionTarget", "executionNamespace", "executionScenario", "inputType", "dispatchRequest"),
                List.copyOf(read.keySet()), "frame");
            equal(List.of("principalId", "artifactId", "collectionId", "contentDigest", "assetPath", "limit", "offset", "includeBody", "includeAssets"),
                List.copyOf(map(read.get("dispatchRequest")).keySet()), "request");
            equal("{\"contractId\":\"api-response.v1\",\"status\":401,\"headers\":{\"content-type\":\"application/json; charset=utf-8\","
                + "\"cache-control\":\"no-store\",\"x-content-type-options\":\"nosniff\",\"x-robots-tag\":\"noindex, nofollow\"},"
                + "\"body\":{\"error\":{\"code\":\"CALLER_REQUIRED\"}}}",
                Json.write(get(ContentProjection.prepareRead(obj(), "library"), "dispatchRequest")), "an error response, byte for byte");
        });
        run("the JsonNode indexer fails on a node that is not an object", () -> {
            fails(IllegalStateException.class, () -> ContentProjection.prepareRead(arr(1L), "library"), "an array input");
            fails(NullPointerException.class, () -> ContentProjection.prepareRead(null, "library"), "a null input");
            fails(IllegalStateException.class, () -> PublicationProjection.answer(obj("result", "text"), null), "a string result is indexed before its type is checked");
            equal(502L, status(PublicationProjection.answer(obj("result", null), null)), "a null result is unavailable");
        });
    }

    // ------------------------------------------------------------------ projection details

    private static void projection() {
        run("Convert.FromBase64String then the canonical re-encoding: one refusal for every non-canonical carrier", () -> {
            String canonical = base64(BYTES);
            for (String encoded : List.of(" " + canonical.substring(1), canonical.substring(0, canonical.length() - 4) + "QR==",
                canonical.substring(0, 10) + "=" + canonical.substring(11))) {
                Map<String, Object> frame = prepareRead("body", "artifactId", ARTIFACT, "revision", DIGEST);
                Map<String, Object> item = source();
                item.put("contentBase64", encoded);
                frame.put("result", owned("READ", item));
                equal("CONTENT_ENCODING_INVALID", code(ContentProjection.projectRead(frame, new LinkedHashMap<>())), "carrier " + encoded);
            }
        });
        run("strict UTF-8 refuses encoded surrogates, overlongs and cut-off sequences", () -> {
            for (byte[] bad : List.of(new byte[] {(byte) 0xED, (byte) 0xA0, (byte) 0x80}, new byte[] {(byte) 0xC0, (byte) 0x80},
                new byte[] {(byte) 0xF4, (byte) 0x90, (byte) 0x80, (byte) 0x80}, new byte[] {'a', (byte) 0xE2, (byte) 0x82})) {
                Map<String, Object> frame = prepareRead("body", "artifactId", ARTIFACT, "revision", ContentProjection.hash(bad));
                frame.put("result", owned("READ", obj("artifactId", ARTIFACT, "contentDigest", ContentProjection.hash(bad), "byteLength", (long) bad.length,
                    "contentBase64", base64(bad))));
                equal("CONTENT_ENCODING_INVALID", code(ContentProjection.projectRead(frame, new LinkedHashMap<>())), "bytes " + base64(bad));
            }
            check(ContentProjection.strictUtf8(new byte[] {(byte) 0xEF, (byte) 0xBB, (byte) 0xBF, (byte) 0xEF, (byte) 0xBF, (byte) 0xBF}),
                "a byte order mark and U+FFFF are well formed");
        });
        run("Encoding.UTF8 and Uri.EscapeDataString write an unpaired surrogate as U+FFFD", () -> {
            equal("a%20b%2F%C3%A9~%281%29.html", ContentProjection.escapeDataString("a b/é~(1).html"), "RFC 3986 unreserved characters stay");
            equal("%EF%BF%BDx%F0%9F%98%80", ContentProjection.escapeDataString("\uD800x\uD83D\uDE00"), "replacement and a pair");
            equal("77+9", base64(ContentProjection.utf8("\uDC00")), "Encoding.UTF8.GetBytes");
            Map<String, Object> frame = obj("operation", "retained-body", "selection", obj("principalId", PRINCIPAL, "contentDigest", ContentProjection.hash(ContentProjection.utf8("\uD800"))));
            Map<String, Object> receipt = obj("contentDigest", ContentProjection.hash(ContentProjection.utf8("\uD800")), "byteLength", 3L);
            frame.put("retainedReceipt", receipt);
            frame.put("result", obj("contractId", "retained-artifact.v1", "status", "READ", "contentDigest", receipt.get("contentDigest"), "byteLength", 3L,
                "isText", true, "text", "\uD800"));
            equal("77+9", text(get(ContentProjection.projectRead(frame, new LinkedHashMap<>()), "body", "base64")), "retained text is encoded as C# encodes it");
        });
        run("?.ToJsonString() comparisons: a decimal literal never equals an integer literal", () -> {
            Map<String, Object> receiptMetadata = source();
            receiptMetadata.remove("contentBase64");
            int size = BYTES.length;
            for (Object length : List.of(new BigDecimal(size + "e0"), new BigDecimal(size / 10.0 + "e1"), new BigDecimal(size + ".0"), String.valueOf(size), (long) size)) {
                Map<String, Object> frame = obj("operation", "retained-body", "selection", obj("principalId", PRINCIPAL, "contentDigest", DIGEST),
                    "retainedReceipt", receiptMetadata, "result", obj("contractId", "retained-artifact.v1", "status", "READ", "contentDigest", DIGEST,
                        "byteLength", length, "contentBase64", base64(BYTES)));
                Object projected = ContentProjection.projectRead(frame, new LinkedHashMap<>());
                if (length instanceof Long) equal(base64(BYTES), text(get(projected, "body", "base64")), "the same integer literal");
                else equal("CONTENT_RETAINED_BYTES_UNAVAILABLE", code(projected), "byteLength " + length + " (" + Json.write(length) + ")");
            }
            check(ContentProjection.sameJson(null, null) && !ContentProjection.sameJson(null, "x"), "null compares as C#'s null text");
            check(ContentProjection.sameJson(47L, 47L) && !ContentProjection.sameJson(new BigDecimal("4.7e1"), 47L), "Long and BigDecimal");
        });
        run("TryGetValue<int>: a decimal or exponent literal is not an int", () -> {
            Map<String, Object> frame = prepareRead("body", "artifactId", ARTIFACT, "revision", DIGEST);
            Map<String, Object> item = source();
            item.put("byteLength", new BigDecimal(BYTES.length + "e0"));
            frame.put("result", owned("READ", item));
            equal("CONTENT_LIMIT_EXCEEDED", code(ContentProjection.projectRead(frame, new LinkedHashMap<>())), "47e0 is not an int to C#");
            equal(null, ContentProjection.integer(new BigDecimal("1")), "no BigDecimal is an int");
            equal(5, ContentProjection.integer(5L), "a Long within 32 bits");
            equal(null, ContentProjection.integer(2147483648L), "beyond 32 bits");
        });
        run("GetValue<int>() throws where C# throws", () -> {
            Map<String, Object> frame = prepareRead("library");
            frame.put("result", obj("contractId", "owned-html-source.v1", "status", "READ", "matchingCount", "2", "items", arr()));
            fails(IllegalStateException.class, () -> ContentProjection.prepareReceipts(frame, "receipt-reader"), "a string count");
            frame.put("result", obj("contractId", "owned-html-source.v1", "status", "READ", "items", arr()));
            fails(NullPointerException.class, () -> ContentProjection.prepareReceipts(frame, "receipt-reader"), "a missing count");
            fails(IllegalStateException.class, () -> ContentProjection.renderingProfile(obj(), obj("externalScripts", "1"), obj()), "a string script count");
            fails(IllegalStateException.class, () -> PublicationProjection.answer(obj("result", obj("contractId", "content-write-outcome.v1", "status", "201")), null),
                "a string write status");
            equal(502L, status(PublicationProjection.answer(obj("result", obj("contractId", "content-write-outcome.v1")), null)), "a missing write status");
            equal(502L, status(PublicationProjection.answer(obj("result", obj("contractId", "content-write-outcome.v1", "status", 600L)), null)), "out of range");
            equal(201L, status(PublicationProjection.answer(obj("result", obj("contractId", "content-write-outcome.v1", "status", 201L)), null)), "in range");
        });
        run("library listing: owned addresses, then retained receipts up to the page", () -> {
            Map<String, Object> receiptMetadata = source();
            receiptMetadata.remove("contentBase64");
            Map<String, Object> frame = prepareRead("library", "limit", "2");
            frame.put("result", obj("contractId", "owned-html-source.v1", "status", "READ", "offset", 0L, "matchingCount", 1L, "items", arr(source())));
            frame.put("receiptsResult", obj("contractId", "principal-html-receipts.v1", "status", "READ", "matchingCount", 3L,
                "items", arr(receiptMetadata, receiptMetadata, receiptMetadata)));
            Object page = ContentProjection.projectRead(frame, new LinkedHashMap<>());
            List<Object> items = list(get(page, "body", "items"));
            equal(2, items.size(), "a page of two");
            equal("owned-artifact", get(items.get(0), "sourceReference", "kind"), "owned first");
            equal("retained-digest", get(items.get(1), "sourceReference", "kind"), "then retained");
            equal(4L, get(page, "body", "matchingCount"), "both counts");
            equal("v1." + frame.get("cursorScope") + ".2", get(page, "body", "nextCursor"), "the next offset");
            equal("completed-root-producer-runs", get(page, "body", "coverageDetail", "retainedDigests"), "receipts were read");
            equal(List.of("contractId", "items", "coverage", "nextCursor", "matchingCount", "coverageDetail"), List.copyOf(map(get(page, "body")).keySet()), "order");
            equal(List.of("contractId", "sourceReference", "contentRevision", "contentDigest", "byteLength", "filename", "title", "mediaType", "encoding",
                "collectionId", "updatedAt", "producerCapabilityId", "producerRunId"), List.copyOf(map(items.get(0)).keySet()), "summary order");
            check(map(items.get(0)).containsKey("collectionId") && map(items.get(0)).get("collectionId") == null, "absent members are JSON null");
        });
        run("SingleOrDefault: a second matching asset is a failure, a matching null is none", () -> {
            Map<String, Object> asset = asset("a.css", "text/css", "body{}".getBytes(StandardCharsets.UTF_8));
            fails(IllegalStateException.class, () -> ContentProjection.singleOrDefault(arr(asset, Json.copy(asset)),
                x -> ContentProjection.text(ContentProjection.opt(x, "path")).equals("a.css")), "two assets at one path");
            equal(null, ContentProjection.singleOrDefault(arr((Object) null), x -> ContentProjection.text(ContentProjection.opt(x, "path")).isEmpty()),
                "a null element matches and is returned as none");
            String duplicated = "{\"contractId\":\"content-package-analysis.v1\",\"status\":\"COMPLETE\",\"contentDigest\":\"$DIGEST\","
                + "\"dependencyManifest\":{\"entries\":[{\"path\":\"a.css\"}]}}";
            if (python != null) {
                fails(IllegalStateException.class, () -> ContentProjection.projectRead(analysisFrame("revision", page(duplicated), arr(asset, Json.copy(asset)),
                    "a.css"), analyzerConfig("directive.py")), "a manifest entry naming two declared assets");
            }
        });
        run("asset carriers: canonical, declared length and digest, allowed type, strict text", () -> {
            byte[] css = "body{color:red}".getBytes(StandardCharsets.UTF_8);
            Map<String, Object> carrier = ContentProjection.assetBytes(asset("a.css", "text/css", css));
            equal(List.of("contractId", "contentDigest", "byteLength", "mediaType", "encoding", "base64"), List.copyOf(carrier.keySet()), "carrier order");
            equal("utf-8", carrier.get("encoding"), "text");
            equal("binary", ContentProjection.assetBytes(asset("x.png", "image/png", new byte[] {1, 2, 3})).get("encoding"), "binary");
            fails(Json.InvalidData.class, () -> ContentProjection.assetBytes(asset("a.css", "text/plain", css)), "type");
            fails(Json.InvalidData.class, () -> ContentProjection.assetBytes(asset("a.css", "text/css", new byte[] {(byte) 0xC3, 0x28})), "strict text");
            ContentProjection.assetBytes(asset("x.png", "image/png", new byte[] {(byte) 0xC3, 0x28}));
            Map<String, Object> wrong = asset("a.css", "text/css", css);
            wrong.put("byteLength", 15.0);
            fails(Json.InvalidData.class, () -> ContentProjection.assetBytes(wrong), "a double length");
        });
    }

    private static Map<String, Object> asset(String path, String mediaType, byte[] bytes) {
        return obj("path", path, "contentDigest", ContentProjection.hash(bytes), "byteLength", (long) bytes.length, "mediaType", mediaType, "base64", base64(bytes));
    }

    // ------------------------------------------------------------------ continuations

    private static void continuations() {
        run("capacity: 64 open requests, then CONTENT_REQUEST_CAPACITY_EXCEEDED", () -> {
            ContentProjection.CONTINUATIONS.clear();
            Map<String, Object> config = config("body");
            for (int index = 0; index < 64; index++) {
                Map<String, Object> root = root(UUID.randomUUID().toString());
                check(!get(ContentProjection.prepare(Json.copy(root), context(config, root)), "executionTarget").equals("answer-api-response"), "request " + index);
            }
            Map<String, Object> root = root(UUID.randomUUID().toString());
            equal("CONTENT_REQUEST_CAPACITY_EXCEEDED", code(get(ContentProjection.prepare(Json.copy(root), context(config, root)), "terminalResponse")), "the 65th");
            equal(503L, status(get(ContentProjection.prepare(Json.copy(root), context(config, root)), "terminalResponse")), "status");
            ContentProjection.CONTINUATIONS.clear();
        });
        run("one request's context: reuse, case, path and principal", () -> {
            ContentProjection.CONTINUATIONS.clear();
            Map<String, Object> config = config("body");
            String id = UUID.randomUUID().toString();
            Map<String, Object> root = root(id);
            ContentProjection.prepare(Json.copy(root), context(config, root));
            equal("CONTENT_REQUEST_CONTEXT_REUSED", code(get(ContentProjection.prepare(Json.copy(root), context(config, root)), "terminalResponse")), "reuse");
            Map<String, Object> upper = root(id.toUpperCase());
            equal("CONTENT_REQUEST_CONTEXT_MISSING", code(get(ContentProjection.prepare(Json.copy(upper), context(config, upper)), "terminalResponse")),
                "the key is the normalized id, which the input's upper-case text is not");
            Map<String, Object> notRequest = root(UUID.randomUUID().toString());
            notRequest.put("executionPath", "replay");
            equal("CONTENT_REQUEST_CONTEXT_MISSING", code(get(ContentProjection.prepare(Json.copy(notRequest), context(config, notRequest)), "terminalResponse")),
                "only the request path");
            Map<String, Object> other = Json.copy(root);
            other.put("principalId", COLLECTION);
            equal("CONTENT_REQUEST_CONTEXT_EXPIRED", code(get(ContentProjection.receipts(carrier(owned("READ", source())), context(config, other)), "terminalResponse")),
                "another principal");
            equal("CONTENT_REQUEST_CONTEXT_MISSING", code(get(ContentProjection.receipts(carrier(owned("READ", source())), context(config, root)), "terminalResponse")),
                "and the continuation is gone");
        });
        run("stages are consumed in order; a failing stage releases the context; a bad carrier does not", () -> {
            ContentProjection.CONTINUATIONS.clear();
            Map<String, Object> config = config("body");
            Map<String, Object> root = root(UUID.randomUUID().toString());
            ContentProjection.prepare(Json.copy(root), context(config, root));
            equal("CONTENT_REQUEST_CONTEXT_EXPIRED", code(get(ContentProjection.bodyReference(carrier(receipts("READ")), context(config, root)), "terminalResponse")),
                "stage 2 before stage 1");
            root = root(UUID.randomUUID().toString());
            ContentProjection.prepare(Json.copy(root), context(config, root));
            ContentProjection.receipts(carrier(owned("READ", source())), context(config, root));
            Map<String, Object> finalRoot = root;
            fails(IllegalStateException.class, () -> ContentProjection.bodyReference(arr(1L), context(config, finalRoot)), "a carrier that is not an object");
            Object second = ContentProjection.bodyReference(carrier(receipts("READ")), context(config, root));
            equal("answer-api-response", get(second, "executionTarget"), "the context survives a carrier failure, which precedes the stage");
            Map<String, Object> library = config("library");
            root = root(UUID.randomUUID().toString());
            ContentProjection.prepare(Json.copy(root), context(library, root));
            Map<String, Object> libraryRoot = root;
            fails(IllegalStateException.class, () -> ContentProjection.receipts(carrier(obj("contractId", "owned-html-source.v1", "status", "READ",
                "matchingCount", "1", "items", arr())), context(library, libraryRoot)), "a failing stage");
            equal("CONTENT_REQUEST_CONTEXT_MISSING", code(get(ContentProjection.bodyReference(carrier(receipts("READ")), context(library, root)), "terminalResponse")),
                "released by the failure");
        });
        run("removal is only of the very state the key still names", () -> {
            ContentProjection.CONTINUATIONS.clear();
            ContentProjection.Continuation first = new ContentProjection.Continuation(obj(), PRINCIPAL);
            ContentProjection.Continuation second = new ContentProjection.Continuation(obj(), PRINCIPAL);
            ContentProjection.CONTINUATIONS.put("k", second);
            ContentProjection.remove("k", first);
            equal(second, ContentProjection.CONTINUATIONS.get("k"), "another state stays");
            ContentProjection.remove("k", second);
            check(ContentProjection.CONTINUATIONS.isEmpty(), "its own state goes");
        });
        run("the continuation keeps a copy of each stage's frame", () -> {
            ContentProjection.CONTINUATIONS.clear();
            Map<String, Object> config = config("body");
            Map<String, Object> root = root(UUID.randomUUID().toString());
            Map<String, Object> frame = map(ContentProjection.prepare(Json.copy(root), context(config, root)));
            frame.put("selection", "tampered");
            Object first = ContentProjection.receipts(carrier(owned("READ", source())), context(config, root));
            equal(ARTIFACT, get(first, "selection", "artifactId"), "the returned frame is not the stored one");
        });
    }

    // ------------------------------------------------------------------ publication

    private static Map<String, Object> publishBody(byte[] page, String manifestDigest) {
        String digest = ContentProjection.hash(page);
        return obj("idempotencyKey", "content-test-request-0001", "siteId", "provider-registry", "normalizedPath", "articles/first-page", "audience", "public",
            "sourceReference", obj("kind", "owned-artifact", "artifactId", ARTIFACT), "contentRevision", digest, "contentDigest", digest,
            "manifestDigest", manifestDigest);
    }

    private static Object publishFlow(byte[] page, String manifestDigest, Map<String, Object> config) {
        ContentProjection.CONTINUATIONS.clear();
        Map<String, Object> root = obj("principalId", PRINCIPAL, "requestExecutionId", UUID.randomUUID().toString(), "executionPath", "request",
            "requestBody", publishBody(page, manifestDigest));
        Object frame = ContentProjection.prepare(Json.copy(root), context(config, root));
        Map<String, Object> pageSource = obj("artifactId", ARTIFACT, "contentDigest", ContentProjection.hash(page), "byteLength", (long) page.length,
            "filename", "p.html", "contentBase64", base64(page), "assets", arr());
        Object first = ContentProjection.receipts(carrier(owned("READ", pageSource)), context(config, root));
        Object second = ContentProjection.bodyReference(carrier(get(first, "dispatchRequest")), context(config, root));
        check(frame != null && second != null, "stages");
        return ContentProjection.preparePublication(carrier(get(second, "dispatchRequest")), context(config, root)).outcomeValue();
    }

    private static void publication() {
        run("publication intent: fields, references and member order", () -> {
            Map<String, Object> input = obj("principalId", PRINCIPAL, "publicationId", ARTIFACT, "requestBody", obj("idempotencyKey", "content-test-request-0001",
                "expectedPublicationRevision", COLLECTION, "sourceReference", obj("kind", "owned-artifact", "artifactId", ARTIFACT.toUpperCase()),
                "contentRevision", DIGEST, "contentDigest", DIGEST, "manifestDigest", DIGEST));
            Map<String, Object> intent = PublicationProjection.intent(input, "update");
            equal(List.of("action", "idempotencyKey", "publicationId", "expectedPublicationRevision", "sourceReference", "contentRevision", "contentDigest",
                "manifestDigest"), List.copyOf(intent.keySet()), "update intent order");
            equal(ARTIFACT.toUpperCase(), get(intent, "sourceReference", "artifactId"), "the reference is copied as written");
            map(get(input, "requestBody", "sourceReference")).put("extra", true);
            fails(PublicationProjection.InvalidIntent.class, () -> PublicationProjection.intent(input, "update"), "a reference with a third member");
            map(get(input, "requestBody", "sourceReference")).remove("extra");
            map(input.get("requestBody")).put("siteId", "provider-registry");
            fails(PublicationProjection.InvalidIntent.class, () -> PublicationProjection.intent(input, "update"), "a publish field on update");
            fails(IllegalStateException.class, () -> PublicationProjection.intent("text", "update"), "an input that is not an object is not ArgumentException");
            Map<String, Object> withdraw = obj("principalId", PRINCIPAL, "publicationId", ARTIFACT, "requestBody", obj("idempotencyKey", "content-test-request-0001",
                "expectedPublicationRevision", COLLECTION));
            Object written = PublicationProjection.prepare(withdraw, context(obj("operation", "withdraw", "writerCapabilityId", "publication-writer"),
                obj("executionPath", "request", "requestExecutionId", UUID.randomUUID().toString())));
            equal("publication-writer", get(written, "executionTarget"), "withdraw dispatches to the writer");
            equal(List.of("action", "idempotencyKey", "publicationId", "expectedPublicationRevision", "intent", "principalId"),
                List.copyOf(map(get(written, "dispatchRequest")).keySet()), "withdraw request order");
            Object missing = PublicationProjection.prepare(withdraw, context(obj("operation", "withdraw"), obj("executionPath", "request", "requestExecutionId", "x")));
            equal("CONTENT_REQUEST_CONTEXT_MISSING", text(get(missing, "dispatchRequest", "body", "error")), "withdraw needs the request context");
        });
        run("an invalid publish request is refused before any read", () -> {
            ContentProjection.CONTINUATIONS.clear();
            Map<String, Object> root = obj("principalId", PRINCIPAL, "requestExecutionId", UUID.randomUUID().toString(), "executionPath", "request",
                "requestBody", obj("idempotencyKey", "short"));
            Object frame = ContentProjection.prepare(Json.copy(root), context(config("publish"), root));
            equal("CONTENT_WRITE_INVALID", code(get(frame, "terminalResponse")), "refused");
            equal(400L, status(get(frame, "terminalResponse")), "as a bad request");
        });
        run("public reads: target, path and metadata", () -> {
            Map<String, Object> config = obj("operation", "public", "readerCapabilityId", "public-reader");
            Object read = PublicationProjection.prepare(obj("targetId", ARTIFACT, "path", "a/b.html"), context(config, null));
            equal(List.of("operation", "principalId", "targetId", "path"), List.copyOf(map(get(read, "dispatchRequest")).keySet()), "anonymous selection");
            check(map(get(read, "dispatchRequest")).get("principalId") == null, "no principal is JSON null");
            for (String path : List.of("a//b", "a/./b", "a\\b", "a%b", "a?b", "a#b", "a\u0000b", "a\u007Fb", "a".repeat(2049), "")) {
                Object refused = PublicationProjection.prepare(obj("targetId", ARTIFACT, "path", path), context(config, null));
                equal(404L, get(refused, "dispatchRequest", "status"), "public path of length " + path.length());
            }
            Object accepted = PublicationProjection.prepare(obj("targetId", ARTIFACT, "path", "a\u0085b/" + "a".repeat(2044)), context(config, null));
            equal("public-reader", get(accepted, "executionTarget"), "C1 controls are not in the refused class, and 2048 characters fit");
        });
    }

    // ------------------------------------------------------------------ the analyzer

    private static final String DIRECTIVE_STUB = String.join("\n",
        "import base64, hashlib, json, sys",
        "request = json.loads(sys.stdin.buffer.read())",
        "raw = base64.b64decode(request['html']['base64'])",
        "text = raw.decode('utf-8')",
        "digest = 'sha256:' + hashlib.sha256(raw).hexdigest()",
        "entries = sorted(({k: a[k] for k in ('path', 'contentDigest', 'byteLength', 'mediaType')} for a in request.get('assets', [])), key=lambda e: e['path'])",
        "marker = '<!--ANALYSIS '",
        "if marker in text:",
        "    start = text.index(marker) + len(marker)",
        "    spec = text[start:text.index('-->', start)]",
        "    sys.stdout.write(spec.replace('$DIGEST', digest).replace('$ENTRIES', json.dumps(entries, separators=(',', ':'))))",
        "else:",
        "    print(json.dumps({'contractId': 'content-package-analysis.v1', 'status': 'COMPLETE', 'contentDigest': digest, 'byteLength': len(raw),",
        "        'title': 'Analyzed', 'language': 'en', 'dependencyManifest': {'entries': entries, 'manifestDigest': digest}, 'references': [],",
        "        'navigation': [], 'unresolved': [], 'observedInlineScriptDigests': [], 'executableInlineScriptDigests': [], 'externalScripts': 0}))",
        "");

    private static void writeStubs() throws IOException {
        stub("directive.py", DIRECTIVE_STUB);
        stub("env.py", "import json, os, sys\nraw = sys.stdin.read()\nprint(json.dumps({'env': sorted(os.environ), 'flags': [sys.flags.isolated, "
            + "sys.flags.no_site, sys.flags.dont_write_bytecode], 'argv': sys.argv[1:], 'raw': raw}))\n");
        stub("exact.py", "import sys\nsys.stdin.read()\nbody = '{\"ok\":true}'\nsys.stdout.write(body + ' ' * (2 * 1024 * 1024 - len(body)))\n");
        stub("over.py", "import sys\nsys.stdin.read()\nsys.stdout.write('x' * (2 * 1024 * 1024 + 1))\n");
        stub("pairs.py", "import sys\nsys.stdin.read()\nbody = '{\"ok\":\"' + '\\U0001F600' * 1000 + '\"}'\n"
            + "sys.stdout.write(body + ' ' * (2 * 1024 * 1024 - len(body) - 999))\n");
        stub("stderr.py", "import sys\nsys.stdin.read()\nsys.stderr.write('e' * (2 * 1024 * 1024 + 1))\nsys.stderr.flush()\nprint('{\"ok\":true}')\n");
        stub("stderr_exact.py", "import sys\nsys.stdin.read()\nsys.stderr.write('e' * (2 * 1024 * 1024))\nsys.stderr.flush()\nprint('{\"ok\":true}')\n");
        stub("nonzero.py", "import sys\nsys.stdin.read()\nprint('{\"ok\":true}')\nsys.exit(5)\n");
        stub("malformed.py", "import sys\nsys.stdin.read()\nprint('{\"a\":1')\n");
        stub("duplicate.py", "import sys\nsys.stdin.read()\nprint('{\"a\":1,\"a\":2}')\n");
        stub("deep64.py", "import sys\nsys.stdin.read()\nprint('[' * 64 + ']' * 64)\n");
        stub("deep65.py", "import sys\nsys.stdin.read()\nprint('[' * 65 + ']' * 65)\n");
        stub("bom8.py", "import sys\nsys.stdin.read()\nsys.stdout.buffer.write(b'\\xef\\xbb\\xbf{\"ok\":1}')\n");
        stub("bom16.py", "import sys\nsys.stdin.read()\nsys.stdout.buffer.write(b'\\xff\\xfe' + '{\"ok\":\"\\u00e9\"}'.encode('utf-16-le'))\n");
        stub("invalid.py", "import sys\nsys.stdin.read()\nsys.stdout.buffer.write(b'{\"ok\":\"a\\xed\\xa0\\x80b\\xe2\\x82c\\xffd\"}')\n");
        String tree = "import os, subprocess, sys, time\nsys.stdin.read()\nchild = subprocess.Popen(['/bin/sleep', '120'])\n"
            + "open(sys.argv[0] + '.pids', 'w').write('%d %d' % (os.getpid(), child.pid))\ntime.sleep(120)\n";
        stub("tree_project.py", tree);
        stub("tree_publish.py", tree);
        stub("block.py", "import sys\nsys.stdin.read()\nsys.stdout.write('x' * (4 * 1024 * 1024))\nsys.stdout.flush()\n");
        stub("unread.py", "import time\ntime.sleep(120)\n");
    }

    private static void stub(String name, String source) throws IOException {
        Files.writeString(stubs.resolve(name), source, StandardCharsets.UTF_8);
    }

    private static Map<String, Object> analysisFrame(String operation, byte[] page, List<Object> assets, String assetPath) {
        Map<String, Object> pageSource = obj("artifactId", ARTIFACT, "contentDigest", ContentProjection.hash(page), "byteLength", (long) page.length,
            "filename", "a b/é.html", "contentBase64", base64(page), "assets", assets, "capabilityId", "producer", "rendererId", "fixed-renderer",
            "rendererDigest", DIGEST, "assetScope", "scope", "producedAt", "2026-12-01T00:00:00Z", "runId", "run");
        return obj("operation", operation, "selection", obj("principalId", PRINCIPAL, "artifactId", ARTIFACT, "contentDigest", ContentProjection.hash(page),
            "assetPath", assetPath), "ownedResult", owned("READ", pageSource));
    }

    private static byte[] page(String directive) {
        return ("<!doctype html><title>T</title>" + (directive == null ? "" : "<!--ANALYSIS " + directive + "-->")).getBytes(StandardCharsets.UTF_8);
    }

    private static Object analyze(String stub) throws IOException {
        return ContentProjection.analyze(obj("filename", "é <&>.html", "assets", arr()), analyzerConfig(stub));
    }

    private static void analyzer() {
        run("the analyzer runs isolated with an empty environment and receives the request as JSON", () -> {
            requirePython();
            Map<String, Object> request = obj("filename", "é <&>\n.html", "n", 1L, "assets", arr());
            Object seen = ContentProjection.analyze(request, analyzerConfig("env.py"));
            List<Object> env = list(get(seen, "env"));
            check(!env.contains("PATH") && !env.contains("HOME"), "the environment is cleared: " + env);
            equal(List.of(1L, 1L, 1L), get(seen, "flags"), "-I -S -B");
            equal(List.of(), get(seen, "argv"), "only the analyzer path");
            equal(Json.write(request), get(seen, "raw"), "standard input is the request's JSON text");
        });
        run("output limits count UTF-16 characters of standard output and standard error", () -> {
            requirePython();
            equal(true, get(analyze("exact.py"), "ok"), "exactly 2*1024*1024 characters");
            equal("CONTENT_ANALYSIS_LIMIT_EXCEEDED", fails(IOException.class, () -> analyze("over.py"), "one more").getMessage(), "refused");
            fails(IOException.class, () -> analyze("pairs.py"), "a surrogate pair counts twice");
            equal(true, get(analyze("stderr_exact.py"), "ok"), "standard error at the limit");
            equal("CONTENT_ANALYSIS_LIMIT_EXCEEDED", fails(IOException.class, () -> analyze("stderr.py"), "standard error over").getMessage(), "refused");
        });
        run("output decoding: byte order marks select the encoding; ill-formed UTF-8 becomes U+FFFD per maximal subpart", () -> {
            requirePython();
            equal(1L, get(analyze("bom8.py"), "ok"), "UTF-8 byte order mark");
            equal("é", get(analyze("bom16.py"), "ok"), "UTF-16 byte order mark");
            equal("a\uFFFD\uFFFD\uFFFDb\uFFFDc\uFFFDd", get(analyze("invalid.py"), "ok"), ".NET's replacement");
        });
        run("output parsing: duplicates are InvalidData, malformed or deeper than 64 is Malformed", () -> {
            requirePython();
            fails(Json.InvalidData.class, () -> analyze("duplicate.py"), "duplicate");
            fails(Json.Malformed.class, () -> analyze("malformed.py"), "malformed");
            check(analyze("deep64.py") instanceof List<?>, "64 levels");
            fails(Json.Malformed.class, () -> analyze("deep65.py"), "65 levels");
        });
        run("starting the analyzer: an empty or missing interpreter is a failure, not an IOException", () -> {
            requirePython();
            fails(IllegalStateException.class, () -> ContentProjection.analyze(obj(), obj("python", "", "analyzer", "x")), "empty");
            fails(ContentProjection.StartFailure.class, () -> ContentProjection.analyze(obj(), obj("python", "/nonexistent/python3", "analyzer", "x")), "missing");
            fails(ContentProjection.StartFailure.class, () -> ContentProjection.analyze(obj(), obj("python", "/", "analyzer", "x")), "a directory");
            equal("IOException", fails(IOException.class, () -> analyze("nonzero.py"), "a non-zero exit").getClass().getSimpleName(), "non-zero exit");
        });
        run("project: a complete analysis becomes the revision descriptor in C#'s member order", () -> {
            requirePython();
            byte[] css = "body{color:red}".getBytes(StandardCharsets.UTF_8);
            Map<String, Object> frame = analysisFrame("revision", page(null), arr(asset("a.css", "text/css", css)), "a.css");
            Object response = ContentProjection.projectRead(frame, analyzerConfig("directive.py"));
            equal(200L, status(response), "ok");
            Object descriptor = get(response, "body");
            equal(List.of("contractId", "sourceReference", "contentRevision", "contentDigest", "byteLength", "filename", "title", "mediaType", "encoding",
                "collectionId", "updatedAt", "producerCapabilityId", "producerRunId", "encodedFilename", "language", "dependencyManifest", "dependencyStatus",
                "unresolvedDependencies", "navigationReferences", "assetScope", "renderingProfileId", "renderingProfileVersion", "renderingProfile",
                "interactionStatus", "scriptDigests", "rendererId", "rendererDigest", "availability"), List.copyOf(map(descriptor).keySet()), "descriptor order");
            equal("content-revision.v1", get(descriptor, "contractId"), "contract");
            equal("Analyzed", get(descriptor, "title"), "the analyzed title");
            equal("a%20b%2F%C3%A9.html", get(descriptor, "encodedFilename"), "Uri.EscapeDataString");
            equal("static-article.v2", get(descriptor, "renderingProfile"), "an article with dependencies");
            equal("{\"download\":{\"available\":true},\"preview\":{\"available\":true,\"reason\":null},\"publish\":{\"available\":true,\"reason\":null}}",
                Json.write(get(descriptor, "availability")), "availability");
            frame.put("publicationIntent", obj());
            Object pack = get(ContentProjection.projectRead(frame, analyzerConfig("directive.py")), "body");
            equal(List.of("descriptor", "base64", "assets"), List.copyOf(map(pack).keySet()), "a publication package");
            equal(1, list(get(pack, "assets")).size(), "with its included asset");
            frame.put("operation", "asset");
            Object assetResponse = ContentProjection.projectRead(frame, analyzerConfig("directive.py"));
            equal(base64(css), get(assetResponse, "body", "base64"), "an included asset's bytes");
            frame.put("selection", obj("principalId", PRINCIPAL, "assetPath", "missing.css"));
            equal("CONTENT_DEPENDENCY_NOT_DECLARED", code(ContentProjection.projectRead(frame, analyzerConfig("directive.py"))), "an asset not included");
        });
        run("project: the analyzer's refusals and inconsistencies", () -> {
            requirePython();
            String[][] cases = {
                {"{\"status\":\"REFUSED\",\"code\":\"CONTENT_ASSET_LIMIT_EXCEEDED\"}", "CONTENT_ASSET_LIMIT_EXCEEDED", "413"},
                {"{\"status\":\"REFUSED\",\"code\":\"CONTENT_PATH_INVALID\"}", "CONTENT_PATH_INVALID", "422"},
                {"{\"status\":\"REFUSED\",\"code\":\"CONTENT_X\\n\"}", "CONTENT_X\n", "422"},
                {"{\"status\":\"REFUSED\",\"code\":\"content_x\"}", "CONTENT_ANALYSIS_UNAVAILABLE", "503"},
                {"{\"contractId\":\"content-package-analysis.v1\",\"status\":\"COMPLETE\",\"contentDigest\":\"sha256:00\"}", "CONTENT_ANALYSIS_UNAVAILABLE", "503"},
                {"{\"contractId\":\"content-package-analysis.v1\",\"status\":\"COMPLETE\",\"contentDigest\":\"$DIGEST\",\"dependencyManifest\":{\"entries\":[{\"path\":\"none.css\"}]}}",
                    "CONTENT_DEPENDENCY_NOT_DECLARED", "404"},
                {"{\"contractId\":\"content-package-analysis.v1\",\"status\":\"INCOMPLETE\",\"contentDigest\":\"$DIGEST\",\"dependencyManifest\":{\"entries\":[]}}",
                    "CONTENT_DEPENDENCIES_INCOMPLETE", "422"}};
            for (String[] row : cases) {
                Object response = ContentProjection.projectRead(analysisFrame("asset", page(row[0]), arr(), "a.css"), analyzerConfig("directive.py"));
                equal(row[1], code(response), row[0]);
                equal(Long.parseLong(row[2]), status(response), row[0]);
            }
            byte[] css = "body{color:red}".getBytes(StandardCharsets.UTF_8);
            String mismatched = "{\"contractId\":\"content-package-analysis.v1\",\"status\":\"COMPLETE\",\"contentDigest\":\"$DIGEST\",\"dependencyManifest\":"
                + "{\"entries\":[{\"path\":\"a.css\",\"contentDigest\":\"" + ContentProjection.hash(css) + "\",\"byteLength\":15.0,\"mediaType\":\"text/css\"}]}}";
            fails(Json.InvalidData.class, () -> ContentProjection.projectRead(analysisFrame("revision", page(mismatched), arr(asset("a.css", "text/css", css)), "a.css"),
                analyzerConfig("directive.py")), "a manifest entry must be the carrier's JSON text");
        });
        run("project and preparePublication map analyzer failures as C# does", () -> {
            requirePython();
            equal("CONTENT_ANALYSIS_UNAVAILABLE", code(mapped("nonzero.py", false)), "a non-zero exit");
            equal("CONTENT_ANALYSIS_UNAVAILABLE", code(mapped("over.py", false)), "the output limit");
            equal("CONTENT_INTEGRITY_FAILURE", code(mapped("duplicate.py", false)), "a duplicate member");
            fails(Json.Malformed.class, () -> mapped("malformed.py", false), "malformed output is not caught");
            fails(ContentProjection.StartFailure.class, () -> mappedPython("/nonexistent/python3", false), "nor is a missing interpreter");
            for (String stub : List.of("nonzero.py", "over.py", "duplicate.py")) {
                equal("CONTENT_PACKAGE_UNAVAILABLE", code(get(mapped(stub, true), "terminalResponse")), "publication: " + stub);
            }
            fails(Json.Malformed.class, () -> mapped("malformed.py", true), "publication: malformed output is not caught");
        });
        run("preparePublication: the writer receives the intent, principal and package", () -> {
            requirePython();
            byte[] page = page(null);
            Object outcome = publishFlow(page, ContentProjection.hash(page), config("publish", "python", python, "analyzer", stubs.resolve("directive.py").toString()));
            equal("content-writer", get(outcome, "executionTarget"), "dispatched to the writer");
            Object request = get(outcome, "dispatchRequest");
            equal(List.of("action", "idempotencyKey", "siteId", "normalizedPath", "audience", "sourceReference", "contentRevision", "contentDigest",
                "manifestDigest", "intent", "principalId", "package"), List.copyOf(map(request).keySet()), "writer request order");
            equal(PRINCIPAL, get(request, "principalId"), "the bound principal");
            equal(base64(page), get(request, "package", "base64"), "the exact bytes");
            outcome = publishFlow(page, ZERO, config("publish", "python", python, "analyzer", stubs.resolve("directive.py").toString()));
            equal("CONTENT_REVISION_CHANGED", code(get(outcome, "terminalResponse")), "another manifest");
            byte[] incomplete = page("{\"contractId\":\"content-package-analysis.v1\",\"status\":\"INCOMPLETE\",\"contentDigest\":\"$DIGEST\","
                + "\"dependencyManifest\":{\"entries\":[],\"manifestDigest\":\"m\"}}");
            outcome = publishFlow(incomplete, ZERO, config("publish", "python", python, "analyzer", stubs.resolve("directive.py").toString()));
            equal("CONTENT_DEPENDENCIES_INCOMPLETE", code(get(outcome, "terminalResponse")), "incomplete dependencies");
        });
    }

    private static Object mapped(String stub, boolean publish) {
        return mappedPython(python, publish, stub);
    }

    private static Object mappedPython(String interpreter, boolean publish) {
        return mappedPython(interpreter, publish, "nonzero.py");
    }

    private static Object mappedPython(String interpreter, boolean publish, String stub) {
        Map<String, Object> config = config("revision", "python", interpreter, "analyzer", stubs.resolve(stub).toString());
        Map<String, Object> root = root(UUID.randomUUID().toString());
        ContentProjection.prepare(Json.copy(root), context(config, root));
        Object first = ContentProjection.receipts(carrier(owned("READ", obj("artifactId", ARTIFACT, "contentDigest", DIGEST, "byteLength", (long) BYTES.length,
            "filename", "p.html", "contentBase64", base64(BYTES), "assets", arr()))), context(config, root));
        Object second = ContentProjection.bodyReference(carrier(get(first, "dispatchRequest")), context(config, root));
        return (publish ? ContentProjection.preparePublication(carrier(get(second, "dispatchRequest")), context(config, root))
            : ContentProjection.project(carrier(get(second, "dispatchRequest")), context(config, root))).outcomeValue();
    }

    // ------------------------------------------------------------------ the 30 s bound

    private static boolean alive(long pid) {
        return ProcessHandle.of(pid).map(ProcessHandle::isAlive).orElse(false);
    }

    private static void awaitDead(long pid, String message) throws InterruptedException {
        for (int attempt = 0; attempt < 100 && alive(pid); attempt++) Thread.sleep(50);
        check(!alive(pid), message + " (pid " + pid + ")");
    }

    private static void killedTree(String stub) throws Exception {
        String[] pids = Files.readString(stubs.resolve(stub + ".pids")).trim().split(" ");
        awaitDead(Long.parseLong(pids[0]), "the analyzer is killed");
        awaitDead(Long.parseLong(pids[1]), "with its descendant");
    }

    private static Thread bound(String name, Body body) {
        Thread thread = new Thread(() -> run(name, body), name);
        thread.start();
        return thread;
    }

    private static void bounded() throws InterruptedException {
        if (python == null) {
            for (String name : List.of("timeout (project)", "timeout (preparePublication)", "timeout after the output limit", "timeout writing standard input")) {
                run(name, ContentProjectionTests::requirePython);
            }
            return;
        }
        ContentProjection.CONTINUATIONS.clear();
        List<Thread> threads = List.of(
            bound("project: past 30 s is CONTENT_ANALYSIS_TIMEOUT and the process tree is killed", () -> {
                long start = System.nanoTime();
                Object response = mapped("tree_project.py", false);
                long elapsed = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start);
                equal("CONTENT_ANALYSIS_TIMEOUT", code(response), "timeout");
                equal(503L, status(response), "status");
                check(elapsed >= 30_000 && elapsed < 40_000, "bounded at 30 s: " + elapsed + " ms");
                killedTree("tree_project.py");
            }),
            bound("preparePublication: past 30 s is CONTENT_PACKAGE_UNAVAILABLE and the process tree is killed", () -> {
                Object outcome = mapped("tree_publish.py", true);
                equal("CONTENT_PACKAGE_UNAVAILABLE", code(get(outcome, "terminalResponse")), "timeout");
                killedTree("tree_publish.py");
            }),
            bound("a reader past its limit stops draining, so an analyzer that keeps writing times out", () -> {
                long start = System.nanoTime();
                fails(ContentProjection.AnalysisTimeout.class, () -> analyze("block.py"), "blocked writer");
                check(TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start) >= 30_000, "after the bound");
            }),
            bound("standard input that the analyzer never reads is bounded too", () -> {
                Map<String, Object> request = obj("filler", "x".repeat(4 * 1024 * 1024));
                fails(ContentProjection.AnalysisTimeout.class, () -> ContentProjection.analyze(request, analyzerConfig("unread.py")), "blocked write");
            }));
        for (Thread thread : threads) thread.join();
    }
}
