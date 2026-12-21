@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo [error] Python 3 was not found on PATH.
  exit /b 1
)
python "%~dp0run_platelet_all.py" %*
exit /b %ERRORLEVEL%
