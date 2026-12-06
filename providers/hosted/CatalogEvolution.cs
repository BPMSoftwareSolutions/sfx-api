using System.Diagnostics;
using System.IO.Compression;
using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Consumer;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

public static class CatalogEvolution
{
    sealed record Run(string Id, JsonObject Admission, JsonObject Worker, DateTimeOffset End, JsonNode Output);

    static async Task<JsonObject> Read(CarrierContext carrier, JsonObject binding, string subject,
        string principal, string runId, CancellationToken ct)
    {
        var invocation = new JsonObject {
            ["executionTarget"] = subject, ["executionNamespace"] = "sidefx:capabilities",
            ["executionScenario"] = subject, ["inputType"] = "json",
            ["dispatchRequest"] = new JsonObject { ["principalId"] = principal, ["runId"] = runId }
        };
        var value = await RequestNamedCapabilityInvocationProvider.InvokeRequestNamedCapability(
            binding["invoke"]!.AsObject(), invocation, null, carrier, ct);
        var result = value?["result"]?.AsObject();
        if ((string?)result?["status"] != "READ" || (string?)result["runId"] != runId)
            throw new InvalidDataException("RUN_EVIDENCE_UNAVAILABLE");
        return result;
    }

    static IEnumerable<JsonObject> Events(JsonObject trace, string id)
    {
        long cursor = 0;
        foreach (var chunk in trace["chunks"]!.AsArray())
        {
            var bytes = Convert.FromBase64String((string)chunk!["content"]!);
            if (CatalogObjects.Digest(bytes) != "sha256:" + (string?)chunk["sha256"])
                throw new InvalidDataException("EVIDENCE_DIGEST_MISMATCH");
            using var compressed = new MemoryStream(bytes);
            using var decoder = new BrotliStream(compressed, CompressionMode.Decompress);
            using var decoded = new MemoryStream();
            var buffer = new byte[8192];
            int count;
            while ((count = decoder.Read(buffer)) > 0)
            {
                if (decoded.Length + count > 8 * 1024 * 1024) throw new InvalidDataException("EVIDENCE_CHUNK_TOO_LARGE");
                decoded.Write(buffer, 0, count);
            }
            var events = JsonNode.Parse(decoded.ToArray())!.AsArray();
            if (events.Count != (int)chunk["recordCount"]! || cursor + 1 != (long)chunk["firstCursor"]!)
                throw new InvalidDataException("EVIDENCE_CURSOR_GAP");
            foreach (var item in events)
            {
                cursor++;
                if ((long)item!["cursor"]! != cursor || (string?)item["eventId"] != $"urn:sfx-api:run-event:{id}:{cursor}")
                    throw new InvalidDataException("EVIDENCE_EVENT_IDENTITY");
                yield return item.AsObject();
            }
            if (cursor != (long)chunk["lastCursor"]!) throw new InvalidDataException("EVIDENCE_CURSOR_GAP");
        }
        if (cursor != (long)trace["lastCursor"]!) throw new InvalidDataException("EVIDENCE_CURSOR_GAP");
    }

    static async Task<Run> Retained(CarrierContext carrier, JsonObject binding, string principal, string id,
        string subject, CancellationToken ct)
    {
        var state = (await Read(carrier, binding, "read-run-state", principal, id, ct))["run"]!;
        if ((string?)state["runId"] != id || (string?)state["state"] != "completed" ||
            (string?)state["capability"]?["subject"] != subject)
            throw new InvalidDataException("RUN_STATE_MISMATCH");
        var trace = await Read(carrier, binding, "read-run-trace-chunks", principal, id, ct);
        var events = Events(trace, id).Where(e => (string?)e["kind"] is "run.admitted" or "run.started" or "run.exited").ToList();
        var admission = events.Single(e => (string?)e["kind"] == "run.admitted")["payload"]!.AsObject();
        var worker = events.Single(e => (string?)e["kind"] == "run.started")["payload"]!.AsObject();
        var exit = events.Single(e => (string?)e["kind"] == "run.exited")["payload"]!;
        if (subject != "publish-host-capabilities")
        {
            var revision = (string?)admission["authorityRevision"];
            var authorities = (exit["authorities"] as JsonArray)?.Where(row =>
                (string?)row?["capabilityId"] == subject).ToArray();
            if (string.IsNullOrEmpty(revision) || authorities is not { Length: > 0 } ||
                authorities.Any(row => (string?)row?["snapshotId"] != revision ||
                    (string?)row?["projectionDigest"] != revision || (string?)row?["viewDefinitionDigest"] != revision))
                throw new InvalidDataException("EXECUTION_AUTHORITY_MISMATCH");
        }
        if ((string?)admission["capability"]?["subject"] != subject || (int)worker["pid"]! <= 0 ||
            new[] { "facadeInstance", "imageDigest", "language", "kernelArtifactDigest" }
                .Any(key => string.IsNullOrWhiteSpace((string?)worker[key])))
            throw new InvalidDataException("RUN_IDENTITY_MISSING");
        var output = (await Read(carrier, binding, "read-run-output", principal, id, ct))["output"]
            ?? throw new InvalidDataException("RUN_OUTPUT_MISSING");
        return new Run(id, admission, worker, DateTimeOffset.Parse((string)state["endedAt"]!), output);
    }

    static async Task<string> HostDigest(CancellationToken ct)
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

    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, ct) =>
    {
        ArgumentNullException.ThrowIfNull(carrier);
        var binding = context.Configuration!["binding"]!["configuration"]!.AsObject();
        var principal = (string)binding["operatorPrincipalId"]!;
        if (!carrier.InvocationChain.SequenceEqual(new[] { "verify-capability-evolution" }))
            throw new UnauthorizedAccessException("HOST_CATALOG_OPERATOR_REQUIRED");
        var command = CatalogGrant.Take((string?)input?["admissionReference"], carrier.InvocationChain[0], principal)["command"]!;
        var subject = (string)command["capabilityId"]!;
        var hostFiles = await HostDigest(ct);
        var bootstrap = "sha256-base64:" + Convert.ToBase64String(System.Security.Cryptography.SHA256.HashData(
            await File.ReadAllBytesAsync("/opt/sfx/authorities/host-bundle/manifest.json", ct)));
        var failures = new JsonArray();
        var steps = new JsonArray();
        var properties = new JsonObject();
        foreach (var key in new[] { "ADDED", "REVISED", "ROLLED_BACK", "RETIRED", "SAME_HOST", "WARM_WORKER" })
            properties[key] = "UNOBSERVED";
        var receipt = new JsonObject {
            ["contractId"] = "capability-evolution-receipt.v1", ["capabilityId"] = subject,
            ["hostFilesDigest"] = hostFiles, ["bootstrapPin"] = bootstrap,
            ["steps"] = steps, ["properties"] = properties, ["failures"] = failures
        };
        if ((string?)command["hostFilesDigest"] != hostFiles || (string?)command["bootstrapPin"] != bootstrap)
            failures.Add("RELEASE_MISMATCH");
        string? instance = null, image = null, previous = null, original = null, originalOutput = null, originalInput = null;
        string? previousDocument = null, previousActivation = null;
        var workers = new Dictionary<string, string>();
        void CheckHost(Run run)
        {
            instance ??= (string)run.Worker["facadeInstance"]!;
            image ??= (string)run.Worker["imageDigest"]!;
            if ((string?)run.Worker["facadeInstance"] != instance || (string?)run.Worker["imageDigest"] != image ||
                image != Environment.GetEnvironmentVariable("SFX_API_IMAGE_DIGEST"))
                throw new InvalidDataException("HOST_INSTANCE_MISMATCH");
        }
        foreach (var step in command["steps"]!.AsArray())
        {
            var evidence = new JsonObject { ["activationRunId"] = step!["activationRunId"]?.DeepClone() };
            steps.Add(evidence);
            try
            {
                var activation = await Retained(carrier, binding, principal, (string)step["activationRunId"]!,
                    "publish-host-capabilities", ct);
                CheckHost(activation);
                var publication = activation.Output;
                var repeated = activation.Id == previousActivation;
                var digest = (string)publication["candidateDigest"]!;
                var revision = (long)publication["generation"]! + "@" + digest;
                evidence["authorityRevision"] = revision;
                evidence["previousCatalogDigest"] = publication["previousCatalogDigest"]?.DeepClone();
                evidence["activationWorker"] = activation.Worker.DeepClone();
                if ((string?)publication["contractId"] != "host-catalog-receipt.v1" ||
                    (string?)publication["runId"] != activation.Id ||
                    (string?)publication["status"] != "ACTIVATED" || (string?)publication["operatorPrincipalId"] != principal ||
                    (long)publication["pointerGenerationAfter"]! <= 0 ||
                    JsonNode.DeepEquals(publication["pointerGenerationBefore"], publication["pointerGenerationAfter"]) ||
                    !publication["writes"]!.AsArray().Any(write => (string?)write?["operation"] == "write-pointer" &&
                        (string?)write["digest"] == digest &&
                        JsonNode.DeepEquals(write["objectGeneration"], publication["pointerGenerationAfter"]) &&
                        JsonNode.DeepEquals(write["expectedGeneration"], publication["pointerGenerationBefore"])) ||
                    digest != (string?)step["catalogDigest"] ||
                    (!repeated && previous != null && (string?)publication["previousCatalogDigest"] != previous))
                    throw new InvalidDataException("ACTIVATION_MISMATCH");
                var snapshot = await CatalogReadPort.Pinned(binding, revision, ct);
                var key = ("sidefx:capabilities", subject);
                if (!snapshot.Capabilities.TryGetValue(key, out var document))
                {
                    var refusal = CatalogGrant.Refusal((string?)step["refusalReference"], principal);
                    if (previousDocument == null || (string?)refusal["subject"] != subject ||
                        (string?)refusal["authorityRevision"] != revision || (string?)refusal["code"] != "CAPABILITY_NOT_DECLARED" ||
                        DateTimeOffset.Parse((string)refusal["at"]!) <= activation.End)
                        throw new InvalidDataException("RETIREMENT_UNPROVEN");
                    evidence["refusal"] = refusal;
                    properties["RETIRED"] = "HELD";
                    previousDocument = null;
                }
                else
                {
                    var run = await Retained(carrier, binding, principal, (string)step["invocationRunId"]!, subject, ct);
                    CheckHost(run);
                    var inputDigest = CanonicalDocumentDigest.Sha256(step["input"]!);
                    var outputDigest = CanonicalDocumentDigest.Sha256(run.Output);
                    evidence["invocationRunId"] = run.Id;
                    evidence["executedRevision"] = revision;
                    evidence["worker"] = run.Worker.DeepClone();
                    evidence["documentDigest"] = document.Digest;
                    evidence["outputDigest"] = outputDigest;
                    evidence["expected"] = JsonNode.DeepEquals(run.Output, step["expected"]);
                    evidence["admittedAt"] = run.Admission["admittedAt"]!.DeepClone();
                    evidence["activationEndedAt"] = activation.End.ToString("O");
                    if (DateTimeOffset.Parse((string)run.Admission["admittedAt"]!) <= activation.End ||
                        (string?)run.Admission["authorityRevision"] != revision ||
                        (string?)run.Admission["capability"]?["inputDigest"] != inputDigest ||
                        !(bool)evidence["expected"]!)
                        throw new InvalidDataException("INVOCATION_MISMATCH");
                    var worker = string.Join("/", new[] { "language", "kernelArtifactDigest", "pid" }.Select(k => run.Worker[k]!.ToString()));
                    if (workers.TryGetValue(worker, out var seen) && seen != revision) properties["WARM_WORKER"] = "HELD";
                    workers[worker] = revision;
                    if (original == null)
                    {
                        if (publication["previousCatalogDigest"] is JsonValue prior)
                        {
                            var before = await CatalogReadPort.Manifest(binding, prior.GetValue<string>(), ct);
                            if (before["capabilities"]!.AsArray().Any(row => (string?)row!["capabilityId"] == subject))
                                throw new InvalidDataException("ADDITION_UNPROVEN");
                        }
                        original = digest;
                        originalOutput = outputDigest;
                        originalInput = inputDigest;
                        properties["ADDED"] = "HELD";
                    }
                    else if ((string?)publication["operation"] == "rollback")
                    {
                        if (digest != original || inputDigest != originalInput || outputDigest != originalOutput ||
                            (string?)properties["REVISED"] != "HELD") throw new InvalidDataException("ROLLBACK_MISMATCH");
                        properties["ROLLED_BACK"] = "HELD";
                    }
                    else if (document.Digest != previousDocument && inputDigest == originalInput && outputDigest != originalOutput)
                        properties["REVISED"] = "HELD";
                    previousDocument = document.Digest;
                }
                previous = digest;
                previousActivation = activation.Id;
            }
            catch (Exception error) when (!ct.IsCancellationRequested)
            {
                var code = error is InvalidDataException ? error.Message : "STEP_EVIDENCE_INVALID";
                evidence["failure"] = code;
                failures.Add(code);
            }
        }
        receipt["facadeInstance"] = instance;
        receipt["imageDigest"] = image;
        if (steps.Count > 0) properties["SAME_HOST"] = failures.Any(code => (string?)code == "HOST_INSTANCE_MISMATCH")
            ? "NOT_HELD" : failures.Count == 0 ? "HELD" : "UNOBSERVED";
        receipt["disposition"] = failures.Count > 0 ? "FAILED" :
            properties.All(pair => (string?)pair.Value == "HELD") ? "HELD" : "INCOMPLETE";
        return new GraphProviderOutcome(receipt);
    };
}
