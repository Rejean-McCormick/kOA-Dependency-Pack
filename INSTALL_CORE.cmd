@echo off
setlocal
chcp 65001 >nul
powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Install.ps1" -Profile Core %*
set "RC=%ERRORLEVEL%"
echo Installer exit code: %RC%
if not defined KOA_NO_PAUSE pause
exit /b %RC%
