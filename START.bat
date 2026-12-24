@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY="
if exist "backend\.venv\Scripts\python.exe" set "PY=backend\.venv\Scripts\python.exe"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo [ERROR] Python 3 not found. Install Python 3.10+ and retry.
  pause
  exit /b 1
)
if "%~1"=="" (
  %PY% run.py --menu
) else (
  %PY% run.py %*
)
if errorlevel 1 (
  echo.
  pause
)
endlocal
