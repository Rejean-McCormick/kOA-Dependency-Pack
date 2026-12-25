@echo off
setlocal
chcp 65001 >nul
powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Verify.ps1" -IncludeGF %*
set "RC=%ERRORLEVEL%"
echo Verification exit code: %RC%
if not defined KOA_NO_PAUSE pause
exit /b %RC%
