@echo off
setlocal
cd /d "%~dp0"
title Agentic AI - First-time setup
 echo ============================================================
 echo AGENTIC AI - FIRST-TIME SETUP AND VERIFICATION
 echo ============================================================
py -3.12 --version >nul 2>&1
if errorlevel 1 (
 echo Python 3.12 is missing. Install it with the Python launcher enabled.
 echo https://www.python.org/downloads/windows/
 echo Optional command: winget install --id Python.Python.3.12 -e
 goto prerequisites
)
where docker >nul 2>&1
if errorlevel 1 (
 echo Install Docker Desktop with WSL 2: https://docs.docker.com/desktop/setup/install/windows-install/
 echo Optional command: winget install --id Docker.DockerDesktop -e
 goto prerequisites
)
where ollama >nul 2>&1
if errorlevel 1 (
 echo Install Ollama: https://ollama.com/download/windows
 echo Optional command: winget install --id Ollama.Ollama -e
 goto prerequisites
)
:docker
 docker info --format "{{.ServerVersion}}" >nul 2>&1
if errorlevel 1 (
 echo Please start Docker Desktop and allow it to initialise.
 choice /c RQ /n /m "R - Retry, Q - Quit: "
 if errorlevel 2 goto cancelled
 goto docker
)
call CODES\Setup.cmd
if errorlevel 1 goto fail
call CODES\Setup_Optional.cmd
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m scripts.setup_project
if errorlevel 1 goto fail
 echo SUCCESS - Setup and selected verification checks completed.
 echo Review any optional checks skipped above, then run Project_RUN.cmd.
 pause
 exit /b 0
:cancelled
 echo CANCELLED - Setup not completed.
 pause
 exit /b 1
:prerequisites
 echo After installation or any required restart, open a new CMD and rerun Project_SETUP.cmd.
 pause
 exit /b 1
:fail
 echo FAIL - Setup did not complete. Review the preceding message and retry.
 pause
 exit /b 1
