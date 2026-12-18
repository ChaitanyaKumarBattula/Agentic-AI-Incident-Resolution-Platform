# Agentic AI Incident Resolution Platform — V8

Local, CPU-only demonstration of a human-approved incident investigation workflow. V8 builds on the owner-verified V7 archive and its Ollama correction. The technical runner remains available. The new presentation application has a login, Home, Manual Reporting and Automatic Detection. Both modes use controlled simulated workloads; no production infrastructure is changed.

## Windows installation (once per new project directory)

Extract the ZIP into `D:\AGENTIC_AI_V8`. Keep the existing V7 directory, `p05-postgres` container and its database volume, and Ollama installation. From the V8 directory, run `call CODES\Setup.cmd && call CODES\Setup_Optional.cmd`. Python 3.12 is used. No new migrations or model training are required if the existing V7 database and models are intact. Do not reset the database volume.

## Launch the presentation application

Double-click `Project_RUN.cmd` (or run it in CMD). It checks the optional SDKs, starts Docker Desktop if installed but not running, starts the existing `p05-postgres` container if stopped, checks/starts Ollama and verifies that `qwen2.5:1.5b` is already installed. It checks the existing PostgreSQL migration head and starts the application with PostgreSQL, pgvector, MCP and local Ollama enabled; it opens Chrome, or the default browser if Chrome is unavailable. The app binds only to `127.0.0.1:8000`. No service installation, image download, schema migration or real fault injection is performed by this launcher.

The first launch requires the existing `p05_app` database password on Docker port 5433, unless the correct application database URL is already configured. You may opt to save it to `.launch.local.json` for subsequent launches. That file contains a local password in plaintext and must be kept private, excluded from Git and ZIPs. Declining storage is safer; the password is requested each time. No administrator password is needed. If port 8000 is occupied, stop the previous server first.

| Demo role | User ID | Password |
|---|---|---|
| Duty Engineer | DemoEngineer | DemoOnly123 |
| Approver | Approver123 | Approver@123 |

These are intentionally predefined **local demonstration credentials**, not suitable for external deployment. The server uses salted password hashes, an expiring HttpOnly SameSite cookie and distinct principals. Approval still needs a separately authenticated approver and an assigned, exact plan. API bearer authentication remains available for the technical console. Use local environment overrides `P05_OPERATOR_PASSWORD` and `P05_APPROVER_PASSWORD` if desired. Do not expose the server to other machines.

## Demonstrate the workflow

1. Login and choose **Manual Reporting** or **Automatic Detection**. The horizontal menu includes Home, both modes and Logout.
2. Manual Reporting retains the six-scenario dropdown and optional description. Register the reported incident and click Investigate. The selected workload is an isolated emulation, explicitly labelled. A separate text-only report without connected observations escalates safely if investigated.
3. Automatic Detection starts a new simulator session when opened. A row is generated every two seconds, with seven columns: UTC timestamp, database pool %, CPU %, memory %, service UP/DOWN, query ms and disk %. The upper panel displays the current readings and recent rows. After two or three healthy rows, the independent threshold detector registers one incident and automatically initiates the existing workflow. Its source is displayed as `AUTO_DETECTED` (ledger value `automatic`). The generator never passes the hidden scenario label to the detector or agents.
4. During investigation and while approval is pending, the same simulated fault remains active. The lower panel displays findings after investigation returns, and shows the status while it runs. The health monitor keeps refreshing independently. Load and assign the approver, enter the approver credentials, approve and execute the approved correction. The previous fixture-only security boundaries remain. The monitor then observes three consecutive healthy rows before it permits the next fault. If the incident is rejected, unresolved, escalated or recovery fails, no new fault is introduced. Restart manually to continue after an escalation.
5. Every completed cycle covers the six scenarios once in shuffled order; the next cycle is reshuffled. Leaving Automatic Detection (including Home, Manual Reporting or Logout) stops the simulator. Browser closure sends a stop request, with a 10-second lost-heartbeat fallback. An already-running LLM request cannot be forcibly cancelled; no new telemetry is generated once stopped, cleanup waits for that request, and pending fixture grants are revoked. Returning to Automatic Detection after cleanup begins a fresh cycle.
6. Generated health records are saved under `reports/health_telemetry/<session-id>.csv`. There is no finite replay input or static dataset dependency. `reports/v8-health-sample.csv` is an actual eight-row timing-test sample, not a runtime input or ML training dataset. The synthetic health percentages are mapped from real in-process fixture observations; they are not production CPU, memory or disk measurements.
7. The incident report shows named agent activity in the audit timeline. Raw evidence is retained. Recovery remains fixture-level verification, not certified operational stability.

## Technical runner and tests

`Project_TRAIN_TEST.cmd` remains the technical menu for training, model reload, fixture demonstrations and checks. Its option 5 retains the token-based technical console at `http://127.0.0.1:8000/legacy` for compatibility. Use the new launcher for the presentation login. From the V8 environment, `python -m pytest -q -rs` runs regression and V8 tests. To exercise the optional PostgreSQL test, set `P05_TEST_POSTGRES_URL` to the existing dedicated **test** database, not `p05_db`, before pytest. `python -m scripts.health_monitor_demo` reproduces an actual two-second monitoring sample in disposable SQLite with mock diagnostics and test-only approvals. `python -m scripts.v8_browser_smoke` is the browser test (requires separately installed Playwright and Chromium).

## Evidence and limitations

See `IMPLEMENTATION_REPORT.md`, `reports/v8-pytest.log`, `reports/v8-health-timing.json`, `reports/v8-browser.log` and `docs/requirements.csv`. V8 code/API tests passed in the build environment; optional integration and real browser checks remain to be performed on Windows. The previous V7 live LLM report is preserved. No new model was trained; original supplied/local models and training datasets are retained. All 388 requirements are preserved and the relevant evidence rows updated, but the complete requirements audit, independent operational model validation, approved stability criteria and Supervisor acceptance remain outstanding. No Platinum or production acceptance is claimed. Historical readme and reports are retained under `docs/` and `reports/`.
