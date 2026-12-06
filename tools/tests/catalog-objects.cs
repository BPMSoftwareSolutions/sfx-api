using System.Net;
using Sfx.HostedProviders;

using System.Text.Json;

var handler = new Store();
using var http = new HttpClient(handler);
var objects = new CatalogObjects(http, "test", "fixture");
var ct = CancellationToken.None;
var bytes = "{ \"version\": 1 }"u8.ToArray();
var first = await objects.Store(bytes, ct);
var second = await objects.Store(bytes, ct);
if (first.Status != "WRITTEN" || second != ("EXISTING", first.Digest, first.Generation)) throw new Exception();
var generation = await objects.Activate(first.Digest, 0, ct);
if (await objects.Active(ct) != (first.Digest, generation)) throw new Exception();
try { await objects.Activate(first.Digest, 0, ct); throw new Exception(); }
catch (InvalidOperationException e) when (e.Message == "HOST_CATALOG_CHANGED") {}
generation = await objects.Activate(first.Digest, generation, ct);
var clock = new Clock();
var reader = new CatalogReader(TimeSpan.FromSeconds(10), TimeSpan.FromSeconds(60), clock);
async Task<string> Release(int version)
{
    var doc = await objects.Store(JsonSerializer.SerializeToUtf8Bytes(new {
        contractId = "sfx-api-host-capability.v1", namespaceId = "ns", capabilityId = "preview", version
    }), ct);
    return (await objects.Store(JsonSerializer.SerializeToUtf8Bytes(new {
        contractId = "host-catalog.v1", generation = version,
        capabilities = new[] { new { namespaceId = "ns", capabilityId = "preview", documentDigest = doc.Digest } }
    }), ct)).Digest;
}
var one = await Release(1);
var two = await Release(2);
generation = await objects.Activate(one, generation, ct);
var before = handler.Reads;
var admissions = await Task.WhenAll(Enumerable.Range(0, 10).Select(_ => reader.Current(objects, ct)));
if (handler.Reads != before + 3 || admissions.Any(x => x.Snapshot.Generation != 1)) throw new Exception();
generation = await objects.Activate(two, generation, ct);
if ((await reader.Current(objects, ct)).Snapshot.Generation != 1) throw new Exception();
clock.Seconds += 10;
var admitted = await reader.Current(objects, ct);
if (admitted.Snapshot.Generation != 2) throw new Exception();
await objects.Activate(one, generation, ct);
clock.Seconds += 10;
before = handler.Reads;
if ((await reader.Current(objects, ct)).Snapshot.Generation != 1 || handler.Reads != before + 1) throw new Exception();
handler.Offline = true;
clock.Seconds += 59;
if ((await reader.Current(objects, ct)).Snapshot.Generation != 1) throw new Exception();
clock.Seconds++;
try { await reader.Current(objects, ct); throw new Exception(); }
catch (InvalidOperationException e) when (e.Message == "HOST_CATALOG_STALE") {}
var queued = await reader.Pinned(objects, admitted.Snapshot.Manifest.Digest, admitted.Snapshot.Generation, ct);
if (queued.Capabilities[("ns", "preview")] != admitted.Snapshot.Capabilities[("ns", "preview")]) throw new Exception();
try { await reader.Pinned(objects, two, 1, ct); throw new Exception(); }
catch (InvalidDataException e) when (e.Message == "HOST_CATALOG_GENERATION_INVALID") {}
handler.Offline = false;
Console.WriteLine("Refresh, warm rollback, staleness and queued snapshot isolation passed.");
Store.Corrupt = true;
try { await objects.Store(bytes, ct); throw new Exception(); }
catch (InvalidDataException e) when (e.Message == "HOST_CATALOG_DOCUMENT_CORRUPT") {}
Console.WriteLine("Immutable write, verified reuse, pointer read, conditional activation and corruption refusal passed.");

sealed class Clock : TimeProvider
{
    internal long Seconds;
    public override long TimestampFrequency => 1;
    public override long GetTimestamp() => Seconds;
}

sealed class Store : HttpMessageHandler
{
    internal int Reads;
    internal bool Offline;
    internal static bool Corrupt;
    readonly Dictionary<string,(byte[] Bytes,long Generation)> rows = new();
    long next;
    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
    {
        var uri = request.RequestUri!;
        if (uri.Host != "storage.googleapis.com" || request.Headers.Authorization?.Parameter != "fixture") throw new Exception();
        if (request.Method == HttpMethod.Get)
        {
            Reads++;
            if (Offline) return new HttpResponseMessage(HttpStatusCode.ServiceUnavailable);
            var row = rows[Uri.UnescapeDataString(uri.Segments.Last())];
            var result = new HttpResponseMessage(HttpStatusCode.OK) {
                Content = new ByteArrayContent(Corrupt ? "{}"u8.ToArray() : row.Bytes)
            };
            result.Headers.Add("x-goog-generation", row.Generation.ToString());
            return result;
        }
        var query = System.Web.HttpUtility.ParseQueryString(uri.Query);
        var key = query["name"]!;
        if (long.Parse(query["ifGenerationMatch"]!) != rows.GetValueOrDefault(key).Generation)
            return new HttpResponseMessage(HttpStatusCode.PreconditionFailed);
        rows[key] = (await request.Content!.ReadAsByteArrayAsync(ct), ++next);
        return new HttpResponseMessage(HttpStatusCode.OK) {
            Content = new StringContent("{\"generation\":\"" + next + "\"}")
        };
    }
}
