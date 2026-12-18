@echo off
setlocal
cd /d "%~dp0.."
where psql >nul 2>&1
if errorlevel 1 (echo FAIL - PostgreSQL psql not on PATH & exit /b 1)
echo WARNING - Dedicated local development database p05_db only.
echo This creates roles/database if absent and prompts to set their passwords.
choice /c YN /n /m "Proceed with local database provisioning? [Y/N] "
if errorlevel 2 exit /b 1
psql -X -h 127.0.0.1 -p 5433 -U postgres -W -d postgres -f db\provision.psql
if errorlevel 1 (echo FAIL & exit /b 1)
echo SUCCESS
