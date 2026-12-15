# Offline expression replay against two publisher declarations. Standard input
# supplies prepared state, language answers, fixture answers and pointer result.
# No provider, store, admission or network call. Only print aggregate measures.
using namespace System.Text.Json.Nodes
param(
    [Parameter(Mandatory)][string]$Baseline,
    [Parameter(Mandatory)][string]$Adapters,
    [switch]$CheckPairs
)
$ErrorActionPreference = 'Stop'
[void][Reflection.Assembly]::LoadFrom((Resolve-Path -LiteralPath $Adapters).Path)
$engine = [ScenarioKernel.Adapters.Consumer.SemanticTransformationEngine]::new()
$data = [JsonNode]::Parse([Console]::In.ReadToEnd())
$path = 'authorities/host-bundle/capabilities/publish-host-capabilities.json'
$repo = Resolve-Path "$PSScriptRoot/../.."
if ($Baseline -notmatch '^[0-9a-f]{7,40}$') { throw 'Supply a baseline commit hash' }
$prior = git -C $repo show "${Baseline}:$path"
if ($LASTEXITCODE) { throw 'Baseline publisher missing' }

function Get-PublisherExpressions([JsonNode]$document) {
    $expressions = @{}
    foreach ($p in $document['graphSource']['interfaceAuthority']['portBindings']) {
        $key = $p['portId'].ToString() -replace '^publish-host-capabilities-', ''
        $expressions[$key] = $p['configuration']['expression']
    }
    return $expressions
}

function Get-ReplayAnswers($jobs, $serial, $values) {
    $i = 0
    $answers = [JsonArray]::new()
    foreach ($job in $jobs) {
        $req = $job['envelope']['request']
        if ($req['subject'].ToString() -eq 'verify-host-catalog-pair') {
            $inputData = $req['input']
            $output = [JsonNode]::Parse('{"outcome":{"contractId":"host-catalog-pair-result.v1","answers":[]}}')
            if ($inputData['items'].Count -ne 2 -or $job['language'].ToString() -ne 'csharp' -or
                $req['crossings'].Count -ne 0 -or
                ![JsonNode]::DeepEquals($inputData['candidateRevision'], $req['authorityRevision'])) {
                throw 'Invalid delivery'
            }
            foreach ($item in $inputData['items']) {
                $old = $serial[$i]['envelope']['request']
                if (![JsonNode]::DeepEquals($old['input'], $item) -or
                    ![JsonNode]::DeepEquals($req['authorityRevision'], $old['authorityRevision']) -or
                    $serial[$i]['language'].ToString() -ne 'csharp' -or $old['crossings'].Count -ne 0) {
                    throw "Changed job at $i"
                }
                $output['outcome']['answers'].Add($values[$i].DeepClone())
                $i++
            }
            $answers.Add($output)
        } else {
            if (![JsonNode]::DeepEquals($job, $serial[$i])) { throw "Changed individual job at $i" }
            $answers.Add($values[$i].DeepClone())
            $i++
        }
    }
    if ($i -ne $values.Count) { throw 'Lost jobs' }
    return ,$answers
}

function Invoke-VerificationReplay($ports, $serial = $null) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $select = $engine.Transform($ports['select-prepare'], $data['prepared'])
    $languages = $data['languages']
    if ($serial) { $languages = Get-ReplayAnswers $select['selections'] $serial.select['selections'] $languages }
    $plan = $engine.Transform($ports['select-plan'], $languages, $select)
    $answers = $data['answers']
    if ($serial) { $answers = Get-ReplayAnswers $plan['fixtureRequests'] $serial.plan['fixtureRequests'] $answers }
    $judge = $engine.Transform($ports['verify-judge'], $answers, $plan)
    $judge['activated'] = $data['activated'].DeepClone()
    $receipt = $engine.Transform($ports['verify-receipt'], $judge)
    $timer.Stop()
    if ($receipt['status'].ToString() -ne 'ACTIVATED' -or
        $select['selections'].Count -ne $languages.Count -or
        $plan['fixtureRequests'].Count -ne $answers.Count -or
        $judge['activation']['catalogDigest'].ToString() -ne $data['prepared']['candidateDigest'].ToString() -or
        ![JsonNode]::DeepEquals($judge['activation']['expectedGeneration'], $data['prepared']['pointer']['objectGeneration'])) {
        throw 'Verification incomplete'
    }
    return @{ milliseconds = $timer.Elapsed.TotalMilliseconds
        select = $select; plan = $plan; judge = $judge; receipt = $receipt }
}

$ports = @{
    before = Get-PublisherExpressions ([JsonNode]::Parse(($prior -join "`n")))
    after = Get-PublisherExpressions ([JsonNode]::Parse([IO.File]::ReadAllText((Join-Path $repo $path))))
}
$results = @{ before = @(); after = @() }
if ($CheckPairs) {
    $serial = Invoke-VerificationReplay $ports.before
    $grouped = Invoke-VerificationReplay $ports.after $serial
    if ($serial.receipt.ToJsonString() -cne $grouped.receipt.ToJsonString() -or
        ![JsonNode]::DeepEquals($serial.judge['activation'], $grouped.judge['activation']) -or
        $grouped.select['selections'].Count -ge $data['languages'].Count) { throw 'Pair replay failed' }
    [ordered]@{ commands = $data['languages'].Count; selections = $grouped.select['selections'].Count
        fixtures = $data['answers'].Count; deliveries = $grouped.plan['fixtureRequests'].Count
        identicalReceipt = $true } | ConvertTo-Json -Compress
    return
}
# Warm up with one pair. Alternate order for the five measured pairs.
for ($i = 0; $i -le 5; $i++) {
    $pair = @{}
    $order = if ($i % 2) { 'after', 'before' } else { 'before', 'after' }
    foreach ($name in $order) { $pair[$name] = Invoke-VerificationReplay $ports[$name] }
    foreach ($member in @('select', 'plan', 'judge', 'receipt')) {
        $field = @{ select = 'selections'; plan = 'fixtureRequests'; judge = 'activation' }[$member]
        $old = $pair.before[$member]
        $new = $pair.after[$member]
        if ($field) { $old = $old[$field]; $new = $new[$field] }
        if (![string]::Equals($old.ToJsonString(), $new.ToJsonString(), [StringComparison]::Ordinal)) {
            throw "Changed result at $member"
        }
    }
    if ($i) {
        foreach ($version in @('before', 'after')) { $results[$version] += $pair[$version].milliseconds }
    }
}
foreach ($version in @('before', 'after')) {
    $summary = [ordered]@{ version = $version; medianMs = [Math]::Round(($results[$version] | Sort-Object)[2], 2) }
    foreach ($key in @('select', 'plan', 'judge', 'receipt')) {
        $summary[$key + 'Bytes'] = [Text.Encoding]::UTF8.GetByteCount($pair[$version][$key].ToJsonString())
    }
    $summary | ConvertTo-Json -Compress
}
