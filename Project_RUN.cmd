@echo off
setlocal
cd /d "%~dp0"
title Agentic AI Incident Resolution Platform
cls
echo ============================================================
echo           AGENTIC AI INCIDENT RESOLUTION PLATFORM
echo ============================================================
echo.
if not exist ".venv\Scripts\python.exe" (
 echo Python environment is missing. Run Project_SETUP.cmd first.
 pause
 exit /b 1
)
where docker >nul 2>&1
if errorlevel 1 (
 echo Docker CLI was not found. Install Docker Desktop and reopen CMD.
 pause
 exit /b 1
)
:docker_check
docker info --format "{{.ServerVersion}}" >nul 2>&1
if not errorlevel 1 goto launch
echo Docker Desktop is not ready.
echo Please start Docker Desktop and allow it to initialise.
choice /c RQ /n /m "Press R to retry or Q to quit: "
if errorlevel 2 exit /b 0
goto docker_check
:launch
echo Docker Engine is ready.
echo Checking PostgreSQL, Ollama and application dependencies...
echo.
echo Application URL: http://127.0.0.1:8000
echo Press Ctrl+C in this window to stop the server.
echo If CMD asks Terminate batch job, answer Y.
echo ============================================================
set PYTHONUNBUFFERED=1
".venv\Scripts\python.exe" -m scripts.launch_application
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" (
 echo Application server stopped.
 exit /b 0
)
echo Application did not exit normally. Review the messages above.
pause
exit /b %RC%
