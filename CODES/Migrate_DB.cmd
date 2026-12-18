@echo off
setlocal
cd /d "%~dp0.."
if not defined P05_DATABASE_URL (echo FAIL - Set P05_DATABASE_URL locally first & exit /b 1)
".venv\Scripts\python.exe" -m alembic upgrade head
if errorlevel 1 (echo FAIL & exit /b 1)
echo SUCCESS
