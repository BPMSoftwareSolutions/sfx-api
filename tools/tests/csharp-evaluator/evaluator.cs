// Evaluate SEJ on the C# kernel's own engine, one JSON line in and one out, so a declaration's tests can run on the
// language that serves it as well as on Python (test_catalog_change.py, SEJ_ENGINE=csharp). No host, store or network.
using System.Diagnostics;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using ScenarioKernel.Adapters.Consumer;

var deep = new JsonDocumentOptions { MaxDepth = 512 };
var writing = new JsonSerializerOptions { MaxDepth = 512 };
using var lines = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false));
using var answers = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true };
while (await lines.ReadLineAsync() is { } line)
{
    var answer = new JsonObject();
    try
    {
        var call = JsonNode.Parse(line, documentOptions: deep)!;
        var clock = Stopwatch.StartNew();
        var value = SemanticTransformationEngine.EvaluateDeclaredExpression(
            new JsonObject { ["expression"] = call["expression"]!.DeepClone() }, call["input"],
            new JsonObject { ["rootInput"] = call["root"]?.DeepClone() });
        answer["ms"] = clock.Elapsed.TotalMilliseconds;
        answer["value"] = value;
    }
    catch (Exception error) { answer["error"] = error.Message; }
    await answers.WriteLineAsync(answer.ToJsonString(writing));
}
