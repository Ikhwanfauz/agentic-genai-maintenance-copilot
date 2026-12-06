# V2 Handover — Current State and Session Protocol

**Last handover update:** 2026-12-06 (Asia/Kuala_Lumpur)

**Phase:** M1 complete. M2 isolated PostgreSQL and end-to-end security checks passed. Owner review is pending.

## 1. Fast orientation

Project: **Agentic GenAI Maintenance Copilot V2**. Build a protected, recruiter-demonstrable maintenance AI solution by enhancing the existing FastAPI/LangGraph/PostgreSQL/pgvector stack. Original source and datasets are protected. The complete M0E Codex architecture report was reviewed, and the owner locked product scope, Operator/Supervisor RBAC, privacy-first synthetic demo, durable approvals/checkpoints, token budgets, AI quality work, and the M1–M7 milestone ordering.

**Verified local baseline:** `C:\Users\ikhwa\maintenance-copilot-v2`, branch `upgrade/v2`, initial commit `0a62e5a4c664d558d3111f3bd982bb2a05add28a`; 531 tests passed / 5 skipped; Ruff clean; FastAPI and Streamlit smoke healthy. See `BASELINE.md` for precise caveats and backup recovery test results.

## 2. State at the 0G handover

| Item | Status |
| --- | --- |
| Backup and recovery smoke | Complete; protected local backups exist |
| Source architecture audit | Complete (read-only Codex report, no changes) |
| Product scope and M1–M7 order | Owner locked |
| High-level architecture | Owner locked |
| Technical vendors, budgets, numeric SLOs | Open gates before affected milestone |
| V2 repo implementation changes | **None yet** |
| Auth, Next.js, PostgreSQL checkpoint migration, hosted deployment | **Not implemented yet** |
| Live hosted V2 URL | **Not available yet** |
| Permission to implement M1 | **Requires explicit current owner instruction** |

## 3. Owner-approved decisions

- Single-organisation, synthetic industrial data.
- Public recruiter landing page and **clickable** guided demo with pre-generated cases, not live model calls.
- Protected live AI demo under verified Operator/Supervisor roles and hard usage safeguards. Operator sees own runs, Supervisor has authorised org scope and final-decision authority.
- Next.js / React / TypeScript / Tailwind frontend, secure server layer and FastAPI backend verification. Preserve core existing backend/agent.
- PostgreSQL/pgvector retained. Hosted LangGraph checkpoints need durable design rather than depending on per-instance SQLite.
- Privacy: minimum data, scoped access, no real credentials to provider, redacted errors/logs, retention/cleanup.
- HITL: verified approver, concurrency safety, repeatable/recoverable state across SQL and graph checkpoints.
- Cost: usage recorded honestly, estimators, limits and a polite live-model usage notice.
- AI quality: retain evidence-grounded checks; add scenario/adversarial evaluation, prompt versioning and measured benchmarks.
- Deploy isolated hosted demo with secure configuration, CI/CD, monitoring, backup/rollback; Vercel is **only a frontend shortlist**.

## 4. Read these files in this order

1. `AGENTS.md` — absolute agent rules and owner-review gates.
2. `BASELINE.md` — original actual measurements, backup boundaries, gaps.
3. `PROJECT_PLAN.md` — scope, success metrics, approved M1–M7 roadmap, open decisions.
4. `ARCHITECTURE.md` — intended trust and storage boundaries; vendor choices pending.
5. `TASKS.md` — per-milestone tasks and acceptance criteria.
6. `TEST_PLAN.md` — tests and release gates.
7. `HANDOVER.md` — ongoing history. For later sessions, update this file with current status.

## 5. Original next action at the 0G handover

- Verify V2 workspace/branch/Git status in read-only mode. Baseline `0a62e5a` is expected until implementation begins. If files have been copied into the worktree, Git will show documentation additions; report them rather than treating them as unknown code changes.
- Read package and inspect only M1-relevant current Compose/startup/CI files. Do not run Compose with shared name, do not run database commands, and do not read `.env`.
- Produce a concise **M1 execution proposal** with exact files to touch, resource-isolation approach, existing tests to preserve, additional tests and risky commands requiring consent.
- **STOP** and wait for the owner's explicit `Start M1 implementation` instruction.

## 6. Session closeout — append/update after every authorized milestone

```text
Date/time:
Milestone:
Owner approval received for:
Starting Git branch/commit/status:
Code and docs changed:
Migrations / DB state / Docker resources:
Tests and exact command/results:
Acceptance criteria satisfied:
What was not tested and why:
Security / secrets / cost impact:
Known risks / unresolved blockers:
Ending Git branch/commit/status:
Reviewer decision: APPROVED / NEEDS FIXES / BLOCKED
Authorized next action:
```

Do not erase previous work results or fabricate a milestone sign-off. Stop between milestones. If original protections might be affected, stop before proceeding.

## 7. M1 foundation implementation and validation

- The owner approved M1 code changes and offline tests only. Docker, database writes,
  migrations, seeding, indexing, pulls and destructive commands require separate
  approval. Azure is legacy. M2–M7 are outside this authorization.
- Start and end HEAD stayed at `0a62e5a4c664d558d3111f3bd982bb2a05add28a` on
  `upgrade/v2`. M1 changes are unstaged and the seven planning files are still
  untracked. The ZIP and starter prompt are ignored by Git and excluded from
  the Docker build context. There are no commits or pushes.
- Changed both Compose files, the container entrypoint, synthetic seed validation,
  liveness/readiness routes, PostgreSQL readiness probe, embedding import timing,
  CI workflow, legacy Azure startup flags, targeted tests and V2 runbooks.
  The existing Alembic revision chain and model configuration were preserved.
  Embedding loading is lazy and the V2 Compose runtime uses offline mode.
- V2 dev uses `maintenance-copilot-v2-dev` with its own database and runtime
  volumes, API port `18000`, dashboard port `18501`, and no published PostgreSQL
  port. V2 test uses `maintenance-copilot-v2-test` with its own PostgreSQL volume
  and loopback port `15432`. Compose rendering and engine resource isolation
  still require runtime verification.
- Offline checks passed with Python 3.11.18. Ruff format and lint passed
  (204 formatted files), `git diff --check` passed, and YAML loaded locally.
  Scoped pytest passed **51**, with **one deselected**, using
  `DATABASE_URL=sqlite+pysqlite:///:memory:`, `RUN_POSTGRES_TESTS=0`,
  `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, and
  `PYTHONDONTWRITEBYTECODE=1`. Command from the V2 root:

  ```powershell
  .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_health.py tests/test_compose_contracts.py tests/test_container_contracts.py tests/test_container_startup.py tests/test_ci_workflow_contracts.py tests/test_azure_infrastructure_contracts.py tests/test_rag_indexing.py::test_load_engineering_documents_creates_stable_chunks -k 'not test_health_endpoint_returns_expected_response'
  ```

- The existing HTTP smoke hung in the sandbox's Windows asyncio loopback
  socket setup and was stopped. Direct route/probe tests covered mocked readiness.
  Full regression, temporary SQLite seed and deterministic indexing fixtures,
  actual PostgreSQL readiness, the five pgvector tests, and restart after
  adding an approval are pending. No Docker or database commands, model downloads,
  paid inference, Azure deployment, or original worktree/backup operations occurred.
- Next approval gates and targets are in the [V2 runbook](docs/postgresql-pgvector.md#v2-local-bootstrap-and-restart)
  and [PostgreSQL verification](docs/postgresql-pgvector.md#automated-verification).
  Run full offline regression only after confirming temporary SQLite fixture
  writes are authorized. Request only the isolated commands needed for each runtime
  step. Preserve the original baseline measurements and stop before M2.

**Status at this checkpoint:** Code ready for review. Runtime acceptance was pending.

## 8. M1 V2 dev application startup and restart acceptance

- The owner approved startup, two restart checks as needed, and one synthetic
  work-order proposal with its pending approval in V2 dev. This batch updated
  only `HANDOVER.md` in Git-visible files. Branch `upgrade/v2` and HEAD
  `0a62e5a4c664d558d3111f3bd982bb2a05add28a` were unchanged. M1 implementation
  changes remain unstaged. No commit or push occurred.
- Docker Engine 29.6.1 was reachable. Checked the dev project and runtime network
  `maintenance-copilot-v2-dev_default`, PostgreSQL volume
  `maintenance-copilot-v2-dev_pgdata`, API runtime volume
  `maintenance-copilot-v2-dev_runtime`, local image `maintenance-copilot-v2:dev`,
  and both Windows loopback ports. Read-only SQL confirmed database
  `maintenance_copilot_v2_dev` and role `maintenance_v2_dev`. PostgreSQL was
  healthy, had no host port, and retained the same container start time throughout.
- Startup used the existing image and started only the API and dashboard. The
  same HTTP checks passed after both application-only restarts. API and Streamlit
  logs showed expected startup markers and no migration, seed, indexing or crash
  markers. Alembic stayed at `6f4506da2226` with pgvector `0.8.7`. Both RAG
  tables stayed empty.

  ```powershell
  $devCompose = @('--env-file', '.env.v2-dev', '-f', 'compose.yaml', '-p', 'maintenance-copilot-v2-dev')
  docker --context desktop-linux compose @devCompose up -d --no-deps --no-build --pull never --wait --wait-timeout 90 api dashboard
  docker --context desktop-linux compose @devCompose restart --no-deps --timeout 20 api dashboard
  curl.exe --noproxy '*' --silent --show-error --fail --max-time 10 http://127.0.0.1:18000/health
  curl.exe --noproxy '*' --silent --show-error --fail --max-time 10 http://127.0.0.1:18000/ready
  curl.exe --noproxy '*' --silent --show-error --fail --max-time 10 http://127.0.0.1:18501/_stcore/health
  ```

- Created `WO-M1-RESTART-20261203` through the existing `propose_work_order`
  service in the API container with typed synthetic input. The work order
  and pending approval both have ID 3. Read-only PostgreSQL checks recorded
  counts and row fingerprints before startup, after startup, after the synthetic
  proposal, and after each restart. The synthetic pair persisted unchanged.
  The original synthetic seed stayed at 4 assets, 7 maintenance records, 2,520
  sensor readings, 2 seeded work orders, and 2 seeded approvals. The earlier
  read-only seed repeat also left all five seeded tables unchanged.
- Previous M1 validation recorded **531 passed, 0 failed, 5 PostgreSQL skipped**
  in the offline regression with 11 HTTP `TestClient` cases excluded due to the
  Windows sandbox loopback stall. The separately authorized PostgreSQL run
  completed **5 passed, 0 failed, 0 skipped** with
  `RUN_POSTGRES_TESTS=1 python -m pytest -q -p no:cacheprovider tests/test_pgvector_store.py`.
  The local HTTP probes in this batch covered the running application.
- **Remaining acceptance:** Rerun the 11 HTTP regression cases in an environment
  with working loopback and obtain owner sign-off. The new GitHub Actions
  PostgreSQL job has not been observed remotely. Live RAG and model inference
  were outside this batch. No RAG indexing, model downloads, paid API calls,
  original-resource changes, or volume cleanup occurred.

**Status at this checkpoint:** API/dashboard startup, health/readiness, and both
application restart and data persistence checks passed.

## 9. M1 final HTTP regression verification

- On 2026-12-03 (Asia/Kuala_Lumpur), reran the 11 FastAPI `TestClient` cases
  excluded because of the Windows sandbox loopback stall. The selection was one
  approval journey, six API route checks, three runtime lifecycle checks, and
  the original HTTP `/health` contract.
- The local `maintenance-copilot-v2:dev` Linux image ran the suite as the
  non-root `maintenance` user in an auto-removed container. Docker used
  `--network none`, `--pull never`, a read-only root and source mounts, and
  a temporary `/tmp`. The suite used in-memory and temporary-file SQLite,
  offline embedding flags, and `RUN_POSTGRES_TESTS=0`. The V2 dev database,
  existing services, and Docker volumes were outside the test container.
- The first attempt stopped before collecting tests because the read-only
  pytest mounts omitted Pluggy's package metadata. Adding the existing local
  dependency metadata fixed the test runner. No application or test code changed.
- **Result: 11 passed, 0 failed, 0 skipped in 5.37 seconds**, using Python
  3.11.18 and pytest 9.1.1. Command inside the test container:

  ```sh
  /usr/bin/timeout --signal=TERM --kill-after=5s 70s python -m pytest -vv \
    -p no:cacheprovider --basetemp=/tmp/m1-http-pytest -o faulthandler_timeout=15 \
    tests/test_agent_api_journey.py tests/test_agent_api_routes.py \
    tests/test_agent_app_runtime.py tests/test_health.py::test_health_endpoint_returns_expected_response
  ```

- The earlier offline regression (531 passed) and the five opt-in PostgreSQL
  passes were separate runs. The new GitHub Actions PostgreSQL job has not been
  observed remotely. Live RAG and paid inference were outside M1 acceptance.
- Branch `upgrade/v2` remains at `0a62e5a4c664d558d3111f3bd982bb2a05add28a`
  with the existing unstaged M1 changes. This batch updated only this handover.
  No commit, push, image pull, model download, paid call, or deployment occurred.

**Status at the M1 checkpoint:** Local HTTP regression passed. The owner subsequently
confirmed M1 acceptance, push of `9574e29`, and all three passing GitHub Actions
checks. Keep the existing pull request in draft.

## 10. M2 authentication, RBAC and privacy

- Owner approved Better Auth with PostgreSQL and minimal Next.js authentication.
  The app handles invite-only sign-in, fixed-lifetime HttpOnly sessions, TOTP
  enrollment and a same-origin server proxy. FastAPI independently verifies
  Ed25519 tokens and resolves the current role and active account. Operator
  access is owner-scoped. Supervisor approvals require fresh TOTP and are
  attributed to the verified local principal. Learn the setup, environment
  variables and test commands in [the M2 runbook](docs/m2-authentication.md).
- The additive Alembic revision `4b8f2c1d7e90` adds local principals, a per-account
  MFA attempt counter, nullable investigation owners and nullable audit actors.
  It performs no historical backfill. The Better Auth migration and synthetic
  provisioning scripts require the isolated V2 test PostgreSQL identity before
  writes. No original, shared, V2-dev or production database was used.
- Public API requests cannot supply thread IDs or approval identities. The
  application scopes runs before graph access and leaves legacy ownerless runs
  inaccessible. Streamlit protected forms and direct MCP actions are disabled.
  Anonymous Telegram and n8n requests are rejected by FastAPI.
- Temporary investigation access defaults to 30 days. The runbook documents
  physical retention planning and the hosted account recovery policy.
  Historical approval attribution and audit records are preserved.
- Offline database checks passed. `python -m alembic upgrade 6f4506da2226`
  followed by `python -m alembic upgrade head` in disposable SQLite preserved
  a pre-existing ownerless row and verified the new audit foreign key.
  `python -m alembic upgrade 6f4506da2226:head --sql` emitted the expected
  additive PostgreSQL DDL without opening a connection.
- The bounded offline regression finished with **560 passed, 0 failed and
  5 PostgreSQL skipped** in 83.31 seconds. Command was `python -m pytest -q -p
  no:cacheprovider --basetemp <isolated-test-directory> -o
  faulthandler_timeout=60`, with `RUN_POSTGRES_TESTS=0`, offline model settings,
  temporary checkpoint storage and a 150-second process limit. The approved
  run outside the Windows sandbox allowed local TestClient loopback.
  `npm test` passed 3 of 3 using real Better Auth with in-memory SQLite.
  `npm run typecheck`, the offline `npm run build`, `ruff check --no-cache .`,
  `ruff format --check --no-cache .` and `git diff --check` passed.
- Isolated PostgreSQL acceptance is blocked. The command-specific read-only
  inspection of `maintenance-copilot-v2-test-postgres-1` could not open the
  Docker Desktop Linux Engine pipe outside the sandbox. The PostgreSQL
  Alembic migration, Better Auth schema/provisioning, integrated sign-in and
  approval through the Next.js proxy, and five pgvector tests still need
  execution against the verified V2 test target. No PostgreSQL writes occurred.
- All edits are unstaged on `upgrade/v2` at `9574e29`. No commits, pushes,
  merges, paid inference, downloads of AI models or deployment were performed.
  M3 approval reliability and PostgreSQL checkpoints remain a separate gate.

### M2 PostgreSQL verification batch — 2026-12-06

- **Blocked before migration.** `docker --context desktop-linux version
  --format '{{.Server.Version}}'` failed both inside and outside the sandbox.
  Windows reported that the `dockerDesktopLinuxEngine` named pipe did not
  exist. The V2 test Compose file declares the expected test project,
  database, role and loopback port. Live resource and database identity checks
  remain pending. No credentials were loaded, no service was started and no
  connection or database write was attempted.
- **Results for this batch:** Migration not run. Zero tests passed or failed.
  The five PostgreSQL cases and related M2 security cases were not run. Prior
  offline results are recorded above. The existing pgvector suite replaces and
  deletes only its UUID-named synthetic fixtures. Before retrying, confirm the
  deletion restriction permits those fixture-only operations or use a reviewed
  rollback-only test setup.
- **End-to-end authentication still pending.** Once the Linux Engine is
  reachable, verify the isolated test database and apply the M2 Alembic
  migration. Separately authorize the Better Auth test schema, synthetic
  Operator and Supervisor accounts, and temporary loopback-only Next.js and
  FastAPI processes. Generate a test-only Better Auth secret and account
  credentials locally, enrol the Supervisor in TOTP, and use matching issuer,
  audience and JWKS settings. Use a deterministic workflow fixture to verify
  the full sign-in, scope enforcement and approval path without paid inference.

### M2 PostgreSQL and end-to-end verification — resumed 2026-12-06

- Docker Linux Engine `29.6.1` responded to the approved read-only command
  outside the sandbox. The already-running PostgreSQL container was healthy.
  Compose resolution and live inspection matched `maintenance-copilot-v2-test`,
  `maintenance-copilot-v2-test_default`, `maintenance-copilot-v2-test_pgdata`
  and `127.0.0.1:15432`. Host and container read-only SQL matched the approved
  database, role and PostgreSQL system identifier. The database credentials
  were loaded privately from `.env.v2-test`; no restart was needed.
- `python -m alembic upgrade head` passed on the isolated V2 test database.
  Revision `4b8f2c1d7e90`, pgvector, the nullable columns, restrictive foreign
  keys and MFA storage verified. Fingerprints of all 10 existing application
  tables matched across the migration and again after the pgvector tests.
- `RUN_POSTGRES_TESTS=1 python -m pytest -q -p no:cacheprovider tests/test_pgvector_store.py`
  passed **5 of 5** in 1.42 seconds using uniquely named fixtures. The focused
  offline pytest run of `tests/test_m2_access.py`, `tests/test_agent_api_journey.py`,
  `tests/test_agent_approval_pause.py` and `tests/test_ui_dashboard.py` passed
  **41 of 41** in 44.54 seconds with temporary SQLite and no model calls.
- **End-to-end PASS.** The test-only Better Auth migration and provisioning
  scripts created schema `better_auth` and synthetic Operator, peer Operator
  and Supervisor accounts. Temporary `next start --hostname 127.0.0.1` and
  `python -m uvicorn` listeners exercised Better Auth → JWKS → FastAPI →
  PostgreSQL with the existing deterministic approval-journey graph fixture.
  Verified invite-only sign-in, session cookie handling and sign-out, no
  browser bearer token, forged-token and wrong-origin rejection, server-owned
  checkpoint identifiers, same-owner reads, cross-owner denial, Supervisor
  scope, Supervisor MFA sign-in and approval, denial with missing/invalid
  TOTP or an Operator role, persisted verified approval identity, and
  immediate rejection of a deactivated account's existing session.
- The first attempt hit Better Auth's shared sign-in limit. The retry waited
  the 10-second window and retired only the one signing key identified as
  belonging to the first synthetic attempt. No product code changes were
  needed. Temporary listeners stopped and synthetic principals from both
  attempts were disabled. The test-only schema and identifiable synthetic
  records remain in the disposable database. No pre-existing records were
  deleted, and no original or V2-dev database was used.
- No remaining blocker for local M2 security verification. Hosted HTTPS
  configuration and account operations remain deployment work. No changes
  were staged, and M3 was outside this batch.

### M2 final policy and review — 2026-12-06

- Owner locked a 30-day investigation access limit. Scheduled physical cleanup
  for SQL, logs and checkpoints is deferred until M3 persistence is stable and
  is a release gate before M7. Approval audit history is excluded from routine
  cleanup. File rotation keeps previous files. The final review removed the
  optional log backup pruning to comply with the locked policy.
- Hosted recovery will be maintainer-controlled. Public registration and
  unrestricted password reset are disabled. Supervisor MFA reset requires
  identity verification. If used, recovery codes must be secured and single-use.
  Hosted recovery is deferred and must be tested before M7 public release.
- The repository remains on `upgrade/v2` at M1 commit `9574e29` with the M2
  changes unstaged. The acceptance evidence above records the isolated
  PostgreSQL and browser-flow run. This final review used offline checks and
  performed no PostgreSQL, Docker or retention operations.
- Final offline checks passed. The focused four-file pytest command above
  passed 41 of 41 in 16.41 seconds. The log configuration check verified the
  30-day access default and rotation without pruning. `npm test` passed 3 of 3,
  including the recovery route exclusions and the rejection of repeat TOTP
  enrolment. `npm run typecheck`, Ruff lint and format, and `git diff --check`
  passed. The review checked the candidate paths and diff for credential
  patterns, database and checkpoint files, and generated artifacts. No
  matches requiring exclusion were present in the candidate set.

#### Exact files recommended for the owner's M2 commit (57)

```text
.dockerignore
.gitignore
ARCHITECTURE.md
HANDOVER.md
PROJECT_PLAN.md
TASKS.md
TEST_PLAN.md
app/agent/approval.py
app/agent/observability.py
app/agent/synthesis.py
app/agent/tool_adapters.py
app/agent/tool_node.py
app/agent/tool_observability.py
app/api/auth.py
app/api/dependencies.py
app/api/maintenance_lookup.py
app/api/routes/agent.py
app/core/config.py
app/core/logging.py
app/core/privacy.py
app/main.py
app/mcp_server.py
app/models/__init__.py
app/models/agent_log.py
app/models/approval.py
app/models/principal.py
app/schemas/agent_api.py
app/services/agent_workflows.py
app/services/approvals.py
app/ui/dashboard.py
docs/m2-authentication.md
frontend/app/api/auth/[...path]/route.ts
frontend/app/api/backend/[...path]/route.ts
frontend/app/layout.tsx
frontend/app/page.tsx
frontend/lib/auth-boundary.ts
frontend/lib/auth.ts
frontend/package-lock.json
frontend/package.json
frontend/scripts/prepare-test-auth.ts
frontend/scripts/provision-test-account.ts
frontend/scripts/test-database.ts
frontend/tests/auth.test.ts
frontend/tsconfig.json
migrations/versions/4b8f2c1d7e90_add_m2_auth_principals.py
requirements.txt
tests/test_agent_api_journey.py
tests/test_agent_api_routes.py
tests/test_agent_app_runtime.py
tests/test_agent_approval_pause.py
tests/test_agent_graph_observability.py
tests/test_agent_observability.py
tests/test_agent_workflow_service.py
tests/test_health.py
tests/test_m2_access.py
tests/test_observability_journey.py
tests/test_ui_dashboard.py
```

Exclude all real environment and credential files, keys and TOTP material,
database/checkpoint files and dumps, logs, temporary validation notes, cache
and build output, installed dependencies, the starter prompt and handover ZIP.
