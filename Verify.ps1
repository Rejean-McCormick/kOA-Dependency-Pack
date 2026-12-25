#requires -Version 5.1
[CmdletBinding()]
param([ValidateSet('Core','Build','Infrastructure','Media','Full')][string]$Profile='Full',[switch]$IncludeGF,[switch]$CheckDockerEngine,[switch]$LegacyPython)
$ErrorActionPreference = 'Stop'
# WinGet and redirected GUI output use UTF-8 where supported.
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
try { [Console]::OutputEncoding = $OutputEncoding } catch { }
Import-Module (Join-Path $PSScriptRoot 'tools/Common.psm1') -Force
$config = Get-KoaConfig $PSScriptRoot
$logDir = New-KoaLogDirectory $PSScriptRoot 'verify'
$results = New-Object 'System.Collections.Generic.List[object]'
$fail = 0
function Test-Tool([string]$Id,[string]$Command,[string[]]$ArgsList) {
    $code = Invoke-KoaNative $Command $ArgsList
    $status = if ($code -eq 0) { 'command_ok' } else { 'missing_or_failed' }
    $results.Add([pscustomobject]@{id=$Id;status=$status;exit_code=$code})
    if ($code -ne 0) { $script:fail++ }
}
Start-Transcript -Path (Join-Path $logDir 'verify.log') | Out-Null
try {
    Update-KoaPath
    Show-KoaCommandCandidates 'uv.exe'
    Show-KoaCommandCandidates 'pwsh.exe'
    Test-Tool 'winget' 'winget.exe' @('--version')
    foreach ($pkg in @(Get-KoaPackages $config $Profile)) {
        if ($pkg.PSObject.Properties['check']) {
            $check = @($pkg.check)
            Test-Tool $pkg.id $check[0] @($check | Select-Object -Skip 1)
        } else {
            $results.Add([pscustomobject]@{id=$pkg.id;status='manual_check_required';exit_code=$null})
        }
    }
    Test-Tool 'npm' 'npm.cmd' @('--version')
    Test-Tool 'pnpm' 'pnpm.cmd' @('--version')
    $versions = @($config.managed_python)
    if ($LegacyPython) { $versions += @($config.optional_legacy_python) }
    foreach ($v in $versions) {
        Test-Tool "uv-python-$v" 'uv.exe' @('python','find','--managed-python','--no-python-downloads',[string]$v)
    }
    if ($Profile -in @('Build','Full')) {
        Test-Tool 'rustc' 'rustc.exe' @('--version')
        Test-Tool 'cargo' 'cargo.exe' @('--version')
        $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
        if (Test-Path -LiteralPath $vswhere) {
            $msvc = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
            $ok = ($LASTEXITCODE -eq 0 -and [bool]$msvc)
        } else { $ok = $false }
        $results.Add([pscustomobject]@{id='msvc-workload';status= $(if($ok){'component_detected'}else{'missing_or_failed'});exit_code=$(if($ok){0}else{1})})
        if (-not $ok) { $fail++ }
    }
    if ($IncludeGF) {
        Test-Tool 'gf' 'gf.exe' @('--version')
        $rgl = $env:GF_LIB_PATH
        if (-not $rgl) { $rgl = [Environment]::GetEnvironmentVariable('GF_LIB_PATH','User') }
        $rglOK = $false
        if ($rgl) {
            foreach ($folder in @($rgl -split ';' | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) })) {
                if (Get-ChildItem -LiteralPath $folder -Filter '*.gfo' -File -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1) { $rglOK = $true; break }
            }
        }
        $results.Add([pscustomobject]@{id='gf-rgl-path';status=$(if($rglOK){'compiled_grammars_detected'}else{'missing_or_failed'});exit_code=$(if($rglOK){0}else{1})})
        if (-not $rglOK) { $fail++ }
    }
    if ($CheckDockerEngine) { Test-Tool 'docker-engine' 'docker' @('info','--format','{{.ServerVersion}}') }
    Write-KoaJson -Data @($results.ToArray()) -Path (Join-Path $logDir 'results.json')
    Write-Host "Failed probes: $fail. Reports: $logDir"
    Write-Host 'Command detection is not project or release qualification.'
} finally { Stop-Transcript | Out-Null }
if ($fail -gt 0) { exit 1 }
exit 0
