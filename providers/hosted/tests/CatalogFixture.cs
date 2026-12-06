using System.Net;
using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;
using Sfx.HostedProviders;

// Only the Cloud Storage transport and clock are fixtures. The declared router,
// digest checks, pointer refresh, compiler and invocation all run normally.
public sealed class CatalogFixture : HttpMessageHandler
{
    sealed class Clock : TimeProvider
    {
        public override long TimestampFrequency => 1;
        public override long GetTimestamp() => long.Parse(File.ReadAllText(Path.Combine(Root, "seconds")));
    }

    static string Root => Environment.GetEnvironmentVariable("SFX_TEST_CATALOG")!;
    static readonly CatalogReader Reader = new(TimeSpan.FromSeconds(10), TimeSpan.FromSeconds(60), new Clock());
    static readonly CatalogObjects Objects = new(new HttpClient(new CatalogFixture()), "fixture", "fixture");

    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, ct) =>
        new GraphProviderOutcome(await CatalogReadPort.Read(input!.AsObject(), Reader, Objects, ct));

    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
    {
        if (request.Method != HttpMethod.Get) throw new InvalidOperationException();
        var name = Uri.UnescapeDataString(request.RequestUri!.Segments.Last());
        var path = Path.Combine(Root, name);
        if (!File.Exists(path)) return new HttpResponseMessage(HttpStatusCode.NotFound);
        var result = new HttpResponseMessage(HttpStatusCode.OK) {
            Content = new ByteArrayContent(await File.ReadAllBytesAsync(path, ct))
        };
        result.Headers.Add("x-goog-generation", "1");
        return result;
    }
}
