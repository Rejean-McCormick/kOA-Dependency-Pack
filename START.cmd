@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
rem Only unblock the pack's own PowerShell files after explicit source review.
powershell.exe -NoLogo -NoProfile -Command "$ErrorActionPreference = 'Stop'; $files = @('Install.ps1','Verify.ps1','tools/Common.psm1','tools/Install-GF.ps1','tools/Start-Launcher.ps1'); $blocked = @($files | Where-Object { (Test-Path -LiteralPath $_) -and (Get-Item -LiteralPath $_ -Stream Zone.Identifier -ErrorAction SilentlyContinue) }); if ($blocked.Count) { Write-Host 'Downloaded scripts are marked as internet files. Review this repository first.'; if ((Read-Host 'Unblock only these pack scripts? Type YES') -cne 'YES') { exit 2 }; $blocked | ForEach-Object { Unblock-File -LiteralPath $_ -ErrorAction Stop } }; exit 0"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto finish
powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0tools\Start-Launcher.ps1"
set "RC=%ERRORLEVEL%"
:finish
popd
if not "%RC%"=="0" (
  echo Launcher exit code: %RC%
  echo See docs\DEMARRAGE_FR.md or README.md for setup and troubleshooting.
  if not defined KOA_NO_PAUSE pause
)
exit /b %RC%
