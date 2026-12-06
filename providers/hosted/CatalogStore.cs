using System.Text.Json;
using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

// Mechanical access to the host's catalog store (sfx-api-host-catalog-read.feature,
// sfx-api-host-catalog-write.feature). The binding names the operation, the store, where its
// arguments are in the input and where its result goes in a copy of the input. Nothing here
// decides what may be published, verified or activated: publish-host-capabilities declares that.
public static class CatalogStore
{
    static readonly HttpClient Http = new(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false })
        { Timeout = TimeSpan.FromSeconds(15) };

    static readonly JsonSerializerOptions Compact = new() { MaxDepth = 256 };

    internal static readonly string[] Reads = ["read-pointer", "read-documents", "read-lineage"];
    internal static readonly string[] Writes = ["write-documents", "write-pointer"];

    // A for-each body receives the fold's operation as its configuration; a port its binding's.
    internal static JsonObject? Configuration(GraphExecutionContext context) =>
        context.Configuration?["binding"]?["configuration"] as JsonObject
        ?? context.Configuration?["bodyConfiguration"] as JsonObject;

    // The write port: documents and the pointer, with the publisher credential its binding names.
    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, ct) =>
    {
        var configuration = Configuration(context) ?? throw new InvalidOperationException("HOST_CATALOG_CONFIGURATION_MISSING");
        var operation = (string?)configuration["operation"];
        if (operation is null || !Writes.Contains(operation)) throw new InvalidOperationException("HOST_CATALOG_OPERATION_INVALID");
        return new GraphProviderOutcome(await Run(configuration, input, ct));
    };

    internal static async Task<JsonNode?> Run(JsonObject configuration, JsonNode? input, CancellationToken ct)
    {
        var operation = (string)configuration["operation"]!;
        var access = new CatalogAccess(Http, (string)configuration["bucket"]!);
        var arguments = At(input, (string?)configuration["argumentsPath"]) as JsonObject ?? new JsonObject();
        JsonNode? result = operation switch
        {
            "read-pointer" => await ReadPointer(access.Reader(), ct),
            "read-documents" => await ReadDocuments(access.Reader(), arguments, ct),
            "read-lineage" => await ReadLineage(access.Reader(), arguments, ct),
            "write-documents" => await WriteDocuments(access, configuration, arguments, ct),
            "write-pointer" => await WritePointer(access, configuration, arguments, ct),
            _ => throw new InvalidOperationException("HOST_CATALOG_OPERATION_INVALID")
        };
        var resultPath = (string?)configuration["resultPath"];
        if (string.IsNullOrEmpty(resultPath)) return result;
        var carried = input is JsonObject source ? (JsonObject)source.DeepClone() : new JsonObject();
        carried[resultPath] = result;
        return carried;
    }

    static JsonNode? At(JsonNode? value, string? path)
    {
        if (string.IsNullOrEmpty(path)) return value;
        foreach (var part in path.Split('.'))
        {
            if (value is not JsonObject member || !member.TryGetPropertyValue(part, out value)) return null;
        }
        return value;
    }

    static Task<CatalogObjects> Writer(CatalogAccess access, JsonObject configuration, CancellationToken ct)
    {
        var config = JsonNode.Parse(File.ReadAllBytes("/opt/sfx/sfx-api.config.json"))!;
        var root = (string)config["languages"]!["python"]!["root"]!;
        return access.Writer(Path.GetFullPath(root, "/opt/sfx"), (string)configuration["publisherCredentialReference"]!, ct);
    }

    // {catalogDigest, objectGeneration}; a store with no pointer answers null and generation 0.
    static async Task<JsonNode> ReadPointer(CatalogObjects store, CancellationToken ct)
    {
        try
        {
            var (digest, generation) = await store.Active(ct);
            return new JsonObject { ["catalogDigest"] = digest, ["objectGeneration"] = generation };
        }
        catch (FileNotFoundException e) when (e.Message == "HOST_CATALOG_POINTER_MISSING")
        {
            return new JsonObject { ["catalogDigest"] = null, ["objectGeneration"] = 0 };
        }
    }

    static async Task<JsonObject> Document(CatalogObjects store, string? digest, JsonArray? members, CancellationToken ct)
    {
        var entry = new JsonObject { ["digest"] = digest };
        try
        {
            var (bytes, generation) = await store.Document(digest ?? "", ct);
            var document = JsonNode.Parse(bytes, documentOptions: new JsonDocumentOptions { MaxDepth = 256 })!.AsObject();
            if (members is not null)
            {
                var selected = new JsonObject();
                foreach (var name in members.Select(m => (string)m!))
                    if (document.TryGetPropertyValue(name, out var value)) selected[name] = value?.DeepClone();
                document = selected;
            }
            entry["objectGeneration"] = generation;
            entry["document"] = document;
        }
        catch (FileNotFoundException) { entry["failure"] = "HOST_CATALOG_DOCUMENT_MISSING"; }
        catch (InvalidDataException e) { entry["failure"] = e.Message; }
        return entry;
    }

    // One entry per digest, in order: the document (or the members named) or the failure the store answered.
    static async Task<JsonNode> ReadDocuments(CatalogObjects store, JsonObject arguments, CancellationToken ct)
    {
        var entries = new JsonArray();
        foreach (var digest in arguments["digests"]?.AsArray() ?? [])
            entries.Add(await Document(store, (string?)digest, arguments["members"] as JsonArray, ct));
        return entries;
    }

    // The catalogs from `from` back through each previousCatalogDigest, at most `limit` of them.
    static async Task<JsonNode> ReadLineage(CatalogObjects store, JsonObject arguments, CancellationToken ct)
    {
        var limit = (int?)arguments["limit"] ?? 0;
        var entries = new JsonArray();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        var digest = (string?)arguments["from"];
        var complete = false;
        while (true)
        {
            // Complete only when the walk reached a catalog that follows none.
            if (digest == null) { complete = true; break; }
            if (entries.Count >= limit || !seen.Add(digest)) break;
            var entry = await Document(store, digest, new JsonArray("contractId", "generation", "previousCatalogDigest"), ct);
            entries.Add(entry);
            if (entry["failure"] != null) break;
            digest = (string?)entry["document"]!["previousCatalogDigest"];
        }
        return new JsonObject { ["entries"] = entries, ["complete"] = complete };
    }

    // One entry per document: its digest, WRITTEN or EXISTING, and its object generation. No documents, no
    // credential opened.
    static async Task<JsonNode> WriteDocuments(CatalogAccess access, JsonObject configuration, JsonObject arguments,
        CancellationToken ct)
    {
        var entries = new JsonArray();
        CatalogObjects? store = null;
        foreach (var document in arguments["documents"]?.AsArray() ?? [])
        {
            store ??= await Writer(access, configuration, ct);
            var bytes = JsonSerializer.SerializeToUtf8Bytes(document, Compact);
            var (status, digest, generation) = await store.Store(bytes, ct);
            entries.Add(new JsonObject { ["digest"] = digest, ["status"] = status, ["objectGeneration"] = generation });
        }
        return entries;
    }

    // Moves the pointer on the condition its object generation is still the expected one. A null catalogDigest
    // writes nothing and answers null; a moved pointer answers HOST_CATALOG_CHANGED.
    static async Task<JsonNode?> WritePointer(CatalogAccess access, JsonObject configuration, JsonObject arguments,
        CancellationToken ct)
    {
        if ((string?)arguments["catalogDigest"] is not { } digest) return null;
        var expected = (long)arguments["expectedGeneration"]!;
        var writer = await Writer(access, configuration, ct);
        try
        {
            return new JsonObject { ["objectGeneration"] = await writer.Activate(digest, expected, ct) };
        }
        catch (InvalidOperationException e) when (e.Message == "HOST_CATALOG_CHANGED")
        {
            return new JsonObject { ["failure"] = e.Message };
        }
    }
}
