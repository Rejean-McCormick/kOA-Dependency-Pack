@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Install.ps1" -Profile Full -InstallGF -Plan %*
set "RC=%ERRORLEVEL%"
if not defined KOA_NO_PAUSE pause
exit /b %RC%
