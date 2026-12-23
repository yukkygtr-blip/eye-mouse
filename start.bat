@echo off
rem Sets up a private Python environment on the first run, then starts the tool.
setlocal
cd /d "%~dp0"
if exist ".venv\ready" goto run

set "PYTHON=python"
where python >nul 2>nul || set "PYTHON=py -3"
%PYTHON% -c "import sys; sys.exit(not (sys.version_info >= (3, 10) and sys.maxsize > 2**32))"
if errorlevel 1 (
  echo.
  echo Python 3.10 or later ^(64-bit^) is required: https://www.python.org/downloads/
  pause
  exit /b 1
)
echo Installing. This takes a few minutes the first time...
%PYTHON% -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
echo ok> ".venv\ready"

:run
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
exit /b

:failed
echo.
echo Installation failed. Check the messages above and your internet connection, then run start.bat again.
pause
exit /b 1
