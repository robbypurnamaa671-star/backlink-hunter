@echo off
rem Optional: enables JavaScript rendering for sites that show no content without JavaScript.
rem Downloads Chromium once (about 150 MB). Then set BH_USE_PLAYWRIGHT=true in backend\.env
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
"backend\.venv\Scripts\python.exe" -m pip install playwright || goto :end
"backend\.venv\Scripts\python.exe" -m playwright install chromium || goto :end
echo.
echo Done. Now open backend\.env and set:  BH_USE_PLAYWRIGHT=true
echo Then restart Backlink Hunter.
:end
pause
