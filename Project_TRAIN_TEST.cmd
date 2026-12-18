@echo off
setlocal
cd /d "%~dp0"
echo AGENTIC AI - TECHNICAL RUNNER
if not exist ".venv\Scripts\python.exe" (
  echo Run Project_SETUP.cmd first.
  exit /b 1
)
echo 1. Run six fixture demonstrations
echo 2. Train CPU models locally (supplied models retained)
echo 3. Test supplied models and run regression tests
echo 4. Test locally trained models
echo 5. Start technical web console (tokens required)
echo 6. Quit
echo 7. Run V3 integrated fixture workflow
echo 8. Generate and test V3 experimental dataset
echo 9. Verify configured database
echo L. Verify actual local Ollama scenarios
echo B. Browser smoke test (requires Playwright and Chromium)
echo H. Verify configured monitoring interval (mock fixtures)
choice /c 123456789LBH /n /m "Select: "
if errorlevel 12 goto timing
if errorlevel 11 goto browser
if errorlevel 10 goto llm
if errorlevel 9 goto store
if errorlevel 8 goto experiment
if errorlevel 7 goto workflow
if errorlevel 6 exit /b 0
if errorlevel 5 goto web
if errorlevel 4 goto localtest
if errorlevel 3 goto test
if errorlevel 2 goto train
".venv\Scripts\python.exe" -m scripts.demo
goto result
:train
call CODES\Train_Model.cmd
goto result
:test
call CODES\Test_Model.cmd supplied
goto result
:localtest
call CODES\Test_Model.cmd local
goto result
:web
if not defined P05_OPERATOR_TOKEN if not defined P05_USERS_JSON (echo FAIL - Operator token or identity configuration required & exit /b 1)
if not defined P05_APPROVER_TOKEN if not defined P05_USERS_JSON (echo FAIL - Approver token or identity configuration required & exit /b 1)
".venv\Scripts\python.exe" -m scripts.check_identity
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m scripts.check_store
if errorlevel 1 exit /b 1
echo Technical console: http://127.0.0.1:8000/legacy
".venv\Scripts\python.exe" -m uvicorn src.api:app --host 127.0.0.1 --port 8000
goto result
:workflow
".venv\Scripts\python.exe" -m scripts.workflow_demo
goto result
:experiment
".venv\Scripts\python.exe" -m scripts.experiment_v3
goto result
:store
".venv\Scripts\python.exe" -m scripts.check_store
goto result
:llm
".venv\Scripts\python.exe" -m scripts.local_llm_verify
goto result
:browser
".venv\Scripts\python.exe" -m scripts.v9_browser_smoke
goto result
:timing
".venv\Scripts\python.exe" -m scripts.health_monitor_demo
goto result
:result
if errorlevel 1 (echo FAIL & exit /b 1)
echo SUCCESS
exit /b 0
