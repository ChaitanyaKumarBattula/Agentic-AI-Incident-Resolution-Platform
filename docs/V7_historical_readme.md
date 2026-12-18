# AGENTIC_AI — P05 accelerated prototype V2

This is a runnable offline prototype, not an accepted enterprise release. It uses an instrumented, bounded Python/SQLite fixture workload, **not** the designed Docker lab. Models are genuinely fitted on fixture-derived measurements. No real infrastructure mutations, no external calls and no LLM claims. Do not expose the API outside loopback.

## Windows CMD (not tested on Windows)
Extract the ZIP, enter `AGENTIC_AI`, install Python 3.12 x64 if unavailable (requires compatible wheels), and run `CODES\Setup.cmd`. Then run `Project_TRAIN_TEST.cmd`. The recorded requirements reflect the Linux execution environment, not a validated Windows lock. If install fails, stop and report the error. No global install is performed by the script.

Menu 1 runs six fixture cases. Menu 2 genuinely trains models on the bundled prototype dataset into `models/local/`; it does not overwrite `models/supplied/`. Menu 3 reloads supplied models and runs the regression tests. Menu 4 reloads local models (regression tests currently exercise supplied models). Trust the ZIP and its origin before using joblib; an attacker can replace both a model and its manifest. For the UI, set two distinct private tokens of at least 20 characters in your own CMD session (`set P05_OPERATOR_TOKEN=...` and `set P05_APPROVER_TOKEN=...`), then menu 5; browse http://127.0.0.1:8000. The minimal UI registers and views cases; fixture investigation/approval/execution are demonstrated via CLI, not connected through UI. Never use these prototype tokens for a deployed system.

## Linux reproduction
From root: `python -m pip install -r requirements.txt`, `python -m scripts.test_model`, `python -m pytest -q`, `python -m scripts.demo`. The dataset generator `python -m scripts.generate` replaces prototype dataset files, so run it only on a copy; the supplied models refer to the original dataset hashes. Train local with `python -m scripts.train --origin local`. No GPU required. Avoid reusing this exploratory holdout for final model selection.

## Evidence
- `reports/generation.log`, `datasets/manifest.json`: actual fixture measurement generation (two immediate samples, not 120-second episodes).
- `models/supplied/manifest.json`, `reports/<run_id>/`: actual training, frozen prototype holdout, independent reload.
- `reports/demo.json`: executed fixture cases, grants, evidence and recovery checks.
- `reports/pytest.log`, `reports/pytest.xml`: actual regression test run.
- `docs/requirements.csv`: all 388 original requirements; no full FR acceptance is asserted.
- `docs/architecture_source_tables.txt`: source architecture and trace matrices, retained for continuation.
- `docs/milestones.csv`: status S02–S23. No step is accepted by the Supervisor.

Continue with Windows/Docker preflight, true lab and 35-episode pilot, final dataset/holdout lock, genuine infrastructure models, real MCP, LangGraph and Postgres, hybrid retrieval, authenticated case-scoped controls, safe executor, complete UI, detailed tests for all 388 FRs, then independent evaluation and release. S24/S25 reserved. See implementation report for limitations.

## V2 additions and limitations
Run `python -m scripts.mock_demo` for direct mock diagnostic routing; `python -m scripts.calibrate` for development-only calibration. No real LLM calls. Optional dependencies in requirements-optional.txt are proposed and not resolved here. For PostgreSQL only, install optional dependencies, set P05_DATABASE_URL locally and run CODES\Migrate_DB.cmd after provisioning database and pgvector with an administrator; migration SQL generated offline but not executed on a database. The API still uses SQLite and does not auto-load .env. Existing SQLite V1 cases lack ACLs and are denied through V2 API; no automatic ACL backfill. Use a fresh isolated V2 project directory and retain V1 separately. Do not overwrite your local environment or secrets. See V2 report for incomplete modules and continuation steps. No production deployment or final acceptance.

## V3/V4 cumulative checkpoint (this section supersedes older descriptions)
The V3 integrated fixture workflow is available via menu 7. Menu 8 generates a fresh V3 experimental dataset; menu 9 checks database readiness. For the browser fixture workflow explicitly set `P05_ENABLE_FIXTURE_UI=1` before menu 5; default is disabled. Set separate operator and approver tokens of at least 20 characters. Use the assigned approver identity to approve, then switch back to operator for fixture execution. No real actions are enabled. Optional SDKs are installed with `CODES\Setup_Optional.cmd`; MCP is constrained to 1.x. V2 passed 29 tests on Owner Windows after the MCP pin; V3/V4 Windows remains unverified.

PostgreSQL: read the provisioning scripts before running them; use a disposable database and migration owner, not production. Apply migrations and runtime grants with the documented administrator/migration-owner configuration. Run `CODES\Seed_Runbooks.cmd` using the migration-owner URL to insert project runbooks without overwriting existing revisions. Set runtime URL with least privilege, `P05_STORE=postgres` for ledger and independently `P05_RETRIEVAL_BACKEND=postgres` for vector retrieval. This mode is lexical hashing, not semantic embeddings; live testing is pending. Default remains SQLite and in-memory retrieval. No credentials supplied in this package.

Run `python -m scripts.anomaly_v4` to reproduce a new normal-only simulator experiment. The saved V4 experiment is separate from V1/V2 and V3 datasets. No replacement of runtime models. See `IMPLEMENTATION_REPORT.md` for exact evidence and limitations. V3/V4 are development checkpoints, no acceptance or production deployment.

## V5 pilot
See `lab/README.md` for the separate opt-in read-only HTTP pilot. Docker unverified. Fixture recovery uses three spaced probes; operational stability remains unapproved.

## V6 development candidate
See docs/V6_continuation.md and IMPLEMENTATION_REPORT.md for execution evidence, local testing and remaining blockers. The existing runtime model is unchanged.
