# V6 continuation and acceptance gates

Authority: Owner-authorized S02–S23; S24/S25 reserved. No paid calls, external disclosures, real infrastructure mutation or release authorization. Preserve O01–O18 and all 388 functional requirements. The supplied requirement register is not a completed audit.

## Baseline
Owner supplied corrected Windows V5 ZIP. Reported 59/59 tests passed with dedicated migrated PostgreSQL test database, Docker PG18 pgvector runtime on localhost 5433, separate PG16/Redis lab, 15 normal HTTP observations, and browser INC001 mock LangGraph/MCP/pgvector approval and fixture reset to RESOLVED. V5 evidence is owner-reported; the saved normal telemetry file is included. V6 changes have not been exercised on Owner Windows.

## V6 local sequence
1. Extract into separate D:\AGENTIC_AI_V6, retain V5. Create fresh Python 3.12 venv and install requirements and optional requirements. MCP is constrained below 2.
2. Run `python -m pytest -q -rs` with `P05_TEST_POSTGRES_URL` set to the separate migrated disposable test database if available; never point test URL to runtime DB. Expected 67 collected tests, actual local count to be recorded. Unit tests force memory/SQLite unless individual tests override. Existing Docker services and database should be preserved. No new migration is introduced by V6.
3. Run `python -m scripts.http_experiment` for independent local reproduction of the bounded HTTP experiment (overwrites only the experimental output directory). Keep supplied experiment evidence separately if comparing.
4. Exercise each Docker startup profile with lab/README.md instructions; collect actual outputs. Current loopback experiment does not establish Docker profile performance.
5. Verify app runtime using restricted application user, PostgreSQL port 5433, pgvector retrieval, MCP and distinct operator/approver identity. Repeat end-to-end browser tests; save audit/recovery evidence. Keep secrets in local environment only.

## Remaining implementation and acceptance blockers
- Live or locally hosted LLM provider integration, structured tool decisions, independent reasoning evaluation and safe fallback. No network calls without explicit authority. Current Supervisor remains mock deterministic.
- Full approved lab design, actual infrastructure fault-specific telemetry, independent truth, campaign splits and challenge evaluation. V6 startup profiles intentionally emulate failure conditions; not equivalent to full lab.
- Operational model training and acceptance thresholds, sustained recovery criteria, runtime model selection. Experimental HTTP model is not a replacement for existing fixture model.
- PostgreSQL/pgvector negative access tests and end-to-end V6 verification; optional SDK checks on target environment.
- Full per-requirement audit, unresolved open decisions, production readiness and Supervisor acceptance. Do not claim Platinum or 100% completion. Current gate AMBER.
