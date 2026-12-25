$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
foreach ($file in Get-ChildItem -Path $root -Recurse -File | Where-Object { $_.Extension -in @('.ps1','.psm1') }) {
    $tokens = $null
    $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$errors)
    if ($errors.Count -gt 0) {
        $errors | Out-Host
        throw "Parser failed: $($file.FullName)"
    }
}
Import-Module (Join-Path $root 'tools/Common.psm1') -Force
$config = Get-KoaConfig $root
if (@(Get-KoaPackages $config 'Full').Count -ne $config.packages.Count) { throw 'Full profile missing packages' }
if (@(Get-KoaPackages $config 'Core').Count -ge $config.packages.Count) { throw 'Core profile invalid' }
# Start a separate PowerShell process: Install.ps1 calls exit.
$exe = (Get-Process -Id $PID).Path
& $exe -NoProfile -File (Join-Path $root 'Install.ps1') -Profile Full -InstallGF -Plan
if ($LASTEXITCODE -ne 0) { throw 'Plan failed' }
$projectPlan = & $exe -NoProfile -File (Join-Path $root 'Install.ps1') -ProjectOnly -ProjectRoot $root -Plan
if ($LASTEXITCODE -ne 0 -or ($projectPlan -join "`n") -notmatch 'project restoration only' -or ($projectPlan -join "`n") -match 'WinGet packages:') { throw 'Project-only plan failed' }
Write-Host 'PowerShell syntax, profile and project-only read-only plan checks passed.' 
