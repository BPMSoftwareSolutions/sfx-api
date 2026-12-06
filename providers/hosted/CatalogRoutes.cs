using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

internal static class CatalogRoutes
{
    static readonly Regex Parameter = new(@"^\{([a-zA-Z][a-zA-Z0-9_]*)\}$");

    static bool Overlap(string left, string right)
    {
        var a = left.Split('/');
        var b = right.Split('/');
        return a.Length == b.Length && a.Zip(b).All(pair =>
            Parameter.IsMatch(pair.First) || Parameter.IsMatch(pair.Second) ||
            string.Equals(pair.First, pair.Second, StringComparison.OrdinalIgnoreCase));
    }

    internal static JsonArray Validate(JsonArray reserved, JsonArray operations, IEnumerable<string> capabilities,
        JsonArray? publicOperations = null)
    {
        var names = capabilities.ToHashSet(StringComparer.Ordinal);
        var accepted = new JsonArray();
        foreach (var item in operations)
        {
            var operation = (JsonObject)item!.DeepClone();
            var id = (string?)operation["operationId"];
            var method = (string?)operation["method"];
            var path = (string?)operation["path"];
            if (string.IsNullOrWhiteSpace(id) || method is not ("GET" or "POST" or "PUT" or "PATCH" or "DELETE")
                || path is null || !path.StartsWith('/') || operation["resolves"]?["kind"]?.GetValue<string>() != "capability"
                || !names.Contains((string?)operation["resolves"]?["capabilityId"] ?? "")
                || operation["callers"] is not JsonArray { Count: > 0 } callers
                || callers.Any(c => (string?)c is not ("user" or "machine" or "anonymous"))
                || (callers.Any(c => (string?)c == "anonymous") &&
                    publicOperations?.Any(allowed => JsonNode.DeepEquals(allowed, operation)) != true))
                throw new InvalidDataException("HOST_CATALOG_OPERATION_INVALID");
            bool Conflicts(JsonNode? other) => (string?)other!["operationId"] == id ||
                ((string?)other["method"] == method && Overlap(path, (string)other["path"]!));
            if (reserved.Any(Conflicts)) throw new InvalidDataException("HOST_CATALOG_SHADOWS_BOOTSTRAP");
            if (accepted.Any(Conflicts)) throw new InvalidDataException("HOST_CATALOG_OPERATION_INVALID");
            var segments = new JsonObject();
            var parameters = new HashSet<string>(StringComparer.Ordinal);
            foreach (var part in ("/sfx/v1" + path).Split('/'))
            {
                var match = Parameter.Match(part);
                if (match.Success)
                {
                    var name = match.Groups[1].Value;
                    if (!parameters.Add(name)) throw new InvalidDataException("HOST_CATALOG_OPERATION_INVALID");
                    segments[segments.Count.ToString()] = new JsonObject { ["param"] = name };
                }
                else
                {
                    if (segments.Count > 0 && (!Regex.IsMatch(part, @"\A[A-Za-z0-9._~-]+\z") || part is "." or ".."))
                        throw new InvalidDataException("HOST_CATALOG_OPERATION_INVALID");
                    segments[segments.Count.ToString()] = part;
                }
            }
            operation["segments"] = segments;
            accepted.Add(operation);
        }
        return accepted;
    }
}

public static class CatalogInterface
{
    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, ct) =>
    {
        ArgumentNullException.ThrowIfNull(carrier);
        var result = input!.DeepClone().AsObject();
        var reserved = result["result"]!["value"]!["interface"]!["operations"]!.AsArray();
        var operations = new JsonArray();
        if (carrier.DataAccess.AuthorityRevision is string revision && revision != "bootstrap")
        {
            var binding = context.Configuration!["binding"]!["configuration"]!;
            var snapshot = await CatalogReadPort.Pinned(binding, revision, ct);
            try
            {
                var manifest = JsonNode.Parse(snapshot.Manifest.Text)!;
                operations = CatalogRoutes.Validate(reserved, manifest["operations"]!.AsArray(),
                    snapshot.Capabilities.Keys.Select(key => key.Capability), binding["publicOperations"] as JsonArray);
            }
            catch (Exception error) when (error is InvalidDataException or InvalidOperationException
                or System.Text.Json.JsonException or InvalidCastException)
            {
                // A catalog from an earlier image may collide with a new bootstrap route.
                // Keep the operator's recovery path available as a complete interface.
                result["catalogError"] = "HOST_CATALOG_OPERATION_INVALID";
            }
        }
        result["publishedOperations"] = operations;
        return new GraphProviderOutcome(result);
    };
}
