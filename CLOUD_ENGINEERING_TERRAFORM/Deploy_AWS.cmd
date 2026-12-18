@echo off
setlocal
cd /d "%~dp0"
py -3.12 cloud_deploy.py %*
if errorlevel 1 (echo [RED] Operation stopped. Review the messages above.& exit /b 1)
echo [GREEN] Requested operation completed.
