@echo off
setlocal
cd /d "%~dp0.."
if not defined P05_DATABASE_URL (echo FAIL - Set migration-owner P05_DATABASE_URL first & exit /b 1)
".venv\Scripts\python.exe" -m scripts.grant_runtime
if errorlevel 1 (echo FAIL & exit /b 1)
echo SUCCESS
