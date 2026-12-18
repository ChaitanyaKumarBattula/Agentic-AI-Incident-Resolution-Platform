@echo off
setlocal
cd /d "%~dp0.."
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
".venv\Scripts\python.exe" -m scripts.train --origin local
if errorlevel 1 exit /b 1
echo SUCCESS
