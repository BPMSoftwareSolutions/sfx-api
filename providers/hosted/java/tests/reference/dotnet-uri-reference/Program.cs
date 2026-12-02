using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

// Reference values for the Java port sfx.hosted.ingress.DotNetUri: .NET's own System.Uri, as the ingress program calls it.
//
//   dotnet run -c Release -- ../dotnet-uri.reference.json
//
// Reads every case's "target" (repeated "repeat" times when given), builds new Uri("http://sfx-api.local" + target),
// reads LocalPath, GetComponents(Query, UriEscaped) and GetComponents(Query, Unescaped), and rewrites the file with
// those answers, or with the UriFormatException's message. It also pins char.IsLetter, which the Uri host parser uses.
// Strings are written with every char outside printable ASCII as \uXXXX, so unpaired surrogates survive.

const string Prefix = "http://sfx-api.local";
const int InlineLimit = 1024; // a longer answer is pinned by its length and the SHA-256 of its UTF-16LE code units

var path = args[0];
var cases = ReadCases(File.ReadAllBytes(path));

var json = new StringBuilder();
json.Append("{\n");
json.Append("  \"about\": ").Append(Quote("System.Uri answers for \"http://sfx-api.local\" + target: LocalPath, GetComponents(Query, UriEscaped), GetComponents(Query, Unescaped). Regenerate with tests/reference/dotnet-uri-reference.")).Append(",\n");
json.Append("  \"runtime\": ").Append(Quote(RuntimeInformation.FrameworkDescription)).Append(",\n");
json.Append("  \"invariantGlobalization\": ").Append(AppContext.TryGetSwitch("System.Globalization.Invariant", out bool invariant) && invariant ? "true" : "false").Append(",\n");
json.Append("  \"prefix\": ").Append(Quote(Prefix)).Append(",\n");
json.Append("  \"letterRanges\": ").Append(Quote(LetterRanges())).Append(",\n");
json.Append("  \"cases\": [");
for (int i = 0; i < cases.Count; i++)
{
    var (target, repeat) = cases[i];
    var input = new StringBuilder(target.Length * repeat);
    for (int k = 0; k < repeat; k++) input.Append(target);

    json.Append(i == 0 ? "\n    {" : ",\n    {");
    json.Append("\"target\": ").Append(Quote(target));
    if (repeat != 1) json.Append(", \"repeat\": ").Append(repeat);
    try
    {
        var uri = new Uri(Prefix + input);
        string localPath = uri.LocalPath;
        string queryEscaped = uri.GetComponents(UriComponents.Query, UriFormat.UriEscaped);
        string queryUnescaped = uri.GetComponents(UriComponents.Query, UriFormat.Unescaped);
        json.Append(", \"localPath\": ").Append(Answer(localPath));
        json.Append(", \"queryEscaped\": ").Append(Answer(queryEscaped));
        json.Append(", \"queryUnescaped\": ").Append(Answer(queryUnescaped));
    }
    catch (UriFormatException e)
    {
        json.Append(", \"error\": ").Append(Quote(e.Message));
    }
    json.Append('}');
}
json.Append("\n  ]\n}\n");
File.WriteAllText(path, json.ToString(), new UTF8Encoding(false));
Console.WriteLine($"{cases.Count} cases written to {path} by {RuntimeInformation.FrameworkDescription}");

static string Answer(string value)
{
    if (value.Length <= InlineLimit) return Quote(value);
    byte[] utf16 = MemoryMarshal.AsBytes(value.AsSpan()).ToArray();
    if (!BitConverter.IsLittleEndian) throw new PlatformNotSupportedException("UTF-16LE digests assume a little-endian machine");
    return "{\"length\": " + value.Length + ", \"sha256\": " + Quote(Convert.ToHexStringLower(SHA256.HashData(utf16))) + "}";
}

// char.IsLetter over the BMP as inclusive [first, last] pairs of chars
static string LetterRanges()
{
    var ranges = new StringBuilder();
    for (int c = 0; c <= 0xFFFF; c++)
    {
        if (!char.IsLetter((char)c)) continue;
        int first = c;
        while (c + 1 <= 0xFFFF && char.IsLetter((char)(c + 1))) c++;
        ranges.Append((char)first).Append((char)c);
    }
    return ranges.ToString();
}

static string Quote(string s)
{
    var b = new StringBuilder(s.Length + 2).Append('"');
    foreach (char c in s)
    {
        if (c == '"') b.Append("\\\"");
        else if (c == '\\') b.Append("\\\\");
        else if (c >= 0x20 && c < 0x7F) b.Append(c);
        else b.Append("\\u").Append(((int)c).ToString("x4"));
    }
    return b.Append('"').ToString();
}

// The cases' "target" and "repeat"; other members (the answers) are ignored. Strings are unescaped by hand, because
// System.Text.Json refuses to read an unpaired surrogate.
static List<(string Target, int Repeat)> ReadCases(byte[] utf8)
{
    var cases = new List<(string, int)>();
    var reader = new Utf8JsonReader(utf8);
    int depth = 0;
    bool inCases = false;
    string? target = null;
    int repeat = 1;
    string? property = null;
    while (reader.Read())
    {
        switch (reader.TokenType)
        {
            case JsonTokenType.PropertyName:
                property = reader.GetString();
                if (depth == 1 && property == "cases") inCases = true;
                break;
            case JsonTokenType.StartObject:
            case JsonTokenType.StartArray:
                depth++;
                if (inCases && depth == 3) { target = null; repeat = 1; }
                break;
            case JsonTokenType.EndObject:
            case JsonTokenType.EndArray:
                if (inCases && depth == 3 && reader.TokenType == JsonTokenType.EndObject)
                    cases.Add((target ?? throw new InvalidDataException("a case without a target"), repeat));
                if (inCases && depth == 2) inCases = false;
                depth--;
                break;
            case JsonTokenType.String when inCases && depth == 3 && property == "target":
                target = Unescape(Encoding.UTF8.GetString(reader.ValueSpan));
                break;
            case JsonTokenType.Number when inCases && depth == 3 && property == "repeat":
                repeat = reader.GetInt32();
                break;
        }
    }
    return cases;
}

static string Unescape(string raw)
{
    var b = new StringBuilder(raw.Length);
    for (int i = 0; i < raw.Length; i++)
    {
        char c = raw[i];
        if (c != '\\') { b.Append(c); continue; }
        char e = raw[++i];
        switch (e)
        {
            case 'u': b.Append((char)Convert.ToInt32(raw.Substring(i + 1, 4), 16)); i += 4; break;
            case 'b': b.Append('\b'); break;
            case 'f': b.Append('\f'); break;
            case 'n': b.Append('\n'); break;
            case 'r': b.Append('\r'); break;
            case 't': b.Append('\t'); break;
            default: b.Append(e); break; // " \ /
        }
    }
    return b.ToString();
}
