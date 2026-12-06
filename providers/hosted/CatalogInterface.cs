using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

// The active catalog's interface operations, read under the delivery's catalog revision, as data.
// serve-api-request declares which of them join the interface (serve-api-request.feature).
public static class CatalogInterface
{
    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, ct) =>
    {
        ArgumentNullException.ThrowIfNull(carrier);
        var result = input!.DeepClone().AsObject();
        var catalog = new JsonObject { ["revision"] = carrier.DataAccess.AuthorityRevision };
        if (carrier.DataAccess.AuthorityRevision is string revision && revision != "bootstrap")
        {
            var binding = context.Configuration!["binding"]!["configuration"]!;
            try
            {
                var snapshot = await CatalogReadPort.Pinned(binding, revision, ct);
                var manifest = JsonNode.Parse(snapshot.Manifest.Text)!;
                catalog["operations"] = manifest["operations"]?.DeepClone() ?? new JsonArray();
                catalog["capabilities"] = new JsonArray(snapshot.Capabilities.Keys
                    .Select(key => (JsonNode?)JsonValue.Create(key.Capability)).ToArray());
            }
            catch (Exception error) when (error is InvalidDataException or InvalidOperationException
                or System.Text.Json.JsonException or IOException or HttpRequestException)
            {
                catalog["error"] = error.Message;
            }
        }
        result["catalog"] = catalog;
        return new GraphProviderOutcome(result);
    };
}
