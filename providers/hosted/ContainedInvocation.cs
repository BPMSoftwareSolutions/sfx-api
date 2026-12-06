using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Graph;
using ScenarioKernel.Bootstrap;

namespace Sfx.HostedProviders;

// The kernel's host invocation (sda-kernel-host-invocation.v1, SDA resident delivery R5) with a failed delivery
// answered as a value: {outcome} with the delivery's scenario output, or {failure, code} with what the failed delivery
// answered. SDA's graph has no declared containment for a failed operation (a scenario's failure transition leaves
// the scenario cell, and a failed operation never reaches it), so a fold of fixtures would fail with its first failed
// fixture. Bound as that fold's body, the declarations judge the failure instead (publish-host-capabilities,
// verify-capability-evolution). It decides nothing: every other error, and cancellation, fails as before.
public static class ContainedInvocation
{
    public static GraphProvider Create(CarrierContext? carrier) => async (input, context, ct) =>
    {
        var scope = DeliveryScope.Current ?? throw new InvalidOperationException("HOST_INVOCATION_NOT_BOUND");
        if (input is not JsonObject declared) throw new InvalidOperationException("HOST_INVOCATION_REQUEST_INVALID");
        try
        {
            var answer = await scope.Invoke((JsonObject)declared.DeepClone(), ct);
            return new GraphProviderOutcome(new JsonObject { ["outcome"] = answer?.DeepClone() });
        }
        catch (KernelEntry.CarrierError failed) when (!ct.IsCancellationRequested)
        {
            return new GraphProviderOutcome(new JsonObject { ["failure"] = failed.Message, ["code"] = failed.Code });
        }
    };
}
