@echo off
setlocal EnableExtensions
title Backlink Hunter
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" goto :setup
if not exist "frontend\dist\index.html" goto :setup
goto :run

:setup
echo  First run: installing Backlink Hunter...
call setup.bat --quiet || exit /b 1

:run
cd backend
".venv\Scripts\python.exe" -m app %*
if errorlevel 1 pause
