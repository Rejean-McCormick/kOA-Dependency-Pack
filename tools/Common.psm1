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
Export-ModuleMember -Function Get-KoaConfig,Update-KoaPath,Invoke-KoaNative,Get-KoaPackages,New-KoaLogDirectory,Write-KoaJson
