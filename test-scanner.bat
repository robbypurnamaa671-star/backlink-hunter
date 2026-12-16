@echo off
rem Runs the automated tests, then a live scan of a few real domains (small batch, polite).
rem Usage: test-scanner.bat example.com wikipedia.org yourblog.com
cd /d "%~dp0backend"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -q pytest
".venv\Scripts\python.exe" -m pytest -q
".venv\Scripts\python.exe" -m app.tools.live_test %*
pause
