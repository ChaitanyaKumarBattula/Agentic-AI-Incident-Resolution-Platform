@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (echo FAIL - Run CODES\Setup.cmd first & exit /b 1)
".venv\Scripts\python.exe" -m pip install -r requirements-optional.txt
if errorlevel 1 (echo FAIL & exit /b 1)
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 (echo FAIL & exit /b 1)
echo SUCCESS
