@echo off
setlocal
cd /d "%~dp0.."
if not defined P05_DATABASE_URL (echo FAIL - Set migration-owner database URL & exit /b 1)
".venv\Scripts\python.exe" -m scripts.seed_runbooks
if errorlevel 1 exit /b 1
echo SUCCESS
