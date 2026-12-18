# P05 — Cumulative V4 engineering checkpoint

**Verdict: AMBER — not final acceptance.** V3 working tree recovered and extended in this turn. V2 Windows evidence was supplied by Owner: 29 passed, MCP 1.30.0, six fixture demonstrations and local training/reload. No new Windows run claimed. V3 evidence retained, including integrated fixture workflows and experimental data. This batch added a distinct normal-only anomaly experiment and wired opt-in pgvector lexical retrieval, ingestion and scope/failure tests. No paid services or real infrastructure actions.

## Actual evidence
- `reports/v4-pytest.log`: 50 passed, 4 skipped, zero failures. Skips cover optional MCP/LangGraph and live PostgreSQL; SDKs/drivers unavailable in this environment. V4 adapter tests use test doubles, not live DB evidence.
- `reports/v3-workflow.json` and `.log`: six isolated fixture resolutions, normal unresolved. Ten roles are typed activity records in deterministic orchestration, not independently reasoning LLM agents. Sustained stability unverified.
- `reports/v3-experiment.log`: 504 measured in-process simulator episodes, 42 mixed-window challenges; classification 126/126, anomaly 36/108, 0/18 normal false alarms. Not final holdout or actual infrastructure telemetry.
- `reports/v4-anomaly.log`, `experiments/anomaly_v4/`: fresh 378 simulator episodes, 126 per split, normal-only fit on 18 training normals, threshold frozen from validation normals, 108/108 fault detections and 0/18 normal false alarms on separate campaign holdout. This simple maximum standardized deviation uses explicit fixture counters and may overperform on separable simulation; the small normal sample cannot establish production false-alarm rate. Artifact reloaded for evaluation. Runtime model unchanged. Prior V3 results retained.
- `src/persistence.py`, `src/retrieval.py`, `scripts/seed_runbooks.py`: opt-in PostgreSQL vector retrieval with SQL case/status/scope filtering, defensive postfilter, no silent fallback on errors; ingestion is insert-only. Live schema/permissions/queries not tested. In-memory hybrid remains default; PostgreSQL mode is vector-only lexical hashing, not semantic or full hybrid DB search.
- `reports/v3-migration.sql`: offline two-revision SQL; no live migration. `db/`, `CODES/` include provisioning and grant scripts; do not run on production.
- V3 browser test blocked by environment; HTTP fixture lifecycle tests passed. V3 two new notebooks retained with outputs. No additional notebook execution claimed in this batch.

## Outstanding gates
Actual isolated Docker e-commerce lab, approved pilot/cadence, infrastructure telemetry and independent acceptance dataset; live LangGraph/MCP expanded path and live DB; durable multi-worker semantics; approved stability window, live provider approval/evaluation; full 388-FR assertion audit and independent acceptance. Existing requirement register and O01–O18 preserved; no blanket completion claim. S24/S25 reserved. No percentage assigned without a defensible audit. No new credentials required.

## Continuation
Use cumulative V4 ZIP, keep previous releases separate. Run internal regression and environment-specific optional integration tests before acceptance. Resolve open decisions with Supervisor/Owner at appropriate gates. Preserve prior experiment and runtime artifacts; do not tune using these holdouts as final acceptance data. No background work continues after response.
