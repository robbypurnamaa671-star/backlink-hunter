@echo off
setlocal EnableExtensions
title Backlink Hunter - setup
cd /d "%~dp0"

echo.
echo  === Backlink Hunter setup ===
echo.

rem ---- Find Python 3.11+ (prefers the "py" launcher)
set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo  [X] Python 3.11 or newer was not found.
  echo      Install it from https://www.python.org/downloads/windows/
  echo      and tick "Add python.exe to PATH" during installation.
  goto :fail
)
for /f "delims=" %%v in ('%PY% -c "import platform; print(platform.python_version())"') do echo  [OK] Python %%v

rem ---- Find Node.js 20+
where node >nul 2>nul || (
  echo  [X] Node.js was not found. Install the LTS version from https://nodejs.org/
  goto :fail
)
node -e "process.exit(+process.versions.node.split('.')[0] >= 20 ? 0 : 1)" || (
  echo  [X] Node.js 20 or newer is required. Install the LTS version from https://nodejs.org/
  goto :fail
)
for /f "delims=" %%v in ('node --version') do echo  [OK] Node.js %%v

rem ---- Backend
if not exist "backend\.venv\Scripts\python.exe" (
  echo.
  echo  Creating Python virtual environment...
  %PY% -m venv backend\.venv || goto :fail
)
echo  Installing backend packages...
"backend\.venv\Scripts\python.exe" -m pip install --upgrade pip >nul
"backend\.venv\Scripts\python.exe" -m pip install -r backend\requirements.txt || goto :fail

rem ---- Frontend
echo.
echo  Installing frontend packages...
pushd frontend
call npm install --no-fund --no-audit || (popd & goto :fail)
echo  Building the dashboard...
call npm run build || (popd & goto :fail)
popd

if not exist "backend\.env" copy "backend\.env.example" "backend\.env" >nul

echo.
echo  [OK] Setup complete. Run start.bat to open Backlink Hunter.
echo.
if /i not "%~1"=="--quiet" pause
exit /b 0

:fail
echo.
echo  Setup did not finish. Read the message above, fix it, then run setup.bat again.
echo.
pause
exit /b 1
