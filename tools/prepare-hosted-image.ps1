param(
    [Parameter(Mandatory=$true)][string]$KernelRoot,
    [Parameter(Mandatory=$true)][string]$NodeKernelRoot,
    [Parameter(Mandatory=$true)][string]$PythonKernelRoot,
    # sfx-api.config.json runs java workers, so staging needs a Java install; it refuses one for a language not run.
    [Parameter(Mandatory=$true)][string]$JavaKernelRoot,
    [Parameter(Mandatory=$true)][string]$Destination,
    [string]$SdaRoot = (Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'scenario-driven-architecture'),
    [string]$WebsiteRoot = (Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'sfx-website')
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot
$kernel = (Resolve-Path -LiteralPath $KernelRoot).Path
$target = [IO.Path]::GetFullPath($Destination)
if (Test-Path -LiteralPath $target) { throw 'Build destination must be new.' }
if ((Split-Path $kernel -Leaf) -notmatch '^[0-9a-f]{64}$') { throw 'Use the admitted kernel artifact directory.' }
& 'C:/Program Files/dotnet/dotnet.exe' build (Join-Path $repo 'providers/hosted/HostedProviders.csproj') -c Release "-p:KernelRoot=$kernel" --nologo
if ($LASTEXITCODE) { throw 'Provider build failed.' }
& python -B (Join-Path $repo 'tools/build-content-release.py')
if ($LASTEXITCODE) { throw 'Content declaration projection failed.' }
& python -B (Join-Path $repo 'tools/build-hosted-release.py')
if ($LASTEXITCODE) { throw 'Bundle projection failed.' }
# Each kernel language's provider authority follows the C# one the bundle projection just wrote.
& python -B (Join-Path $repo 'tools/derive-language-authorities.py')
if ($LASTEXITCODE) { throw 'Language authority derivation failed.' }
New-Item -ItemType Directory -Path $target | Out-Null
& python -B (Join-Path $repo 'tools/stage-node-providers.py') $WebsiteRoot (Join-Path $target 'node_modules')
if ($LASTEXITCODE) { throw 'Node provider staging failed.' }
$installs = @($kernel, (Resolve-Path -LiteralPath $NodeKernelRoot).ProviderPath, (Resolve-Path -LiteralPath $PythonKernelRoot).Path, $SdaRoot)
if ($JavaKernelRoot) { $installs += (Resolve-Path -LiteralPath $JavaKernelRoot).Path }
& python -B (Join-Path $repo 'tools/stage-hosted-kernels.py') $repo $target @installs
if ($LASTEXITCODE) { throw 'Kernel staging failed.' }
foreach ($name in @('Dockerfile','start.sh')) {
    Copy-Item -LiteralPath (Join-Path $repo "deploy/$name") -Destination (Join-Path $target $name)
}
foreach ($name in @('host','authorities/host-bundle')) {
    $destinationPath = Join-Path $target $name
    New-Item -ItemType Directory -Path $destinationPath -Force | Out-Null
    $sourcePath = Join-Path $repo $name
    Get-ChildItem -LiteralPath $sourcePath -File | Copy-Item -Destination $destinationPath
    if ($name -eq 'authorities/host-bundle') { Copy-Item -LiteralPath (Join-Path $sourcePath 'capabilities') -Destination $destinationPath -Recurse }
}
New-Item -ItemType Directory -Path (Join-Path $target 'providers/hosted'),(Join-Path $target 'contracts') -Force | Out-Null
Get-ChildItem -LiteralPath (Join-Path $repo 'providers') -Filter 'host-provider-authority*.json' -File | Copy-Item -Destination (Join-Path $target 'providers')
foreach ($name in @('validate.py','requirements.txt')) {
    Copy-Item -LiteralPath (Join-Path $repo "providers/hosted/$name") -Destination (Join-Path $target 'providers/hosted')
}
Copy-Item -LiteralPath (Join-Path $repo 'providers/hosted/bin/Release/net10.0/Sfx.HostedProviders.dll') -Destination (Join-Path $target 'providers/hosted')
# The Java estate-read provider's sources; the image compiles them against the staged Java kernel (deploy/Dockerfile).
if ($JavaKernelRoot) {
    New-Item -ItemType Directory -Path (Join-Path $target 'providers/hosted/java') -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $repo 'providers/hosted/java/src') -Destination (Join-Path $target 'providers/hosted/java') -Recurse
}
New-Item -ItemType Directory -Path (Join-Path $target 'providers/content') -Force | Out-Null
foreach ($name in @('package.py','requirements.txt')) {
    Copy-Item -LiteralPath (Join-Path $repo "providers/content/$name") -Destination (Join-Path $target 'providers/content')
}
Get-ChildItem -LiteralPath (Join-Path $repo 'contracts') -File | Where-Object { $_.Extension -in '.json','.py' } | Copy-Item -Destination (Join-Path $target 'contracts')
# File-byte pins are verified from the final context, not merely the checkout.
$verify = @'
import base64, hashlib, json, pathlib, runpy, sys
p=pathlib.Path(sys.argv[1]); m=p/'authorities/host-bundle/manifest.json'
for c in json.loads(m.read_bytes())['capabilities']:
 assert base64.b64encode(hashlib.sha256((m.parent/c['document']).read_bytes()).digest()).decode()==c['sha256Base64'],c['capabilityId']
authority=json.loads((p/'providers/host-provider-authority.json').read_bytes())
bindings=authority['eventPorts'][0]['configuration']['graphSource']['interfaceAuthority']['portBindings']
expected=next(b['configuration']['expression']['fields']['sha256Base64']['value'] for b in bindings if b['portId']=='answer-host-declared-read-manifest-request')
assert base64.b64encode(hashlib.sha256(m.read_bytes()).digest()).decode()==expected,'startup manifest pin'
print('Host files: '+runpy.run_path(str(p/'host/host_files.py'))['host_files_digest'](p, 'boot'))
print('Verified build context: '+str(p))
'@
$verify | python - $target
if ($LASTEXITCODE) { throw 'Context pin verification failed.' }
