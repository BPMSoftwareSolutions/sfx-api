using System.Text.Json.Nodes;
using ScenarioKernel.Bootstrap;

// Local component acceptance substitutes the pinned read rowsets. Compilation,
// provider resolution and execution still go through SDA's normal in-session invocation.
internal static class LocalReadSession
{
    sealed class Observation : IObservationChannel
    {
        public bool Record(JsonObject value) { Frame(value); return true; }
        public void Frame(JsonObject value) => Console.Error.WriteLine("SFX_OBSERVATION " + value.ToJsonString());
    }

    public static async Task Run(string root, string rowsFile, string providerAuthority)
    {
        var fixture = JsonNode.Parse(File.ReadAllText(rowsFile))!;
        var boot = new KernelBootConfiguration(root, "DB_CONNECTION_STRING",
            new CredentialVaultConfiguration("", 8192, "linux-secret-service-credential-store-provider"),
            1000, 30000, ProviderAuthorityPath: providerAuthority);
        Task<DataAccess> Open() => DataAccess.CreateAsync(new DataAccessQuery((statement, input, _) =>
        {
            var id = input?["capabilityId"]?.GetValue<string>() ?? "";
            var result = fixture["reads"]![statement]?[id] ?? fixture["reads"]![statement]?[""];
            return Task.FromResult<JsonNode?>(result?.DeepClone() ?? throw new InvalidDataException(statement + ":" + id));
        }), fixture["ground"]!.AsObject(), declaredRead: DeclaredReadPort.Resolve(boot));
        var session = new ReadQuerySession(null!, null!, new JsonObject(), queryRowLimit: 1000);
        while (Console.ReadLine() is { } line)
        {
            var envelope = JsonNode.Parse(line)!.AsObject();
            var observation = DeliveryObservation.Admit(envelope, false, new Observation());
            observation.Open();
            var access = await Open();
            try
            {
                var request = envelope["request"]!.AsObject();
                await access.ResolveRevisionAsync((string?)request["authorityRevision"]);
                var answer = await InvocationBoot.InvokeDeclaredCapabilityInSessionAsync(request, session,
                    new ReadSessionEvidence(), access, root, new JsonObject(), observation.Observe, providerAuthorityPath: providerAuthority);
                Console.WriteLine(answer.ToJsonString());
            }
            catch (Exception error)
            {
                Console.Error.WriteLine(error);
                Console.WriteLine(new JsonObject { ["disposition"] = "failed", ["error"] = error.Message }.ToJsonString());
            }
            finally { observation.Close(); }
        }
    }
}
