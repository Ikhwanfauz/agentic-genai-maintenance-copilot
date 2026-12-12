# Test and Validation Plan — Maintenance Copilot V2

**Principle:** preserve original behavior, add test evidence for each new risk, and never use paid inference or private original data as the default test path. All thresholds not measured or approved are marked **TBD**.

## 1. Starting baseline (historical; don't overwrite)

- Isolated Python 3.11.18; **536 collected, 531 passed, 5 PostgreSQL integration tests skipped, 0 failed** in 27.74 s, `RUN_POSTGRES_TESTS=0`.
- `python -m ruff format --check .`: 197 formatted. `python -m ruff check .`: passed.
- `uv pip check`: passed. FastAPI local `/health` and Streamlit HTTP health/page smoke passed. All checks were clean on `upgrade/v2` commit `0a62e5a`.
- Five opt-in pgvector integration tests need a dedicated isolated PostgreSQL test DB. Historical integrated results are documented, but are not re-verified in V2.

## 2. Test environment isolation

- Use the V2-only virtual environment and disposable synthetic fixtures. Keep dev, test, and original integration databases, Docker volumes, cache, and checkpoint paths separate. Use explicit env files for Compose interpolation.
- Dev uses `compose.yaml`, `.env.v2-dev`, project `maintenance-copilot-v2-dev`, network `maintenance-copilot-v2-dev_default`, volumes `maintenance-copilot-v2-dev_pgdata` and `maintenance-copilot-v2-dev_runtime`, and image `maintenance-copilot-v2:dev`. Database `maintenance_copilot_v2_dev` and role `maintenance_v2_dev` are internal. Only API `127.0.0.1:18000` and dashboard `127.0.0.1:18501` are published.
- Opt-in PostgreSQL tests use `compose.postgres.yaml`, `.env.v2-test`, project `maintenance-copilot-v2-test`, network `maintenance-copilot-v2-test_default`, and volume `maintenance-copilot-v2-test_pgdata`. The approved destination for `V2_POSTGRES_TEST_URL` is database `maintenance_copilot_v2_test` as role `maintenance_v2_test` at `127.0.0.1:15432`.
- Use mocked providers for CI, deterministic synthetic RAG fixtures and canned AI messages for budget and role tests.
- Production/provider live tests are **manual opt-in** with owner approval, strict financial cap and explicit recorded results; no automated network calls to paid APIs.
- Log no secrets or unredacted sensitive data. Verify `.env` remains excluded. Preserve test evidence under approved report paths, not original backups.

## 3. Standard local quality commands (after safe setup)

```powershell
Set-Location "C:\Users\ikhwa\maintenance-copilot-v2"
$python = ".\.venv\Scripts\python.exe"
& $python -m ruff format --check .
& $python -m ruff check .
$env:RUN_POSTGRES_TESTS = "0"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
& $python -m pytest -q
```

The above commands are **reference-only**, not permission to run. Restore relevant environment variables after testing, verify local command prerequisites and record exit codes. Prefer project CI commands when they change through approved development.

Use the [V2 test database runbook](docs/postgresql-pgvector.md#automated-verification)
for Compose validation, read-only identity verification, and approved migration.
With `V2_POSTGRES_TEST_URL` set securely and the migrated disposable target
verified, run the opt-in suite:

```powershell
$env:RUN_POSTGRES_TESTS = "1"
& $python -m pytest -q -p no:cacheprovider tests/test_pgvector_store.py
$env:RUN_POSTGRES_TESTS = "0"
```

Verify host, port, role, database, Compose project, container, network, and
volume before enabling the test flag. Keep database credentials out of command
output and test reports.

## 4. Traceability matrix

| Milestone | Test category | Mandatory evidence | Gate |
| --- | --- | --- | --- |
| M1 | Compose isolation | V2 and V1 resolved Docker resource names do not overlap; no original volumes touched | PASS |
| M1 | Bootstrap and restart | Repeated restart after valid new work-order/approval records; no unintended reseed | PASS |
| M1 | DB/CI readiness | V2-specific PostgreSQL, migration and pgvector tests; liveness vs DB readiness | PASS |
| M2 | Auth and RBAC | Anonymous/Operator/Supervisor matrix for reads, investigate, approval and asset lookup | PASS |
| M2 | Ownership and privacy | Cross-user run IDOR attempts denied; secret/error redaction; LLM minimization | PASS |
| M2 | Integrations | Service identity cannot escalate role; legacy anonymous access denied or disabled | PASS |
| M3 | HITL concurrency | Simultaneous approve/reject produce single authoritative final decision | PASS |
| M3 | Replay/recovery | Duplicate/stale/expired requests and crash after SQL commit before graph resume | PASS |
| M3 | Checkpoint durability | Restart/replica replacement, thread ownership mismatch, pending approval recovery | PASS |
| M4 | Public demo | No login, no paid LLM, no backend dependency, no shared writes; interactive evidence/decision replay | PASS |
| M4 | Protected frontend | TypeScript/typecheck, lint, component/e2e, auth states, role and stale UX | PASS |
| M5 | Budget correctness | Token/cost counting, unknown usage, preflight/atomic quota and exhaustion | PASS |
| M5 | Context integrity | Reduced tokens must not remove required evidence/citations or break grounding | PASS |
| M6 | Quality | Scripted scenarios, semantic support, injection/out-of-scope/abstention and approval safety | PASS |
| M6 | Benchmarks | Reproducible baseline vs V2 with environment, workload, sample sizes and uncertainty | PASS |
| M7 | Public release | HTTPS, frontend availability, guided demo, auth gates, synthetic DB, no exposed secrets | PASS |
| M7 | Operations | Isolated deployment, rollback/restart, health/monitoring, spend guard, runbook | PASS |
| M7 | Scheduled retention | Verify SQL, log and checkpoint cleanup on isolated data after M3 persistence stabilizes. Confirm the 30-day access limit still works and approval audit history is preserved. | PASS |
| M7 | Hosted account recovery | Exercise the maintainer workflow, deny unverified Supervisor MFA resets and public self-service, and verify secure single use if recovery codes are enabled. | PASS |

### Proposed M4 acceptance gates

M4A is design only. The following are pending implementation and verification.
See the [M4 design and acceptance plan](docs/m4-frontend-plan.md).

- M4B: Cold-load and complete both synthetic cases with auth unconfigured and
  the API, database and model provider unavailable. Record browser requests
  and fail on protected API calls, cross-origin requests or mutations.
- M4C: Assert anonymous and deactivated denial, Operator owner isolation,
  Supervisor scope, the 30-day window and safe paging if history is approved.
  Verify evidence, abstention, stale views and unknown investigation-start
  outcome using deterministic fixtures.
- M4D: Verify TOTP-gated approve/reject, HTTP 202/200/409 body distinctions,
  bounded polling, single recorded decision and restart recovery in isolated
  tests. Check keyboard operation, narrow viewport and status announcements.

M4B verification used the production build, nine frontend tests, typecheck,
and a loopback Edge smoke with unconfigured auth and network interception.
See [the handover](HANDOVER.md#m4b-public-landing-guided-replay-and-login) for
the covered browser states and live-auth limitations.

## 5. Security/role acceptance matrix

| Principal | Public demo | Start own investigation | Read own run | Read another Operator's run | Approve/reject | Org runs |
| --- | --- | --- | --- | --- | --- | --- |
| Anonymous | YES (synthetic replay) | NO | NO | NO | NO | NO |
| Operator | YES | YES | YES | NO | NO | NO |
| Supervisor | YES | YES | YES | YES (authorized same org) | YES (same org) | YES (same org) |
| Integration service identity | Not applicable | NO by default | NO by default | NO | NO | Lookup only, explicit scope |

All protected actions must be rejected server-side when role, identity, ownership, session or signature is invalid. Tests must cover direct API attempts, not just frontend UI states.

## 6. HITL failure/replay scenarios

- Two supervisors request opposite decisions concurrently; one commits, second returns defined conflict/replay result without overwriting final state.
- Same authorized approval repeated; verify documented idempotent behavior, unchanged audit record, no duplicate graph transitions.
- Approval marked decided in SQL but LangGraph resume fails; service exposes recoverable state and reconciliation eventually resumes or safely reports an actionable incomplete state.
- Crash/restart while awaiting approval; durable checkpoint exists; identity and version remain consistent and no duplicate work order created.
- Caller tries stale approval version, wrong work order, different thread/run or wrong organisation; safely denied.
- Expired session or revoked Supervisor permission at action time; safely denied, no state write.

## 7. AI safety and performance

- Validate existing four evidence sources, exact citations, unsupported/duplicate references, out-of-scope, abstention, contradictions, prompt injection, budget exhaustion, provider timeout and retry boundaries.
- Distinguish **citation identity** from **claim-level semantic support**. Both should have meaningful evaluation cases.
- Use versioned prompts and representative synthetic datasets. At the start of M6 define benchmark sizes, hardware/provider version and meaningful success metrics. **No predetermined 96% or 4.2-second claims**; UI mockups contained illustrative numbers only.
- Measure p50/p95 latency (if sufficient samples), tokens, model calls, failure/abstention rate, grounded citation support, and estimated cost for matched before/after workloads. Report sample sizes, caps, provider variance and any missing metadata.
- Prove a public guided walkthrough makes no network calls to a billable model and no writes to shared operational data.

## 8. Milestone exit report template

```text
Milestone: M#
Branch / before and after commits:
Files changed:
Implementation summary:
Acceptance criteria: PASS / FAIL / NOT TESTED for each
Tests executed: command, pass/fail/skip counts, runtime, exit status
PostgreSQL integration: executed or explicitly skipped and why
Security/privacy review:
Data/migration impact and rollback:
External spend/network operations: none OR separately approved record
Remaining risks/unverified areas:
Git status:
Recommendation: READY FOR OWNER REVIEW / BLOCKED
```

No green milestone can be inferred from a successful liveness probe alone. A new test failure must be explained and fixed; skipped tests are not passes.
