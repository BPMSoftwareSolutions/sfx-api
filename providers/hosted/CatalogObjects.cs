using System.Net;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text.Json;

namespace Sfx.HostedProviders;

// One instance per provider call. The caller owns the credential and deadline.
internal sealed class CatalogObjects(HttpClient http, string bucket, Func<CancellationToken, Task<string>> token)
{
    internal CatalogObjects(HttpClient http, string bucket, string bearer)
        : this(http, bucket, _ => Task.FromResult(bearer)) {}
    internal static string Digest(byte[] bytes) => "sha256:" + Convert.ToHexStringLower(SHA256.HashData(bytes));

    static string Name(string digest)
    {
        if (!System.Text.RegularExpressions.Regex.IsMatch(digest, @"\Asha256:[0-9a-f]{64}\z"))
            throw new InvalidDataException("HOST_CATALOG_DIGEST_INVALID");
        return "documents/sha256/" + digest[7..] + ".json";
    }

    async Task<HttpResponseMessage> Send(string name, byte[]? bytes, long generation, CancellationToken ct)
    {
        var path = "storage/v1/b/" + Uri.EscapeDataString(bucket) + "/o";
        var key = Uri.EscapeDataString(name);
        var url = bytes is null ? path + "/" + key + "?alt=media"
            : $"upload/{path}?uploadType=media&name={key}&ifGenerationMatch={generation}&fields=generation";
        using var request = new HttpRequestMessage(bytes is null ? HttpMethod.Get : HttpMethod.Post,
            "https://storage.googleapis.com/" + url);
        request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", await token(ct));
        request.Headers.CacheControl = new CacheControlHeaderValue { NoCache = true };
        if (bytes is not null)
        {
            request.Content = new ByteArrayContent(bytes);
            request.Content.Headers.ContentType = new MediaTypeHeaderValue("application/json");
        }
        return await http.SendAsync(request, ct);
    }

    static long Generation(string? value) => long.TryParse(value, out var n) && n > 0
        ? n : throw new InvalidDataException("HOST_CATALOG_GENERATION_INVALID");

    static async Task<long> Written(HttpResponseMessage response, CancellationToken ct)
    {
        response.EnsureSuccessStatusCode();
        using var result = JsonDocument.Parse(await response.Content.ReadAsByteArrayAsync(ct));
        return Generation(result.RootElement.GetProperty("generation").GetString());
    }

    async Task<(byte[] Bytes, long Generation)> Read(string name, CancellationToken ct)
    {
        using var response = await Send(name, null, 0, ct);
        if (response.StatusCode == HttpStatusCode.NotFound)
            throw new FileNotFoundException(name == "active.json"
                ? "HOST_CATALOG_POINTER_MISSING" : "HOST_CATALOG_DOCUMENT_MISSING");
        response.EnsureSuccessStatusCode();
        var bytes = await response.Content.ReadAsByteArrayAsync(ct);
        if (!response.Headers.TryGetValues("x-goog-generation", out var generations))
            throw new InvalidDataException("HOST_CATALOG_GENERATION_INVALID");
        return (bytes, Generation(generations.Single()));
    }

    static JsonElement Parse(byte[] bytes)
    {
        try
        {
            using var document = JsonDocument.Parse(bytes, new JsonDocumentOptions {
                AllowDuplicateProperties = false, MaxDepth = 256
            });
            if (document.RootElement.ValueKind == JsonValueKind.Object)
                return document.RootElement.Clone();
        }
        catch (JsonException)
        {
            throw new InvalidDataException("HOST_CATALOG_DOCUMENT_CORRUPT");
        }
        throw new InvalidDataException("HOST_CATALOG_DOCUMENT_CORRUPT");
    }

    internal async Task<(byte[] Bytes, long Generation)> Document(string digest, CancellationToken ct)
    {
        var result = await Read(Name(digest), ct);
        if (Digest(result.Bytes) != digest) throw new InvalidDataException("HOST_CATALOG_DOCUMENT_CORRUPT");
        Parse(result.Bytes);
        return result;
    }

    internal async Task<(string Status, string Digest, long Generation)> Store(byte[] bytes, CancellationToken ct)
    {
        Parse(bytes);
        var digest = Digest(bytes);
        using var response = await Send(Name(digest), bytes, 0, ct);
        // An identity with create but no delete permission can receive 403 on
        // an existing object. Only verified bytes can establish idempotence.
        if (response.StatusCode == HttpStatusCode.Forbidden)
        {
            try
            {
                var held = await Document(digest, ct);
                return ("EXISTING", digest, held.Generation);
            }
            catch (FileNotFoundException) { response.EnsureSuccessStatusCode(); }
        }
        if (response.StatusCode != HttpStatusCode.PreconditionFailed)
            return ("WRITTEN", digest, await Written(response, ct));
        var existing = await Document(digest, ct);
        return ("EXISTING", digest, existing.Generation);
    }

    internal async Task<(string Digest, long Generation)> Active(CancellationToken ct)
    {
        var result = await Read("active.json", ct);
        var pointer = Parse(result.Bytes);
        var digest = pointer.GetProperty("catalogDigest").GetString() ?? "";
        Name(digest);
        return (digest, result.Generation);
    }

    internal async Task<long> Activate(string digest, long expectedGeneration, CancellationToken ct)
    {
        Name(digest);
        ArgumentOutOfRangeException.ThrowIfNegative(expectedGeneration);
        var bytes = JsonSerializer.SerializeToUtf8Bytes(new { catalogDigest = digest });
        using var response = await Send("active.json", bytes, expectedGeneration, ct);
        if (response.StatusCode == HttpStatusCode.PreconditionFailed)
            throw new InvalidOperationException("HOST_CATALOG_CHANGED");
        return await Written(response, ct);
    }
}
