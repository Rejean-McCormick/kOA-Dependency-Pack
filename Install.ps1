#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('Core','Build','Infrastructure','Media','Full')][string]$Profile = 'Core',
    [switch]$Plan,
    [switch]$Update,
    [switch]$LegacyPython,
    [switch]$InstallGF,
    [string]$ProjectRoot,
    [switch]$ProjectOnly,
    [string]$SelectionFile,
    [string]$RetryReport,
    [switch]$AuditProjects,
    [switch]$IncludeReferences,
    [switch]$AllowUnlocked,
    [switch]$AllowProjectScripts,
    [switch]$Yes
)
$ErrorActionPreference = 'Stop'
# WinGet and redirected GUI output use UTF-8 where supported.
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
try { [Console]::OutputEncoding = $OutputEncoding } catch { }
Import-Module (Join-Path $PSScriptRoot 'tools/Common.psm1') -Force
$config = Get-KoaConfig $PSScriptRoot
$packages = @(Get-KoaPackages $config $Profile)
$python = @($config.managed_python)
if ($LegacyPython) { $python += @($config.optional_legacy_python) }
if ($ProjectOnly) {
    Write-Host 'kOA Dependency Pack - project restoration only (no system installation)'
} else {
    Write-Host "kOA Dependency Pack - profile $Profile"
    Write-Host "WinGet packages: $($packages.Count)"
    foreach ($p in $packages) { Write-Host ("  {0,-44} {1}" -f $p.id,$p.name) }
    Write-Host "uv-managed CPython: $($python -join ', ')"
    Write-Host "pnpm baseline: $($config.pnpm_version)"
    if ($InstallGF) { Write-Host 'Grammatical Framework 3.12 and pinned RGL release (verified archives)' }
}
if ($ProjectRoot) { Write-Host "Dependency sync root: $ProjectRoot" }
if (($ProjectOnly -or $SelectionFile -or $RetryReport -or $AuditProjects) -and -not $ProjectRoot) { throw 'Project root required.' }
if ($SelectionFile -and $RetryReport) { throw 'Select jobs OR retry a report, not both.' }
foreach ($file in @($SelectionFile,$RetryReport)) {
    if ($file -and -not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Selection/retry file missing: $file" }
}
if ($SelectionFile) { Write-Host "Reviewed selection: $SelectionFile" }
if ($RetryReport) { Write-Host "Retry failed jobs from: $RetryReport" }
if ($AuditProjects) { Write-Host 'Optional npm/pnpm vulnerability audit enabled; no fixes.' }
if ($Plan) { Write-Host 'Plan only. No downloads or changes.'; exit 0 }
if ($env:OS -ne 'Windows_NT') { throw 'This entry point requires Windows. See docs/WSL.md for Linux.' }
if (-not $ProjectOnly -and -not (Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue)) {
    throw 'WinGet is missing. Install/update Microsoft App Installer from Microsoft Store, then reopen the terminal.'
}
if ($ProjectRoot) {
    if (-not (Test-Path -LiteralPath $ProjectRoot -PathType Container)) { throw 'ProjectRoot must be an existing directory.' }
    $resolvedRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
    if ($resolvedRoot.TrimEnd('\') -eq [IO.Path]::GetPathRoot($resolvedRoot).TrimEnd('\')) { throw 'Choose a project folder, not a drive root.' }
}
if (-not $Yes) {
    Write-Host ''
    if ($ProjectOnly) {
        Write-Host 'Restoring selected project dependencies only; no system packages will be installed.' -ForegroundColor Yellow
    } else {
        Write-Host 'This will download/install software using WinGet, uv and npm. Third-party license agreements apply.' -ForegroundColor Yellow
        Write-Host 'Full includes Docker Desktop and Visual Studio Build Tools; admin prompts and a reboot may occur.'
    }
    if ($AuditProjects) { Write-Host 'Audit sends dependency metadata to configured npm/pnpm registries.' }

    if ($ProjectRoot) { Write-Host 'Project sync may rebuild local .venv/node_modules; unlocked resolution and JS lifecycle scripts are opt-in.' }
    if ((Read-Host 'Continue? Type YES') -cne 'YES') { Write-Host 'Cancelled.'; exit 0 }
}
$logDir = New-KoaLogDirectory $PSScriptRoot 'install'
$results = New-Object 'System.Collections.Generic.List[object]'
$failed = 0
$pending = 0
function Add-Result([string]$Id,[string]$Status,[int]$Code) {
    $results.Add([pscustomobject]@{ id=$Id; status=$Status; exit_code=$Code })
    if ($Status -eq 'failed') { $script:failed++ }
    if ($Status -eq 'pending') { $script:pending++ }
    Write-KoaJson -Data @($results.ToArray()) -Path (Join-Path $logDir 'results.json')
}
Start-Transcript -Path (Join-Path $logDir 'install.log') | Out-Null
try {
    Update-KoaPath
    if (-not $ProjectOnly) {
    foreach ($p in $packages) {
        $argsList = @('install','--id',[string]$p.id,'--exact','--source','winget','--accept-source-agreements','--accept-package-agreements','--silent','--disable-interactivity')
        if (-not $Update) { $argsList += '--no-upgrade' }
        if ($p.PSObject.Properties['version']) { $argsList += @('--version',[string]$p.version) }
        if ($p.PSObject.Properties['override']) { $argsList += @('--override',[string]$p.override) }
        # Check list output for the exact identifier: no guess based on display names.
        if (-not $Update) {
            $existing = @()
            $listCode = 1
            try {
                $existing = & winget.exe list --id $p.id --exact --source winget --accept-source-agreements --disable-interactivity 2>$null
                $listCode = $LASTEXITCODE
            } catch { Write-Warning "WinGet list was unavailable for $($p.id); attempting exact install." }
            if ($listCode -eq 0 -and (($existing -join "`n") -match ('(?im)(?:^|\s)' + [regex]::Escape($p.id) + '(?:\s|$)'))) {
                Add-Result $p.id 'present' 0; continue
            }
        }
        $code = Invoke-KoaNative 'winget.exe' $argsList
        Update-KoaPath
        if ($code -eq 0) { Add-Result $p.id 'installed_or_present' $code }
        else { Add-Result $p.id 'failed' $code }
    }
    if (@($packages | Where-Object { $_.id -eq 'Graphviz.Graphviz' }).Count -gt 0) {
        if (Repair-KoaGraphvizPath) { Add-Result 'graphviz-path' 'present' 0 }
        else { Add-Result 'graphviz-path' 'pending' 2 }
    }
    foreach ($v in $python) {
        $code = Invoke-KoaNative 'uv.exe' @('python','install',[string]$v)
        if ($code -eq 0) { Add-Result "python-$v" 'installed_or_present' 0 } else { Add-Result "python-$v" 'failed' $code }
    }
    Update-KoaPath
    $pnpm = [string]$config.pnpm_version
    $currentPnpm = $null
    if (Get-Command pnpm.cmd -CommandType Application -ErrorAction SilentlyContinue) {
        $currentPnpm = (& pnpm.cmd --version 2>$null | Select-Object -Last 1)
    }
    if ($currentPnpm -and $currentPnpm.Trim() -eq $pnpm) { Add-Result "pnpm-$pnpm" 'present' 0 }
    elseif ($currentPnpm -and -not $Update) {
        Write-Warning "Existing pnpm $currentPnpm preserved; project sync uses exact declared versions."
        Add-Result "pnpm-$pnpm" 'pending' 2
    } else {
        $code = Invoke-KoaNative 'npm.cmd' @('install','--global',"pnpm@$pnpm")
        if ($code -eq 0) { Add-Result "pnpm-$pnpm" 'installed_or_present' 0 } else { Add-Result "pnpm-$pnpm" 'failed' $code }
    }
    Update-KoaPath
    if ($InstallGF) {
        $code = Invoke-KoaNative 'powershell.exe' @('-NoProfile','-ExecutionPolicy','RemoteSigned','-File',(Join-Path $PSScriptRoot 'tools/Install-GF.ps1'),'-Yes')
        if ($code -eq 0) { Add-Result 'gf-rgl' 'installed_or_present' 0 } else { Add-Result 'gf-rgl' 'failed' $code }
    } else {
        Write-Host 'GF / RGL: run Install.ps1 -InstallGF when desired. See docs/SPECIALIZED.md.'
    }
    } # end workstation provisioning; project-only mode skips all of it.
    if ($ProjectRoot -and $failed -gt 0) {
        Write-Warning 'Project restoration skipped because system installation failed. Repair and rerun.'
        Add-Result 'project-sync' 'pending' 2
    } elseif ($ProjectRoot) {
        $path = (Resolve-Path -LiteralPath $ProjectRoot).Path
        $syncArgs = @('run','--no-project','--python','3.12','python',(Join-Path $PSScriptRoot 'tools/koa_projects.py'),$path,'--apply','--report',(Join-Path $logDir 'projects.json'))
        if ($AllowUnlocked) { $syncArgs += '--allow-unlocked' }
        if ($AllowProjectScripts) { $syncArgs += '--allow-scripts' }
        if ($SelectionFile) { $syncArgs += @('--selection',(Resolve-Path -LiteralPath $SelectionFile).Path) }
        if ($RetryReport) { $syncArgs += @('--retry-report',(Resolve-Path -LiteralPath $RetryReport).Path) }
        if ($AuditProjects) { $syncArgs += '--audit' }
        if ($IncludeReferences) { $syncArgs += '--include-references' }
        $code = Invoke-KoaNative 'uv.exe' $syncArgs
        if ($code -eq 0) { Add-Result 'project-sync' 'completed' 0 }
        elseif ($code -eq 2) { Add-Result 'project-sync' 'pending' $code }
        else { Add-Result 'project-sync' 'failed' $code }
    }
    Write-Host "Results: $logDir"
    Write-Host "Failed steps: $failed; pending steps: $pending. Reopen the terminal after installation."
    Write-Host 'Run VERIFY_ALL.cmd. WSL, database services and specialist qualification are separate.'
} finally {
    Stop-Transcript | Out-Null
}
if ($failed -gt 0) { exit 1 }
if ($pending -gt 0) { exit 2 }
exit 0
