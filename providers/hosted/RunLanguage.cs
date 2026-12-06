using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Consumer;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

public static class RunLanguage
{
    // Selection uses the same carrier and compile-only read as the kernel's
    // provider-requirements port. It never executes the candidate capability.
    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, token) =>
    {
        ArgumentNullException.ThrowIfNull(carrier);
        var admission = input?["admission"] as JsonObject;
        var id = (admission?["subject"] ?? input?["capabilityId"])?.GetValue<string>();
        if (string.IsNullOrWhiteSpace(id))
            return new GraphProviderOutcome(Refusal("ADMISSION_INVALID", null));
        var selection = new JsonObject { ["capabilityId"] = id,
            ["namespaceId"] = (admission?["namespace"] ?? input?["namespaceId"])?.DeepClone() ?? "sidefx:capabilities" };
        var config = context.Configuration?["binding"]?["configuration"]?.AsObject()
            ?? throw new InvalidOperationException("LANGUAGE_CONFIGURATION_MISSING");
        var estate = await DeliveryRead.ReadExecutionDeliveryAsync(carrier.DataAccess, token);
        var target = carrier.DeliveryTarget ?? estate["defaultTarget"]?.GetValue<string>();
        var scope = selection.DeepClone().AsObject();
        if (target != null) scope["target"] = target;
        AuthorityBundle bundle;
        try
        {
            bundle = await AuthorityRead.ReadAuthorityAsync(carrier.DataAccess, scope, retainObjects: false,
                documents: false, mechanics: carrier.Mechanics, cancellationToken: token);
        }
        catch (InvalidOperationException error) when (error.Message == "CAPABILITY_NOT_FOUND")
        {
            if (carrier.DataAccess.AuthorityRevision == "bootstrap")
                return new GraphProviderOutcome(Refusal("HOST_CATALOG_STALE", id));
            var refusal = Refusal("CAPABILITY_NOT_DECLARED", id);
            refusal["error"]!["namespaceId"] = selection["namespaceId"]!.DeepClone();
            if (admission != null && config["operatorAdmission"] is JsonObject policy &&
                CatalogGrant.Authorized(policy, carrier.InvocationChain, input!.AsObject()))
                refusal["error"]!["refusalReference"] = CatalogGrant.Record(new JsonObject {
                    ["operatorPrincipalId"] = input["principalId"]!.DeepClone(),
                    ["capabilityId"] = "refused-admission", ["subject"] = id,
                    ["authorityRevision"] = carrier.DataAccess.AuthorityRevision,
                    ["at"] = DateTimeOffset.UtcNow.ToString("O"), ["code"] = "CAPABILITY_NOT_DECLARED"
                });
            return new GraphProviderOutcome(refusal);
        }
        if (bundle.Closure["recordsets"]?[0] is not JsonArray closure)
            throw new InvalidOperationException("CAPABILITY_CLOSURE_UNAVAILABLE");
        var ids = new[] { id }.Concat(closure.Select(row => (string?)row?["owning_capability_id"])
            .OfType<string>()).Distinct(StringComparer.Ordinal);
        var requirements = new List<JsonObject>();
        foreach (var capability in ids)
        {
            selection["capabilityId"] = capability;
            requirements.Add(await ProviderRequirementsProvider.RequirementsAsync(carrier, selection, token));
        }
        var plan = Select(requirements, config);
        if (plan["language"] != null && admission != null)
        {
            var request = input!.DeepClone();
            var supplied = admission["input"];
            if (supplied is JsonValue value && value.TryGetValue<string>(out var text))
            {
                try { supplied = JsonNode.Parse(text); }
                catch (System.Text.Json.JsonException) { supplied = value; }
            }
            request["admission"]!["inputDigest"] = CanonicalDocumentDigest.Sha256(supplied ?? new JsonObject());
            // Only the delivery can supply the pin, including on a caller-crafted admission.
            request["admission"]!.AsObject().Remove("authorityRevision");
            if (carrier.DataAccess.AuthorityRevision is string revision)
                request["admission"]!["authorityRevision"] = revision;
            if (config["operatorAdmission"] is JsonObject policy &&
                policy["capabilities"]!.AsArray().Any(item => (string?)item == id) &&
                !CatalogGrant.Admit(policy, carrier.InvocationChain, request.AsObject()))
                return new GraphProviderOutcome(Refusal("HOST_CATALOG_OPERATOR_REQUIRED", id));
            request["admission"]!["language"] = plan["language"]!.DeepClone();
            request["admission"]!["crossings"] = plan["crossings"]!.DeepClone();
            plan["registration"] = request;
        }
        return new GraphProviderOutcome(plan);
    };

    private static JsonObject Refusal(string code, string? capability, JsonArray? providers = null) => new()
    {
        ["error"] = new JsonObject { ["code"] = code, ["capabilityId"] = capability, ["providers"] = providers }
    };

    public static JsonObject Select(IReadOnlyList<JsonObject> requirements, JsonObject config)
    {
        var preference = config["preference"]!.AsArray().Select(n => (string)n!).ToArray();
        var host = config["providerLanguages"]!.AsObject();
        var routes = new List<(string Capability, string Language)>();
        var crosses = false;
        foreach (var cap in requirements)
        {
            var id = (string)cap["capabilityId"]!;
            var providers = new JsonArray();
            var eligible = preference.ToHashSet(StringComparer.Ordinal);
            var missing = false;
            foreach (var provider in cap["providers"]!.AsArray())
            {
                var profile = (string)provider!["providerProfileId"]!;
                var installed = host[profile] as JsonArray;
                if (installed == null && (bool)provider["kernelProvided"]!) continue;
                var languages = provider["languages"]!.AsArray().Concat(installed ?? new JsonArray())
                    .Select(n => (string)n!).Distinct(StringComparer.Ordinal).ToArray();
                providers.Add(new JsonObject { ["providerProfileId"] = profile,
                    ["languages"] = new JsonArray(languages.Select(s => (JsonNode?)JsonValue.Create(s)).ToArray()) });
                missing |= languages.Length == 0;
                eligible.IntersectWith(languages);
            }
            if (eligible.Count == 0)
                return Refusal(missing ? "PROVIDER_BINDING_DIVERGENCE" : "PROVIDER_LANGUAGE_UNAVAILABLE", id, providers);
            var root = routes.Count == 0 ? null : routes[0].Language;
            var language = root != null && eligible.Contains(root) ? root : preference.First(eligible.Contains);
            crosses |= root != null && root != language;
            routes.Add((id, language));
        }
        var crossings = new JsonArray();
        // Once a run crosses, an explicit route back to the entry language is
        // needed when a deeper invocation originates on the other side.
        if (crosses)
            foreach (var route in routes.Skip(1))
                crossings.Add(new JsonObject { ["capabilityId"] = route.Capability, ["language"] = route.Language });
        return new JsonObject { ["language"] = routes[0].Language, ["crossings"] = crossings };
    }
}
