@echo off
setlocal
chcp 65001 >nul
if "%~1"=="" (
  echo Usage: SYNC_PROJECTS.cmd C:\mycode [--apply] [--allow-unlocked] [--allow-scripts]
  echo Default: read-only plan. Use --apply only for trusted projects.
  exit /b 2
)
uv run --no-project --python 3.12 python "%~dp0tools\koa_projects.py" %*
set "RC=%ERRORLEVEL%"
echo Sync exit code: %RC%
if not defined KOA_NO_PAUSE pause
exit /b %RC%
