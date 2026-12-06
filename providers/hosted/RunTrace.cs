using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

// Decodes a retained run trace (read-run-trace-chunks' answer) into its events, as data: each
// chunk's bytes are checked against the digest it was retained under, then decompressed. The
// declarations that read the events decide what they prove (verify-capability-evolution).
public static class RunTrace
{
    const long Limit = 8 * 1024 * 1024;

    public static GraphProvider Create(CarrierContext? carrier) => (input, context, ct) =>
    {
        var configuration = context.Configuration?["binding"]?["configuration"] as JsonObject ?? new JsonObject();
        var result = input is JsonObject source ? (JsonObject)source.DeepClone() : new JsonObject();
        var traces = At(input, (string?)configuration["argumentsPath"]) as JsonArray ?? [];
        var kinds = (configuration["kinds"] as JsonArray)?.Select(kind => (string?)kind).ToHashSet(StringComparer.Ordinal);
        result[(string?)configuration["resultPath"] ?? "decoded"] =
            new JsonArray(traces.Select(trace => Decode(trace, kinds)).ToArray());
        return ValueTask.FromResult(new GraphProviderOutcome(result));
    };

    static JsonNode? At(JsonNode? value, string? path)
    {
        if (string.IsNullOrEmpty(path)) return value;
        foreach (var part in path.Split('.'))
            if (value is not JsonObject member || !member.TryGetPropertyValue(part, out value)) return null;
        return value;
    }

    // {sequence, events, chunks, lastCursor} or {failure}: EVIDENCE_DIGEST_MISMATCH, EVIDENCE_CHUNK_TOO_LARGE or
    // EVIDENCE_UNREADABLE. sequence is every event's {cursor, eventId} in order; events are the events of the kinds the
    // binding names (every event when it names none); chunks is each chunk's declared {recordCount, firstCursor,
    // lastCursor} with the count it decoded.
    static JsonNode Decode(JsonNode? trace, HashSet<string?>? kinds)
    {
        var events = new JsonArray();
        var sequence = new JsonArray();
        var chunks = new JsonArray();
        try
        {
            foreach (var chunk in trace?["chunks"]?.AsArray() ?? [])
            {
                var bytes = Convert.FromBase64String((string)chunk!["content"]!);
                if (!string.Equals(Convert.ToHexStringLower(SHA256.HashData(bytes)), (string?)chunk["sha256"], StringComparison.Ordinal))
                    return new JsonObject { ["failure"] = "EVIDENCE_DIGEST_MISMATCH" };
                using var compressed = new MemoryStream(bytes);
                using var decoder = new BrotliStream(compressed, CompressionMode.Decompress);
                using var decoded = new MemoryStream();
                var buffer = new byte[8192];
                int count;
                while ((count = decoder.Read(buffer)) > 0)
                {
                    if (decoded.Length + count > Limit) return new JsonObject { ["failure"] = "EVIDENCE_CHUNK_TOO_LARGE" };
                    decoded.Write(buffer, 0, count);
                }
                var items = JsonNode.Parse(decoded.ToArray())!.AsArray();
                chunks.Add(new JsonObject { ["recordCount"] = chunk["recordCount"]?.DeepClone(),
                    ["firstCursor"] = chunk["firstCursor"]?.DeepClone(), ["lastCursor"] = chunk["lastCursor"]?.DeepClone(),
                    ["decodedCount"] = items.Count });
                foreach (var item in items)
                {
                    sequence.Add(new JsonObject { ["cursor"] = item?["cursor"]?.DeepClone(), ["eventId"] = item?["eventId"]?.DeepClone() });
                    if (kinds is null || kinds.Contains((string?)item?["kind"])) events.Add(item?.DeepClone());
                }
            }
        }
        catch (Exception error) when (error is FormatException or InvalidDataException or System.Text.Json.JsonException
            or InvalidOperationException or NullReferenceException)
        {
            return new JsonObject { ["failure"] = "EVIDENCE_UNREADABLE" };
        }
        return new JsonObject { ["sequence"] = sequence, ["events"] = events, ["chunks"] = chunks,
            ["lastCursor"] = trace?["lastCursor"]?.DeepClone() };
    }
}
