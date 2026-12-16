@echo off
rem Development mode: backend with auto-reload + Vite dev server with hot reload.
cd /d "%~dp0"
start "Backlink Hunter API" cmd /k "cd backend && .venv\Scripts\python.exe -m app --reload"
start "Backlink Hunter UI" cmd /k "cd frontend && npm run dev"
timeout /t 4 >nul
start "" http://localhost:5173
