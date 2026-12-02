package sfx.hosted.trace;

import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import scenario.kernel.adapters.DeclaredProviderOperation;
import scenario.kernel.adapters.JsonDocuments;

/** Run the deployed Java declaration against outputs from the C# kernel's DeclaredProviderResolver. */
public final class TraceEncoderTests {
    @SuppressWarnings("unchecked")
    public static void main(String[] args) throws Exception {
        Path authorityFile = Path.of(args[0]);
        Path kernelRoot = Path.of(args[1]);
        Path referenceFile = Path.of(args[2]);
        var authority = (Map<?, ?>) JsonDocuments.parse(Files.readString(authorityFile));
        var providers = (List<Map<String, Object>>) authority.get("declaredProviders");
        var entry = providers.stream().filter(p -> "sfx-api-run-trace-encode.v2".equals(p.get("providerProfileId")))
            .findFirst().orElseThrow();
        var encoder = DeclaredProviderOperation.resolveDeclaredProvider(entry, Map.of(), Map.of("sdaRoot", kernelRoot));
        var cases = (List<Map<String, Object>>) JsonDocuments.parse(Files.readString(referenceFile));

        for (var sample : cases) {
            var input = Map.of("events", sample.get("events"), "runId", "test-run",
                "firstCursor", 42L, "lastCursor", 78L, "recordCount", 2L);
            var expected = new LinkedHashMap<>(input);
            expected.remove("events");
            for (String field : List.of("nativeEvents", "content", "digest")) expected.put(field, sample.get(field));

            var actual = (Map<?, ?>) encoder.execute(input, null).outcomeValue();
            if (!expected.equals(actual)) throw new AssertionError(sample.get("name") + ": " + actual);
            byte[] bytes = Base64.getDecoder().decode((String) actual.get("content"));
            String digest = Base64.getEncoder().encodeToString(MessageDigest.getInstance("SHA-256").digest(bytes));
            if (!digest.equals(actual.get("digest"))) throw new AssertionError(sample.get("name") + ": digest");
        }
        System.out.println(cases.size() + " C# trace encoder references matched");
    }
}
