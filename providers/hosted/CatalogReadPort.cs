using System.Collections.Concurrent;
using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

public static class CatalogReadPort
{
    static readonly HttpClient Http = new(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false })
        { Timeout = TimeSpan.FromSeconds(5) };
    static readonly ConcurrentDictionary<(string Bucket, int Refresh, int Stale), CatalogReader> Readers = new();

    // Bound at the declared-read port, it answers the router's reads. Bound with a declared
    // store operation (a publisher's read of the pointer, documents or lineage), it reads the store.
    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, ct) =>
    {
        var operation = CatalogStore.Configuration(context);
        if (operation?["operation"] is JsonValue declared)
        {
            if (!CatalogStore.Reads.Contains(declared.GetValue<string>()))
                throw new InvalidOperationException("HOST_CATALOG_OPERATION_INVALID");
            return new GraphProviderOutcome(await CatalogStore.Run(operation, input, ct));
        }
        var binding = context.Configuration?["binding"]?["configuration"]
            ?? throw new InvalidOperationException("HOST_CATALOG_CONFIGURATION_MISSING");
        var (reader, store) = Source(binding);
        return new GraphProviderOutcome(await Read(input!.AsObject(), reader, store, ct));
    };

    static (CatalogReader, CatalogObjects) Source(JsonNode binding)
    {
        var bucket = binding["bucket"]!.GetValue<string>();
        var refresh = binding["refreshSeconds"]!.GetValue<int>();
        var stale = binding["staleSeconds"]!.GetValue<int>();
        var reader = Readers.GetOrAdd((bucket, refresh, stale), key =>
            new CatalogReader(TimeSpan.FromSeconds(key.Refresh), TimeSpan.FromSeconds(key.Stale)));
        var store = new CatalogAccess(Http, bucket).Reader();
        return (reader, store);
    }

    internal static async Task<JsonObject> Manifest(JsonNode binding, string digest, CancellationToken ct)
    {
        var (_, store) = Source(binding);
        var document = await store.Document(digest, ct);
        return JsonNode.Parse(document.Bytes)!.AsObject();
    }

    internal static Task<CatalogSnapshot> Pinned(JsonNode binding, string revision, CancellationToken ct)
    {
        var (reader, store) = Source(binding);
        return Pinned(reader, store, revision, ct);
    }

    static Task<CatalogSnapshot> Pinned(CatalogReader reader, CatalogObjects store, string revision, CancellationToken ct)
    {
        var parts = revision.Split('@');
        if (parts.Length != 2 || !long.TryParse(parts[0], out var generation))
            throw new InvalidDataException("HOST_CATALOG_GENERATION_INVALID");
        return reader.Pinned(store, parts[1], generation, ct);
    }

    internal static async Task<JsonObject> Read(JsonObject input, CatalogReader reader, CatalogObjects store,
        CancellationToken ct)
    {
        var result = (JsonObject)input.DeepClone();
        var request = input["carry"]!;
        var selection = request["input"] as JsonObject;
        var requested = (string?)request["authorityRevision"];
        if ((string?)request["readId"] == "host-catalog-revision")
            requested = (string?)selection?["authorityRevision"];

        CatalogSnapshot snapshot;
        if (requested == "bootstrap")
        {
            result["revision"] = requested;
            return result;
        }
        if (requested is null)
        {
            try
            {
                var active = await reader.Current(store, ct);
                snapshot = active.Snapshot;
                result["pointerGeneration"] = active.PointerGeneration;
            }
            catch (Exception error) when (!ct.IsCancellationRequested &&
                error is IOException or InvalidDataException or InvalidOperationException or HttpRequestException
                    or System.Text.Json.JsonException or KeyNotFoundException or OperationCanceledException)
            {
                // Keep recovery reachable. The declared router decides which reads
                // are available while a published snapshot cannot be established.
                result["revision"] = "bootstrap";
                result["catalogError"] = "HOST_CATALOG_STALE";
                return result;
            }
        }
        else
        {
            snapshot = await Pinned(reader, store, requested, ct);
        }

        var bootstrap = JsonNode.Parse(input["text"]!.GetValue<string>())!["capabilities"]!.AsArray();
        var reserved = bootstrap.Select(row => (string)row!["capabilityId"]!).ToHashSet(StringComparer.Ordinal);
        if (snapshot.Capabilities.Keys.Any(key => reserved.Contains(key.Capability)))
        {
            if (requested != null) throw new InvalidDataException("HOST_CATALOG_SHADOWS_BOOTSTRAP");
            result["revision"] = "bootstrap";
            result["catalogError"] = "HOST_CATALOG_SHADOWS_BOOTSTRAP";
            return result;
        }
        result["revision"] = $"{snapshot.Generation}@{snapshot.Manifest.Digest}";
        var id = (string?)selection?["capabilityId"];
        var ns = (string?)selection?["namespaceId"] ?? "sidefx:capabilities";
        if (id != null && snapshot.Capabilities.TryGetValue((ns, id), out var document))
        {
            result["publishedText"] = document.Text;
            result["documentDigest"] = document.Digest;
            result["documentGeneration"] = document.ObjectGeneration;
        }
        return result;
    }
}
