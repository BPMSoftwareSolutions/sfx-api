using System.Diagnostics;
using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Consumer;
using ScenarioKernel.Adapters.Graph;
using Sfx.HostedProviders;

if (args[0] == "local-read-session") {
    await LocalReadSession.Run(args[1], args[2], args[3]); return;
}

if (args[0] == "lock") {
    using var held = new FileStream(Path.Combine(args[1],"coordinator.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None);
    Console.WriteLine("LOCKED"); await Task.Delay(Timeout.Infinite); return;
}
var repo=Path.GetFullPath(args[0]); var directory=Path.Combine(Path.GetTempPath(),"sfx-hosted-"+Guid.NewGuid()); Directory.CreateDirectory(directory);
Directory.CreateDirectory(Path.Combine(repo,".tmp"));
int passed=0;
void Check(bool condition,string message) { if(!condition)throw new Exception(message); passed++; }
JsonNode Load(string p)=>HostedAcceptance.Parse(File.ReadAllText(Path.Combine(repo,p)));
var id="11111111-1111-4111-8111-000000000011";
try {
    var synthetic=Convert.ToBase64String(Enumerable.Range(0,32).Select(x=>(byte)x).ToArray());
    string Request(string headers,string body="{}")=>"POST /sfx/v1/hosted-execution/acceptance HTTP/1.1\r\n"+headers+"\r\n\r\n"+body;
    HostedAcceptance.CaptureRequestCredential(id,Request("Authorization: Bearer "+synthetic));
    Check(HostedAcceptance.TakeRequestCredential(id)==synthetic,"request session not available");
    Check(HostedAcceptance.TakeRequestCredential(id)=="","request session replay");
    HostedAcceptance.CaptureRequestCredential(id,Request("Authorization: Bearer "+synthetic));
    Check(HostedAcceptance.TakeRequestCredential(Guid.NewGuid().ToString())=="","cross-request credential release");
    Check(HostedAcceptance.TakeRequestCredential(id)=="","mismatched request left credential");
    foreach(var raw in new[]{Request("Authorization: Bearer "+synthetic+"\r\nauthorization: Bearer "+synthetic),
        Request("", "Authorization: Bearer "+synthetic), Request("Authorization: Bearer invalid"),
        Request("Authorization: Bearer "+synthetic).Replace("POST ","GET "),
        Request("Authorization: Bearer "+synthetic).Replace("/acceptance ","/acceptance/other ")}) {
        HostedAcceptance.CaptureRequestCredential(id,raw);Check(HostedAcceptance.TakeRequestCredential(id)=="","invalid credential carrier admitted");
    }
    HostedAcceptance.CaptureRequestCredential(id,Request("Authorization: Bearer "+synthetic));
    HostedAcceptance.CaptureRequestCredential("","");
    Check(HostedAcceptance.TakeRequestCredential(id)=="","next ingress did not clear credential");
    var redacted=ScenarioKernel.Bootstrap.ReleasedCredentials.Process.Redact(new JsonObject{["text"]=synthetic});
    Check(!redacted.ToJsonString().Contains(synthetic),"request session not registered for redaction");
    foreach(var value in new[]{"{\"a\":1,\"\\u0061\":2}","{\"x\":{\"a\":1,\"a\":2}}"}) {
        bool refused=false; try{HostedAcceptance.Parse(value);}catch(InvalidDataException){refused=true;} Check(refused,"duplicate accepted");
    }
    var config=new JsonObject{["operatorPrincipalId"]="565de6d4-ebcd-408b-9359-04d21dc62183",["requestKernelTimeout"]="195000",["recordDirectory"]=directory};
    var context=new GraphExecutionContext("g","c","cell","root","sfx-api-host-http-request",new JsonObject{["binding"]=new JsonObject{["configuration"]=config}},null,null);
    var wrong=HostedAcceptance.Read(new JsonObject{["attemptId"]=id,["caller"]=new JsonObject{["kind"]="user",["principalId"]="forged"}},context,CancellationToken.None);
    Check(wrong["code"]!.GetValue<string>()=="ACCEPTANCE_PRINCIPAL_REQUIRED","caller gate");
    Check(!Directory.EnumerateFiles(directory).Any(),"unauthorized read touched records");
    var forged=Load("contracts/examples/hosted-execution-v5/trusted-context.json");
    var gate=await HostedAcceptance.Accept(new JsonObject{["context"]=new JsonObject{["invocation"]=forged}},context,CancellationToken.None);
    Check(gate.OutcomeValue!["code"]!.GetValue<string>()=="ACCEPTANCE_REQUEST_PATH_REQUIRED","forged request path admitted");
    var absent=HostedAcceptance.ReadRecord(directory,id); Check(absent["status"]!.GetValue<string>()=="NOT_FOUND","read created an attempt");
    var record=Load("contracts/examples/hosted-execution-v5/read-result-running.json"); id=record["attemptId"]!.GetValue<string>();
    File.WriteAllText(Path.Combine(directory,id+".json"),record.ToJsonString());
    var unknown=HostedAcceptance.ReadRecord(directory,id); Check(unknown["status"]!.GetValue<string>()=="UNKNOWN","abandoned attempt not unknown");
    Check(LoadExternal(Path.Combine(directory,id+".json"))["status"]!.GetValue<string>()=="UNKNOWN","unknown not durable");
    File.WriteAllText(Path.Combine(directory,id+".json"),record.ToJsonString());
    File.WriteAllText(Path.Combine(directory,"active.json"),new JsonObject{["attemptId"]=id}.ToJsonString());
    var start=new ProcessStartInfo(Environment.ProcessPath!){UseShellExecute=false,RedirectStandardOutput=true};
    start.ArgumentList.Add("lock");start.ArgumentList.Add(directory);
    using(var child=Process.Start(start)!) {
        try {
            Check(await child.StandardOutput.ReadLineAsync()=="LOCKED","separate process lock");
            var live=HostedAcceptance.ReadRecord(directory,id);
            Check(live["status"]!.GetValue<string>()=="RUNNING","live lock not honored: "+live.ToJsonString());
        } finally { child.Kill(true); await child.WaitForExitAsync(); }
    }
    JsonNode afterCrash=HostedAcceptance.ReadRecord(directory,id);
    for(var tries=0;tries<100 && afterCrash["status"]!.GetValue<string>()=="RUNNING";tries++) {
        await Task.Delay(10); afterCrash=HostedAcceptance.ReadRecord(directory,id);
    }
    Check(afterCrash["status"]!.GetValue<string>()=="UNKNOWN","crash retained admission ownership");
    var retained=Load("contracts/examples/hosted-execution-v5/read-result-receipt.json");
    id=retained["attemptId"]!.GetValue<string>();File.WriteAllText(Path.Combine(directory,id+".json"),retained.ToJsonString());
    Check(JsonNode.DeepEquals(HostedAcceptance.ReadRecord(directory,id),retained),"receipt bytes changed after restart");
    var authority=Load("authorities/host-bundle/capabilities/serve-api-request.json");
    var expressions=authority["graphSource"]!["semanticTransformations"]!.AsArray().ToDictionary(x=>x!["id"]!.GetValue<string>(),x=>x!["expression"]!.AsObject());
    var engine=new SemanticTransformationEngine();
    var incoming=new JsonObject{["request"]=new JsonObject{["method"]="POST",["segments"]=JsonNode.Parse("[\"\",\"sfx\",\"v1\",\"hosted-execution\",\"acceptance\"]"),
        ["body"]="{}",["query"]=new JsonObject(),["headers"]=new JsonObject{["x-sfx-acceptance-attempt-id"]=id,["x-sfx-hosted-profile-digest"]=forged["expectedProfileDigest"]!.DeepClone()},
        ["requestExecutionId"]=forged["requestExecutionId"]!.DeepClone(),["executionPath"]="request"},["caller"]=forged["caller"]!.DeepClone()};
    var carried=engine.Transform(expressions["serve-carry-interface"],incoming);
    var resolved=engine.Transform(expressions["serve-resolve-request"],carried)!;
    var input=resolved["dispatchRequest"]!;
    Check(input["requestExecutionId"]?.GetValue<string>()==forged["requestExecutionId"]!.GetValue<string>(),"request identity not bound");
    Check(input["request"]?["body"] is JsonObject b&&b.Count==0,"empty body not bound");
    Check(input["caller"]?["principalId"]?.GetValue<string>()==config["operatorPrincipalId"]!.GetValue<string>(),"trusted operator not bound");
    incoming["caller"]=null;
    var unauth=engine.Transform(expressions["serve-resolve-request"],engine.Transform(expressions["serve-carry-interface"],incoming))!;
    Check(unauth["dispatchRequest"]?["body"]?["contractId"]?.GetValue<string>()=="hosted-execution-invocation-error.v1","unauthenticated request lacks typed failure");
    Check(unauth["dispatchRequest"]?["body"]?["requestExecutionId"] is null,"unauthenticated failure claims coordinator identity");
    var expression=Load("providers/hosted/receipt-expression.json").AsObject();
    var example=Load("contracts/examples/hosted-execution-v5/receipt-accepted.json");
    var observations=new JsonObject{["contractId"]="hosted-acceptance-observations.v1",["executionId"]=example["evaluator"]!["executionId"]!.DeepClone(),
        ["executedAt"]=example["executedAt"]!.DeepClone(),["deployment"]=example["deployment"]!.DeepClone(),["invocation"]=forged.DeepClone(),
        ["coordinator"]=new JsonObject{["executionPath"]="request",["workerSlots"]=0},["checks"]=new JsonObject()};
    observations["deployment"]!["established"]=true;
    foreach(var pair in example["checks"]!.AsObject()) {
        var entry=new JsonObject{["attemptId"]=forged["attemptId"]!.DeepClone(),["runIds"]=pair.Value!["runIds"]!.DeepClone()};
        var field=pair.Key switch{"T3"=>"observed","T4"=>"measurement","T7"=>"runs",_=>"output"};
        entry[field]=(pair.Key=="T7"?pair.Value!["observed"]!["runs"]:pair.Value!["observed"])!.DeepClone();
        if(pair.Key=="T7")foreach(var run in entry["runs"]!.AsArray())foreach(var stamp in new[]{"startedAt","endedAt"})
            run![stamp+"Ms"]=DateTimeOffset.Parse(run[stamp]!.GetValue<string>()).ToUnixTimeMilliseconds();
        observations["checks"]![pair.Key]=entry;
    }
    var receipt=engine.Transform(expression,observations)!;
    File.WriteAllText(Path.Combine(repo,".tmp/projected-receipt.json"),receipt.ToJsonString());
    Check(receipt["status"]!.GetValue<string>()=="ACCEPTED","synthetic passing observations rejected");
    Check(receipt["evaluator"]!["executionId"]!.GetValue<string>()==receipt["invocation"]!["requestExecutionId"]!.GetValue<string>(),"receipt lost actual request identity");
    // Exercise the exact declared ingress program with mixed-case duplicate headers.
    var provider=Load("providers/host-provider-authority.json")["declaredProviders"]!.AsArray().Single(p=>p!["providerProfileId"]!.GetValue<string>()=="sfx-api-ingress-resolve.v2")!.AsObject();
    provider["assembly"]=typeof(HostedAcceptance).Assembly.Location;
    var ingress=DeclaredProviderResolver.ResolveProvider(provider);
    var ingressBinding=Load("authorities/host-bundle/capabilities/serve-http-request.json")["graphSource"]!["interfaceAuthority"]!["portBindings"]!.AsArray()
        .Single(b=>b!["portId"]!.GetValue<string>()=="serve-http-request-ingress")!;
    var ingressContext=context with { Configuration=new JsonObject{["binding"]=ingressBinding.DeepClone()} };
    foreach(var duplicate in new[]{false,true}) {
        var raw="POST /sfx/v1/hosted-execution/acceptance HTTP/1.1\r\nX-SFX-Acceptance-Attempt-Id: "+id+"\r\n"+
            (duplicate?"x-sfx-acceptance-attempt-id: "+id+"\r\n":"")+"\r\n{}";
        var parsed=await ingress(new JsonObject{["raw"]=raw,["requestExecutionId"]=id,["executionPath"]="request"},ingressContext,CancellationToken.None);
        Check(parsed.OutcomeValue!["headers"]!["x-sfx-acceptance-attempt-id"]!.GetValue<string>()==(duplicate?"":id),"duplicate header ambiguity");
    }
    var hostAuthority=Load("providers/host-provider-authority.json");
    var bundleProvider=hostAuthority["declaredProviders"]!.AsArray().Single(p=>p!["providerProfileId"]!.GetValue<string>()=="sfx-api-host-bundle-read")!.AsObject();
    var manifestBinding=hostAuthority["eventPorts"]![0]!["configuration"]!["graphSource"]!["interfaceAuthority"]!["portBindings"]!.AsArray()
        .Single(b=>b!["portId"]!.GetValue<string>()=="answer-host-declared-read-manifest-request")!;
    var manifestRequest=engine.Transform(manifestBinding["configuration"]!["expression"]!.AsObject(),new JsonObject())!;
    manifestRequest["path"]=Path.Combine(repo,"authorities/host-bundle/manifest.json");
    var manifestRead=await DeclaredProviderResolver.ResolveProvider(bundleProvider)(manifestRequest,context,CancellationToken.None);
    Check(manifestRead.OutcomeValue?["text"]?.GetValue<string>()==File.ReadAllText(Path.Combine(repo,"authorities/host-bundle/manifest.json")),"startup manifest byte pin failed");
    // select-api-run-language.feature, "A slot the scheduler composes itself places no language on the run".
    var languages=new JsonObject{["preference"]=JsonNode.Parse("[\"csharp\",\"node\",\"python\",\"java\"]"),["providerLanguages"]=new JsonObject()};
    JsonObject Requirements(params (string Mechanic,string Profile,string[] Languages,bool Kernel)[] slots)=>new JsonObject{["capabilityId"]="cap",
        ["bindings"]=new JsonArray(slots.Select(s=>(JsonNode)new JsonObject{["mechanicId"]=s.Mechanic,["providerProfileId"]=s.Profile}).ToArray()),
        ["providers"]=new JsonArray(slots.DistinctBy(s=>s.Profile).Select(s=>(JsonNode)new JsonObject{["providerProfileId"]=s.Profile,
            ["languages"]=new JsonArray(s.Languages.Select(l=>(JsonNode)JsonValue.Create(l)).ToArray()),["kernelProvided"]=s.Kernel}).ToArray())};
    var composedOnly=RunLanguage.Select([Requirements(("invoke-scenario","node:provider:invoke-scenario",[],false),
        ("let","sda-semantic-value-graph-provider.v1",[],true))],languages);
    Check(composedOnly["language"]?.GetValue<string>()=="csharp","an invoke-scenario slot refused the run: "+composedOnly.ToJsonString());
    var composedPython=RunLanguage.Select([Requirements(("invoke-scenario","node:provider:invoke-scenario",[],false),
        ("python-port","python-only",["python"],false))],languages);
    Check(composedPython["language"]?.GetValue<string>()=="python","an invoke-scenario slot constrained the language: "+composedPython.ToJsonString());
    var shared=RunLanguage.Select([Requirements(("invoke-scenario","shared-profile",[],false),("some-port","shared-profile",[],false))],languages);
    Check(shared["error"]?["code"]?.GetValue<string>()=="PROVIDER_BINDING_DIVERGENCE","a profile also bound at a called slot was let through: "+shared.ToJsonString());
    var unentered=RunLanguage.Select([Requirements(("some-port","no-entry",[],false))],languages);
    Check(unentered["error"]?["code"]?.GetValue<string>()=="PROVIDER_BINDING_DIVERGENCE","ADR-0019 4a divergence lost: "+unentered.ToJsonString());
    // governed-estate-change.feature: the projected bundle's admission refusals and run queue, as the C# engine reads them.
    var admitDoc=Load("authorities/host-bundle/capabilities/admit-api-run-live.json");
    JsonObject AdmitPort(string suffix)=>admitDoc["graphSource"]!["interfaceAuthority"]!["portBindings"]!.AsArray()
        .Single(b=>b!["portId"]!.GetValue<string>()=="admit-api-run-live-"+suffix)!["configuration"]!["expression"]!.AsObject();
    var governedSettings=Load("authorities/host-bundle/capabilities/read-api-host-configuration.json")["graphSource"]!["interfaceAuthority"]!["portBindings"]!
        .AsArray().Single(b=>b!["portId"]!.GetValue<string>()=="read-api-host-configuration-answer")!["configuration"]!["expression"]!["value"]!["governedChanges"]!;
    var governedOperator=governedSettings["principals"]![0]!.GetValue<string>();
    JsonNode Register(string subject,string principal,string language="csharp",JsonArray? crossings=null)=>engine.Transform(AdmitPort("register-prepare"),
        new JsonObject{["result"]=new JsonObject{["registration"]=new JsonObject{["principalId"]=principal,
            ["admission"]=new JsonObject{["subject"]=subject,["language"]=language,["crossings"]=crossings??new JsonArray()}}}})!;
    string? Refused(JsonNode answer)=>answer["executionTarget"]?.GetValue<string>()=="answer-api-response"
        ? answer["dispatchRequest"]?["body"]?["error"]?["code"]?.GetValue<string>() : null;
    var stranger=Guid.NewGuid().ToString();
    Check(Refused(Register("apply-declared-change",governedOperator))==null,"governed capability refused its operator");
    Check(Refused(Register("apply-declared-change",stranger))=="GOVERNED_CHANGE_NOT_AUTHORIZED","governed capability admitted a stranger");
    Check(Register("model-author-capability-meaning",stranger)["dispatchRequest"]!["status"]!.GetValue<int>()==422,"governed refusal is not 422");
    Check(Refused(Register("apply-declared-change",governedOperator,"csharp",new JsonArray(new JsonObject{["capabilityId"]="x",["language"]="python"})))
        =="GOVERNED_CHANGE_CROSSING_UNSUPPORTED","governed crossing admitted");
    Check(Refused(Register("apply-declared-change",governedOperator,"node"))=="GOVERNED_CHANGE_LANGUAGE_UNAVAILABLE","governed run admitted without a governed kernel");
    Check(Refused(Register("read-ontology-declaration-set",stranger))==null,"an ordinary capability was gated");
    Check(Refused(Register("submit-ontology-change-set",governedOperator))==null,"submission refused its operator");
    Check(Refused(Register("submit-ontology-change-set",stranger))=="GOVERNED_CHANGE_NOT_AUTHORIZED","submission admitted a stranger");
    Check(Refused(Register("preview-ontology-change-set",stranger))==null,"the preview was gated");
    Check(Refused(Register("open-capability-change",stranger))==null,"the retired change lifecycle is still governed");
    Check(Refused(Register("publish-host-capabilities",stranger))=="HOST_CATALOG_OPERATOR_REQUIRED","the operator gate was lost");
    var selectionRefused=engine.Transform(AdmitPort("register-prepare"),new JsonObject{["result"]=new JsonObject{["error"]=new JsonObject{["code"]="PROVIDER_BINDING_DIVERGENCE"},
        ["registration"]=new JsonObject{["principalId"]=stranger,["admission"]=new JsonObject{["subject"]="apply-declared-change"}}}})!;
    Check(Refused(selectionRefused)=="PROVIDER_BINDING_DIVERGENCE","a selection refusal was replaced by the governed gate");
    JsonObject? queueExpression=null;
    void FindQueue(JsonNode? node){ if(node is JsonObject o){ if(o["op"]?.GetValue<string>()=="object"&&o["fields"] is JsonObject f&&f["queue"] is JsonObject q&&f["language"] is not null) queueExpression=q;
        foreach(var p in o) FindQueue(p.Value);} else if(node is JsonArray a) foreach(var i in a) FindQueue(i); }
    FindQueue(AdmitPort("answer"));
    Check(queueExpression is not null,"the run plan names no queue");
    JsonNode? QueueOf(string subject)=>engine.Transform(new JsonObject{["op"]="let",["bindings"]=new JsonObject{["admitted"]=new JsonObject{["op"]="path",["path"]=""}},
        ["value"]=queueExpression!.DeepClone()},new JsonObject{["admission"]=new JsonObject{["subject"]=subject}});
    Check(QueueOf("apply-declared-change")?.GetValue<string>()=="governed","a governed run's plan names no governed queue");
    Check(QueueOf("open-capability-change") is null,"the retired change lifecycle still names the governed queue");
    Check(QueueOf("read-ontology-declaration-set") is null,"an ordinary run's plan names a queue");
    Check(QueueOf("submit-ontology-change-set")?.GetValue<string>()=="governed","a submission's plan names no governed queue");
    Check(QueueOf("preview-ontology-change-set") is null,"a preview's plan names the governed queue");
    Console.WriteLine($"{passed} provider checks passed (synthetic; no deployment claim).");
} catch(Exception error) { Console.Error.WriteLine(error); throw; }
finally { try { Directory.Delete(directory,true); } catch(IOException) { Console.Error.WriteLine("Test temporary directory retained: "+directory); } }
static JsonNode LoadExternal(string path)=>HostedAcceptance.Parse(File.ReadAllText(path));
