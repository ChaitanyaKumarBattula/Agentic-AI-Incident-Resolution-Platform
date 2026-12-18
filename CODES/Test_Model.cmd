@echo off
setlocal
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m scripts.test_model --origin %1
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest -q
if errorlevel 1 exit /b 1
echo SUCCESS
