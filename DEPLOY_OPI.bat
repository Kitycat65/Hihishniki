@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python 3 not found in PATH.
  pause
  exit /b 1
)
python "%~dp0deploy_opi.py" %*
set EXITCODE=%ERRORLEVEL%
echo.
if not "%EXITCODE%"=="0" (
  echo Deploy failed with code %EXITCODE%.
)
pause
exit /b %EXITCODE%
