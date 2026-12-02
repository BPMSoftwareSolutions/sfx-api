using System.Text.Json.Nodes;
using ScenarioKernel.Bootstrap;

// Reference values for the Java estate-read provider: C#'s own NormalizeSql, Stable and HashValue.
var values = new (string name, object? value)[]
{
    ("null", null),
    ("dbnull", DBNull.Value),
    ("datetime", new DateTime(2026, 1, 2, 3, 4, 5, 678).AddTicks(9999)),
    ("date", new DateTime(2026, 12, 1)),
    ("datetimeoffset", new DateTimeOffset(2026, 1, 2, 3, 4, 5, 678, TimeSpan.FromHours(2))),
    ("varbinary", new byte[] { 0, 1, 254, 255 }),
    ("decimal-12.50", 12.50m),
    ("decimal-0.1", 0.1m),
    ("decimal-large", 12345678901234567890.123m),
    ("decimal-tiny", 0.0000001m),
    ("decimal-int", 42m),
    ("bit", true),
    ("string", "quote\" backslash\\ newline\n tab\t cr\r bell" + (char)7 + " esc" + (char)0x1b + " nul" + (char)0 + " e" + (char)0xe9 + " han" + (char)0x6f22 + " emoji" + char.ConvertFromUtf32(0x1F600) + " ls" + (char)0x2028 + " ps" + (char)0x2029 + " <>&'+"),
    ("string-controls", "bs" + (char)8 + " ff" + (char)12 + " del" + (char)0x7f + " nel" + (char)0x85 + " nbsp" + (char)0xa0 + " repl" + (char)0xfffd + " lone" + (char)0xd800 + " end" + (char)0x1f + " bom" + (char)0xfeff + " zw" + (char)0x200b),
    ("guid", new Guid("0F8FAD5B-D9CB-469F-A165-70867728950E")),
    ("tinyint", (byte)7),
    ("smallint", (short)-12),
    ("int", 123456),
    ("bigint", 9007199254740993L),
    ("real-0.1", 0.1f),
    ("real-1e20", 1e20f),
    ("real-1.5", 1.5f),
    ("float-0.1", 0.1),
    ("float-1e15", 1e15),
    ("float-1e14", 1e14),
    ("float-123456789012345", 123456789012345.0),
    ("float-1e-5", 1e-5),
    ("float-1e-4", 1e-4),
    ("float-123.456", 123.456),
    ("float-1e300", 1e300),
    ("float-neg", -2.5),
    ("float-third", 1.0 / 3.0),
    ("float-2^-1074", double.Epsilon),
    ("float-1e16", 1e16),
    ("float-1e17", 1e17),
    ("float-12345678901234567", 12345678901234567.0),
    ("float-9.5e16", 9.5e16),
    ("float-1.25e-5", 1.25e-5),
    ("float-0.00012", 0.00012),
    ("float-negzero", -0.0),
    ("float-1.7976931348623157e308", double.MaxValue),
    ("real-123456789", 123456789f),
    ("real-1e8", 1e8f),
    ("real-1e9", 1e9f),
    ("real-1e-5", 1e-5f),
    ("real-0.3333", 1f / 3f),
    ("decimal-1e16", 10000000000000000m),
    ("decimal-neg", -0.005m),
    ("time", new TimeSpan(0, 1, 2, 3, 456)),
    ("time-whole", new TimeSpan(13, 0, 0)),
};
var normalized = new JsonObject();
foreach (var (name, value) in values)
{
    var node = DatabaseReadSession.NormalizeSql(value);
    normalized[name] = new JsonObject
    {
        ["json"] = node?.ToJsonString() ?? "null",
        ["stable"] = DatabaseReadSession.Stable(node),
        ["hash"] = DatabaseReadSession.HashValue(node)
    };
}
var row = new JsonObject { ["z"] = "last", ["a"] = null, ["m"] = new JsonArray(1, null, "x"), ["b"] = new JsonObject { ["y"] = 2, ["x"] = 1.5 } };
var result = new JsonObject
{
    ["normalized"] = normalized,
    ["row"] = new JsonObject { ["stable"] = DatabaseReadSession.Stable(row), ["hash"] = DatabaseReadSession.HashValue(row) },
    ["digestBytes"] = DatabaseReadSession.DigestBytes(System.Text.Encoding.UTF8.GetBytes("SELECT 1")),
};
Console.WriteLine(result.ToJsonString(new System.Text.Json.JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
