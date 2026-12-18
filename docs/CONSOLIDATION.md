# Consolidated release notes

## Entrypoints
- `Project_SETUP.cmd`: guided fresh-PC setup. Missing Python 3.12, Docker Desktop/WSL 2 and Ollama installations are guided manually; Windows restart may be required. Installs Python packages, provisions dedicated PostgreSQL/pgvector when absent, runs migrations and grants, seeds runbooks, checks runtime, downloads missing Qwen model and runs model reload and regression. Optional Redis, disposable PostgreSQL test database and actual LLM checks are prompted. Existing database data and role passwords are retained.
- `Project_RUN.cmd`: regular application launcher; Docker readiness retry/quit; Ctrl+C stops server.
- `Project_TRAIN_TEST.cmd`: existing technical menu plus local LLM, browser and monitoring timing checks. The optional browser test requires Playwright and Chromium installation. The GUI defaults to supplied models; retraining does not switch the GUI automatically.

## Cleanup
Removed redundant root launchers, empty `cd` file, saved local database credential file, Python bytecode/cache, pytest cache, local runtime telemetry and obsolete patch instructions/checksums. Replaced the editable demo login file with generic demo-only credentials. Kept model bundles (including local models), datasets, notebooks, historical evidence, migration and test assets. Do not commit private local settings or actual passwords. Extract to a new folder rather than overlaying the old installation: overlay extraction does not remove obsolete files. Existing Docker volumes are not touched. Local configuration will be requested again when launching. The original uploaded archive is unchanged.

## Validation and limitations
- Existing regression suite: 97 passed, 5 skipped (LangGraph/MCP or dedicated PostgreSQL resources unavailable). Subsequent targeted login test passed after adding explicit alternate-username coverage.
- Supplied model reload: 70 fixture samples, accuracy 1.0, macro F1 1.0, 60 detected fault samples, one normal false alarm. These are simulated fixture results, not production accuracy.
- Dashboard JavaScript syntax and simulated UI state tests passed. Python compile checks passed.
- Adapted old login tests to the already-existing demo-only permissive login behaviour; kept the configured internal identity, role and technical API policy. Empty passwords are rejected by request validation. Updated obsolete timing label and timing probe for configured five-second interval; the updated timing probe was not run here.
- Windows CMD execution, Docker provisioning, live PostgreSQL/MCP/Ollama integration, browser smoke and the full fresh-PC procedure have not been executed in this environment. Do not claim these passed. Historical reports describe their original version and scope.
