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

    // Only the overlap test arms this rendezvous, once per phase. A serial
    // scheduler cannot produce both distinct reads before the timeout.
    static readonly HashSet<string> Waiting = new();
    static TaskCompletionSource ready = new(TaskCreationOptions.RunContinuationsAsynchronously);
    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, ct) =>
    {
        var id = (string?)input?["carry"]?["input"]?["capabilityId"];
        var gate = Path.Combine(Root, "wait-for-both");
        if ((id is "stop-agent-turn" or "withdraw-agent-message") && File.Exists(gate))
        {
            Task wait;
            lock (Waiting)
            {
                wait = ready.Task;
                Waiting.Add(id);
                if (Waiting.Count == 2)
                {
                    File.Move(gate, Path.Combine(Root, "both-arrived"));
                    ready.SetResult();
                    ready = new(TaskCreationOptions.RunContinuationsAsynchronously);
                    Waiting.Clear();
                }
            }
            try { await wait.WaitAsync(TimeSpan.FromSeconds(10), ct); }
            catch
            {
                File.WriteAllText(Path.Combine(Root, "gate-failed"), id);
                throw;
            }
        }
        return new GraphProviderOutcome(await CatalogReadPort.Read(input!.AsObject(), Reader, Objects, ct));
    };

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
