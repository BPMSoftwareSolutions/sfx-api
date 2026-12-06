using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

// Facts about the delivery and the host it runs on, as data: the invocation chain and catalog
// revision of the delivery and, when the binding asks for them, the image digest the deployer
// recorded, the host files digest and the bootstrap pin. The declarations that read them decide
// what they allow (publish-host-capabilities, verify-capability-evolution).
public static class HostFacts
{
    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, ct) =>
    {
        ArgumentNullException.ThrowIfNull(carrier);
        var configuration = context.Configuration?["binding"]?["configuration"] as JsonObject ?? new JsonObject();
        var facts = new JsonObject {
            ["invocationChain"] = new JsonArray(carrier.InvocationChain.Select(id => (JsonNode?)JsonValue.Create(id)).ToArray()),
            ["authorityRevision"] = carrier.DataAccess.AuthorityRevision
        };
        if ((bool?)configuration["host"] == true)
        {
            facts["imageDigest"] = Environment.GetEnvironmentVariable("SFX_API_IMAGE_DIGEST");
            facts["hostFilesDigest"] = await HostFilesDigest(ct);
            facts["bootstrapPin"] = "sha256-base64:" + Convert.ToBase64String(SHA256.HashData(
                await File.ReadAllBytesAsync("/opt/sfx/authorities/host-bundle/manifest.json", ct)));
        }
        var result = input is JsonObject source ? (JsonObject)source.DeepClone() : new JsonObject();
        result[(string?)configuration["resultPath"] ?? "facts"] = facts;
        return new GraphProviderOutcome(result);
    };

    static async Task<string> HostFilesDigest(CancellationToken ct)
    {
        var start = new ProcessStartInfo("/usr/local/bin/python3") {
            UseShellExecute = false, RedirectStandardOutput = true,
            ArgumentList = { "-I", "-S", "-B", "-c",
                "import runpy; print(runpy.run_path('/opt/sfx/host/host_files.py')['host_files_digest']('/opt/sfx'))" }
        };
        using var process = Process.Start(start)!;
        var value = await process.StandardOutput.ReadToEndAsync(ct);
        await process.WaitForExitAsync(ct);
        if (process.ExitCode != 0) throw new InvalidDataException("HOST_FILES_UNAVAILABLE");
        return value.Trim();
    }
}
