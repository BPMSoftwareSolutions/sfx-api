using System.Security.Cryptography;
using System.Text.Json.Nodes;

namespace Sfx.HostedProviders;

// A queued worker receives an opaque, single-use reference. The command and
// principal come from the HTTP admission, outside caller-controlled run input.
internal static class CatalogGrant
{
    static string DirectoryPath => Path.Combine(Environment.GetEnvironmentVariable("XDG_RUNTIME_DIR")
        ?? throw new InvalidOperationException("HOST_CATALOG_OPERATOR_REQUIRED"), "catalog-admissions");

    internal static bool Authorized(JsonObject policy, IReadOnlyList<string> chain, JsonObject request)
    {
        var principal = (string?)request["principalId"];
        var expected = (string?)policy["operatorPrincipalId"];
        if (string.IsNullOrEmpty(expected) || principal != expected || !OperatingSystem.IsLinux()) return false;
        if (!chain.SequenceEqual(policy["ingressChain"]!.AsArray().Select(item => (string)item!))) return false;
        return Environment.GetEnvironmentVariable("SFX_API_KERNEL_ROLE") == "kernel";
    }

    internal static string Record(JsonObject grant)
    {
        if (!OperatingSystem.IsLinux()) throw new PlatformNotSupportedException();
        Directory.CreateDirectory(DirectoryPath, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
        var reference = Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(32));
        using var stream = new FileStream(Path.Combine(DirectoryPath, reference), FileMode.CreateNew,
            FileAccess.Write, FileShare.None);
        System.Text.Json.JsonSerializer.Serialize(stream, grant);
        return reference;
    }

    internal static bool Admit(JsonObject policy, IReadOnlyList<string> chain, JsonObject request)
    {
        if (!Authorized(policy, chain, request)) return false;
        var admission = request["admission"]!.AsObject();
        var command = admission["input"];
        if (command is JsonValue text) command = JsonNode.Parse(text.GetValue<string>());
        if (command is not JsonObject) return false;
        var grant = new JsonObject {
            ["operatorPrincipalId"] = request["principalId"]!.DeepClone(), ["command"] = command.DeepClone(),
            ["capabilityId"] = admission["subject"]!.DeepClone()
        };
        var reference = Record(grant);
        admission["input"] = new JsonObject { ["admissionReference"] = reference };
        admission["inputType"] = "json";
        return true;
    }

    internal static JsonObject Refusal(string? reference, string principal)
    {
        if (reference is null || !System.Text.RegularExpressions.Regex.IsMatch(reference, @"\A[a-f0-9]{64}\z"))
            throw new InvalidDataException("RETIREMENT_UNPROVEN");
        var record = JsonNode.Parse(File.ReadAllBytes(Path.Combine(DirectoryPath, reference)))!.AsObject();
        if ((string?)record["operatorPrincipalId"] != principal || (string?)record["capabilityId"] != "refused-admission")
            throw new InvalidDataException("RETIREMENT_UNPROVEN");
        return record;
    }

    internal static JsonObject Take(string? reference, string capability, string? expected)
    {
        if (string.IsNullOrWhiteSpace(expected) || reference is null ||
            !System.Text.RegularExpressions.Regex.IsMatch(reference, @"\A[a-f0-9]{64}\z"))
            throw new UnauthorizedAccessException("HOST_CATALOG_OPERATOR_REQUIRED");
        var path = Path.Combine(DirectoryPath, reference);
        var claimed = path + "." + Guid.NewGuid().ToString("N");
        try { File.Move(path, claimed); }
        catch (FileNotFoundException) { throw new UnauthorizedAccessException("HOST_CATALOG_OPERATOR_REQUIRED"); }
        try
        {
            var grant = JsonNode.Parse(File.ReadAllBytes(claimed))!.AsObject();
            if ((string?)grant["operatorPrincipalId"] != expected || (string?)grant["capabilityId"] != capability)
                throw new UnauthorizedAccessException("HOST_CATALOG_OPERATOR_REQUIRED");
            return grant;
        }
        finally { File.Delete(claimed); }
    }
}
