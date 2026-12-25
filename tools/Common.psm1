Set-StrictMode -Version Latest
function Get-KoaConfig {
    param([string]$Root)
    Get-Content -LiteralPath (Join-Path $Root 'manifests/workstation.windows.json') -Raw | ConvertFrom-Json
}
function Update-KoaPath {
    $parts = @($env:Path -split ';')
    foreach ($scope in @('Machine','User')) {
        $p = [Environment]::GetEnvironmentVariable('Path', $scope)
        if ($p) { $parts += $p -split ';' }
    }
    if ($env:APPDATA) { $parts += (Join-Path $env:APPDATA 'npm') }
    if ($env:USERPROFILE) {
        $parts += (Join-Path $env:USERPROFILE '.cargo/bin')
        $parts += (Join-Path $env:USERPROFILE '.local/bin')
    }
    $env:Path = (@($parts | Where-Object { $_ } | Select-Object -Unique) -join ';')
}
function Repair-KoaGraphvizPath {
    # Only use existing Graphviz installations under standard Program Files roots.
    if (Get-Command dot.exe -CommandType Application -ErrorAction SilentlyContinue) { return $true }
    $roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:ProgramW6432) |
        Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } | Select-Object -Unique
    $bins = @(
        foreach ($root in $roots) {
            foreach ($dir in @(Get-ChildItem -LiteralPath $root -Directory -Filter 'Graphviz*' -ErrorAction SilentlyContinue)) {
                $bin = Join-Path $dir.FullName 'bin'
                if (Test-Path -LiteralPath (Join-Path $bin 'dot.exe') -PathType Leaf) { $bin }
            }
        }
    ) | Select-Object -Unique
    $bins = @($bins | Where-Object { $_ })
    if ($bins.Count -ne 1) {
        Write-Warning "Expected one installed Graphviz bin directory, found $($bins.Count). Review the PATH manually."
        return $false
    }
    $bin = $bins[0]
    try {
        $old = [Environment]::GetEnvironmentVariable('Path','User')
        $parts = @($old -split ';' | Where-Object { $_ })
        if ($parts -notcontains $bin) {
            [Environment]::SetEnvironmentVariable('Path', (($parts + $bin) -join ';'), 'User')
        }
        Update-KoaPath
        Write-Host "Graphviz user PATH configured: $bin"
        return [bool](Get-Command dot.exe -CommandType Application -ErrorAction SilentlyContinue)
    } catch {
        Write-Warning "Could not configure Graphviz PATH: $($_.Exception.Message)"
        return $false
    }
}
function Show-KoaCommandCandidates {
    param([string]$Command)
    $sources = @(Get-Command $Command -CommandType Application -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source } | Select-Object -Unique)
    if ($sources.Count -gt 1) {
        Write-Warning "Multiple $Command executables detected. First on PATH: $($sources[0]). Alternatives: $($sources[1..($sources.Count - 1)] -join '; ')"
    }
}
function Invoke-KoaNative {
    param([string]$Command, [string[]]$Arguments)
    $exe = Get-Command $Command -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $exe) { Write-Host "Missing executable: $Command" -ForegroundColor Yellow; return 127 }
    Write-Host ('> ' + $Command + ' ' + ($Arguments -join ' ')) -ForegroundColor Cyan
    try {
        & $exe.Source @Arguments | Out-Host
        return [int]$LASTEXITCODE
    } catch {
        Write-Host $_.Exception.Message -ForegroundColor Red
        return 1
    }
}
function Get-KoaPackages {
    param($Config, [string]$Profile)
    $groups = @($Config.profiles.PSObject.Properties[$Profile].Value)
    @($Config.packages | Where-Object { @($_.profiles | Where-Object { $groups -contains $_ }).Count -gt 0 })
}
function New-KoaLogDirectory {
    param([string]$Root, [string]$Prefix)
    $base = Join-Path $Root 'logs'
    New-Item -Path $base -ItemType Directory -Force | Out-Null
    $stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + ([guid]::NewGuid().ToString('N').Substring(0,8))
    $path = Join-Path $base "$Prefix-$stamp"
    New-Item -Path $path -ItemType Directory | Out-Null
    $path
}
function Write-KoaJson {
    param($Data,[string]$Path)
    $Data | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $Path -Encoding UTF8
}
Export-ModuleMember -Function Get-KoaConfig,Update-KoaPath,Repair-KoaGraphvizPath,Show-KoaCommandCandidates,Invoke-KoaNative,Get-KoaPackages,New-KoaLogDirectory,Write-KoaJson
