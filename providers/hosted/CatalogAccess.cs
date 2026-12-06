using System.Diagnostics;
using System.Net.Http.Json;
using System.Text.Json;

namespace Sfx.HostedProviders;

// The binding supplies the store and credential reference. Neither is taken
// from the document or from the caller's operation arguments.
internal sealed class CatalogAccess(HttpClient http, string bucket)
{
    internal CatalogObjects Reader() => new(http, bucket, WorkloadToken);

    async Task<string> WorkloadToken(CancellationToken ct)
    {
        using var request = new HttpRequestMessage(HttpMethod.Get,
            "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token");
        request.Headers.Add("Metadata-Flavor", "Google");
        using var response = await http.SendAsync(request, ct);
        response.EnsureSuccessStatusCode();
        if (!response.Headers.TryGetValues("Metadata-Flavor", out var flavors) || !flavors.Contains("Google"))
            throw new InvalidDataException("HOST_CATALOG_IDENTITY_INVALID");
        var body = await response.Content.ReadFromJsonAsync<JsonElement>(ct);
        var token = body.GetProperty("access_token").GetString();
        if (string.IsNullOrWhiteSpace(token)) throw new InvalidDataException("HOST_CATALOG_IDENTITY_INVALID");
        return token;
    }

    internal async Task<CatalogObjects> Writer(string pythonRoot, string credentialReference, CancellationToken ct)
    {
        var start = new ProcessStartInfo("/usr/local/bin/python3") {
            WorkingDirectory = pythonRoot, UseShellExecute = false,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            ArgumentList = { "-I", "-S", "-B", "/opt/sfx/providers/hosted/catalog_publisher.py", credentialReference }
        };
        foreach (var name in start.Environment.Keys.ToArray())
            if (name is not ("HOME" or "PATH" or "DBUS_SESSION_BUS_ADDRESS" or "XDG_RUNTIME_DIR" or "LANG"))
                start.Environment.Remove(name);
        using var child = Process.Start(start) ?? throw new InvalidOperationException("HOST_CATALOG_PUBLISHER_UNAVAILABLE");
        child.StandardInput.Close();
        try
        {
            var output = child.StandardOutput.ReadToEndAsync(ct);
            var errors = child.StandardError.BaseStream.CopyToAsync(Stream.Null, ct);
            await child.WaitForExitAsync(ct);
            await errors;
            var token = await output;
            if (child.ExitCode != 0 || string.IsNullOrWhiteSpace(token))
                throw new InvalidOperationException("HOST_CATALOG_PUBLISHER_UNAVAILABLE");
            return new CatalogObjects(http, bucket, token);
        }
        finally
        {
            if (!child.HasExited) child.Kill(entireProcessTree: true);
        }
    }
}
