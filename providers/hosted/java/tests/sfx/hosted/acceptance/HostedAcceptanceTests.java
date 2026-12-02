package sfx.hosted.acceptance;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.ConcurrentLinkedDeque;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;
import java.util.function.UnaryOperator;
import java.util.stream.Stream;
import scenario.kernel.adapters.DeclaredProviderOperation;
import scenario.kernel.adapters.SemanticTransformationEngine;
import scenario.kernel.kernel.bootstrap.ReleasedCredentials;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ExecutionContext;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ProviderOutcome;
import sfx.hosted.json.Json;

/**
 * HostedAcceptance against the C# module's own checks ({@code providers/hosted/tests/Program.cs}, every check that
 * does not need the C# kernel) and a case for each decision the port makes.
 *
 * <p>What this machine cannot run is reached through the provider's package-private seams: the request-kernel
 * fact (only a Linux kernel started with {@code --timeout} is one), the clock behind the credential's lifetime,
 * the {@code /usr/bin/timeout} wrapper of the observation command (dropped, so Python runs the program directly),
 * and the validator's five-second bound. Every process here is real: the coordinator lock is a real flock held by
 * the Python helper, and observation and validation run real Python programs.
 *
 * <pre>
 * java -cp &lt;kernel classes&gt;:&lt;provider and test classes&gt; sfx.hosted.acceptance.HostedAcceptanceTests &lt;sfx-api checkout&gt;
 * </pre>
 */
public final class HostedAcceptanceTests {
    private static int tests;
    private static int checks;
    private static final List<String> failures = new ArrayList<>();

    private static final String OPERATOR = "565de6d4-ebcd-408b-9359-04d21dc62183";
    private static final String ATTEMPT = "11111111-1111-4111-8111-000000000011";
    private static final String EXECUTION = "11111111-1111-4111-8111-000000000001";
    private static final String SYNTHETIC = synthetic();
    private static final String RECORD_PROFILE = "sfx-api-host-acceptance-record";
    private static final List<String> PYTHON_ADDED = List.of("LC_CTYPE", "__CF_USER_TEXT_ENCODING");
    private static final byte[] REQUEST_KERNEL =
        commandLine("/opt/java/openjdk/bin/java", "-cp", "classes", "scenario.kernel.Main", "--timeout", "195000", "");

    private static final BooleanSupplier LINUX = HostedAcceptance.linux;
    private static final HostedAcceptance.CommandLine COMMAND_LINE = HostedAcceptance.commandLine;
    private static final LongSupplier MONOTONIC = HostedAcceptance.monotonicMillis;
    private static final String PYTHON = HostedAcceptance.python3;
    private static final UnaryOperator<List<String>> LAUNCHER = HostedAcceptance.observationLauncher;
    private static final long VALIDATION = HostedAcceptance.receiptValidationMillis;

    private static Path repo;
    private static Path directory;
    private static int cases;

    // The stub providers' state; each test starts it empty.
    static volatile String parserMode = "parse";
    static final List<Object[]> parserCalls = new CopyOnWriteArrayList<>();
    static final ConcurrentLinkedDeque<Object> recordAnswers = new ConcurrentLinkedDeque<>();
    static final List<Object[]> recordCalls = new CopyOnWriteArrayList<>();
    static final List<List<String>> launched = new CopyOnWriteArrayList<>();

    private HostedAcceptanceTests() {}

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
        } finally {
            restore();
            Thread.interrupted();
        }
    }

    private static void check(boolean condition, String message) {
        checks++;
        if (!condition) throw new AssertionError(message);
    }

    private static void equal(Object expected, Object actual, String message) {
        checks++;
        if (!Objects.equals(expected, actual)) throw new AssertionError(message + ": expected " + expected + ", got " + actual);
    }

    private static void same(Object expected, Object actual, String message) {
        checks++;
        if (!Json.deepEquals(expected, actual)) {
            throw new AssertionError(message + ": expected " + Json.write(expected) + ", got " + Json.write(actual));
        }
    }

    private static <T extends Throwable> T refused(Class<T> type, Body body, String message) throws Exception {
        checks++;
        try {
            body.run();
        } catch (Throwable failure) {
            if (type.isInstance(failure)) return type.cast(failure);
            throw new AssertionError(message + ": expected " + type.getSimpleName() + ", got " + failure, failure);
        }
        throw new AssertionError(message + ": expected " + type.getSimpleName() + ", nothing was thrown");
    }

    public static void main(String[] args) throws Exception {
        repo = Path.of(args[0]).toAbsolutePath().normalize();
        directory = Files.createTempDirectory("sfx-hosted-");
        try {
            credentialGate();
            errors();
            requestPath();
            ingress();
            locks();
            records();
            reads();
            retains();
            observation();
            validation();
            exchange();
            declarations();
        } finally {
            restore();
            delete(directory);
        }
        System.out.printf("HOSTED ACCEPTANCE: tests %d, pass %d, fail %d (%d checks)%n",
            tests, tests - failures.size(), failures.size(), checks);
        if (!failures.isEmpty()) System.exit(1);
    }

    // ------------------------------------------------------------------ the request credential

    private static String request(String headers) {
        return request(headers, "{}");
    }

    private static String request(String headers, String body) {
        return "POST /sfx/v1/hosted-execution/acceptance HTTP/1.1\r\n" + headers + "\r\n\r\n" + body;
    }

    /** Whether a capture of this raw request under ATTEMPT holds the synthetic bearer. */
    private static boolean admits(String raw) {
        HostedAcceptance.captureRequestCredential(ATTEMPT, raw);
        return SYNTHETIC.equals(HostedAcceptance.takeRequestCredential(ATTEMPT));
    }

    private static void credentialGate() {
        run("C#: the request session is available once", () -> {
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            equal(SYNTHETIC, HostedAcceptance.takeRequestCredential(ATTEMPT), "request session not available");
            equal("", HostedAcceptance.takeRequestCredential(ATTEMPT), "request session replay");
        });
        run("C#: another request's take releases nothing and clears it", () -> {
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            equal("", HostedAcceptance.takeRequestCredential(java.util.UUID.randomUUID().toString()), "cross-request credential release");
            equal("", HostedAcceptance.takeRequestCredential(ATTEMPT), "mismatched request left credential");
        });
        run("C#: invalid credential carriers are not admitted", () -> {
            for (String raw : List.of(
                request("Authorization: Bearer " + SYNTHETIC + "\r\nauthorization: Bearer " + SYNTHETIC),
                request("", "Authorization: Bearer " + SYNTHETIC),
                request("Authorization: Bearer invalid"),
                request("Authorization: Bearer " + SYNTHETIC).replace("POST ", "GET "),
                request("Authorization: Bearer " + SYNTHETIC).replace("/acceptance ", "/acceptance/other "))) {
                check(!admits(raw), "invalid credential carrier admitted: " + Json.write(raw));
            }
        });
        run("C#: the next ingress clears an unused credential", () -> {
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            HostedAcceptance.captureRequestCredential("", "");
            equal("", HostedAcceptance.takeRequestCredential(ATTEMPT), "next ingress did not clear credential");
        });
        run("C#: the bearer is registered for redaction", () -> {
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            HostedAcceptance.takeRequestCredential(ATTEMPT);
            Map<String, Object> redacted = ReleasedCredentials.PROCESS_CREDENTIALS.redact(Json.object("text", SYNTHETIC));
            check(!Json.write(redacted).contains(SYNTHETIC), "request session not registered for redaction");
        });
        run("C#: duplicate members are InvalidDataException", () -> {
            for (String value : List.of("{\"a\":1,\"\\u0061\":2}", "{\"x\":{\"a\":1,\"a\":2}}")) {
                refused(Json.InvalidData.class, () -> HostedAcceptance.parse(value), "duplicate accepted: " + value);
            }
        });
        run("the request line: HTTP/1.0 and a bare \\n are accepted, HTTP/1.2 is not", () -> {
            check(admits("POST /sfx/v1/hosted-execution/acceptance HTTP/1.0\nAuthorization: Bearer " + SYNTHETIC + "\n\n{}"),
                "HTTP/1.0 with \\n refused");
            check(!admits(request("Authorization: Bearer " + SYNTHETIC).replace("HTTP/1.1", "HTTP/1.2")), "HTTP/1.2 admitted");
            check(!admits(" " + request("Authorization: Bearer " + SYNTHETIC)), "request line must start the request");
        });
        run("the header: ASCII case, spaces and tabs; the bearer itself is case-sensitive", () -> {
            check(admits(request("AUTHORIZATION:\tBEARER \t" + SYNTHETIC + " \t")), "header case or whitespace refused");
            check(admits(request("authorization:bearer " + SYNTHETIC)), "no space after the colon refused");
            check(!admits(request("Authorization: Bearer" + SYNTHETIC)), "bearer without separator admitted");
            check(!admits(request(" Authorization: Bearer " + SYNTHETIC)), "indented header admitted");
            String lastInvalid = SYNTHETIC.substring(0, 42) + "B=";
            check(!admits(request("Authorization: Bearer " + lastInvalid)), "non-canonical last base64 character admitted");
            check(!admits(request("Authorization: Bearer " + SYNTHETIC + "x")), "trailing text admitted");
        });
        run("the head ends at the first blank line, \\r\\n or \\n", () -> {
            check(!admits("POST /sfx/v1/hosted-execution/acceptance HTTP/1.1\r\nX: y\n\nAuthorization: Bearer " + SYNTHETIC),
                "header after \\n\\n counted");
            check(!admits("POST /sfx/v1/hosted-execution/acceptance HTTP/1.1\r\nX: y\n\r\nAuthorization: Bearer " + SYNTHETIC),
                "header after \\n\\r\\n counted");
            check(admits("POST /sfx/v1/hosted-execution/acceptance HTTP/1.1\r\nAuthorization: Bearer " + SYNTHETIC),
                "request without a body refused");
            check(admits(request("Authorization: Bearer " + SYNTHETIC, "Authorization: Bearer " + SYNTHETIC)),
                "a body line was counted as a header");
        });
        run(".NET's only line terminator is \\n (UNIX_LINES)", () -> {
            // A bare \r does not start a line, so this head has no Authorization header at all.
            check(!admits(request("X: y\rAuthorization: Bearer " + SYNTHETIC)), "header after a bare \\r counted");
            // ... and a second header after a bare \r is not a duplicate.
            check(admits(request("Authorization: Bearer " + SYNTHETIC + "\r\nX: y\rauthorization: Bearer " + SYNTHETIC)),
                "header after a bare \\r made a duplicate");
            // Uuid's $ matches before a final \n, as in .NET.
            String trailing = ATTEMPT + "\n";
            HostedAcceptance.captureRequestCredential(trailing, request("Authorization: Bearer " + SYNTHETIC));
            equal(SYNTHETIC, HostedAcceptance.takeRequestCredential(trailing), "id with a final \\n refused");
            HostedAcceptance.captureRequestCredential(ATTEMPT + "\n\n", request("Authorization: Bearer " + SYNTHETIC));
            equal("", HostedAcceptance.takeRequestCredential(ATTEMPT + "\n\n"), "id with two final \\n admitted");
        });
        run("case equivalence is ASCII, as .NET's invariant culture: dotted and dotless i are other letters", () -> {
            check(!admits(request("Author\u0130zation: Bearer " + SYNTHETIC)), "U+0130 matched i");
            check(!admits(request("Author\u0131zation: Bearer " + SYNTHETIC)), "U+0131 matched i");
            check(admits(request("Authorization: Bearer " + SYNTHETIC + "\r\nAuthor\u0130zation: Bearer " + SYNTHETIC)),
                "U+0130 header counted as a duplicate");
        });
        run("an id must be a lowercase UUID", () -> {
            String upper = ATTEMPT.toUpperCase(java.util.Locale.ROOT).replace("1111", "AAAA");
            HostedAcceptance.captureRequestCredential(upper, request("Authorization: Bearer " + SYNTHETIC));
            equal("", HostedAcceptance.takeRequestCredential(upper), "uppercase id admitted");
            HostedAcceptance.captureRequestCredential("", request("Authorization: Bearer " + SYNTHETIC));
            equal("", HostedAcceptance.takeRequestCredential(""), "empty id admitted");
        });
        run("the credential lives 195000 ms on the monotonic clock", () -> {
            long[] now = {1_000_000};
            HostedAcceptance.monotonicMillis = () -> now[0];
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            now[0] += 194_999;
            equal(SYNTHETIC, HostedAcceptance.takeRequestCredential(ATTEMPT), "credential expired early");
            now[0] = 1_000_000;
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            now[0] += 195_000;
            equal("", HostedAcceptance.takeRequestCredential(ATTEMPT), "credential outlived its lifetime");
        });
        run("an invalid capture still clears the held credential", () -> {
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer invalid"));
            equal("", HostedAcceptance.takeRequestCredential(ATTEMPT), "invalid capture kept the previous credential");
        });
    }

    // ------------------------------------------------------------------ errors and the request path

    private static void errors() {
        run("Error: C#'s members, order and text", () -> {
            equal("{\"contractId\":\"hosted-execution-invocation-error.v1\",\"attemptId\":\"" + ATTEMPT + "\",\"outcome\":\"FAILED\","
                    + "\"stage\":\"dispatch\",\"code\":\"PROFILE_CHANGED\",\"httpStatus\":409,\"requestExecutionId\":\"" + EXECUTION + "\","
                    + "\"message\":\"The hosted acceptance invocation could not complete: PROFILE_CHANGED.\",\"automaticRetry\":false,\"receipt\":null}",
                Json.write(HostedAcceptance.error(ATTEMPT, "dispatch", "PROFILE_CHANGED", 409, EXECUTION)), "error text");
            equal("UNKNOWN", HostedAcceptance.error(ATTEMPT, "collection", "ACCEPTANCE_TRANSPORT_UNCERTAIN", 504, EXECUTION).get("outcome"),
                "uncertain transport outcome");
            for (String stage : List.of("caller", "discovery")) {
                equal(null, HostedAcceptance.error(ATTEMPT, stage, "X", 403, EXECUTION).get("requestExecutionId"), stage + " claims an execution");
                check(HostedAcceptance.error(ATTEMPT, stage, "X", 403, EXECUTION).containsKey("requestExecutionId"), stage + " omits the member");
            }
            equal(null, HostedAcceptance.error(ATTEMPT, "execution", "X", 503).get("requestExecutionId"), "no execution");
        });
    }

    private static void requestKernel() {
        HostedAcceptance.linux = () -> true;
        HostedAcceptance.commandLine = REQUEST_KERNEL::clone;
    }

    private static void requestPath() {
        Map<String, Object> config = Json.object("requestKernelTimeout", "195000");
        run("this macOS process is not a request kernel", () -> {
            check(!"Linux".equals(System.getProperty("os.name")), "these tests expect macOS");
            check(!HostedAcceptance.requestPath(config), "request path on macOS");
        });
        run("a Linux kernel started with --timeout <requestKernelTimeout> is a request kernel", () -> {
            requestKernel();
            check(HostedAcceptance.requestPath(config), "request kernel refused");
            check(!HostedAcceptance.requestPath(Json.object("requestKernelTimeout", "30000")), "another timeout accepted");
            check(!HostedAcceptance.requestPath(Json.object()), "absent timeout accepted");
            check(!HostedAcceptance.requestPath(Json.object("requestKernelTimeout", 195000L)), "a numeric timeout accepted");
        });
        run("the first --timeout decides; it must have a value", () -> {
            HostedAcceptance.linux = () -> true;
            HostedAcceptance.commandLine = () -> commandLine("java", "--timeout", "x", "--timeout", "195000", "");
            check(!HostedAcceptance.requestPath(config), "a later --timeout decided");
            HostedAcceptance.commandLine = () -> commandLine("java", "--timeout");
            check(!HostedAcceptance.requestPath(config), "a --timeout without value accepted");
            HostedAcceptance.commandLine = () -> commandLine("java", "--timeout", "195000");
            check(HostedAcceptance.requestPath(config), "a final value without NUL refused");
            HostedAcceptance.commandLine = () -> commandLine("java", "--Timeout", "195000", "");
            check(!HostedAcceptance.requestPath(config), "--timeout is case-sensitive");
        });
        run("the command line is read only on Linux, and its failure propagates", () -> {
            HostedAcceptance.commandLine = () -> {
                throw new IOException("unreadable");
            };
            check(!HostedAcceptance.requestPath(config), "read off Linux");
            HostedAcceptance.linux = () -> true;
            refused(IOException.class, () -> HostedAcceptance.requestPath(config), "failure swallowed");
        });
    }

    // ------------------------------------------------------------------ ingress

    /** A stub Java parser: records its call; "observe" consumes the held credential to show it was captured first. */
    public static Object parserStub(Object input, ExecutionContext context) {
        parserCalls.add(new Object[] {input, context});
        switch (parserMode) {
            case "observe" -> {
                return Json.object("held", HostedAcceptance.takeRequestCredential(Json.text(Json.get(input, "requestExecutionId"))));
            }
            case "fail" -> throw new IllegalStateException("PARSER_REFUSED");
            default -> {
                return new ProviderOutcome(Json.object("parsed", Json.get(input, "raw")), "PARSED", "completed");
            }
        }
    }

    private static Map<String, Object> ingressConfig(Object javaParser) {
        Map<String, Object> csharp = Json.object("providerProfileId", "sfx-api-ingress-parser.v2", "language", "csharp",
            "type", "System.Text.RegularExpressions.Regex", "method", ".ctor", "assembly", "System.Text.RegularExpressions", "factory", true);
        Map<String, Object> config = Json.object("requestKernelTimeout", "195000", "parser", csharp);
        if (javaParser != null) config.put("parsers", Json.object("java", javaParser));
        return config;
    }

    private static Map<String, Object> stubParser() {
        return Json.object("providerProfileId", "sfx-api-ingress-parser.v2", "language", "java",
            "providerModule", HostedAcceptanceTests.class.getName(), "providerExport", "parserStub");
    }

    private static ExecutionContext context(String provider, Map<String, Object> configuration) {
        return new ExecutionContext("g", "c", "cell", "root", provider, Json.object("binding", Json.object("configuration", configuration)),
            null, null, null);
    }

    private static Map<String, Object> ingressInput(String id) {
        return Json.object("raw", request("Authorization: Bearer " + SYNTHETIC), "requestExecutionId", id, "executionPath", "request");
    }

    private static void ingress() {
        run("ingress: the credential is captured before the Java parser runs", () -> {
            requestKernel();
            parserMode = "observe";
            ProviderOutcome outcome = (ProviderOutcome) HostedAcceptance.ingress(ingressInput(EXECUTION),
                context("sfx-api-ingress-resolve.v2", ingressConfig(stubParser())));
            equal(SYNTHETIC, Json.get(outcome.outcomeValue(), "held"), "parser did not see the captured credential");
        });
        run("ingress: the parser gets the input and context, and its outcome is the answer", () -> {
            requestKernel();
            Map<String, Object> input = ingressInput(EXECUTION);
            ExecutionContext context = context("sfx-api-ingress-resolve.v2", ingressConfig(stubParser()));
            ProviderOutcome outcome = (ProviderOutcome) HostedAcceptance.ingress(input, context);
            equal(1, parserCalls.size(), "parser calls");
            check(parserCalls.get(0)[0] == input && parserCalls.get(0)[1] == context, "parser input or context replaced");
            equal("PARSED", outcome.outcomeVariant(), "parser outcome replaced");
            equal(input.get("raw"), Json.get(outcome.outcomeValue(), "parsed"), "parser answer");
            equal(SYNTHETIC, HostedAcceptance.takeRequestCredential(EXECUTION), "a parsed request lost its credential");
        });
        run("ingress: a parser failure takes the credential and is rethrown", () -> {
            requestKernel();
            parserMode = "fail";
            IllegalStateException failure = refused(IllegalStateException.class, () -> HostedAcceptance.ingress(ingressInput(EXECUTION),
                context("sfx-api-ingress-resolve.v2", ingressConfig(stubParser()))), "parser failure swallowed");
            equal("PARSER_REFUSED", failure.getMessage(), "parser failure replaced");
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            parserMode = "fail";
            refused(IllegalStateException.class, () -> HostedAcceptance.ingress(ingressInput(EXECUTION),
                context("sfx-api-ingress-resolve.v2", ingressConfig(stubParser()))), "parser failure swallowed");
            equal("", HostedAcceptance.takeRequestCredential(EXECUTION), "failed parse left its credential");
        });
        run("ingress: without parsers.java the binding is refused in the kernel's words, and the credential taken", () -> {
            requestKernel();
            IllegalStateException failure = refused(IllegalStateException.class, () -> HostedAcceptance.ingress(ingressInput(EXECUTION),
                context("sfx-api-ingress-resolve.v2", ingressConfig(null))), "C#-only parser resolved");
            equal("PROVIDER_LANGUAGE_UNAVAILABLE: 'sfx-api-ingress-parser.v2' is declared for 'csharp', not 'java'.",
                failure.getMessage(), "refusal");
            equal("", HostedAcceptance.takeRequestCredential(EXECUTION), "refused ingress left its credential");
        });
        run("ingress: off the request path the capture is keyed to no id, so it clears and holds nothing", () -> {
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            HostedAcceptance.ingress(ingressInput(EXECUTION), context("sfx-api-ingress-resolve.v2", ingressConfig(stubParser())));
            equal(1, parserCalls.size(), "parser not called");
            equal("", HostedAcceptance.takeRequestCredential(ATTEMPT), "earlier credential survived");
            equal("", HostedAcceptance.takeRequestCredential(EXECUTION), "credential captured off the request path");
        });
        run("ingress: an operation-program parser resolves through the kernel", () -> {
            requestKernel();
            Map<String, Object> parser = Json.object("providerProfileId", "sfx-api-ingress-parser.v2", "language", "java",
                "module", "java.util.LinkedHashMap", "operations", Json.array(Json.object("operationId", "resolve-request",
                    "parameters", Json.array(Json.object("name", "raw", "source", "input", "path", "raw")),
                    "result", Json.object("from", "value"),
                    "program", Json.array(
                        Json.object("bind", "value", "invocation", "new java.util.LinkedHashMap"),
                        Json.object("invocation", "value.put", "arguments", Json.array(
                            Json.object("op", "literal", "value", "raw"), Json.object("op", "path", "from", "scope", "path", "raw")))))));
            Map<String, Object> input = ingressInput(EXECUTION);
            ProviderOutcome outcome = (ProviderOutcome) HostedAcceptance.ingress(input, context("sfx-api-ingress-resolve.v2", ingressConfig(parser)));
            equal(input.get("raw"), Json.get(outcome.outcomeValue(), "raw"), "operation program answer");
            equal(SYNTHETIC, HostedAcceptance.takeRequestCredential(EXECUTION), "credential not captured");
        });
        run("ingress: an input that is not an object fails before the capture, as C#'s indexer does", () -> {
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            refused(IllegalStateException.class, () -> HostedAcceptance.ingress(Json.array(),
                context("sfx-api-ingress-resolve.v2", ingressConfig(stubParser()))), "array input accepted");
            equal(0, parserCalls.size(), "parser called");
            equal(SYNTHETIC, HostedAcceptance.takeRequestCredential(ATTEMPT), "held credential cleared by a failed indexer");
        });
        run("ingress: the kernel binds the export by position", () -> {
            requestKernel();
            parserMode = "observe";
            ProviderOutcome outcome = DeclaredProviderOperation.resolveDeclaredProvider(Json.object("providerProfileId",
                "sfx-api-ingress-resolve.v2", "language", "java", "providerModule", HostedAcceptance.class.getName(),
                "providerExport", "ingress", "providerAssembly", classes()), Map.of(), Map.of())
                .execute(ingressInput(EXECUTION), context("sfx-api-ingress-resolve.v2", ingressConfig(stubParser())));
            equal(SYNTHETIC, Json.get(outcome.outcomeValue(), "held"), "kernel-bound ingress");
        });
    }

    // ------------------------------------------------------------------ the coordinator lock

    private static Process python(String script, String... arguments) throws IOException {
        List<String> command = new ArrayList<>(List.of(PYTHON, "-I", "-S", "-B", "-c", script));
        command.addAll(List.of(arguments));
        return new ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.INHERIT).start();
    }

    private static String line(Process process) throws IOException {
        StringBuilder text = new StringBuilder();
        InputStream stream = process.getInputStream();
        for (int next = stream.read(); next >= 0 && next != '\n'; next = stream.read()) text.append((char) next);
        return text.toString();
    }

    /** C#'s "lock" child: another process holding flock(LOCK_EX) on the coordinator lock. */
    private static Process holder(Path root) throws IOException {
        Files.createDirectories(root);
        Process holder = python(String.join("\n",
            "import fcntl, os, sys, time",
            "descriptor = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o666)",
            "fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)",
            "print('LOCKED', flush=True)",
            "time.sleep(3600)"), root.resolve("coordinator.lock").toString());
        String answer = line(holder);
        if (!"LOCKED".equals(answer)) {
            holder.destroyForcibly();
            throw new AssertionError("separate process lock: " + answer);
        }
        return holder;
    }

    private static void kill(Process process) throws InterruptedException {
        process.destroyForcibly();
        process.waitFor();
    }

    /** Whether another process can take flock(LOCK_EX|LOCK_NB) on the coordinator lock now. */
    private static String probe(Path root) throws Exception {
        Process probe = python(String.join("\n",
            "import errno, fcntl, os, sys",
            "descriptor = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o666)",
            "try:",
            "    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)",
            "    print('FREE')",
            "except OSError as refused:",
            "    print('HELD' if refused.errno in (errno.EWOULDBLOCK, errno.EAGAIN) else 'ERROR')"),
            root.resolve("coordinator.lock").toString());
        String answer = line(probe);
        probe.waitFor();
        return answer;
    }

    private static Path fresh(String name) {
        return directory.resolve(String.format("%03d-%s", ++cases, name));
    }

    private static void locks() {
        run("lock: creates the record directory and coordinator.lock, and excludes a second holder", () -> {
            Path root = fresh("lock").resolve("records");
            try (HostedAcceptance.CoordinatorLock held = HostedAcceptance.lock(root.toString())) {
                check(held != null, "lock not taken");
                check(Files.isRegularFile(root.resolve("coordinator.lock")), "coordinator.lock not created");
                equal(null, HostedAcceptance.lock(root.toString()), "a second holder in this process");
            }
            try (HostedAcceptance.CoordinatorLock again = HostedAcceptance.lock(root.toString())) {
                check(again != null, "close did not release the lock");
            }
        });
        run("lock: it is a real flock, which a C# kernel's FileShare.None would see", () -> {
            Path root = fresh("flock").resolve("records");
            try (HostedAcceptance.CoordinatorLock held = HostedAcceptance.lock(root.toString())) {
                equal("HELD", probe(root), "another process took the lock");
            }
            equal("FREE", probe(root), "the lock outlived close");
        });
        run("lock: another process's flock makes it busy (null), until that process dies", () -> {
            Path root = fresh("busy").resolve("records");
            Process holder = holder(root);
            try {
                equal(null, HostedAcceptance.lock(root.toString()), "lock taken while held elsewhere");
            } finally {
                kill(holder);
            }
            try (HostedAcceptance.CoordinatorLock held = HostedAcceptance.lock(root.toString())) {
                check(held != null, "process death did not release the lock");
            }
        });
        run("lock: failures are errors, not busy", () -> {
            refused(IllegalArgumentException.class, () -> HostedAcceptance.lock(""), "empty root");
            Path file = fresh("file");
            Files.writeString(file, "x");
            refused(IOException.class, () -> HostedAcceptance.lock(file.toString()), "root that is a file");
            Path root = fresh("directory-lock").resolve("records");
            Files.createDirectories(root.resolve("coordinator.lock"));
            IOException failure = refused(IOException.class, () -> HostedAcceptance.lock(root.toString()), "lock file that is a directory");
            check(failure.getMessage().contains("IsADirectoryError"), "helper failure detail: " + failure.getMessage());
            HostedAcceptance.python3 = fresh("missing-python").toString();
            refused(IOException.class, () -> HostedAcceptance.lock(fresh("no-helper").toString()), "missing helper");
        });
    }

    // ------------------------------------------------------------------ records

    private static Object load(String relative) throws IOException {
        return Json.parse(Files.readString(repo.resolve(relative)));
    }

    private static List<String> names(Path root) throws IOException {
        try (Stream<Path> files = Files.list(root)) {
            return files.map(path -> path.getFileName().toString()).sorted().toList();
        }
    }

    private static void records() {
        run("C#: an absent record is NOT_FOUND, and reading creates no attempt", () -> {
            Path root = fresh("absent");
            Object absent = HostedAcceptance.readRecord(root.toString(), ATTEMPT);
            equal("{\"contractId\":\"hosted-execution-acceptance-read-result.v1\",\"attemptId\":\"" + ATTEMPT + "\",\"status\":\"NOT_FOUND\"}",
                Json.write(absent), "read created an attempt");
            equal(List.of("coordinator.lock"), names(root), "files after a read");
        });
        run("C#: an abandoned RUNNING attempt is UNKNOWN, durably", () -> {
            Path root = fresh("abandoned");
            Files.createDirectories(root);
            Object running = load("contracts/examples/hosted-execution-v5/read-result-running.json");
            String id = Json.text(Json.get(running, "attemptId"));
            Files.writeString(root.resolve(id + ".json"), Json.write(running));
            Object unknown = HostedAcceptance.readRecord(root.toString(), id);
            equal("UNKNOWN", Json.get(unknown, "status"), "abandoned attempt not unknown");
            Map<String, Object> expected = Json.copy(asMap(running));
            expected.put("status", "UNKNOWN");
            equal(Json.write(expected), Files.readString(root.resolve(id + ".json")), "unknown not durable, or reordered");
            equal(List.of(id + ".json", "coordinator.lock"), names(root), "temporary files left");
        });
        run("C#: a live owner (lock held elsewhere, active.json naming the attempt) keeps RUNNING; its death makes UNKNOWN", () -> {
            Path root = fresh("live");
            Files.createDirectories(root);
            Object running = load("contracts/examples/hosted-execution-v5/read-result-running.json");
            String id = Json.text(Json.get(running, "attemptId"));
            Files.writeString(root.resolve(id + ".json"), Json.write(running));
            Files.writeString(root.resolve("active.json"), Json.write(Json.object("attemptId", id)));
            Process holder = holder(root);
            try {
                Object live = HostedAcceptance.readRecord(root.toString(), id);
                equal("RUNNING", Json.get(live, "status"), "live lock not honored: " + Json.write(live));
                equal(Json.write(running), Files.readString(root.resolve(id + ".json")), "live record rewritten");
            } finally {
                kill(holder);
            }
            Object afterCrash = HostedAcceptance.readRecord(root.toString(), id);
            for (int tries = 0; tries < 100 && "RUNNING".equals(Json.get(afterCrash, "status")); tries++) {
                Thread.sleep(10);
                afterCrash = HostedAcceptance.readRecord(root.toString(), id);
            }
            equal("UNKNOWN", Json.get(afterCrash, "status"), "crash retained admission ownership");
        });
        run("a held lock with active.json naming another attempt: UNKNOWN, but not written by a non-owner", () -> {
            Path root = fresh("other-active");
            Files.createDirectories(root);
            Object running = load("contracts/examples/hosted-execution-v5/read-result-running.json");
            String id = Json.text(Json.get(running, "attemptId"));
            Files.writeString(root.resolve(id + ".json"), Json.write(running));
            Files.writeString(root.resolve("active.json"), Json.write(Json.object("attemptId", EXECUTION)));
            Process holder = holder(root);
            try {
                equal("UNKNOWN", Json.get(HostedAcceptance.readRecord(root.toString(), id), "status"), "another attempt's owner kept it live");
                equal(Json.write(running), Files.readString(root.resolve(id + ".json")), "a non-owner wrote the record");
                Files.delete(root.resolve("active.json"));
                equal("UNKNOWN", Json.get(HostedAcceptance.readRecord(root.toString(), id), "status"), "no active.json kept it live");
            } finally {
                kill(holder);
            }
        });
        run("C#: a retained receipt reads back unchanged", () -> {
            Path root = fresh("receipt");
            Files.createDirectories(root);
            Object retained = load("contracts/examples/hosted-execution-v5/read-result-receipt.json");
            String id = Json.text(Json.get(retained, "attemptId"));
            Files.writeString(root.resolve(id + ".json"), Json.write(retained));
            Object read = HostedAcceptance.readRecord(root.toString(), id);
            same(retained, read, "receipt bytes changed after restart");
            equal(Json.write(retained), Json.write(read), "receipt member order changed");
        });
        run("records: invalid ids, foreign records and invalid JSON are refused", () -> {
            Path root = fresh("invalid");
            Files.createDirectories(root);
            refused(Json.InvalidData.class, () -> HostedAcceptance.readRecord(root.toString(), "not-a-uuid"), "invalid id");
            equal(List.of(), names(root), "an invalid id took the lock");
            // Uuid's $ matches before a final \n, as in .NET: such an id is valid, and names its own file.
            equal("NOT_FOUND", Json.get(HostedAcceptance.readRecord(root.toString(), ATTEMPT + "\n"), "status"), "id with a final \\n");
            refused(Json.InvalidData.class, () -> HostedAcceptance.readRecord(root.toString(), ATTEMPT + "\n\n"), "id with two final \\n");
            refused(Json.InvalidData.class, () -> HostedAcceptance.readRecord(root.toString(), ATTEMPT.toUpperCase(java.util.Locale.ROOT)
                .replace("1111", "AAAA")), "uppercase id");
            Files.writeString(root.resolve(ATTEMPT + ".json"), Json.write(Json.object("attemptId", EXECUTION, "status", "RUNNING")));
            refused(Json.InvalidData.class, () -> HostedAcceptance.readRecord(root.toString(), ATTEMPT), "foreign record");
            Files.writeString(root.resolve(ATTEMPT + ".json"), "{\"attemptId\":\"" + ATTEMPT + "\",\"attemptId\":\"" + ATTEMPT + "\"}");
            refused(Json.InvalidData.class, () -> HostedAcceptance.readRecord(root.toString(), ATTEMPT), "duplicate member");
            Files.writeString(root.resolve(ATTEMPT + ".json"), "{\"attemptId\":");
            refused(Json.Malformed.class, () -> HostedAcceptance.readRecord(root.toString(), ATTEMPT), "malformed record");
            Files.writeString(root.resolve(ATTEMPT + ".json"), "[]");
            refused(IllegalStateException.class, () -> HostedAcceptance.readRecord(root.toString(), ATTEMPT), "array record");
            Files.writeString(root.resolve(ATTEMPT + ".json"), "null");
            refused(NullPointerException.class, () -> HostedAcceptance.readRecord(root.toString(), ATTEMPT), "null record");
        });
        run("records: File.Exists: a directory is not a record, a dangling link is one", () -> {
            Path root = fresh("exists");
            Files.createDirectories(root.resolve(ATTEMPT + ".json"));
            equal("NOT_FOUND", Json.get(HostedAcceptance.readRecord(root.toString(), ATTEMPT), "status"), "a directory read as a record");
            Files.delete(root.resolve(ATTEMPT + ".json"));
            Files.createSymbolicLink(root.resolve(ATTEMPT + ".json"), root.resolve("nowhere.json"));
            refused(IOException.class, () -> HostedAcceptance.readRecord(root.toString(), ATTEMPT), "a dangling link read as absent");
            Files.delete(root.resolve(ATTEMPT + ".json"));
            Files.writeString(root.resolve("target.json"), Json.write(Json.object("attemptId", ATTEMPT, "status", "FAILED")));
            Files.createSymbolicLink(root.resolve(ATTEMPT + ".json"), root.resolve("target.json"));
            equal("FAILED", Json.get(HostedAcceptance.readRecord(root.toString(), ATTEMPT), "status"), "a link to a record");
        });
        run("records: File.ReadAllText drops a byte order mark", () -> {
            Path root = fresh("bom");
            Files.createDirectories(root);
            byte[] text = Json.write(Json.object("attemptId", ATTEMPT, "status", "FAILED")).getBytes(StandardCharsets.UTF_8);
            byte[] marked = new byte[text.length + 3];
            marked[0] = (byte) 0xEF;
            marked[1] = (byte) 0xBB;
            marked[2] = (byte) 0xBF;
            System.arraycopy(text, 0, marked, 3, text.length);
            Files.write(root.resolve(ATTEMPT + ".json"), marked);
            equal("FAILED", Json.get(HostedAcceptance.readRecord(root.toString(), ATTEMPT), "status"), "BOM refused");
            equal("{}", HostedAcceptance.decode(new byte[] {(byte) 0xFF, (byte) 0xFE, '{', 0, '}', 0}), "UTF-16LE");
            equal("{}", HostedAcceptance.decode(new byte[] {(byte) 0xFE, (byte) 0xFF, 0, '{', 0, '}'}), "UTF-16BE");
            equal("{", HostedAcceptance.decode(new byte[] {(byte) 0xFF, (byte) 0xFE, 0, 0, '{', 0, 0, 0}), "UTF-32LE");
            equal("a\uFFFDb", HostedAcceptance.decode(new byte[] {'a', (byte) 0xFF, 'b'}), "invalid UTF-8 replaced");
        });
        run("Write: the target is replaced by rename; no temporary file survives success or failure", () -> {
            Path root = fresh("write");
            Files.createDirectories(root);
            Path target = root.resolve("record.json");
            HostedAcceptance.write(target, Json.object("a", 1L));
            HostedAcceptance.write(target, Json.object("b", "\u00e9<"));
            equal("{\"b\":\"\\u00E9\\u003C\"}", Files.readString(target), "written text");
            Path occupied = root.resolve("occupied.json");
            Files.createDirectories(occupied.resolve("inside"));
            refused(IOException.class, () -> HostedAcceptance.write(occupied, Json.object()), "rename over a directory");
            Path empty = root.resolve("empty.json");
            Files.createDirectories(empty);
            refused(IOException.class, () -> HostedAcceptance.write(empty, Json.object()), "rename over an empty directory");
            check(Files.isDirectory(empty), "the empty directory was replaced, not renamed over");
            equal(List.of("empty.json", "occupied.json", "record.json"), names(root), "temporary files left");
            refused(IOException.class, () -> HostedAcceptance.write(root.resolve("missing/record.json"), Json.object()), "missing directory");
        });
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> asMap(Object value) {
        return (Map<String, Object>) value;
    }

    // ------------------------------------------------------------------ the record port

    private static Map<String, Object> recordConfig(Path root) {
        return Json.object("operatorPrincipalId", OPERATOR, "requestKernelTimeout", "195000", "recordDirectory", root.toString());
    }

    private static Map<String, Object> operator() {
        return Json.object("kind", "user", "principalId", OPERATOR);
    }

    private static void reads() {
        run("C#: a forged caller is refused and touches no record", () -> {
            Path root = fresh("forged-read");
            Files.createDirectories(root);
            Object wrong = HostedAcceptance.read(Json.object("attemptId", ATTEMPT, "caller", Json.object("kind", "user", "principalId", "forged")),
                context("sfx-api-host-http-request", recordConfig(root)));
            equal("ACCEPTANCE_PRINCIPAL_REQUIRED", Json.get(wrong, "code"), "caller gate");
            equal(List.of(), names(root), "unauthorized read touched records");
        });
        run("read: the gates, in C#'s order", () -> {
            Path root = fresh("read-gates");
            ExecutionContext context = context("sfx-api-host-http-request", recordConfig(root));
            Object invalid = HostedAcceptance.read(Json.object("attemptId", "x", "caller", Json.object("kind", "nobody")), context);
            equal("ACCEPTANCE_REQUEST_INVALID", Json.get(invalid, "code"), "invalid id code");
            equal(400L, Json.get(invalid, "httpStatus"), "invalid id status");
            equal("dispatch", Json.get(invalid, "stage"), "invalid id stage");
            check(Json.text(Json.get(invalid, "attemptId")).matches("[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"),
                "invalid id is answered under a new attempt: " + Json.get(invalid, "attemptId"));
            equal("ACCEPTANCE_PRINCIPAL_REQUIRED", Json.get(HostedAcceptance.read(Json.object("attemptId", ATTEMPT,
                "caller", Json.object("kind", "service", "principalId", OPERATOR)), context), "code"), "non-user caller");
            Object path = HostedAcceptance.read(Json.object("attemptId", ATTEMPT, "caller", operator()), context);
            equal(Json.write(HostedAcceptance.error(ATTEMPT, "dispatch", "ACCEPTANCE_REQUEST_PATH_REQUIRED", 403)), Json.write(path), "request path gate");
            check(!Files.exists(root), "a refused read touched the record directory");
            refused(IllegalStateException.class, () -> HostedAcceptance.read(Json.object("attemptId", ATTEMPT, "caller", "user"), context),
                "a caller that is not an object");
        });
        run("read: on the request path it answers the record, or RECORD_UNAVAILABLE", () -> {
            requestKernel();
            Path root = fresh("read");
            ExecutionContext context = context("sfx-api-host-http-request", recordConfig(root));
            Map<String, Object> input = Json.object("attemptId", ATTEMPT, "caller", operator());
            equal("NOT_FOUND", Json.get(HostedAcceptance.read(input, context), "status"), "absent record");
            Files.writeString(root.resolve(ATTEMPT + ".json"), "{");
            equal(Json.write(HostedAcceptance.error(ATTEMPT, "execution", "ACCEPTANCE_RECORD_UNAVAILABLE", 503)),
                Json.write(HostedAcceptance.read(input, context)), "unreadable record");
            Path file = fresh("read-file");
            Files.writeString(file, "x");
            equal("ACCEPTANCE_RECORD_UNAVAILABLE", Json.get(HostedAcceptance.read(input, context("sfx-api-host-http-request", recordConfig(file))),
                "code"), "unlockable directory");
        });
        run("read: the kernel binds the export by position", () -> {
            requestKernel();
            Path root = fresh("read-kernel");
            ProviderOutcome outcome = DeclaredProviderOperation.resolveDeclaredProvider(Json.object("providerProfileId", RECORD_PROFILE,
                "language", "java", "providerModule", HostedAcceptance.class.getName(), "providerExport", "read", "providerAssembly", classes()),
                Map.of(), Map.of()).execute(Json.object("attemptId", ATTEMPT, "caller", operator()), context(RECORD_PROFILE, recordConfig(root)));
            equal("NOT_FOUND", Json.get(outcome.outcomeValue(), "status"), "kernel-bound read");
        });
    }

    private static void retains() {
        run("retain: gates throw InvalidDataException", () -> {
            Path root = fresh("retain-gates");
            Files.createDirectories(root);
            ExecutionContext context = context(RECORD_PROFILE, recordConfig(root));
            Map<String, Object> record = Json.object("attemptId", ATTEMPT, "status", "RUNNING");
            refused(Json.InvalidData.class, () -> HostedAcceptance.retain(Json.object("caller", operator(), "record", record), context), "off the request path");
            requestKernel();
            refused(Json.InvalidData.class, () -> HostedAcceptance.retain(Json.object("caller", Json.object("kind", "user", "principalId", "forged"),
                "record", record), context), "forged caller");
            refused(Json.InvalidData.class, () -> HostedAcceptance.retain(Json.object("caller", operator(),
                "record", Json.object("attemptId", "x")), context), "invalid attempt");
            refused(Json.InvalidData.class, () -> HostedAcceptance.retain(Json.object("caller", operator()), context), "no record");
            equal(List.of(), names(root), "a refused retain wrote");
        });
        run("retain: writes the record's exact text and answers STORED", () -> {
            requestKernel();
            Path root = fresh("retain");
            Files.createDirectories(root);
            ExecutionContext context = context(RECORD_PROFILE, recordConfig(root));
            Map<String, Object> record = Json.object("contractId", "hosted-execution-acceptance-read-result.v1", "attemptId", ATTEMPT,
                "status", "RUNNING", "requestExecutionId", EXECUTION, "profileDigest", "sha256:x");
            Object answer = HostedAcceptance.retain(Json.object("caller", operator(), "record", record), context);
            equal("{\"disposition\":\"STORED\",\"attemptId\":\"" + ATTEMPT + "\"}", Json.write(answer), "answer");
            equal(Json.write(record), Files.readString(root.resolve(ATTEMPT + ".json")), "written record");
            record.put("status", "UNKNOWN");
            HostedAcceptance.retain(Json.object("caller", operator(), "record", record), context);
            equal(Json.write(record), Files.readString(root.resolve(ATTEMPT + ".json")), "replaced record");
            equal(List.of(ATTEMPT + ".json"), names(root), "temporary or lock files");
        });
        run("retain: does not create the record directory", () -> {
            requestKernel();
            Path root = fresh("retain-missing");
            refused(IOException.class, () -> HostedAcceptance.retain(Json.object("caller", operator(),
                "record", Json.object("attemptId", ATTEMPT)), context(RECORD_PROFILE, recordConfig(root))), "missing directory");
            check(!Files.exists(root), "retain created the directory");
        });
    }

    // ------------------------------------------------------------------ observation and validation

    private static String py(String text) {
        return Json.write(text);
    }

    // stdin is read only once select says it is readable: a closed stdin is (at end of file), an open one is not.
    private static final String REPORT_PROGRAM = String.join("\n",
        "import json, os, select, sys",
        "stdin = sys.stdin.read() if select.select([sys.stdin], [], [], 5)[0] else '<open>'",
        "print(json.dumps({'environment': {k: v for k, v in os.environ.items() if k not in ('LC_CTYPE', '__CF_USER_TEXT_ENCODING')},",
        "    'arguments': sys.argv[1:], 'stdin': stdin}))");

    private static void observation() {
        Map<String, Object> plan = Json.object("probe", "synthetic", "limit", 3L, "text", "<&>");
        Map<String, Object> input = Json.object("context", Json.object("invocation", Json.object("requestExecutionId", EXECUTION),
            "plan", plan));
        run("observe: the command, the environment and closed stdin, and the credential consumed", () -> {
            requestKernel();
            HostedAcceptance.observationLauncher = command -> {
                launched.add(command);
                return command.subList(3, command.size());
            };
            HostedAcceptance.captureRequestCredential(EXECUTION, request("Authorization: Bearer " + SYNTHETIC));
            Object report = HostedAcceptance.observe(input, Json.object("observationProgram", REPORT_PROGRAM));
            equal(List.of(List.of("/usr/bin/timeout", "--kill-after=5", "175", "/usr/local/bin/python3", "-I", "-S", "-B", "-c",
                REPORT_PROGRAM, Json.write(plan))), launched, "command");
            Map<String, Object> environment = Json.object("SFX_ACCEPTANCE_SESSION", SYNTHETIC);
            if (System.getenv("SFX_API_IMAGE_DIGEST") != null) environment.put("SFX_API_IMAGE_DIGEST", System.getenv("SFX_API_IMAGE_DIGEST"));
            same(environment, Json.get(report, "environment"), "environment");
            same(Json.array(Json.write(plan)), Json.get(report, "arguments"), "plan argument");
            equal("", Json.get(report, "stdin"), "stdin was not closed");
            equal("", HostedAcceptance.takeRequestCredential(EXECUTION), "credential not consumed");
        });
        run("observe: no credential is CredentialUnavailable, before any process", () -> {
            HostedAcceptance.observationLauncher = command -> {
                launched.add(command);
                return command.subList(3, command.size());
            };
            Exception failure = refused(Exception.class, () -> HostedAcceptance.observe(input, Json.object("observationProgram", REPORT_PROGRAM)),
                "observed without a credential");
            equal("CredentialUnavailable", failure.getClass().getSimpleName(), "failure");
            equal(List.of(), launched, "a process started");
        });
        run("observe: a non-zero exit is an IOException; output is parsed as Parse parses", () -> {
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            HostedAcceptance.captureRequestCredential(EXECUTION, request("Authorization: Bearer " + SYNTHETIC));
            refused(IOException.class, () -> HostedAcceptance.observe(input, Json.object("observationProgram",
                "import sys\nprint('{}')\nsys.exit(3)")), "non-zero exit");
            HostedAcceptance.captureRequestCredential(EXECUTION, request("Authorization: Bearer " + SYNTHETIC));
            refused(Json.Malformed.class, () -> HostedAcceptance.observe(input, Json.object("observationProgram", "print('not json')")), "not JSON");
            HostedAcceptance.captureRequestCredential(EXECUTION, request("Authorization: Bearer " + SYNTHETIC));
            refused(Json.InvalidData.class, () -> HostedAcceptance.observe(input, Json.object("observationProgram",
                "print('{\"a\":1,\"a\":2}')")), "duplicate member");
            HostedAcceptance.captureRequestCredential(EXECUTION, request("Authorization: Bearer " + SYNTHETIC));
            Object output = HostedAcceptance.observe(input, Json.object("observationProgram",
                "import sys\nsys.stderr.write('x' * 200000)\nsys.stdout.buffer.write(b'\\xef\\xbb\\xbf{\"a\": [1, 2.50]}\\n')"));
            equal("{\"a\":[1,2.50]}", Json.write(output), "output with a BOM and a large stderr");
        });
        run("observe: an absent plan fails after the credential is consumed", () -> {
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            HostedAcceptance.captureRequestCredential(EXECUTION, request("Authorization: Bearer " + SYNTHETIC));
            refused(NullPointerException.class, () -> HostedAcceptance.observe(Json.object("context", Json.object("invocation",
                Json.object("requestExecutionId", EXECUTION))), Json.object("observationProgram", REPORT_PROGRAM)), "absent plan");
            equal("", HostedAcceptance.takeRequestCredential(EXECUTION), "credential survived");
        });
    }

    /** A validator script: records its stdin and environment names, then exits with the code (or sleeps). */
    private static Path validator(Path work, int exit, boolean slow) throws IOException {
        Files.createDirectories(work);
        Path script = work.resolve("validator.py");
        Files.writeString(script, String.join("\n",
            "import json, os, sys, time",
            "open(" + py(work.resolve("validator.pid").toString()) + ", 'w').write(str(os.getpid()))",
            slow ? "time.sleep(30)" : "",
            "data = sys.stdin.buffer.read()",
            "json.dump({'stdin': data.decode('utf-8'), 'environment': sorted(k for k in os.environ if k not in ('LC_CTYPE', '__CF_USER_TEXT_ENCODING'))},",
            "    open(" + py(work.resolve("validated.json").toString()) + ", 'w'))",
            "sys.exit(" + exit + ")",
            ""));
        return script;
    }

    private static boolean alive(Path pidFile) throws IOException {
        long pid = Long.parseLong(Files.readString(pidFile).trim().split(" ")[0]);
        return ProcessHandle.of(pid).map(ProcessHandle::isAlive).orElse(false);
    }

    private static void eventually(BooleanSupplier condition, String message) throws InterruptedException {
        for (int tries = 0; tries < 200 && !condition.getAsBoolean(); tries++) Thread.sleep(25);
        check(condition.getAsBoolean(), message);
    }

    private static void validation() {
        Map<String, Object> receipt = Json.object("contractId", "hosted-execution-acceptance.v1", "text", "\u00e9+<");
        run("validate: the receipt text on stdin, an empty environment, exit 0 is valid", () -> {
            Path work = fresh("validate");
            check(HostedAcceptance.validateReceipt(receipt, Json.object("receiptValidator", validator(work, 0, false).toString())), "exit 0 invalid");
            Object seen = Json.parse(Files.readString(work.resolve("validated.json")));
            equal(Json.write(receipt), Json.get(seen, "stdin"), "stdin");
            same(Json.array(), Json.get(seen, "environment"), "environment");
        });
        run("validate: a non-zero exit, or a missing validator, is invalid", () -> {
            check(!HostedAcceptance.validateReceipt(receipt, Json.object("receiptValidator", validator(fresh("invalid"), 1, false).toString())),
                "exit 1 valid");
            check(!HostedAcceptance.validateReceipt(receipt, Json.object("receiptValidator", fresh("absent").resolve("v.py").toString())),
                "missing validator valid");
        });
        run("validate: past its bound it is a timeout, and the validator is killed", () -> {
            HostedAcceptance.receiptValidationMillis = 400;
            Path work = fresh("slow");
            Path script = validator(work, 0, true);
            long started = System.nanoTime();
            refused(TimeoutException.class, () -> HostedAcceptance.validateReceipt(receipt, Json.object("receiptValidator", script.toString())),
                "unbounded validator");
            check(System.nanoTime() - started < 5_000_000_000L, "the bound did not hold");
            eventually(() -> {
                try {
                    return !alive(work.resolve("validator.pid"));
                } catch (IOException unreadable) {
                    return false;
                }
            }, "validator survived its bound");
        });
    }

    // ------------------------------------------------------------------ the acceptance exchange

    /**
     * The record port provider for stubbed answers: "retain" delegates to the real retain, and "interrupt" also
     * leaves the thread interrupted. Each call records whether the thread arrived interrupted.
     */
    public static Object recordStub(Object input, ExecutionContext context) throws Exception {
        recordCalls.add(new Object[] {Json.copy(input), context, Thread.currentThread().isInterrupted()});
        Object answer = recordAnswers.poll();
        if ("interrupt".equals(answer)) {
            Object stored = HostedAcceptance.retain(input, context);
            Thread.currentThread().interrupt();
            return stored;
        }
        if ("retain".equals(answer)) return HostedAcceptance.retain(input, context);
        if (answer instanceof RuntimeException failure) throw failure;
        return answer;
    }

    private static String classes() throws Exception {
        return Path.of(HostedAcceptance.class.getProtectionDomain().getCodeSource().getLocation().toURI()).toString();
    }

    private static Map<String, Object> retainEntry() throws Exception {
        return Json.object("providerProfileId", RECORD_PROFILE, "language", "java", "providerModule", HostedAcceptance.class.getName(),
            "providerExport", "retain", "providerAssembly", classes());
    }

    private static Map<String, Object> stubRecordEntry() {
        return Json.object("providerProfileId", RECORD_PROFILE, "language", "java", "providerModule", HostedAcceptanceTests.class.getName(),
            "providerExport", "recordStub");
    }

    /** One exchange against the capability's own port configuration, with the paths and programs of a test. */
    private static final class Exchange {
        final Path work;
        final Path records;
        final Map<String, Object> config;
        final Map<String, Object> invocation;
        final Map<String, Object> context;
        final Map<String, Object> input;

        Exchange(String name) throws Exception {
            work = fresh(name);
            records = work.resolve("records");
            Files.createDirectories(work);
            Object document = load("authorities/host-bundle/capabilities/accept-hosted-execution-profile.json");
            Map<String, Object> binding = null;
            for (Object candidate : (List<?>) Json.get(Json.get(Json.get(document, "graphSource"), "interfaceAuthority"), "portBindings")) {
                if ("accept-hosted-execution-profile-exchange".equals(Json.get(candidate, "portId"))) binding = asMap(candidate);
            }
            config = Json.copy(asMap(binding.get("configuration")));
            config.put("recordDirectory", records.toString());
            config.put("receiptValidator", validator(work, 0, false).toString());
            config.put("observationProgram", "import sys\nsys.stdout.write(open(" + py(work.resolve("observations.json").toString()) + ").read())");
            Map<String, Object> recordBinding = asMap(config.get("recordBinding"));
            asMap(recordBinding.get("configuration")).put("recordDirectory", records.toString());
            recordBinding.put("providers", Json.object("java", retainEntry()));
            invocation = asMap(load("contracts/examples/hosted-execution-v5/trusted-context.json"));
            context = Json.object("invocation", invocation, "admission", "ADMITTED", "plan", Json.object("probe", "synthetic"));
            input = Json.object("context", context);
            Files.writeString(work.resolve("observations.json"), Json.write(observations()));
        }

        ExecutionContext graph() {
            return HostedAcceptanceTests.context("sfx-api-host-http-request", config);
        }

        Map<String, Object> accept() throws Exception {
            return asMap(HostedAcceptance.accept(input, graph()).outcomeValue());
        }

        void credential() {
            HostedAcceptance.captureRequestCredential(EXECUTION, request("Authorization: Bearer " + SYNTHETIC));
        }

        void observe(Object observations) throws IOException {
            Files.writeString(work.resolve("observations.json"), Json.write(observations));
        }

        Object record() throws IOException {
            return Json.parse(Files.readString(records.resolve(ATTEMPT + ".json")));
        }

        String recordText() throws IOException {
            return Files.readString(records.resolve(ATTEMPT + ".json"));
        }
    }

    /** Program.cs's synthetic observations: receipt-accepted.json's checks as the observation program reports them. */
    private static Map<String, Object> observations() throws IOException {
        Object example = load("contracts/examples/hosted-execution-v5/receipt-accepted.json");
        Object forged = load("contracts/examples/hosted-execution-v5/trusted-context.json");
        Map<String, Object> observations = Json.object("contractId", "hosted-acceptance-observations.v1",
            "executionId", Json.copy(Json.get(Json.get(example, "evaluator"), "executionId")),
            "executedAt", Json.copy(Json.get(example, "executedAt")), "deployment", Json.copy(Json.get(example, "deployment")),
            "invocation", Json.copy(forged), "coordinator", Json.object("executionPath", "request", "workerSlots", 0L),
            "checks", Json.object());
        asMap(observations.get("deployment")).put("established", true);
        for (Map.Entry<String, Object> pair : asMap(Json.get(example, "checks")).entrySet()) {
            Map<String, Object> entry = Json.object("attemptId", Json.copy(Json.get(forged, "attemptId")),
                "runIds", Json.copy(Json.get(pair.getValue(), "runIds")));
            String field = switch (pair.getKey()) {
                case "T3" -> "observed";
                case "T4" -> "measurement";
                case "T7" -> "runs";
                default -> "output";
            };
            Object observed = Json.get(pair.getValue(), "observed");
            entry.put(field, Json.copy("T7".equals(pair.getKey()) ? Json.get(observed, "runs") : observed));
            if ("T7".equals(pair.getKey())) {
                for (Object run : (List<?>) entry.get("runs")) {
                    for (String stamp : List.of("startedAt", "endedAt")) {
                        asMap(run).put(stamp + "Ms", OffsetDateTime.parse(Json.text(Json.get(run, stamp))).toInstant().toEpochMilli());
                    }
                }
            }
            asMap(observations.get("checks")).put(pair.getKey(), entry);
        }
        return observations;
    }

    private static String sha256(byte[] bytes) throws Exception {
        return "sha256:" + HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }

    private static void failed(Map<String, Object> result, String stage, String code, long status, String execution, String message) {
        equal(Json.write(HostedAcceptance.error(ATTEMPT, stage, code, (int) status, execution)), Json.write(result), message);
    }

    private static void exchange() {
        run("C#: a forged request path is refused", () -> {
            Exchange exchange = new Exchange("forged-path");
            Map<String, Object> result = exchange.accept();
            failed(result, "dispatch", "ACCEPTANCE_REQUEST_PATH_REQUIRED", 403, EXECUTION, "forged request path admitted");
            check(!Files.exists(exchange.records), "a refused exchange touched the record directory");
        });
        run("accept: caller gates answer without an execution identity", () -> {
            Exchange exchange = new Exchange("caller");
            Map<String, Object> none = asMap(HostedAcceptance.accept(Json.object("context", Json.object()), exchange.graph()).outcomeValue());
            equal("ACCEPTANCE_PRINCIPAL_REQUIRED", none.get("code"), "no invocation");
            equal(null, none.get("requestExecutionId"), "no invocation execution");
            check(!ATTEMPT.equals(none.get("attemptId")) && Json.text(none.get("attemptId")).length() == 36, "no invocation attempt");
            exchange.invocation.put("caller", Json.object("kind", "user", "principalId", "forged"));
            failed(exchange.accept(), "caller", "ACCEPTANCE_PRINCIPAL_REQUIRED", 403, null, "forged caller");
            exchange.invocation.put("caller", "user");
            refused(IllegalStateException.class, exchange::accept, "a caller that is not an object");
            refused(IllegalStateException.class, () -> HostedAcceptance.accept(Json.object("context", "x"), exchange.graph()), "a context that is not an object");
        });
        run("accept: dispatch gates, in C#'s order", () -> {
            requestKernel();
            Exchange exchange = new Exchange("dispatch");
            exchange.invocation.put("executionPath", "worker");
            failed(exchange.accept(), "dispatch", "ACCEPTANCE_REQUEST_PATH_REQUIRED", 403, EXECUTION, "worker path");
            exchange.invocation.put("executionPath", "request");
            exchange.invocation.put("requestExecutionId", "x");
            failed(exchange.accept(), "dispatch", "ACCEPTANCE_REQUEST_INVALID", 400, null, "invalid execution");
            exchange.invocation.put("requestExecutionId", EXECUTION);
            for (Object body : List.of(Json.object("a", 1L), "{}", Json.array())) {
                asMap(exchange.invocation.get("request")).put("body", body);
                failed(exchange.accept(), "dispatch", "ACCEPTANCE_REQUEST_INVALID", 400, EXECUTION, "body " + Json.write(body));
            }
            asMap(exchange.invocation.get("request")).put("body", Json.object());
            asMap(exchange.invocation.get("request")).put("method", "GET");
            failed(exchange.accept(), "dispatch", "ACCEPTANCE_REQUEST_INVALID", 400, EXECUTION, "method");
            asMap(exchange.invocation.get("request")).put("method", "POST");
            asMap(exchange.invocation.get("request")).put("path", "/sfx/v1/other");
            failed(exchange.accept(), "dispatch", "ACCEPTANCE_REQUEST_INVALID", 400, EXECUTION, "path");
            asMap(exchange.invocation.get("request")).put("path", "/sfx/v1/hosted-execution/acceptance");
            exchange.invocation.put("expectedProfileDigest", "sha256:other");
            failed(exchange.accept(), "dispatch", "PROFILE_CHANGED", 409, EXECUTION, "digest");
            exchange.invocation.put("attemptId", "x");
            Map<String, Object> fresh = exchange.accept();
            equal("ACCEPTANCE_REQUEST_INVALID", fresh.get("code"), "invalid attempt code");
            check(!"x".equals(fresh.get("attemptId")) && Json.text(fresh.get("attemptId")).length() == 36, "invalid attempt replaced");
            check(!Files.exists(exchange.records), "a refused exchange touched the record directory");
        });
        run("accept: an unlockable record directory, a busy lock, an existing attempt", () -> {
            requestKernel();
            Exchange exchange = new Exchange("admission");
            Files.writeString(exchange.records, "x");
            failed(exchange.accept(), "execution", "ACCEPTANCE_RECORD_UNAVAILABLE", 503, EXECUTION, "unlockable");
            Files.delete(exchange.records);
            Process holder = holder(exchange.records);
            try {
                failed(exchange.accept(), "dispatch", "ACCEPTANCE_BUSY", 409, EXECUTION, "busy");
            } finally {
                kill(holder);
            }
            Files.createDirectories(exchange.records.resolve(ATTEMPT + ".json"));
            asMap(exchange.config.get("recordBinding")).put("providers", Json.object("java", stubRecordEntry()));
            recordAnswers.add(new IllegalStateException("stop"));
            failed(exchange.accept(), "execution", "ACCEPTANCE_RECORD_UNAVAILABLE", 503, EXECUTION, "a directory is not an attempt");
            equal(1, recordCalls.size(), "a directory stopped the attempt");
            Files.delete(exchange.records.resolve(ATTEMPT + ".json"));
            Files.createSymbolicLink(exchange.records.resolve(ATTEMPT + ".json"), exchange.records.resolve("nowhere.json"));
            failed(exchange.accept(), "dispatch", "ACCEPTANCE_REQUEST_INVALID", 409, EXECUTION, "a dangling link is an attempt");
            Files.delete(exchange.records.resolve(ATTEMPT + ".json"));
            Files.writeString(exchange.records.resolve(ATTEMPT + ".json"), "{}");
            failed(exchange.accept(), "dispatch", "ACCEPTANCE_REQUEST_INVALID", 409, EXECUTION, "existing attempt");
            equal("{}", exchange.recordText(), "existing attempt rewritten");
        });
        run("accept: the RUNNING record goes through the Java record provider with C#'s bound context", () -> {
            requestKernel();
            Exchange exchange = new Exchange("bound");
            asMap(exchange.config.get("recordBinding")).put("providers", Json.object("java", stubRecordEntry()));
            recordAnswers.add(Json.object("disposition", "STORED", "attemptId", ATTEMPT));
            recordAnswers.add(Json.object("disposition", "STORED", "attemptId", ATTEMPT));
            exchange.context.put("admission", "PENDING");
            exchange.accept();
            equal(2, recordCalls.size(), "record provider calls");
            Object first = recordCalls.get(0)[0];
            same(Json.object("caller", operator(), "record", Json.object("contractId", "hosted-execution-acceptance-read-result.v1",
                "attemptId", ATTEMPT, "status", "RUNNING", "requestExecutionId", EXECUTION,
                "profileDigest", exchange.config.get("profileDigest"))), first, "RUNNING record input");
            equal(Json.write(Json.get(first, "record")), Json.write(Json.object("contractId", "hosted-execution-acceptance-read-result.v1",
                "attemptId", ATTEMPT, "status", "RUNNING", "requestExecutionId", EXECUTION, "profileDigest", exchange.config.get("profileDigest"))),
                "RUNNING record member order");
            ExecutionContext bound = (ExecutionContext) recordCalls.get(0)[1];
            equal(RECORD_PROFILE, bound.providerProfileId(), "bound provider profile");
            same(Json.object("binding", Json.object("configuration", Json.get(exchange.config.get("recordBinding"), "configuration"))),
                bound.configuration(), "bound configuration");
            equal(List.of("g", "c", "cell", "root"), List.of(bound.graphId(), bound.cellId(), bound.cellExecutionId(), bound.rootExecutionId()),
                "the rest of the context");
            check(Files.exists(exchange.records.resolve("active.json")), "active.json not written");
        });
        run("accept: without providers.java, or with a wrong answer, the record is unavailable", () -> {
            requestKernel();
            Exchange exchange = new Exchange("record-provider");
            asMap(exchange.config.get("recordBinding")).remove("providers");
            failed(exchange.accept(), "execution", "ACCEPTANCE_RECORD_UNAVAILABLE", 503, EXECUTION, "no Java record provider");
            check(!Files.exists(exchange.records.resolve("active.json")), "active.json written without a record");
            IllegalStateException refusal = refused(IllegalStateException.class, () -> HostedAcceptance.javaEntry(
                asMap(exchange.config.get("recordBinding")), "provider", "providers"), "C#-only record provider resolved");
            equal("PROVIDER_LANGUAGE_UNAVAILABLE: 'sfx-api-host-acceptance-record' is declared for 'csharp', not 'java'.",
                refusal.getMessage(), "refusal");
            asMap(exchange.config.get("recordBinding")).put("providers", Json.object("java", stubRecordEntry()));
            for (Object answer : List.of(Json.object("disposition", "STORED", "attemptId", EXECUTION), Json.object("disposition", "stored",
                "attemptId", ATTEMPT), Json.array(), new IllegalStateException("refused"))) {
                recordAnswers.clear();
                recordAnswers.add(answer);
                Object result = exchange.accept();
                equal("ACCEPTANCE_RECORD_UNAVAILABLE", Json.get(result, "code"), "record answer " + answer);
            }
            check(!Files.exists(exchange.records.resolve(ATTEMPT + ".json")), "a record written");
        });
        run("accept: without admission the credential is unavailable, and it is not consumed", () -> {
            requestKernel();
            Exchange exchange = new Exchange("not-admitted");
            exchange.context.put("admission", "PENDING");
            exchange.credential();
            Map<String, Object> result = exchange.accept();
            failed(result, "credential", "ACCEPTANCE_CREDENTIAL_UNAVAILABLE", 503, EXECUTION, "not admitted");
            equal(Json.write(Json.object("contractId", "hosted-execution-acceptance-read-result.v1", "attemptId", ATTEMPT, "status", "FAILED",
                "error", result)), exchange.recordText(), "FAILED record");
            equal(Json.write(Json.object("attemptId", ATTEMPT)), Files.readString(exchange.records.resolve("active.json")), "active.json");
            equal(SYNTHETIC, HostedAcceptance.takeRequestCredential(EXECUTION), "C# leaves an unadmitted request's credential held");
        });
        run("accept: no credential, or another request's, is unavailable", () -> {
            requestKernel();
            Exchange exchange = new Exchange("no-credential");
            failed(exchange.accept(), "credential", "ACCEPTANCE_CREDENTIAL_UNAVAILABLE", 503, EXECUTION, "no credential");
            Files.delete(exchange.records.resolve(ATTEMPT + ".json"));
            HostedAcceptance.captureRequestCredential(ATTEMPT, request("Authorization: Bearer " + SYNTHETIC));
            failed(exchange.accept(), "credential", "ACCEPTANCE_CREDENTIAL_UNAVAILABLE", 503, EXECUTION, "another request's credential");
        });
        run("accept: an observation failure is CLIENT_FAILED", () -> {
            requestKernel();
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            for (String program : List.of("import sys\nsys.exit(4)", "print('not json')", "print('[1]')", "print('null')",
                "print('{\"deployment\": \"up\"}')", "print('{\"deployment\": {\"established\": \"true\"}}')")) {
                Exchange exchange = new Exchange("observation-failure");
                exchange.config.put("observationProgram", program);
                exchange.credential();
                Map<String, Object> result = exchange.accept();
                failed(result, "execution", "ACCEPTANCE_CLIENT_FAILED", 503, EXECUTION, "program " + program);
                equal("FAILED", Json.get(exchange.record(), "status"), "record for " + program);
            }
        });
        run("accept: a deployment not established is CLIENT_FAILED, without validation", () -> {
            requestKernel();
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            Exchange exchange = new Exchange("not-established");
            Map<String, Object> observations = observations();
            asMap(observations.get("deployment")).put("established", false);
            exchange.observe(observations);
            exchange.credential();
            failed(exchange.accept(), "execution", "ACCEPTANCE_CLIENT_FAILED", 503, EXECUTION, "not established");
            check(!Files.exists(exchange.work.resolve("validated.json")), "validator ran");
        });
        run("accept: the expression's answer decides: another contract fails, an UNKNOWN error is UNKNOWN", () -> {
            requestKernel();
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            Exchange other = new Exchange("other-contract");
            other.config.put("receiptExpression", Json.object("op", "literal", "value", Json.object("contractId", "other.v1")));
            other.credential();
            failed(other.accept(), "execution", "ACCEPTANCE_CLIENT_FAILED", 503, EXECUTION, "another contract");
            Exchange unknown = new Exchange("unknown-error");
            Map<String, Object> uncertain = Json.object("contractId", "hosted-execution-invocation-error.v1", "outcome", "UNKNOWN", "code", "X");
            unknown.config.put("receiptExpression", Json.object("op", "literal", "value", uncertain));
            unknown.credential();
            equal(Json.write(uncertain), Json.write(unknown.accept()), "the expression's error is the answer");
            equal(Json.write(Json.object("contractId", "hosted-execution-acceptance-read-result.v1", "attemptId", ATTEMPT, "status", "UNKNOWN",
                "requestExecutionId", EXECUTION, "profileDigest", unknown.config.get("profileDigest"))), unknown.recordText(), "UNKNOWN record");
            check(!Files.exists(unknown.work.resolve("validated.json")), "an error was validated");
            Exchange failedError = new Exchange("failed-error");
            Map<String, Object> refusal = Json.object("contractId", "hosted-execution-invocation-error.v1", "outcome", "FAILED", "code", "Y");
            failedError.config.put("receiptExpression", Json.object("op", "literal", "value", refusal));
            failedError.credential();
            failedError.accept();
            equal(Json.write(Json.object("contractId", "hosted-execution-acceptance-read-result.v1", "attemptId", ATTEMPT, "status", "FAILED",
                "error", refusal)), failedError.recordText(), "FAILED record");
            Exchange nothing = new Exchange("null-result");
            nothing.config.put("receiptExpression", Json.object("op", "literal", "value", null));
            nothing.credential();
            failed(nothing.accept(), "execution", "ACCEPTANCE_CLIENT_FAILED", 503, EXECUTION, "no result");
        });
        run("accept: a valid receipt is RECEIPT_AVAILABLE with C#'s record, bytes and digest", () -> {
            requestKernel();
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            Exchange exchange = new Exchange("receipt");
            exchange.credential();
            ProviderOutcome outcome = DeclaredProviderOperation.resolveDeclaredProvider(Json.object("providerProfileId",
                "sfx-api-host-http-request", "language", "java", "providerModule", HostedAcceptance.class.getName(),
                "providerExport", "accept", "providerAssembly", classes()), Map.of(), Map.of()).execute(exchange.input, exchange.graph());
            Map<String, Object> receipt = asMap(outcome.outcomeValue());
            equal("hosted-execution-acceptance.v1", receipt.get("contractId"), "receipt contract: " + Json.write(receipt));
            equal("ACCEPTED", receipt.get("status"), "synthetic passing observations rejected");
            equal(EXECUTION, Json.get(Json.get(receipt, "evaluator"), "executionId"), "receipt lost actual request identity");
            byte[] bytes = Json.write(receipt).getBytes(StandardCharsets.UTF_8);
            Map<String, Object> expected = Json.object("contractId", "hosted-execution-acceptance-read-result.v1", "attemptId", ATTEMPT,
                "status", "RECEIPT_AVAILABLE", "requestExecutionId", EXECUTION, "profileDigest", exchange.config.get("profileDigest"),
                "receiptByteLength", (long) bytes.length, "receiptSha256", sha256(bytes),
                "receiptBytesBase64", Base64.getEncoder().encodeToString(bytes), "receipt", receipt);
            equal(Json.write(expected), exchange.recordText(), "retained record");
            Object seen = Json.parse(Files.readString(exchange.work.resolve("validated.json")));
            equal(Json.write(receipt), Json.get(seen, "stdin"), "validated text");
            equal(Json.write(Json.object("attemptId", ATTEMPT)), Files.readString(exchange.records.resolve("active.json")), "active.json");
            same(expected, HostedAcceptance.readRecord(exchange.records.toString(), ATTEMPT), "read back");
            equal(List.of(ATTEMPT + ".json", "active.json", "coordinator.lock"), names(exchange.records), "record directory");
            equal("FREE", probe(exchange.records), "the lock outlived the exchange");
            equal("", HostedAcceptance.takeRequestCredential(EXECUTION), "credential not consumed");
        });
        run("accept: a receipt the validator refuses is RECEIPT_INVALID", () -> {
            requestKernel();
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            Exchange exchange = new Exchange("invalid-receipt");
            exchange.config.put("receiptValidator", validator(exchange.work, 1, false).toString());
            exchange.credential();
            Map<String, Object> result = exchange.accept();
            failed(result, "verification", "ACCEPTANCE_RECEIPT_INVALID", 502, EXECUTION, "refused receipt");
            equal(Json.write(Json.object("contractId", "hosted-execution-acceptance-read-result.v1", "attemptId", ATTEMPT, "status", "FAILED",
                "error", result)), exchange.recordText(), "FAILED record");
        });
        run("accept: a validator past its bound is TRANSPORT_UNCERTAIN, and the record UNKNOWN", () -> {
            requestKernel();
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            HostedAcceptance.receiptValidationMillis = 400;
            Exchange exchange = new Exchange("slow-validator");
            exchange.config.put("receiptValidator", validator(exchange.work, 0, true).toString());
            exchange.credential();
            Map<String, Object> result = exchange.accept();
            failed(result, "collection", "ACCEPTANCE_TRANSPORT_UNCERTAIN", 504, EXECUTION, "slow validator");
            equal("UNKNOWN", result.get("outcome"), "outcome");
            equal("UNKNOWN", Json.get(exchange.record(), "status"), "record");
            check(!Thread.currentThread().isInterrupted(), "a timeout interrupted the thread");
        });
        run("accept: an interrupt pending at the terminal record waits until the lock is released", () -> {
            requestKernel();
            Exchange exchange = new Exchange("pending-interrupt");
            asMap(exchange.config.get("recordBinding")).put("providers", Json.object("java", stubRecordEntry()));
            recordAnswers.add("interrupt");
            recordAnswers.add("retain");
            exchange.context.put("admission", "PENDING");
            failed(exchange.accept(), "credential", "ACCEPTANCE_CREDENTIAL_UNAVAILABLE", 503, EXECUTION, "not admitted");
            check(Thread.interrupted(), "the pending interrupt was lost");
            equal(false, recordCalls.get(1)[2], "the terminal record ran interrupted");
            equal("FAILED", Json.get(exchange.record(), "status"), "terminal record");
            equal("FREE", probe(exchange.records), "the lock outlived the exchange");
        });
        run("accept: a terminal record that cannot be retained fails the exchange; the attempt reads UNKNOWN", () -> {
            requestKernel();
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            Exchange exchange = new Exchange("terminal");
            asMap(exchange.config.get("recordBinding")).put("providers", Json.object("java", stubRecordEntry()));
            recordAnswers.add("retain");
            recordAnswers.add(new IllegalStateException("disk full"));
            exchange.credential();
            failed(exchange.accept(), "execution", "ACCEPTANCE_RECORD_UNAVAILABLE", 503, EXECUTION, "terminal failure");
            equal("RUNNING", Json.get(exchange.record(), "status"), "the RUNNING record");
            equal("UNKNOWN", Json.get(HostedAcceptance.readRecord(exchange.records.toString(), ATTEMPT), "status"), "abandoned attempt");
        });
        run("accept: an interrupt (the kernel's cancellation) is TRANSPORT_UNCERTAIN; the tree is killed and the record still written", () -> {
            requestKernel();
            HostedAcceptance.observationLauncher = command -> command.subList(3, command.size());
            Exchange exchange = new Exchange("interrupted");
            Path pids = exchange.work.resolve("pids");
            exchange.config.put("observationProgram", String.join("\n",
                "import os, subprocess, sys, time",
                "child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', 'import time; time.sleep(60)'])",
                "open(" + py(pids + ".tmp") + ", 'w').write('%d %d' % (os.getpid(), child.pid))",
                "os.replace(" + py(pids + ".tmp") + ", " + py(pids.toString()) + ")",
                "time.sleep(60)"));
            exchange.credential();
            AtomicReference<Object> answer = new AtomicReference<>();
            AtomicBoolean interrupted = new AtomicBoolean();
            Thread accepting = new Thread(() -> {
                try {
                    answer.set(exchange.accept());
                } catch (Throwable failure) {
                    answer.set(failure);
                }
                interrupted.set(Thread.currentThread().isInterrupted());
            });
            accepting.start();
            eventually(() -> Files.exists(pids), "observation did not start");
            Thread.sleep(100);
            accepting.interrupt();
            accepting.join(20000);
            check(!accepting.isAlive(), "accept did not return");
            check(answer.get() instanceof Map<?, ?>, "accept threw: " + answer.get());
            failed(asMap(answer.get()), "collection", "ACCEPTANCE_TRANSPORT_UNCERTAIN", 504, EXECUTION, "interrupted");
            check(interrupted.get(), "the interrupt was swallowed");
            equal("UNKNOWN", Json.get(exchange.record(), "status"), "record");
            String[] both = Files.readString(pids).trim().split(" ");
            for (String pid : both) {
                eventually(() -> !ProcessHandle.of(Long.parseLong(pid)).map(ProcessHandle::isAlive).orElse(false),
                    "observation process " + pid + " survived");
            }
            equal("FREE", probe(exchange.records), "the lock outlived the exchange");
        });
    }

    // ------------------------------------------------------------------ the capability's declarations

    private static void declarations() {
        run("C#: serve-api-request binds the request identity, an empty body and the trusted operator", () -> {
            Object authority = load("authorities/host-bundle/capabilities/serve-api-request.json");
            Map<String, Map<String, Object>> expressions = new java.util.LinkedHashMap<>();
            for (Object transformation : (List<?>) Json.get(Json.get(authority, "graphSource"), "semanticTransformations")) {
                expressions.put(Json.text(Json.get(transformation, "id")), asMap(Json.get(transformation, "expression")));
            }
            Object forged = load("contracts/examples/hosted-execution-v5/trusted-context.json");
            SemanticTransformationEngine engine = new SemanticTransformationEngine();
            Map<String, Object> incoming = Json.object("request", Json.object("method", "POST",
                    "segments", Json.parse("[\"\",\"sfx\",\"v1\",\"hosted-execution\",\"acceptance\"]"), "body", "{}", "query", Json.object(),
                    "headers", Json.object("x-sfx-acceptance-attempt-id", ATTEMPT,
                        "x-sfx-hosted-profile-digest", Json.copy(Json.get(forged, "expectedProfileDigest"))),
                    "requestExecutionId", Json.copy(Json.get(forged, "requestExecutionId")), "executionPath", "request"),
                "caller", Json.copy(Json.get(forged, "caller")));
            Object carried = engine.transform(expressions.get("serve-carry-interface"), incoming);
            Object resolved = engine.transform(expressions.get("serve-resolve-request"), carried);
            Object input = Json.get(resolved, "dispatchRequest");
            equal(Json.get(forged, "requestExecutionId"), Json.get(input, "requestExecutionId"), "request identity not bound");
            check(Json.get(Json.get(input, "request"), "body") instanceof Map<?, ?> body && body.isEmpty(), "empty body not bound");
            equal(OPERATOR, Json.get(Json.get(input, "caller"), "principalId"), "trusted operator not bound");
            incoming.put("caller", null);
            Object unauth = engine.transform(expressions.get("serve-resolve-request"), engine.transform(expressions.get("serve-carry-interface"), incoming));
            equal("hosted-execution-invocation-error.v1", Json.get(Json.get(Json.get(unauth, "dispatchRequest"), "body"), "contractId"),
                "unauthenticated request lacks typed failure");
            equal(null, Json.get(Json.get(Json.get(unauth, "dispatchRequest"), "body"), "requestExecutionId"),
                "unauthenticated failure claims coordinator identity");
        });
        run("C#: the receipt expression projects the synthetic observations as ACCEPTED", () -> {
            Map<String, Object> expression = asMap(load("providers/hosted/receipt-expression.json"));
            Map<String, Object> observations = observations();
            Object receipt = new SemanticTransformationEngine().transform(expression, observations);
            equal("ACCEPTED", Json.get(receipt, "status"), "synthetic passing observations rejected");
            equal(Json.get(Json.get(receipt, "invocation"), "requestExecutionId"), Json.get(Json.get(receipt, "evaluator"), "executionId"),
                "receipt lost actual request identity");
            Object example = load("contracts/examples/hosted-execution-v5/receipt-accepted.json");
            same(example, receipt, "the projection differs from receipt-accepted.json");
        });
        run("C#: the startup manifest read pins its bytes (the Java bundle-read sibling)", () -> {
            Object hostAuthority = load("providers/host-provider-authority.java.json");
            Map<String, Object> bundleProvider = null;
            for (Object provider : (List<?>) Json.get(hostAuthority, "declaredProviders")) {
                if ("sfx-api-host-bundle-read".equals(Json.get(provider, "providerProfileId"))) bundleProvider = asMap(provider);
            }
            Object manifestBinding = null;
            Object eventPort = ((List<?>) Json.get(hostAuthority, "eventPorts")).get(0);
            for (Object binding : (List<?>) Json.get(Json.get(Json.get(Json.get(eventPort, "configuration"), "graphSource"), "interfaceAuthority"),
                "portBindings")) {
                if ("answer-host-declared-read-manifest-request".equals(Json.get(binding, "portId"))) manifestBinding = binding;
            }
            Object manifestRequest = new SemanticTransformationEngine().transform(
                asMap(Json.get(Json.get(manifestBinding, "configuration"), "expression")), Json.object());
            Path manifest = repo.resolve("authorities/host-bundle/manifest.json");
            asMap(manifestRequest).put("path", manifest.toString());
            ProviderOutcome read = DeclaredProviderOperation.resolveDeclaredProvider(bundleProvider, Map.of(), Map.of())
                .execute(manifestRequest, context("sfx-api-host-http-request", Json.object()));
            equal(Files.readString(manifest), Json.get(read.outcomeValue(), "text"), "startup manifest byte pin failed");
        });
    }

    // ------------------------------------------------------------------ plumbing

    /** /proc/self/cmdline's bytes: the arguments, each ended by NUL ("" last for the final NUL). */
    private static byte[] commandLine(String... arguments) {
        return String.join(String.valueOf((char) 0), arguments).getBytes(StandardCharsets.UTF_8);
    }

    private static String synthetic() {
        byte[] bytes = new byte[32];
        for (int index = 0; index < bytes.length; index++) bytes[index] = (byte) index;
        return Base64.getEncoder().encodeToString(bytes);
    }

    private static void restore() {
        HostedAcceptance.linux = LINUX;
        HostedAcceptance.commandLine = COMMAND_LINE;
        HostedAcceptance.monotonicMillis = MONOTONIC;
        HostedAcceptance.python3 = PYTHON;
        HostedAcceptance.observationLauncher = LAUNCHER;
        HostedAcceptance.receiptValidationMillis = VALIDATION;
        HostedAcceptance.takeRequestCredential("");
        parserMode = "parse";
        parserCalls.clear();
        recordAnswers.clear();
        recordCalls.clear();
        launched.clear();
    }

    private static void delete(Path root) throws IOException {
        if (!Files.exists(root)) return;
        try (Stream<Path> paths = Files.walk(root)) {
            for (Path path : paths.sorted(Comparator.reverseOrder()).toList()) Files.deleteIfExists(path);
        }
    }
}
