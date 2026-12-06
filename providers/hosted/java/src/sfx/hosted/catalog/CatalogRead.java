package sfx.hosted.catalog;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.TimeUnit;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ExecutionContext;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ProviderOutcome;
import sfx.hosted.json.Json;

public final class CatalogRead {
    private static final Map<String, CatalogRead> stores = new ConcurrentHashMap<>();
    private final Map<String, Map<?, ?>> snapshots = new LinkedHashMap<>();
    private String active;
    private Long attempted;
    private long confirmed;

    private static Map<?, ?> load(Object request) throws InterruptedException {
        var builder = new ProcessBuilder("/usr/local/bin/python3", "-I", "-S", "-B",
            "/opt/sfx/providers/hosted/catalog_snapshot.py");
        builder.environment().clear();
        builder.redirectError(ProcessBuilder.Redirect.DISCARD);
        try {
            Process child = builder.start();
            var deadline = java.util.concurrent.CompletableFuture.delayedExecutor(30, TimeUnit.SECONDS);
            deadline.execute(() -> { if (child.isAlive()) child.destroyForcibly(); });
            try {
                try (var input = child.getOutputStream()) {
                    input.write(Json.write(request).getBytes(StandardCharsets.UTF_8));
                }
                try (var output = child.getInputStream()) {
                    byte[] bytes = output.readNBytes(64 * 1024 * 1024 + 1);
                    if (bytes.length > 64 * 1024 * 1024 || child.waitFor() != 0) return Map.of("error", "invalid");
                    return (Map<?, ?>) Json.parse(new String(bytes, StandardCharsets.UTF_8));
                }
            } finally {
                if (child.isAlive()) child.destroyForcibly();
            }
        } catch (IOException error) {
            return Map.of("error", "invalid");
        }
    }

    private synchronized Map<?, ?> select(Map<?, ?> config, String requested, String manifest) throws InterruptedException {
        if ("bootstrap".equals(requested)) return null;
        if (snapshots.containsKey(requested)) return snapshots.get(requested);
        long refresh = TimeUnit.SECONDS.toNanos(((Number) config.get("refreshSeconds")).longValue());
        long stale = TimeUnit.SECONDS.toNanos(((Number) config.get("staleSeconds")).longValue());
        long started = System.nanoTime();
        if (requested != null || attempted == null || started - attempted >= refresh) {
            var capabilities = (List<?>) Json.get(Json.parse(manifest), "capabilities");
            var reserved = capabilities.stream().map(row -> Json.get(row, "capabilityId")).toList();
            var result = load(Json.object("bucket", config.get("bucket"), "requested", requested,
                "held", List.copyOf(snapshots.keySet()), "reserved", reserved));
            if (!result.containsKey("error")) {
                String revision = (String) result.get("revision");
                if (result.containsKey("documents")) snapshots.put(revision, result);
                if (requested == null) {
                    active = revision;
                    confirmed = started;
                }
                while (snapshots.size() > 32) {
                    String discard = snapshots.keySet().stream()
                        .filter(key -> !key.equals(active) && !key.equals(revision)).findFirst().orElseThrow();
                    snapshots.remove(discard);
                }
            } else if (requested != null) throw new IllegalStateException("DECLARED_READ_REVISION_UNAVAILABLE");
            else if (!"transient".equals(result.get("error"))) active = null;
            if (requested == null) attempted = started;
        }
        if (requested != null) return snapshots.get(requested);
        return System.nanoTime() - confirmed >= stale ? null : snapshots.get(active);
    }

    public static ProviderOutcome read(Object value, ExecutionContext context) throws InterruptedException {
        var config = (Map<?, ?>) Json.get(Json.get(context.configuration(), "binding"), "configuration");
        var cache = stores.computeIfAbsent((String) config.get("bucket"), ignored -> new CatalogRead());
        Object request = Json.get(value, "carry");
        Object selection = Json.get(request, "input");
        Object source = "host-catalog-revision".equals(Json.get(request, "readId")) ? selection : request;
        var snapshot = cache.select(config, (String) Json.get(source, "authorityRevision"), (String) Json.get(value, "text"));
        var answer = Json.object("carry", request, "text", Json.get(value, "text"), "revision", "bootstrap");
        if (snapshot != null) {
            answer.put("revision", snapshot.get("revision"));
            Object document = ((Map<?, ?>) snapshot.get("documents")).get(Json.get(selection, "capabilityId"));
            Object namespace = Json.get(selection, "namespaceId");
            if ((namespace == null || "sidefx:capabilities".equals(namespace)) && document instanceof Map<?, ?> fields)
                fields.forEach((key, item) -> answer.put((String) key, item));
        }
        return new ProviderOutcome(answer);
    }
}
