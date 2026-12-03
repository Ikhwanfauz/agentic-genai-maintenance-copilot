# Verified Pre-V2 Baseline

**Date:** 2026-12-01  
**Reference:** integration worktree baseline commit `0a62e5a4c664d558d3111f3bd982bb2a05add28a`  
**V2 worktree:** `C:\Users\ikhwa\maintenance-copilot-v2` on `upgrade/v2`  
**Purpose:** record the starting state without implying a production readiness certificate.

## 1. Repository and isolation

| Item | Observed state |
| --- | --- |
| Original main worktree | `C:\Users\ikhwa\agentic-genai-maintenance-copilot`; local `main` at `38bb62e` at audit time |
| Integration worktree | `C:\Users\ikhwa\maintenance-copilot-integrations`; `feature/maintenance-integrations` at `0a62e5a` |
| V2 implementation worktree | `C:\Users\ikhwa\maintenance-copilot-v2`; branch `upgrade/v2` at `0a62e5a` |
| Protected annotated tag | `pre-v2-integrations-baseline-20261201` points to baseline commit |
| Current remote context at audit | `origin/main` at `a7cf753`, already merged integration PR; do not force-reset or rebase |
| Worktree status | Clean after all baseline checks and Codex read-only audit |

The original repository, integration worktree, and backups must remain untouched unless the owner separately approves an operation. Initial V2 checkout had **no `.env` and no `.venv`**; a separate V2-only virtual environment was subsequently created. Secrets have never been copied into the handover package.

## 2. Backups and recovery smoke tests

- Local file backup: `C:\Users\ikhwa\MaintenanceCopilot_Backups\integrations_preV2_20261201_105805` (contains local sensitive data; keep private and offline).
- `robocopy /L` comparison: 435 files, 55 directories, **0** mismatches, failed copies, or extra files at that checkpoint.
- Archive `postgres_volume.tar.gz`: 9,838,090 bytes; tar integrity tested; SHA-256 `FDA6632EA971686B64FF3E9C1DCCBA26D8D25B4275986BF3F5D58FB14807E592`.
- Archive `runtime_volume.tar.gz`: 83,777,017 bytes; tar integrity tested; SHA-256 `B7C672AC2FC0FC5F093E506C0DDE6BBECF9185733470EA5AFD287084F417B2A1`.
- Self-contained Git bundle created and independently cloned in `C:\Users\ikhwa\MaintenanceCopilot_Recovery_Test_20261201` at `0a62e5a`, clean. Post-tag bundle `maintenance-copilot-git-posttag.bundle` verified complete (861 objects), SHA-256 `9828B84271E25BE55CCACACD109CB57050ACA9D9FE59BA410D7E303D43D3A24C`.
- PostgreSQL 17 archive restored into isolated test-only volume `maintenance-copilot-v2-restore-test-20261201`. Offline container read-only SQL checks succeeded against database `maintenance_copilot` as role `maintenance`; PostgreSQL 17.12, pgvector extension 0.8.7, Alembic revision `6f4506da2226`.
- Restored data checkpoint: 11 tables including `alembic_version`; 2,582 application rows across 10 app tables. This was a **restore smoke test**, not full referential-integrity or application recovery testing. Runtime volume archive was verified as a tarball but **not independently restored**.
- Both original and restore-test PostgreSQL containers were exited after the test. The isolated restore-test volume remained allocated at the checkpoint. **Never use it as V2 development data.**

## 3. Python and tests

- Project/CI Python target: **3.11**. Isolated V2 environment: Python **3.11.18**, created with `uv`.
- Dependencies installed from `requirements-dev.txt`; `uv pip check` passed.
- `python -m pytest --collect-only -q`: **536 collected** with no collection errors.
- Full regression: **531 passed, 5 skipped, 0 failed in 27.74 s**, with `RUN_POSTGRES_TESTS=0`, `HF_HUB_OFFLINE=1`, and `TRANSFORMERS_OFFLINE=1`; no `.env` in V2.
- Ruff formatting: **197 files already formatted**, exit 0.
- Ruff lint: **All checks passed**, exit 0.
- Additional scoped baseline: 15 selected tests passed in 9.85 s.
- Git working tree remained clean.

**Skipped tests:** five PostgreSQL/pgvector opt-in tests in `tests/test_pgvector_store.py` gated by `RUN_POSTGRES_TESTS=1`. Historical README/demo documentation reports a prior environment where all 536 passed **with PostgreSQL enabled**; that historical statement is **not** the result of the isolated V2 baseline execution. Do not claim otherwise.

## 4. Local runtime smoke results

| Check | Verified output | Limitation |
| --- | --- | --- |
| FastAPI local startup | `GET http://127.0.0.1:18765/health` → `status: healthy`, `service: Agentic GenAI Maintenance Copilot`, `version: 0.1.0` | Health is static metadata; does not prove DB or model readiness |
| Streamlit local startup | `/_stcore/health` → HTTP 200; `/` → HTTP 200 | Serving a page does not prove interactive full-stack E2E |
| Cleanup | Temporary processes stopped; Git clean | No live investigation performed |

No live model provider calls, new paid API calls, or V2 Docker Compose startup were performed for these smoke checks.

## 5. Existing architecture at this commit

- Streamlit dashboard; typed HTTP client; FastAPI routes for `/health`, investigation start/read/approval, asset last-service and latest-temperature.
- LangGraph with four deterministic tools: asset details, maintenance history, sensor analysis, engineering-document search.
- Structured `MaintenanceDiagnosis`, evidence ledger/citation allowlist, abstention and grounded-only work-order proposal gate.
- SQLAlchemy, PostgreSQL application data and pgvector document retrieval in Docker; Alembic migration lineage with two migrations.
- SQLite LangGraph checkpoint saver; default local settings also refer to SQLite. **Do not infer PostgreSQL checkpoint durability from PostgreSQL application data.**
- Human-in-the-loop interrupt/approval and idempotent proposals; persisted runs, steps, tool calls, token counters.
- 15 committed scripted evaluation scenarios; Telegram/n8n and MCP integrations; Docker, CI and Azure infrastructure templates.

## 6. Known risks and gaps from Codex read-only architecture audit

**Source:** owner-supplied `Milestone 0E — Architecture and gap audit` report, produced on clean `upgrade/v2` at baseline commit. Use exact repository file/line references in the original report for evidence.

**High-priority:** no verified API caller/approver identity or RBAC; approval concurrency and DB/checkpoint partial-failure reconciliation gap; caller-provided `thread_id` can be reused; routine startup can fail after legitimate work-order/approval activity; duplicate Compose project/resource naming across worktrees; `/health` is not a dependency-readiness check.

**Further improvement:** missing comprehensive retention/redaction/deletion policy; AI usage recorded but no functional cost estimator or cumulative budget enforcement; relevance/coverage citation validation does not prove semantic truth of every free-text claim; limited benchmark/live-evaluation evidence; unverified hosted deployment.

## 7. Not yet verified in the V2 environment

- Five PostgreSQL integration tests with a **new isolated** test database and safe opt-in.
- Full FastAPI → PostgreSQL → LangGraph → hosted model end-to-end investigation, approval and restart.
- Simultaneous approvals, approval commit vs graph resume crash boundary, replay and checkpoint recovery after restart/replica replacement.
- Hosted auth/access policy, live Telegram/n8n/MCP connectivity, alert suppression, operational availability, provider usage reconciliation, performance baselines and live-model quality.
- Full restore of runtime checkpoint archive and full database consistency checks.

## 8. Non-negotiable regression baseline

For each milestone, distinguish the original measurement above from **new tests collected and passed**. Preserve the original application features; do not delete old tests to report higher pass rates. Maintain isolated execution, no credentials in logs, no live inference without budgeted opt-in, and avoid original Compose resource collisions.
