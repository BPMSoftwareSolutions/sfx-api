package sfx.hosted.acceptance;

import java.io.ByteArrayOutputStream;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Base64;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.CancellationException;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Future;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;
import java.util.function.UnaryOperator;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import scenario.kernel.adapters.DeclaredProviderOperation;
import scenario.kernel.adapters.SemanticTransformationEngine;
import scenario.kernel.kernel.bootstrap.ReleasedCredentials;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ExecutionContext;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.Provider;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ProviderOutcome;
import sfx.hosted.json.Json;

/**
 * {@code providers/hosted/HostedAcceptance.cs} for SDA's Java kernel, behavior for behavior: the declared HTTP
 * acceptance ingress, the acceptance exchange, and the acceptance record port's read and retain. All identities,
 * paths, the measurement plan and the receipt expression are port configuration.
 *
 * <p>The kernel binds each entry point by position, as {@code (input, context)}: {@link #ingress},
 * {@link #accept}, {@link #read} and {@link #retain}. The nested providers C# resolves from the capability
 * documents are resolved here from their Java siblings: the ingress binding's {@code parsers.java} and the
 * record binding's {@code providers.java}. A binding without one is refused as the kernel refuses a profile
 * declared for another language.
 *
 * <p>Where Java's platform differs from .NET's, this class does what .NET does:
 * <ul>
 *   <li>Every pattern is compiled with {@link Pattern#UNIX_LINES}: .NET's only line terminator is {@code \n}, which
 *   governs {@code ^} and {@code $}. Case-insensitive parts compare as .NET does under the image's culture
 *   ({@code LANG=C.UTF-8} is .NET's invariant culture, whose regex case equivalence for these letters is ASCII).</li>
 *   <li>The coordinator lock is a real {@code flock(LOCK_EX|LOCK_NB)}, the lock .NET's {@code FileShare.None}
 *   takes on Linux. Java's {@code FileChannel.tryLock} takes an fcntl record lock, which does not exclude a flock,
 *   so a helper process holds it; see {@link CoordinatorLock}.</li>
 *   <li>Text files and child output are decoded as .NET's {@code StreamReader} decodes them: UTF-8 unless a byte
 *   order mark says otherwise, the mark dropped and invalid bytes replaced.</li>
 *   <li>A C# {@code node[name]} on a value that is not an object throws; {@link #at} does the same, so the same
 *   inputs fail the same way.</li>
 *   <li>There is no cancellation token. The thread's interrupt is the kernel's cancellation: an interrupted wait on
 *   the observation or validation process is C#'s {@code OperationCanceledException}, and the terminal record is
 *   still written, as C# writes it with {@code CancellationToken.None}.</li>
 * </ul>
 */
public final class HostedAcceptance {
    static final String ACCEPTANCE = "hosted-execution-acceptance.v1";
    static final String INVOCATION_ERROR = "hosted-execution-invocation-error.v1";
    static final String READ_RESULT = "hosted-execution-acceptance-read-result.v1";

    // .NET's patterns, with .NET's line terminator. (?i) is ASCII here, as under .NET's invariant culture.
    private static final Pattern UUID_PATTERN = Pattern.compile(
        "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", Pattern.UNIX_LINES);
    private static final Pattern REQUEST_LINE = Pattern.compile(
        "\\APOST /sfx/v1/hosted-execution/acceptance HTTP/1\\.[01]\\r?\\n", Pattern.UNIX_LINES);
    private static final Pattern HEAD_END = Pattern.compile("\\r?\\n\\r?\\n", Pattern.UNIX_LINES);
    private static final Pattern AUTHORIZATION = Pattern.compile("(?im)^authorization:[^\\r\\n]*", Pattern.UNIX_LINES);
    private static final Pattern BEARER = Pattern.compile(
        "\\A(?i:authorization:[ \\t]*bearer[ \\t]+)([A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=)[ \\t]*\\z", Pattern.UNIX_LINES);

    private static final long CREDENTIAL_LIFETIME_MS = 195000;
    private static final String NOT_JSON_OBJECT = "The node must be of type 'JsonObject'.";
    private static final String INVALID_DATA = "Found invalid data while decoding.";
    private static final String IO_ERROR = "I/O error occurred.";

    /** The script that holds {@code coordinator.lock}: argv[1] is the lock file. */
    static final String LOCK_HELPER = String.join("\n",
        "import errno, fcntl, os, sys",
        "descriptor = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o666)",
        "try:",
        "    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)",
        "except OSError as refused:",
        "    if refused.errno in (errno.EWOULDBLOCK, errno.EAGAIN):",
        "        sys.stdout.write('BUSY\\n')",
        "        sys.stdout.flush()",
        "        sys.exit(0)",
        "    # .NET's FileStream ignores every other flock failure and opens the file unlocked.",
        "sys.stdout.write('LOCKED\\n')",
        "sys.stdout.flush()",
        "sys.stdin.buffer.read()",
        "");

    // ------------------------------------------------------------------ seams (tests replace these)

    /** {@code OperatingSystem.IsLinux()}. */
    static volatile BooleanSupplier linux = () -> "Linux".equals(System.getProperty("os.name"));

    /** The bytes of {@code /proc/self/cmdline}. */
    static volatile CommandLine commandLine = () -> readAllBytes(Path.of("/proc/self/cmdline"));

    /** {@code Environment.TickCount64}: a monotonic clock in milliseconds. */
    static volatile LongSupplier monotonicMillis = () -> System.nanoTime() / 1_000_000L;

    /** The Python 3 interpreter C# hard-codes, here and in the image. */
    static volatile String python3 = "/usr/local/bin/python3";

    /** The observation command as started; the identity in production. */
    static volatile UnaryOperator<List<String>> observationLauncher = UnaryOperator.identity();

    /** ValidateReceipt's bound ({@code CancelAfter(5000)}). */
    static volatile long receiptValidationMillis = 5000;

    @FunctionalInterface
    interface CommandLine {
        byte[] read() throws IOException;
    }

    private HostedAcceptance() {}

    // ------------------------------------------------------------------ the request credential

    // Each request kernel serves one HTTP request at a time. The credential is
    // held outside graph values, keyed to the host admission UUID, and consumed
    // once. Every later ingress clears a failed request's unused credential.
    private static final Object CREDENTIAL_GATE = new Object();
    private record HeldCredential(String id, String bearer, long until) {}
    private static HeldCredential requestCredential;

    static void captureRequestCredential(String id, String raw) {
        synchronized (CREDENTIAL_GATE) {
            requestCredential = null;
            if (!isUuid(id) || !REQUEST_LINE.matcher(raw).find()) return;
            // Regex.Split(raw, ...)[0]: the text before the first separator, or all of it.
            Matcher separator = HEAD_END.matcher(raw);
            String head = separator.find() ? raw.substring(0, separator.start()) : raw;
            Matcher headers = AUTHORIZATION.matcher(head);
            String header = null;
            int count = 0;
            while (headers.find()) {
                if (count++ == 0) header = headers.group();
            }
            if (count != 1) return;
            Matcher match = BEARER.matcher(header);
            if (!match.find()) return;
            String bearer = match.group(1);
            ReleasedCredentials.PROCESS_CREDENTIALS.register(bearer);
            requestCredential = new HeldCredential(id, bearer, monotonicMillis.getAsLong() + CREDENTIAL_LIFETIME_MS);
        }
    }

    static String takeRequestCredential(String id) {
        synchronized (CREDENTIAL_GATE) {
            HeldCredential held = requestCredential;
            requestCredential = null;
            return held != null && held.id().equals(id) && monotonicMillis.getAsLong() < held.until() ? held.bearer() : "";
        }
    }

    // ------------------------------------------------------------------ ingress

    /** The declared ingress: captures the acceptance request's bearer, then runs the binding's Java parser. */
    public static Object ingress(Object input, ExecutionContext context) throws Exception {
        Map<String, Object> config = config(context);
        captureRequestCredential(requestPath(config) ? Json.text(at(input, "requestExecutionId")) : "", Json.text(at(input, "raw")));
        try {
            Map<String, Object> parser = javaEntry(config, "parser", "parsers");
            return DeclaredProviderOperation.resolveDeclaredProvider(parser, Map.of(), Map.of()).execute(input, context);
        } catch (Throwable failure) {
            takeRequestCredential(Json.text(at(input, "requestExecutionId")));
            throw failure;
        }
    }

    // ------------------------------------------------------------------ shared helpers

    private static boolean isUuid(String value) {
        return UUID_PATTERN.matcher(value).find();
    }

    private static Map<String, Object> config(ExecutionContext context) {
        return asObject(at(at(context.configuration(), "binding"), "configuration"));
    }

    private static String hash(byte[] bytes) {
        try {
            return "sha256:" + HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException missing) {
            throw new IllegalStateException(missing);
        }
    }

    /** {@code JsonNode.DeepClone} through {@code node!}: a null node is a null reference. */
    private static Object clone(Object node) {
        if (node == null) throw new NullPointerException("Object reference not set to an instance of an object.");
        return Json.copy(node);
    }

    /** C#'s {@code node[name]}: a member of an object, null when absent; any other node throws. */
    static Object at(Object node, String name) {
        if (node instanceof Map<?, ?> map) return map.get(name);
        if (node == null) throw new NullPointerException("Object reference not set to an instance of an object.");
        throw new IllegalStateException(NOT_JSON_OBJECT);
    }

    /** C#'s {@code node?[name]}. */
    static Object atOrNull(Object node, String name) {
        return node == null ? null : at(node, name);
    }

    /** C#'s {@code node[name] = value}. */
    @SuppressWarnings("unchecked")
    private static void set(Object node, String name, Object value) {
        if (node instanceof Map<?, ?> map) {
            ((Map<String, Object>) map).put(name, value);
            return;
        }
        if (node == null) throw new NullPointerException("Object reference not set to an instance of an object.");
        throw new IllegalStateException(NOT_JSON_OBJECT);
    }

    /** C#'s {@code node!.AsObject()}. */
    @SuppressWarnings("unchecked")
    private static Map<String, Object> asObject(Object node) {
        if (node instanceof Map<?, ?> map) return (Map<String, Object>) map;
        if (node == null) throw new NullPointerException("Object reference not set to an instance of an object.");
        throw new IllegalStateException(NOT_JSON_OBJECT);
    }

    /**
     * The Java sibling of a C#-only provider entry: {@code owner[languages].java}. Absent, the binding is refused
     * in the kernel's own words for a profile declared for another language.
     */
    static Map<String, Object> javaEntry(Map<String, Object> owner, String csharp, String languages) {
        Object entry = atOrNull(owner.get(languages), "java");
        if (entry == null) {
            throw new IllegalStateException("PROVIDER_LANGUAGE_UNAVAILABLE: '"
                + Json.text(Json.get(owner.get(csharp), "providerProfileId")) + "' is declared for 'csharp', not 'java'.");
        }
        return asObject(entry);
    }

    private static Json.InvalidData invalidData() {
        return new Json.InvalidData(INVALID_DATA);
    }

    /** A {@code VirtualMachineError} is not caught where C# catches everything: .NET would not survive it either. */
    private static void rethrowFatal(Throwable failure) {
        if (failure instanceof VirtualMachineError fatal) throw fatal;
    }

    /** {@code HostedAcceptance.Parse}. */
    public static Object parse(String text) {
        return Json.parse(text);
    }

    /** {@code HostedAcceptance.Error}: the typed invocation error. */
    public static Map<String, Object> error(String attempt, String stage, String code, int status) {
        return error(attempt, stage, code, status, null);
    }

    /** {@code HostedAcceptance.Error}: the typed invocation error. */
    public static Map<String, Object> error(String attempt, String stage, String code, int status, String execution) {
        return Json.object(
            "contractId", INVOCATION_ERROR, "attemptId", attempt,
            "outcome", "ACCEPTANCE_TRANSPORT_UNCERTAIN".equals(code) ? "UNKNOWN" : "FAILED", "stage", stage, "code", code,
            "httpStatus", (long) status, "requestExecutionId", "caller".equals(stage) || "discovery".equals(stage) ? null : execution,
            "message", "The hosted acceptance invocation could not complete: " + code + ".",
            "automaticRetry", false, "receipt", null);
    }

    private static boolean caller(Object input, Map<String, Object> config) {
        return "user".equals(Json.text(atOrNull(at(input, "caller"), "kind")))
            && Json.text(atOrNull(at(input, "caller"), "principalId")).equals(Json.text(config.get("operatorPrincipalId")));
    }

    /** Whether this kernel process is a request kernel: a fact about the process, not caller input. */
    static boolean requestPath(Map<String, Object> config) throws IOException {
        if (!linux.getAsBoolean()) return false;
        String[] command = decode(commandLine.read()).split("\0", -1);
        int index = -1;
        for (int position = 0; position < command.length; position++) {
            if (command[position].equals("--timeout")) {
                index = position;
                break;
            }
        }
        return index >= 0 && index + 1 < command.length && command[index + 1].equals(Json.text(config.get("requestKernelTimeout")));
    }

    // ------------------------------------------------------------------ files

    /** {@code Path.Combine(root, name)}. */
    private static Path combine(String root, String name) {
        return Path.of(root).resolve(name);
    }

    /** {@code File.Exists}: something that is not a directory, following links; a dangling link exists. */
    private static boolean fileExists(Path path) {
        return Files.exists(path, LinkOption.NOFOLLOW_LINKS) && !Files.isDirectory(path);
    }

    // Plain file streams: unlike FileChannel, an interrupt cannot close them part-way, as cancellation cannot
    // interrupt C#'s file I/O.
    private static byte[] readAllBytes(Path path) throws IOException {
        try (InputStream file = new FileInputStream(path.toFile())) {
            return file.readAllBytes();
        }
    }

    /** {@code File.ReadAllText}. */
    static String readAllText(Path path) throws IOException {
        return decode(readAllBytes(path));
    }

    /** Bytes as .NET's {@code StreamReader} decodes them by default: UTF-8, or the encoding a byte order mark names. */
    static String decode(byte[] bytes) {
        int length = bytes.length;
        int b0 = length > 0 ? bytes[0] & 0xff : -1, b1 = length > 1 ? bytes[1] & 0xff : -1;
        int b2 = length > 2 ? bytes[2] & 0xff : -1, b3 = length > 3 ? bytes[3] & 0xff : -1;
        if (b0 == 0xFE && b1 == 0xFF) return new String(bytes, 2, length - 2, StandardCharsets.UTF_16BE);
        if (b0 == 0xFF && b1 == 0xFE) {
            if (length >= 4 && b2 == 0 && b3 == 0) return new String(bytes, 4, length - 4, Charset.forName("UTF-32LE"));
            return new String(bytes, 2, length - 2, StandardCharsets.UTF_16LE);
        }
        if (b0 == 0xEF && b1 == 0xBB && b2 == 0xBF) return new String(bytes, 3, length - 3, StandardCharsets.UTF_8);
        if (b0 == 0 && b1 == 0 && b2 == 0xFE && b3 == 0xFF) return new String(bytes, 4, length - 4, Charset.forName("UTF-32BE"));
        return new String(bytes, StandardCharsets.UTF_8);
    }

    /**
     * Terminal JSON: a new file named {@code target.<uuid>.tmp}, written and flushed to disk (fsync), then renamed
     * over the target. The temporary file never survives.
     */
    static void write(Path target, Object value) throws IOException {
        Path temporary = Path.of(target + "." + UUID.randomUUID() + ".tmp");
        try {
            Files.createFile(temporary); // FileMode.CreateNew
            try (FileOutputStream file = new FileOutputStream(temporary.toFile())) {
                file.write(Json.write(value).getBytes(StandardCharsets.UTF_8));
                file.getFD().sync(); // Flush(true)
            }
            Files.move(temporary, target, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } finally {
            Files.deleteIfExists(temporary);
        }
    }

    // ------------------------------------------------------------------ the coordinator lock

    /**
     * {@code coordinator.lock}, held. A Python helper opens the file and holds {@code flock(LOCK_EX|LOCK_NB)} on it
     * until its standard input closes: when {@link #close} closes it, or when this JVM dies, as process death
     * releases the C# kernel's lock.
     */
    static final class CoordinatorLock implements AutoCloseable {
        private final Process holder;
        private boolean closed;

        private CoordinatorLock(Process holder) {
            this.holder = holder;
        }

        @Override
        public void close() {
            synchronized (this) {
                if (closed) return;
                closed = true;
            }
            try {
                holder.getOutputStream().close();
            } catch (IOException ignored) {
                // The helper is gone already; so is its lock.
            }
            if (!waitUninterruptibly(holder, 5000)) {
                holder.destroyForcibly();
                waitUninterruptibly(holder);
            }
            closeQuietly(holder.getInputStream());
            closeQuietly(holder.getErrorStream());
        }
    }

    /** {@code Lock}: the coordinator lock, or null when another process holds it. */
    static CoordinatorLock lock(String root) throws IOException {
        if (root.isEmpty()) throw new IllegalArgumentException("The value cannot be an empty string. (Parameter 'path')");
        Files.createDirectories(Path.of(root)); // Directory.CreateDirectory
        ProcessBuilder start = new ProcessBuilder(python3, "-I", "-S", "-B", "-c", LOCK_HELPER,
            combine(root, "coordinator.lock").toString());
        start.environment().clear();
        Process holder = start.start();
        String line;
        try {
            line = firstLine(holder.getInputStream());
        } catch (IOException | RuntimeException failure) {
            holder.destroyForcibly();
            waitUninterruptibly(holder);
            throw failure;
        }
        if ("LOCKED".equals(line)) return new CoordinatorLock(holder);
        // BUSY, or a failure: either way the helper exits without holding the lock.
        closeQuietly(holder.getOutputStream());
        if (!waitUninterruptibly(holder, 5000)) {
            holder.destroyForcibly();
            waitUninterruptibly(holder);
        }
        if ("BUSY".equals(line)) {
            closeQuietly(holder.getInputStream());
            closeQuietly(holder.getErrorStream());
            return null;
        }
        String detail = decode(holder.getErrorStream().readAllBytes()).strip();
        closeQuietly(holder.getInputStream());
        closeQuietly(holder.getErrorStream());
        throw new IOException("The coordinator lock helper answered '" + line + "' (exit " + holder.exitValue() + ")"
            + (detail.isEmpty() ? "" : ": " + detail));
    }

    private static String firstLine(InputStream stream) throws IOException {
        ByteArrayOutputStream line = new ByteArrayOutputStream();
        for (int next = stream.read(); next >= 0 && next != '\n'; next = stream.read()) line.write(next);
        return line.toString(StandardCharsets.UTF_8);
    }

    // ------------------------------------------------------------------ the record port

    private static Map<String, Object> record(String attempt, String status, String execution, String digest) {
        return Json.object("contractId", READ_RESULT, "attemptId", attempt,
            "status", status, "requestExecutionId", execution, "profileDigest", digest);
    }

    /** The record port's read: the operator's retained record of one attempt. */
    public static Object read(Object input, ExecutionContext context) throws IOException {
        Map<String, Object> config = config(context);
        String attempt = Json.text(at(input, "attemptId"));
        if (!isUuid(attempt)) return error(UUID.randomUUID().toString(), "dispatch", "ACCEPTANCE_REQUEST_INVALID", 400);
        if (!caller(input, config)) return error(attempt, "caller", "ACCEPTANCE_PRINCIPAL_REQUIRED", 403);
        if (!requestPath(config)) return error(attempt, "dispatch", "ACCEPTANCE_REQUEST_PATH_REQUIRED", 403);
        try {
            return readRecord(Json.text(config.get("recordDirectory")), attempt);
        } catch (Throwable failure) {
            rethrowFatal(failure);
            return error(attempt, "execution", "ACCEPTANCE_RECORD_UNAVAILABLE", 503);
        }
    }

    /** The record port's retain: writes the record the exchange hands it. */
    public static Object retain(Object input, ExecutionContext context) throws IOException {
        Map<String, Object> config = config(context);
        String attempt = Json.text(atOrNull(at(input, "record"), "attemptId"));
        if (!caller(input, config) || !requestPath(config) || !isUuid(attempt)) throw invalidData();
        write(combine(Json.text(config.get("recordDirectory")), attempt + ".json"), at(input, "record"));
        return Json.object("disposition", "STORED", "attemptId", attempt);
    }

    private static void retainRecord(Map<String, Object> record, Object invocation, Map<String, Object> config,
        ExecutionContext context) throws Exception {
        Map<String, Object> binding = asObject(config.get("recordBinding"));
        Map<String, Object> entry = javaEntry(binding, "provider", "providers");
        Provider provider = DeclaredProviderOperation.resolveDeclaredProvider(entry, Map.of(), Map.of());
        ExecutionContext bound = new ExecutionContext(context.graphId(), context.cellId(), context.cellExecutionId(),
            context.rootExecutionId(), Json.text(entry.get("providerProfileId")),
            Json.object("binding", Json.object("configuration", clone(binding.get("configuration")))),
            context.primitiveProfileId(), context.rootInput(), context.foldIndex(), context.altitude(),
            context.executionKind(), context.decompositionInput(), context.iterationId(), context.effectSink());
        ProviderOutcome outcome = provider.execute(
            Json.object("caller", clone(at(invocation, "caller")), "record", clone(record)), bound);
        Object value = outcome.outcomeValue();
        if (!"STORED".equals(Json.text(atOrNull(value, "disposition")))
            || !Json.text(atOrNull(value, "attemptId")).equals(Json.text(record.get("attemptId")))) {
            throw new IOException(IO_ERROR);
        }
    }

    /** {@code ReadRecord}: an attempt's record; a RUNNING record that no live owner holds is UNKNOWN. */
    public static Object readRecord(String root, String attempt) throws IOException {
        if (!isUuid(attempt)) throw invalidData();
        try (CoordinatorLock admission = lock(root)) {
            Path file = combine(root, attempt + ".json");
            if (!fileExists(file)) return Json.object("contractId", READ_RESULT, "attemptId", attempt, "status", "NOT_FOUND");
            Object record = parse(readAllText(file));
            if (!Json.text(at(record, "attemptId")).equals(attempt)) throw invalidData();
            if ("RUNNING".equals(Json.text(at(record, "status")))) {
                // Lock ownership, shared by all request kernels/instances, is the
                // liveness proof. An abandoned attempt is never replayed.
                Path activePath = combine(root, "active.json");
                Object active = fileExists(activePath) ? parse(readAllText(activePath)) : null;
                if (admission != null || !Json.text(atOrNull(active, "attemptId")).equals(attempt)) {
                    set(record, "status", "UNKNOWN");
                    if (admission != null) write(file, record);
                }
            }
            return record;
        }
    }

    // ------------------------------------------------------------------ the acceptance exchange

    private static ProviderOutcome fail(String attempt, String execution, String stage, String code, int status) {
        return new ProviderOutcome(error(attempt, stage, code, status, isUuid(execution) ? execution : null));
    }

    /** The acceptance exchange: admit, record RUNNING, observe, project and validate the receipt, record the end. */
    public static ProviderOutcome accept(Object input, ExecutionContext context) throws Exception {
        Map<String, Object> config = config(context);
        Object invocation = atOrNull(at(input, "context"), "invocation");
        String supplied = Json.text(atOrNull(invocation, "attemptId"));
        String attempt = isUuid(supplied) ? supplied : UUID.randomUUID().toString();
        String execution = Json.text(atOrNull(invocation, "requestExecutionId"));
        if (invocation == null || !caller(invocation, config)) {
            return fail(attempt, execution, "caller", "ACCEPTANCE_PRINCIPAL_REQUIRED", 403);
        }
        if (!requestPath(config) || !"request".equals(Json.text(at(invocation, "executionPath")))) {
            return fail(attempt, execution, "dispatch", "ACCEPTANCE_REQUEST_PATH_REQUIRED", 403);
        }
        if (!isUuid(execution) || !isUuid(Json.text(at(invocation, "attemptId")))
            || !(atOrNull(at(invocation, "request"), "body") instanceof Map<?, ?> body) || !body.isEmpty()
            || !"POST".equals(Json.text(atOrNull(at(invocation, "request"), "method")))
            || !Json.text(atOrNull(at(invocation, "request"), "path")).equals(Json.text(config.get("path")))) {
            return fail(attempt, execution, "dispatch", "ACCEPTANCE_REQUEST_INVALID", 400);
        }
        if (!Json.text(at(invocation, "expectedProfileDigest")).equals(Json.text(config.get("profileDigest")))) {
            return fail(attempt, execution, "dispatch", "PROFILE_CHANGED", 409);
        }
        String root = Json.text(config.get("recordDirectory"));
        CoordinatorLock admission;
        try {
            admission = lock(root);
        } catch (Throwable failure) {
            rethrowFatal(failure);
            return fail(attempt, execution, "execution", "ACCEPTANCE_RECORD_UNAVAILABLE", 503);
        }
        if (admission == null) return fail(attempt, execution, "dispatch", "ACCEPTANCE_BUSY", 409);
        boolean cancelled = false;
        try (admission) {
            Path file = combine(root, attempt + ".json");
            if (fileExists(file)) return fail(attempt, execution, "dispatch", "ACCEPTANCE_REQUEST_INVALID", 409);
            Map<String, Object> record = record(attempt, "RUNNING", execution, Json.text(config.get("profileDigest")));
            try {
                retainRecord(record, invocation, config, context);
                write(combine(root, "active.json"), Json.object("attemptId", attempt));
            } catch (Throwable failure) {
                rethrowFatal(failure);
                return fail(attempt, execution, "execution", "ACCEPTANCE_RECORD_UNAVAILABLE", 503);
            }
            Object result;
            try {
                if (!"ADMITTED".equals(Json.text(atOrNull(at(input, "context"), "admission")))) throw new CredentialUnavailable();
                Object observations = observe(input, config);
                set(observations, "executionId", execution);
                set(observations, "invocation", clone(invocation));
                if (!Boolean.TRUE.equals(established(observations))) {
                    result = error(attempt, "execution", "ACCEPTANCE_CLIENT_FAILED", 503, execution);
                } else {
                    result = new SemanticTransformationEngine().transform(asObject(config.get("receiptExpression")), observations);
                }
                if (!ACCEPTANCE.equals(Json.text(at(result, "contractId"))) && !INVOCATION_ERROR.equals(Json.text(at(result, "contractId")))) {
                    result = error(attempt, "execution", "ACCEPTANCE_CLIENT_FAILED", 503, execution);
                }
                if (ACCEPTANCE.equals(Json.text(at(result, "contractId"))) && !validateReceipt(result, config)) {
                    result = error(attempt, "verification", "ACCEPTANCE_RECEIPT_INVALID", 502, execution);
                }
            } catch (CredentialUnavailable unavailable) {
                result = error(attempt, "credential", "ACCEPTANCE_CREDENTIAL_UNAVAILABLE", 503, execution);
            } catch (InterruptedException | TimeoutException | CancellationException cancellation) {
                cancelled |= cancellation instanceof InterruptedException;
                result = error(attempt, "collection", "ACCEPTANCE_TRANSPORT_UNCERTAIN", 504, execution);
            } catch (Throwable failure) {
                rethrowFatal(failure);
                result = error(attempt, "execution", "ACCEPTANCE_CLIENT_FAILED", 503, execution);
            }
            // Cancellation stops probes, but cannot skip the terminal record: the
            // interrupt waits until the lock is released.
            cancelled |= Thread.interrupted();
            try {
                if (ACCEPTANCE.equals(Json.text(at(result, "contractId")))) {
                    byte[] bytes = Json.write(result).getBytes(StandardCharsets.UTF_8);
                    record.put("status", "RECEIPT_AVAILABLE");
                    record.put("receiptByteLength", (long) bytes.length);
                    record.put("receiptSha256", hash(bytes));
                    record.put("receiptBytesBase64", Base64.getEncoder().encodeToString(bytes));
                    record.put("receipt", clone(result));
                } else if ("UNKNOWN".equals(Json.text(at(result, "outcome")))) {
                    record.put("status", "UNKNOWN");
                } else {
                    record = Json.object("contractId", READ_RESULT, "attemptId", attempt,
                        "status", "FAILED", "error", clone(result));
                }
                retainRecord(record, invocation, config, context);
            } catch (Throwable failure) {
                rethrowFatal(failure);
                return fail(attempt, execution, "execution", "ACCEPTANCE_RECORD_UNAVAILABLE", 503);
            }
            return new ProviderOutcome(result);
        } finally {
            if (cancelled) Thread.currentThread().interrupt();
        }
    }

    /** {@code observations["deployment"]?["established"]?.GetValue<bool>()}. */
    private static Boolean established(Object observations) {
        Object established = atOrNull(at(observations, "deployment"), "established");
        if (established == null || established instanceof Boolean) return (Boolean) established;
        throw new IllegalStateException("An element of this kind cannot be converted to a 'System.Boolean'.");
    }

    private static final class CredentialUnavailable extends Exception {
        private static final long serialVersionUID = 1L;

        CredentialUnavailable() {
            super(null, null, false, false);
        }
    }

    // ------------------------------------------------------------------ child processes

    /** The receipt validator, in an empty environment, bounded at {@link #receiptValidationMillis}: valid when it exits 0. */
    static boolean validateReceipt(Object receipt, Map<String, Object> config) throws Exception {
        ProcessBuilder start = new ProcessBuilder(python3, "-I", "-S", "-B", Json.text(config.get("receiptValidator")));
        start.environment().clear();
        Process child = start.start();
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(receiptValidationMillis);
        FutureTask<byte[]> stdout = background(child.getInputStream()::readAllBytes);
        FutureTask<byte[]> stderr = background(child.getErrorStream()::readAllBytes);
        try {
            byte[] bytes = Json.write(receipt).getBytes(StandardCharsets.UTF_8);
            await(background(() -> {
                OutputStream stdin = child.getOutputStream();
                stdin.write(bytes);
                stdin.close();
                return null;
            }), deadline);
            if (!child.waitFor(deadline - System.nanoTime(), TimeUnit.NANOSECONDS)) throw new TimeoutException();
            await(stdout, deadline);
            await(stderr, deadline);
            return child.exitValue() == 0;
        } finally {
            if (child.isAlive()) {
                killTree(child);
                waitUninterruptibly(child);
            }
        }
    }

    /**
     * The bounded probe: consumes the request's credential and runs the observation program under
     * {@code timeout} in an environment holding only the session and the image digest.
     */
    static Object observe(Object input, Map<String, Object> config) throws Exception {
        String secret = takeRequestCredential(Json.text(atOrNull(atOrNull(at(input, "context"), "invocation"), "requestExecutionId")));
        if (secret.isEmpty()) throw new CredentialUnavailable();
        Object plan = at(at(input, "context"), "plan");
        if (plan == null) throw new NullPointerException("Object reference not set to an instance of an object.");
        List<String> command = List.of("/usr/bin/timeout", "--kill-after=5", "175", python3, "-I", "-S", "-B", "-c",
            Json.text(config.get("observationProgram")), Json.write(plan));
        ProcessBuilder child = new ProcessBuilder(observationLauncher.apply(command));
        Map<String, String> environment = child.environment();
        environment.clear();
        environment.put("SFX_ACCEPTANCE_SESSION", secret);
        String digest = System.getenv("SFX_API_IMAGE_DIGEST");
        if (digest != null) environment.put("SFX_API_IMAGE_DIGEST", digest); // .NET omits a null value
        Process driver = child.start();
        environment.remove("SFX_ACCEPTANCE_SESSION");
        secret = null;
        driver.getOutputStream().close();
        FutureTask<byte[]> errors = background(driver.getErrorStream()::readAllBytes);
        try {
            byte[] output = await(background(driver.getInputStream()::readAllBytes));
            driver.waitFor();
            await(errors);
            if (driver.exitValue() != 0) throw new IOException(IO_ERROR);
            return parse(decode(output));
        } finally {
            if (driver.isAlive()) {
                killTree(driver);
                waitUninterruptibly(driver);
            }
        }
    }

    /** {@code Process.Kill(entireProcessTree: true)}. */
    private static void killTree(Process process) {
        List<ProcessHandle> descendants = process.descendants().toList();
        process.destroyForcibly();
        for (ProcessHandle descendant : descendants) descendant.destroyForcibly();
    }

    private static <T> FutureTask<T> background(Callable<T> work) {
        FutureTask<T> task = new FutureTask<>(work);
        Thread thread = new Thread(task, "sfx-hosted-acceptance-io");
        thread.setDaemon(true);
        thread.start();
        return task;
    }

    /** A background task's result, or its own failure; an interrupt cancels the wait. */
    private static <T> T await(Future<T> task) throws Exception {
        try {
            return task.get();
        } catch (ExecutionException failed) {
            throw unwrap(failed);
        }
    }

    /** A background task's result by the deadline ({@code System.nanoTime}), or its own failure. */
    private static <T> T await(Future<T> task, long deadline) throws Exception {
        try {
            return task.get(deadline - System.nanoTime(), TimeUnit.NANOSECONDS);
        } catch (ExecutionException failed) {
            throw unwrap(failed);
        }
    }

    private static Exception unwrap(ExecutionException failed) {
        Throwable cause = failed.getCause();
        if (cause instanceof Exception exception) return exception;
        if (cause instanceof Error error) throw error;
        return failed;
    }

    /** {@code WaitForExitAsync(CancellationToken.None)}: an interrupt is kept for the caller, not obeyed. */
    private static void waitUninterruptibly(Process process) {
        boolean interrupted = false;
        while (true) {
            try {
                process.waitFor();
                break;
            } catch (InterruptedException interrupt) {
                interrupted = true;
            }
        }
        if (interrupted) Thread.currentThread().interrupt();
    }

    private static boolean waitUninterruptibly(Process process, long millis) {
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(millis);
        boolean interrupted = false;
        boolean exited;
        while (true) {
            try {
                exited = process.waitFor(deadline - System.nanoTime(), TimeUnit.NANOSECONDS);
                break;
            } catch (InterruptedException interrupt) {
                interrupted = true;
            }
        }
        if (interrupted) Thread.currentThread().interrupt();
        return exited;
    }

    private static void closeQuietly(AutoCloseable stream) {
        try {
            stream.close();
        } catch (Exception ignored) {
            // Nothing is waiting on it.
        }
    }
}
