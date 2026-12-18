# P05 V7 — development candidate (AMBER)

Baseline: distributed V6 ZIP, preserving prior code and evidence. Owner reported 67/67 Windows tests and integrated mock workflow, seven bounded Docker profiles and recovery. Raw local V6 telemetry was not uploaded. V7 is not final acceptance.

## Implementation and execution
- Optional local Ollama structured read-only diagnostic selector, wired into workflow. Fixed loopback endpoint; explicit opt-in; bounded output, allowlist, no redirects or proxies; numeric evidence only. Six new tests use simulated responses or failure injection, not actual LLM inference. Mock remains default. No paid or external calls made.
- New CPU robustness experiment: 175 fresh bounded loopback episodes, five campaigns, 70 training / 35 validation / 70 holdout. Profile-specific logical counters removed from model features. Three logistic configurations selected on validation only. Holdout accuracy 87.1429%; macro F1 83.8782%. Not independent operational validation. Runtime models unchanged. Raw observations, CSV, model hash and confusion matrix retained under experiments/robustness_v7.
- Actual V7 test run: 69 passed, 4 skipped, 0 failed (73 total). Skips are LangGraph, two MCP checks and PostgreSQL. See reports/v7-pytest.log. No V7 Windows or Docker run here.
- Requirements register retains all 388 IDs; statuses {'NOT_STARTED': 339, 'PARTIAL_NOT_ACCEPTED': 45, 'PARTIAL_TESTED': 4}. No requirement formally accepted. This is a status review, not a full requirement-by-requirement assertion audit.
- No new database migrations. Existing notebooks preserved; no additional notebook executed.

## Remaining blockers
Actual local model inference and evaluation; independent real infrastructure fault campaigns and truth labels; operational model acceptance and recovery thresholds; full requirement assertion coverage; unresolved O01–O18 and Supervisor acceptance. No Platinum or release claim. See docs/V7_continuation.md.
