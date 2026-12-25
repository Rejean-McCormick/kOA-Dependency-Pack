#requires -Version 5.1
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
# WinGet and redirected GUI output use UTF-8 where supported.
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
try { [Console]::OutputEncoding = $OutputEncoding } catch { }
Import-Module (Join-Path $PSScriptRoot 'Common.psm1') -Force
$root = Split-Path $PSScriptRoot -Parent
function Find-LauncherPython {
    Update-KoaPath
    $candidates = @()
    # Discover installed native CPython without invoking Windows Store aliases.
    $py = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($py) {
        try {
            $installed = & $py.Source -0p 2>$null
            if ($LASTEXITCODE -eq 0 -and ($installed -join "`n") -match '(?m)(?:^|\s)-(?:V:)?3\.12(?:[-\s]|$)') {
                $p = & $py.Source -3.12 -c 'import sys; print(sys.executable)' 2>$null | Select-Object -Last 1
                if ($LASTEXITCODE -eq 0 -and $p) { $candidates += $p }
            }
        } catch { }
    }
    foreach ($key in @('HKCU:\Software\Python\PythonCore\3.12\InstallPath','HKLM:\Software\Python\PythonCore\3.12\InstallPath')) {
        if (Test-Path -LiteralPath $key) {
            $reg = Get-Item -LiteralPath $key
            $base = $reg.GetValue('')
            if ($base) { $candidates += (Join-Path $base 'python.exe') }
        }
    }
    if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe') }
    if ($env:ProgramFiles) { $candidates += (Join-Path $env:ProgramFiles 'Python312\python.exe') }
    foreach ($path in @($candidates | Select-Object -Unique)) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
        $pythonw = Join-Path (Split-Path $path -Parent) 'pythonw.exe'
        if (-not (Test-Path -LiteralPath $pythonw -PathType Leaf)) { continue }
        try {
            & $path -c 'import sys, tkinter; assert sys.version_info >= (3,12); tkinter.Tcl()' 2>$null | Out-Null
            if ($LASTEXITCODE -eq 0) { return $pythonw }
        } catch { }
    }
    return $null
}
$pythonw = Find-LauncherPython
if (-not $pythonw) {
    Write-Host 'Python 3.12 with Tkinter is required to open the graphical launcher.'
    if ((Read-Host 'Install Python 3.12 via WinGet and accept its license? Type YES') -cne 'YES') { exit 2 }
    if (-not (Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue)) {
        throw 'WinGet is missing. Install or update Microsoft App Installer, then reopen START.cmd.'
    }
    $rc = Invoke-KoaNative 'winget.exe' @('install','--id','Python.Python.3.12','--exact','--source','winget','--accept-source-agreements','--accept-package-agreements','--silent','--disable-interactivity','--no-upgrade')
    if ($rc -ne 0) { throw "Python installation failed (exit $rc). See WinGet output." }
    $pythonw = Find-LauncherPython
}
if (-not $pythonw) {
    throw 'Python with Tkinter was not detected after installation. Open a new terminal and rerun START.cmd. Repair the Python Tcl/Tk feature if needed, or use INSTALL_ALL.cmd directly.'
}
$launcher = Join-Path $root 'Launcher.pyw'
Start-Process -FilePath $pythonw -ArgumentList @('"' + $launcher + '"') -WorkingDirectory $root
exit 0
