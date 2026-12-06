using System.Text.Json;
using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

// One publication belongs to one graph execution. The verified candidate and
// CAS precondition never come from the input to the final write operation.
public static class CatalogPublication
{
    static readonly HttpClient Http = new(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false })
        { Timeout = TimeSpan.FromSeconds(15) };

    public static GraphProvider Create(CarrierContext? carrier)
    {
        ArgumentNullException.ThrowIfNull(carrier);
        Publication? publication = null;
        return async (input, context, ct) =>
        {
            var binding = context.Configuration!["binding"]!["configuration"]!.AsObject();
            var step = (string)binding["operation"]!;
            if (step == "open")
            {
                if (publication != null || carrier.InvocationChain.Count != 1 ||
                    carrier.InvocationChain[0] != (string)binding["capabilityId"]!)
                    throw new UnauthorizedAccessException("HOST_CATALOG_OPERATOR_REQUIRED");
                var grant = CatalogGrant.Take((string?)input?["admissionReference"], carrier.InvocationChain[0],
                    (string?)binding["operatorPrincipalId"]);
                publication = new Publication(binding, grant, (string)input!["runId"]!);
                await publication.Open(ct);
            }
            else
            {
                if (publication == null) throw new UnauthorizedAccessException("HOST_CATALOG_OPERATOR_REQUIRED");
                switch (step)
                {
                    case "write-document": await publication.Publish(ct); break;
                    case "verify": await publication.Verify(ct); break;
                    case "write-pointer": await publication.Activate(ct); break;
                    default: throw new InvalidOperationException("HOST_CATALOG_OPERATION_INVALID");
                }
            }
            return new GraphProviderOutcome(publication.Receipt.DeepClone());
        };
    }

    sealed class Publication(JsonObject binding, JsonObject grant, string runId)
    {
        readonly CatalogAccess access = new(Http, (string)binding["bucket"]!);
        readonly JsonObject command = grant["command"]!.AsObject();
        readonly JsonArray writes = new();
        readonly JsonArray fixtures = new();
        readonly JsonArray failures = new();
        string? previous;
        long expected;
        string? verified;
        internal JsonObject Receipt { get; } = new() {
            ["contractId"] = "host-catalog-receipt.v1",
            ["runId"] = runId,
            ["operatorPrincipalId"] = grant["operatorPrincipalId"]!.DeepClone()
        };

        CatalogObjects? writerForPublication;

        async Task<CatalogObjects> Writer(CancellationToken ct)
        {
            if (writerForPublication != null) return writerForPublication;
            var config = JsonNode.Parse(File.ReadAllBytes("/opt/sfx/sfx-api.config.json"))!;
            var root = (string)config["languages"]!["python"]!["root"]!;
            writerForPublication = await access.Writer(Path.GetFullPath(root, "/opt/sfx"),
                (string)binding["publisherCredentialReference"]!, ct);
            return writerForPublication;
        }

        internal async Task Open(CancellationToken ct)
        {
            var action = (string?)command["operation"];
            if (action is not ("publish" or "activate" or "rollback" or "read"))
                throw new InvalidDataException("HOST_CATALOG_OPERATION_INVALID");
            try { (previous, expected) = await access.Reader().Active(ct); }
            catch (FileNotFoundException e) when (e.Message == "HOST_CATALOG_POINTER_MISSING") { }
            Receipt["operation"] = action;
            Receipt["previousCatalogDigest"] = previous;
            Receipt["pointerGenerationBefore"] = expected;
            Receipt["pointerGenerationAfter"] = expected;
            Receipt["writes"] = writes;
            Receipt["fixtures"] = fixtures;
            Receipt["failures"] = failures;
            Receipt["status"] = action == "read" ? "READ" : "PENDING";
        }

        async Task<string> Store(JsonNode value, CancellationToken ct)
        {
            var bytes = JsonSerializer.SerializeToUtf8Bytes(value, new JsonSerializerOptions { MaxDepth = 256 });
            var writer = await Writer(ct);
            var stored = await writer.Store(bytes, ct);
            writes.Add(new JsonObject { ["operation"] = "write-document", ["status"] = stored.Status,
                ["digest"] = stored.Digest, ["objectGeneration"] = stored.Generation });
            return stored.Digest;
        }

        async Task<JsonObject> Manifest(string digest, CancellationToken ct)
        {
            var result = await access.Reader().Document(digest, ct);
            return JsonNode.Parse(result.Bytes, documentOptions: new JsonDocumentOptions { MaxDepth = 256 })!.AsObject();
        }

        internal async Task Publish(CancellationToken ct)
        {
            if ((string?)command["operation"] != "publish") throw new InvalidOperationException();
            if (command.ContainsKey("previousCatalogDigest") && (string?)command["previousCatalogDigest"] != previous)
            {
                Fail("HOST_CATALOG_CHANGED");
                return;
            }
            var generation = previous == null ? 1 : checked((long)(await Manifest(previous, ct))["generation"]! + 1);
            var entries = new JsonArray();
            foreach (var item in command["capabilities"]!.AsArray())
            {
                var document = item!["document"]!.AsObject();
                entries.Add(new JsonObject {
                    ["capabilityId"] = document["capabilityId"]!.DeepClone(),
                    ["namespaceId"] = document["namespaceId"]!.DeepClone(),
                    ["documentDigest"] = await Store(document, ct),
                    ["fixtures"] = item["fixtures"]!.AsArray().DeepClone()
                });
            }
            var manifest = new JsonObject {
                ["contractId"] = "host-catalog.v1", ["generation"] = generation,
                ["previousCatalogDigest"] = previous, ["capabilities"] = entries,
                ["operations"] = command["operations"]!.AsArray().DeepClone()
            };
            Receipt["candidateDigest"] = await Store(manifest, ct);
            Receipt["generation"] = generation;
            Receipt["status"] = "PUBLISHED";
        }

        static async Task<JsonNode?> Invoke(string language, string id, JsonNode? input, string revision,
            JsonNode? crossings, CancellationToken ct)
        {
            var scope = DeliveryScope.Current ?? throw new InvalidOperationException("HOST_INVOCATION_NOT_STREAMED");
            var request = new JsonObject {
                ["object"] = "capability", ["verb"] = "invoke", ["subject"] = id,
                ["namespace"] = "sidefx:capabilities", ["inputType"] = "json", ["input"] = input?.DeepClone(),
                ["authorityRevision"] = revision, ["crossings"] = crossings?.DeepClone() ?? new JsonArray()
            };
            return await scope.Invoke(new JsonObject {
                ["language"] = language,
                ["envelope"] = new JsonObject { ["operation"] = "capability invoke", ["request"] = request }
            }, ct);
        }

        void Fail(string code, string? id = null)
        {
            failures.Add(new JsonObject { ["code"] = code, ["capabilityId"] = id });
            Receipt["status"] = "REFUSED";
        }

        internal async Task Verify(CancellationToken ct)
        {
            var action = (string?)command["operation"];
            if (action is not ("activate" or "rollback")) throw new InvalidOperationException();
            var digest = (string)command["candidateDigest"]!;
            var manifest = await Manifest(digest, ct);
            Receipt["candidateDigest"] = digest;
            Receipt["generation"] = manifest["generation"]!.DeepClone();
            if (action == "activate" && (string?)manifest["previousCatalogDigest"] != previous)
            {
                Fail("HOST_CATALOG_CHANGED");
                return;
            }
            if (action == "rollback")
            {
                var ancestor = previous;
                var visited = new HashSet<string>();
                while (ancestor != null && visited.Add(ancestor))
                {
                    ancestor = (string?)(await Manifest(ancestor, ct))["previousCatalogDigest"];
                    if (ancestor == digest) break;
                }
                if (ancestor != digest) { Fail("HOST_CATALOG_NOT_ANCESTOR"); return; }
            }
            var revision = (long)manifest["generation"]! + "@" + digest;
            var entries = manifest["capabilities"]!.AsArray();
            var reserved = binding["bootstrapCapabilities"]!.AsArray().Select(n => (string)n!).ToHashSet();
            foreach (var entry in entries)
            {
                var id = (string)entry!["capabilityId"]!;
                if (reserved.Contains(id)) Fail("HOST_CATALOG_SHADOWS_BOOTSTRAP", id);
                if ((string?)entry["namespaceId"] != "sidefx:capabilities") Fail("HOST_CATALOG_INVALID", id);
                try { await access.Reader().Document((string)entry["documentDigest"]!, ct); }
                catch (FileNotFoundException) { Fail("HOST_CATALOG_DOCUMENT_MISSING", id); }
            }
            if (failures.Count != 0) return;
            var snapshot = await CatalogReadPort.Pinned(binding, revision, ct);
            try
            {
                CatalogRoutes.Validate(binding["bootstrapOperations"]!.AsArray(), manifest["operations"]!.AsArray(),
                    snapshot.Capabilities.Keys.Select(key => key.Capability), binding["publicOperations"] as JsonArray);
            }
            catch (InvalidDataException error) { Fail(error.Message); return; }

            var plans = new Dictionary<string, JsonNode>();
            foreach (var entry in entries)
            {
                var id = (string)entry!["capabilityId"]!;
                var selection = new JsonObject { ["capabilityId"] = id, ["namespaceId"] = "sidefx:capabilities" };
                try
                {
                    var plan = await Invoke("csharp", "select-api-run-language", selection, revision, null, ct);
                    if (plan?["language"] == null)
                        Fail((string?)plan?["error"]?["code"] == "CAPABILITY_NOT_DECLARED"
                            ? "CAPABILITY_NOT_DECLARED" : "HOST_PROVIDER_NOT_INSTALLED", id);
                    else plans.Add(id, plan);
                }
                catch (InvalidOperationException error)
                {
                    Fail(error.Message.Contains("CAPABILITY_NOT_FOUND", StringComparison.Ordinal)
                        ? "CAPABILITY_NOT_DECLARED" : "HOST_PROVIDER_NOT_INSTALLED", id);
                }
            }
            if (failures.Count != 0) return;
            foreach (var entry in entries)
            {
                var id = (string)entry!["capabilityId"]!;
                var plan = plans[id];
                foreach (var fixture in entry["fixtures"]!.AsArray())
                {
                    var invocation = new JsonObject { ["executionTarget"] = id,
                        ["executionNamespace"] = "sidefx:capabilities", ["inputType"] = "json",
                        ["dispatchRequest"] = fixture!["input"]?.DeepClone() };
                    JsonNode? answer;
                    try
                    {
                        answer = await Invoke((string)plan["language"]!, "run-host-catalog-fixture",
                            invocation, revision, plan["crossings"], ct);
                    }
                    catch (InvalidOperationException)
                    {
                        fixtures.Add(new JsonObject { ["runId"] = runId, ["fixtureOrdinal"] = fixtures.Count + 1,
                            ["capabilityId"] = id, ["authorityRevision"] = revision,
                            ["passed"] = false, ["failure"] = "HOST_CATALOG_FIXTURE_FAILED" });
                        Fail("HOST_CATALOG_FIXTURE_FAILED", id);
                        continue;
                    }
                    var passed = fixture.AsObject().ContainsKey("expected") && JsonNode.DeepEquals(answer, fixture["expected"]);
                    fixtures.Add(new JsonObject { ["runId"] = runId, ["fixtureOrdinal"] = fixtures.Count + 1,
                        ["capabilityId"] = id, ["authorityRevision"] = revision,
                        ["outcome"] = answer?.DeepClone(), ["passed"] = passed });
                    if (!passed) Fail("HOST_CATALOG_FIXTURE_FAILED", id);
                }
            }
            if (failures.Count == 0)
            {
                verified = digest;
                Receipt["status"] = "VERIFIED";
            }
        }

        internal async Task Activate(CancellationToken ct)
        {
            if (verified == null || failures.Count != 0) return;
            var writer = await Writer(ct);
            try
            {
                var generation = await writer.Activate(verified, expected, ct);
                Receipt["pointerGenerationAfter"] = generation;
                Receipt["status"] = "ACTIVATED";
                writes.Add(new JsonObject { ["operation"] = "write-pointer", ["expectedGeneration"] = expected,
                    ["objectGeneration"] = generation, ["digest"] = verified });
                verified = null;
            }
            catch (InvalidOperationException e) when (e.Message == "HOST_CATALOG_CHANGED") { Fail(e.Message); }
        }
    }
}
