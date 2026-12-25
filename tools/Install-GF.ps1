#requires -Version 5.1
[CmdletBinding()]
param([switch]$Yes,[string]$GFZip,[string]$GFSha256,[string]$RGLZip,[string]$RGLSha256)
$ErrorActionPreference = 'Stop'
# WinGet and redirected GUI output use UTF-8 where supported.
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
try { [Console]::OutputEncoding = $OutputEncoding } catch { }
$ProgressPreference = 'SilentlyContinue'
$base = Join-Path $env:LOCALAPPDATA 'kOA/DependencyPack'
$gfVersion = '3.12'
$rglTag = '20260403' # Reference binary release; project pins still take precedence.
if (-not $Yes) {
    if ((Read-Host 'Install GF 3.12 and RGL 20260403 into your user-local tool directory? Type YES') -cne 'YES') { exit 0 }
}
if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -and $env:PROCESSOR_ARCHITEW6432 -ne 'AMD64') { throw 'This GF binary is for the Windows x64 baseline. See docs/SPECIALIZED.md for alternatives.' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
function Get-VerifiedArchive([string]$Repo,[string]$Tag,[string]$Pattern,[string]$LocalZip,[string]$Sha,[string]$Temp) {
    if ($LocalZip) {
        if ($Sha -notmatch '^[a-fA-F0-9]{64}$') { throw 'A local ZIP requires an independently verified SHA256.' }
        $path = (Resolve-Path -LiteralPath $LocalZip).Path
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $Sha) { throw "SHA256 mismatch: $path" }
        return $path
    }
    $api = "https://api.github.com/repos/$Repo/releases/tags/$Tag"
    $release = Invoke-RestMethod -Uri $api -Headers @{'User-Agent'='kOA-Dependency-Pack';'Accept'='application/vnd.github+json'}
    $asset = @($release.assets | Where-Object { $_.name -match $Pattern })
    if ($asset.Count -ne 1) { throw "Expected one matching official ZIP for $Repo/$Tag. Supply a verified local archive. See docs/SPECIALIZED.md." }
    $url = [string]$asset[0].browser_download_url
    if (-not $url.StartsWith("https://github.com/$Repo/releases/download/$Tag/", [StringComparison]::Ordinal)) { throw 'Unexpected download source.' }
    $digest = [string]$asset[0].digest
    if ($digest -notmatch '^sha256:([a-fA-F0-9]{64})$') { throw 'Official release API has no SHA256 digest. Supply a local archive and independently verified hash.' }
    $expected = $Matches[1]
    $path = Join-Path $Temp ([IO.Path]::GetFileName([string]$asset[0].name))
    Invoke-WebRequest -Uri $url -UseBasicParsing -OutFile $path
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $expected) { throw 'Downloaded archive SHA256 mismatch.' }
    return $path
}
function Expand-SafeZip([string]$Zip,[string]$Destination) {
    $archive = [IO.Compression.ZipFile]::OpenRead($Zip)
    try {
        $root = [IO.Path]::GetFullPath($Destination).TrimEnd('\') + '\'
        foreach ($entry in $archive.Entries) {
            $target = [IO.Path]::GetFullPath((Join-Path $Destination $entry.FullName))
            if (-not $target.StartsWith($root,[StringComparison]::OrdinalIgnoreCase)) { throw "Unsafe archive entry: $($entry.FullName)" }
        }
    } finally { $archive.Dispose() }
    [IO.Compression.ZipFile]::ExtractToDirectory($Zip,$Destination)
}
$temp = Join-Path ([IO.Path]::GetTempPath()) ("koa-gf-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temp | Out-Null
try {
    $gfDest = Join-Path $base "gf-$gfVersion"
    $rglDest = Join-Path $base "gf-rgl-$rglTag"
    if (-not (Test-Path -LiteralPath $gfDest)) {
        $zip = Get-VerifiedArchive 'GrammaticalFramework/gf-core' 'release-3.12' '^gf-3\.12-windows\.zip$' $GFZip $GFSha256 $temp
        $stage = Join-Path $temp 'gf'
        Expand-SafeZip $zip $stage
        $exe = @(Get-ChildItem -LiteralPath $stage -Filter 'gf.exe' -Recurse -File)
        if ($exe.Count -ne 1) { throw 'GF ZIP must contain exactly one gf.exe.' }
        New-Item -ItemType Directory -Path $base -Force | Out-Null
        Move-Item -LiteralPath $stage -Destination $gfDest
    }
    if (-not (Test-Path -LiteralPath $rglDest)) {
        $zip = Get-VerifiedArchive 'GrammaticalFramework/gf-rgl' $rglTag '^gf-rgl.*\.zip$' $RGLZip $RGLSha256 $temp
        $stage = Join-Path $temp 'rgl'
        Expand-SafeZip $zip $stage
        if (-not (Get-ChildItem -LiteralPath $stage -Filter '*.gfo' -Recurse -File | Select-Object -First 1)) { throw 'No compiled RGL grammars found.' }
        Move-Item -LiteralPath $stage -Destination $rglDest
    }
    $exe = @(Get-ChildItem -LiteralPath $gfDest -Filter 'gf.exe' -Recurse -File)
    if ($exe.Count -ne 1) { throw 'Existing GF directory is incomplete or ambiguous. Inspect it before retry.' }
    $libraries = @(Get-ChildItem -LiteralPath $rglDest -Filter '*.gfo' -Recurse -File | ForEach-Object { $_.Directory.FullName } | Sort-Object -Unique)
    if (-not $libraries.Count) { throw 'RGL directory is incomplete.' }
    $oldPath = [Environment]::GetEnvironmentVariable('Path','User')
    $bin = $exe[0].Directory.FullName
    $newPath = @($oldPath -split ';' | Where-Object { $_ })
    if ($newPath -notcontains $bin) { [Environment]::SetEnvironmentVariable('Path',(($newPath + $bin) -join ';'),'User') }
    $oldRgl = [Environment]::GetEnvironmentVariable('GF_LIB_PATH','User')
    if (-not $oldRgl) { [Environment]::SetEnvironmentVariable('GF_LIB_PATH',($libraries -join ';'),'User') }
    else { Write-Warning "Existing GF_LIB_PATH preserved. New compiled grammars: $($libraries -join ';')" }
    & $exe[0].FullName --version
    if ($LASTEXITCODE -ne 0) { throw 'GF executable probe failed.' }
    Write-Host 'GF and RGL files present. Reopen your terminal; validate project-specific GF/RGL pins and grammars.'
} finally {
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
}
