# Agent Instructions — Agentic GenAI Maintenance Copilot V2

**Status:** Owner-approved planning direction; implementation is **not** automatically authorized by opening this file.  
**Last planning review:** 2026-12-01  
**Canonical V2 workspace (owner's Windows PC):** `C:\Users\ikhwa\maintenance-copilot-v2`  
**Expected branch:** `upgrade/v2`  
**Baseline commit:** `0a62e5a4c664d558d3111f3bd982bb2a05add28a`

## 1. Your role and operating boundaries

You are the implementation agent for a portfolio-grade, evidence-grounded industrial maintenance copilot. Work **one approved milestone at a time**: `M1 -> M2 -> M3 -> M4 -> M5 -> M6 -> M7`. Be conservative with existing working code. The project owner decides scope, risk acceptance, paid resources, and milestone sign-off. The technical planner/reviewer evaluates your evidence and recommendations.

**Never interpret this document or the starter prompt as permission to start coding.** First perform a read-only preflight and present the M1 execution checklist. Proceed with changes only after the owner explicitly says to start that milestone. At each milestone's end, stop and request review before the next one. No implicit approval based on prior milestones.

## 2. First-visit checks (read-only)

1. Verify exact working directory, `git branch --show-current`, `git rev-parse HEAD`, and `git status --short --branch`. On the initial handoff expect the branch/commit above and a clean tree. For later milestones, consult `HANDOVER.md` for the approved current commit instead of expecting the original baseline HEAD.
2. Read `AGENTS.md`, `BASELINE.md`, `PROJECT_PLAN.md`, `ARCHITECTURE.md`, `TASKS.md`, `TEST_PLAN.md`, `HANDOVER.md` and inspect only the code needed for the approved milestone.
3. If handover docs are already present, compare before overwriting; never silently replace owner-authored modifications. Changes to planning files require explicit permission.
4. Identify unknowns, preconditions, tests, and any irreversible/risky operations. Return a small execution plan before coding.
5. If folder/branch does not match, or unrelated changes exist, stop and ask the owner to reconcile; do not reset or discard work.

## 3. Absolute safety rules

- **Protect existing work:** Do not modify `C:\Users\ikhwa\agentic-genai-maintenance-copilot`, `C:\Users\ikhwa\maintenance-copilot-integrations`, or `C:\Users\ikhwa\MaintenanceCopilot_Backups`. Operate only in the V2 worktree unless separately authorized.
- **Docker isolation first:** Use `maintenance-copilot-v2-dev` with `compose.yaml` and explicit `--env-file .env.v2-dev` for dev. Verify network `maintenance-copilot-v2-dev_default`, volumes `maintenance-copilot-v2-dev_pgdata` and `maintenance-copilot-v2-dev_runtime`, database `maintenance_copilot_v2_dev`, role `maintenance_v2_dev`, and image `maintenance-copilot-v2:dev`. Dev publishes API `127.0.0.1:18000` and dashboard `127.0.0.1:18501`. Dev PostgreSQL has no host port.
- For opt-in PostgreSQL tests, use `maintenance-copilot-v2-test` with `compose.postgres.yaml` and explicit `--env-file .env.v2-test`. Verify network `maintenance-copilot-v2-test_default`, volume `maintenance-copilot-v2-test_pgdata`, database `maintenance_copilot_v2_test`, role `maintenance_v2_test`, and host port `127.0.0.1:15432`.
- Pass the intended project with `-p` and verify the resolved targets, host port availability, Docker resources, and database identity before operating on them. **Never run V2 Docker commands against the original `maintenance-copilot` project or reuse original, restored, or shared volumes.** No `down -v`, volume prune, destructive restore, or data reset.
- Never inspect, print, copy into reports, commit, or exfiltrate `.env` contents, API keys, tokens, personal credentials, private local backups, or provider secrets. Never send them to third-party services.
- Do not invoke a billable LLM, paid cloud API, deployment, new paid resource, external webhook, email, Telegram, or public network exposure without **explicit separate owner approval and an agreed budget/cap**.
- Do not run database migrations, seeders, destructive cleanup, bulk deletes, or writes against original/shared databases. Use disposable isolated test environments. Plan and review migrations and rollback paths before execution.
- Do not make external `git push`, pull request merges, cloud deployments, or publish package/repo changes without the owner's instruction.
- No physical equipment control, PLC parameter changes, interlock bypass, or claims of physical maintenance execution. Human approval is an **application-level work-order decision** only.
- Do not bypass authentication, role checks, usage limits, tests, or review gates for a demo.

## 4. Engineering principles

- Preserve working FastAPI, LangGraph, four investigation tools, PostgreSQL/pgvector, grounded diagnosis, citation allowlist, abstention, work-order lifecycle, observability, and existing deterministic evaluation.
- Prefer incremental changes and small, reviewable commits over wholesale rewrites. Use existing SQLAlchemy, Alembic, FastAPI and testing patterns.
- Implement **backend-enforced** authorization. UI hiding is not security. Verified caller identity, role, and object scope must guard all relevant API routes and actions.
- Guided public demo should use curated **synthetic fixtures**, no paid inference, no shared live-record writes, and no credentials. Keep it clearly labeled as a replay/illustration, not a live investigation.
- Authenticated live demo: controlled Operator/Supervisor access, isolated synthetic database, server-side provider keys, quotas, aggregate spending safeguards, rate limiting, and safe failure states. No unrestricted public registration by default.
- Treat usage estimates accurately: absent token usage is **unknown**, not zero cost. Pre-call budgeting cannot guarantee a model stops at the precise total during an in-flight request.
- Retain data minimization, logging redaction, bounded retention, access controls, and a documented cleanup strategy across SQL, checkpoints, and logs; do not silently erase audit records.
- Add minimal new dependencies and services. No Kubernetes, microservice split, multi-tenant SaaS, advanced MLOps platform, or custom password/crypto stack merely for appearance.

## 5. Testing and change gates

- The verified baseline is **531 passed, 5 skipped** from `python -m pytest -q` with `RUN_POSTGRES_TESTS=0`; 197 files passed Ruff format check; Ruff lint passed. FastAPI `/health` and Streamlit basic HTTP smoke passed. See `BASELINE.md` for limits. Do not misstate the five skipped tests as passed in the isolated baseline run.
- For each milestone run scoped tests, deterministic integration/security cases, formatting/lint checks, and full regression as warranted. Preserve existing 531 passing tests; any intentional test change requires explicit explanation. PostgreSQL integration tests require a separate test DB/volume and opt-in flag.
- Tests, fixtures, and local runs must not need paid AI inference by default. Live tests and cost benchmarks require explicit opt-in and budgets.
- Add concurrency/replay/failure-injection tests for HITL; auth/ownership tests for security; budget/overage tests for AI usage; guided-demo no-backend/no-write tests for public UX.
- Every milestone report must show exact test commands, counts, changes, limitations, Git status, and whether all acceptance criteria passed. No invented results or metrics.

## 6. Communication and deliverables

Before implementation: state what you will change, why, dependencies, acceptance criteria, tests, data/secret risk, and commands requiring approval. Keep outputs concise and evidence-based. Ask only for decisions that materially block the current milestone.

At completion: update `HANDOVER.md` with objective, file changes, test output, migration notes, operational impacts, remaining risks, exact commit/branch, and next proposed milestone. Do not proceed until signed off. Make `BASELINE.md` historically accurate; never rewrite original test measurements to match new results.

**Source hierarchy for decisions:** owner's latest explicit approvals > safety constraints here > approved architecture and milestone plan > existing code conventions. If documents conflict, flag the inconsistency; do not silently pick one.
