# V2 Handover — Current State and Session Protocol

**Last handover update:** 2026-12-11 (Asia/Kuala_Lumpur)

**Phase:** The owner confirmed M1–M5 development complete, with all three GitHub Actions jobs passing at `138f75b` in run #28. Draft PR #2 remains unmerged. The M6 scripted-offline final audit passed. Owner-controlled Git review and CI on the M6 commit are pending. Live provider and deployment gates remain pending.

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

## 11. M3 durable approvals and PostgreSQL checkpoints

The owner accepted M2 at `f13e131` with all three GitHub Actions checks passing.
M3 started on clean `upgrade/v2` at that commit. PR #2 remains a draft. M3
changes are unstaged and no deployment or commit was made.

- Implemented a single SQL decision transaction with current Supervisor
  verification, ordered row locks, durable resume job and bound proposal.
  PostgreSQL mode has strict LangGraph deserialization, dedicated checkpoint
  schema, per-run session exclusion, synchronous approval checkpoints and
  database-backed retries. The worker resumes only the matching approved
  interrupt and finalizes an already-reconciled checkpoint without replay.
  Missing or mismatched state stops for review. The losing approval cannot
  overwrite the winning actor or decision. Agent startup cannot overwrite a
  status already advanced by approval.
- The [M3 runbook](docs/m3-approval-reliability.md) records the 202/200/409 API
  for M4, separate checkpoint setup and recovery requirements for M7. No API
  or worker path attempts physical actions or retention cleanup. Preserve the
  30-day investigation access limit and approval audit history.
- Docker Engine access and the already-running isolated V2-test container,
  network, volume, image, port, database and role matched. Host and container
  read-only SQL matched the PostgreSQL system identifier. `python -m alembic
  upgrade head` applied `3ef9a24c861b`; fingerprints of all 12 pre-existing
  application tables matched. `python -m app.agent.checkpoint_admin setup-test`
  created and verified only the isolated `langgraph_checkpoints` schema.
- No backend cutover was performed. A read-only V2-test inventory found one
  owned legacy run with an active status and a disabled owner. The read-only
  readiness probe confirmed the saver schema and refused legacy cutover. V2-dev
  PostgreSQL and SQLite files remain untouched. Before any real switch,
  inventory an authorized frozen SQLite copy and reconcile it against SQL.
  Drain pending runs or obtain separate import approval. Retain both stores
  and the audit trail on rollback. The downgrade deliberately refuses to
  discard M3 recovery records.
- **Verification:** The bounded offline `python -m pytest -q -p
  no:cacheprovider --basetemp <isolated-scratch>` passed **561**, with **0
  failures** and **13 PostgreSQL tests skipped**. The isolated opt-in
  `RUN_POSTGRES_TESTS=1 python -m pytest -q -p no:cacheprovider
  tests/test_m3_postgres.py tests/test_pgvector_store.py` then passed **13 of
  13** in 9.40 seconds, including all five pgvector tests. The new cases cover
  conflicting and duplicate Supervisor decisions, rollback before the
  approval transaction commits, crash after the graph commits, a transient
  resume failure and automatic startup recovery, wrong interrupt, stale or
  expired input, unauthorized actor, HTTP status, and the initial-status race.
  The fixture runs the real work-order proposal twice and verifies one bound
  proposal. It uses the real PostgreSQL saver and a deterministic approval
  graph. Uniquely named M3 fixtures remain in the disposable database.
- Disposable SQLite Alembic upgrade and foreign-key check passed. Ruff lint
  and format, CI YAML parsing, `git diff --check`, `npm run typecheck`, and
  all three `npm test` cases passed. The PostgreSQL CI job now includes saver
  setup and M3 coverage. GitHub Actions and the Docker image smoke were not
  run for these unstaged changes. No paid inference or AI-model downloads
  occurred. Ready for final security and Git review. Legacy cutover remains a
  separate owner gate.

### M3 final security, Git and cutover review

- Reviewed M3 row locking and the commit boundary for the SQL decision, audit
  identity and job. Reviewed replay comparison, per-run PostgreSQL session
  locks and same-session checkpoint writes, attempt fencing and ancestry
  checks. Existing M2 FastAPI scope and MFA dependencies remain in force.
  No security issue requiring a commit hold was found.
- Repeated the bounded offline regression with only temporary SQLite.
  **561 passed, 0 failed and 13 PostgreSQL cases skipped** in 27.96 seconds.
  `npm test` passed **3 of 3** and `npm run typecheck` passed. The earlier
  isolated PostgreSQL result was verified against the run evidence
  (**13 passed in 9.40 seconds**, eight M3 and five pgvector cases).
  This review did not rerun the write-enabled PostgreSQL tests.
- The [M3 runbook](docs/m3-approval-reliability.md#historical-v2-dev-pre-cutover-inventory-procedure)
  includes exact metadata-only commands. No V2-dev inventory or cutover
  occurred. Confirm writer quiescence, backups and isolated restore, pending
  workflow disposition, dev-specific bootstrap and rollback before approving
  a switch. The worker bounds batch size and checkpoint calls. End-to-end
  SQL lock and connection timeouts still require deployment verification.
- Branch `upgrade/v2` remains at `f13e131`. All listed changes are unstaged.
  Keep real environment files, credentials, database or checkpoint material
  and dumps, logs, caches, build outputs, dependency folders, the handover
  ZIP and starter prompt outside the commit. `.env.example` is a template.
- Ruff lint and format, `git diff --check`, installed checkpoint dependency
  compatibility, and added-content credential and artifact checks passed. The
  29-file manifest matches the working tree. PowerShell inventory blocks parsed
  without execution.

#### Historical M3 staging manifest (29 files before recovery and cutover)

Use the final 37-file manifest at the end of this handover for current staging.

```text
.env.example
.github/workflows/ci.yml
HANDOVER.md
app/agent/checkpoint_admin.py
app/agent/postgres_checkpoint.py
app/agent/runtime.py
app/api/dependencies.py
app/api/routes/agent.py
app/api/routes/health.py
app/core/config.py
app/db/session.py
app/main.py
app/models/__init__.py
app/models/agent_log.py
app/models/approval_resume.py
app/models/work_order.py
app/schemas/agent_api.py
app/services/agent_workflows.py
app/services/approvals.py
app/services/durable_approvals.py
app/services/exceptions.py
app/services/work_orders.py
docs/m3-approval-reliability.md
migrations/versions/3ef9a24c861b_durable_approval_resume.py
requirements.txt
tests/test_agent_api_routes.py
tests/test_checkpoint_inventory.py
tests/test_health.py
tests/test_m3_postgres.py
```

### V2-dev backup and isolated restore rehearsal — 2026-12-07

- Verified Docker Linux Engine, V2-dev volume ownership, loopback-only API,
  dedicated network, and PostgreSQL with no published port. Read-only SQL
  verified database `maintenance_copilot_v2_dev`, role `maintenance_v2_dev`
  and revision `6f4506da2226`. Metadata scans found no SQLite checkpoint or
  sidecars at the configured `/app/runtime/langgraph_checkpoints.sqlite` or in
  the approved runtime and fallback directories. No active runs or steps.
- **Backup PASS.** Streamed a custom archive with `pg_dump --format=custom
  --snapshot=<read-only-repeatable-read-snapshot> --lock-wait-timeout=5s`.
  Source counts and row fingerprints were captured in the same snapshot.
  `pg_restore --list` verified the source database and all 11 table-data
  entries. Archive size is 73,602 bytes. SHA-256 is
  `a135214458f8c36592166eb580f1806707ad97447b44eea89ca268dc286c90d1`.
  The archive and verification manifest are in
  `.v2-backups/maintenance-copilot-v2-m3-rehearsal-20261207/`, excluded from
  Git and Docker build context and restricted to the owner and SYSTEM by
  the local Windows directory ACL. Rehearsal credentials remain private.
- **Restore and preservation PASS.** The cached `pgvector/pgvector:0.8.7-pg17-trixie`
  image started with `--pull never` under `maintenance-copilot-v2-m3-rehearsal-20261207`.
  Its dedicated network and volume have `_default` and `_pgdata` suffixes.
  The only published port is `127.0.0.1:25432`. Verified the empty database
  `maintenance_copilot_m3_rehearsal`, role `maintenance_m3_rehearsal` and a
  different PostgreSQL cluster identifier before restoring.
  `pg_restore --single-transaction --exit-on-error --no-owner --no-acl`
  preserved all 11 table fingerprints, including three work orders, three
  approvals, two pending states and the historical decision and actor.
  This restore maps ownership to the rehearsal role. Deployment roles and
  grants require separate review and verification.
- **Migration and recovery rehearsal PASS.** Ran `python -m alembic upgrade
  4b8f2c1d7e90` then `python -m alembic upgrade 3ef9a24c861b` only against
  the reverified rehearsal target. All historical row fingerprints matched
  at both steps after excluding the new nullable columns. Initialized and
  verified the dedicated `langgraph_checkpoints` schema with the pinned saver.
  Synthetic workflows exercised checkpoint reopen with a fresh saver,
  competing decisions, idempotent retry, cross-connection exclusion,
  simulated crash after graph commit, later SQL finalization and wrong
  interrupt rejection. No duplicate work order or physical execution.
  The six original work-order and approval rows matched again afterward.
  There were no paid calls, model downloads or PostgreSQL container restarts.
- **V2-dev cutover remains gated.** The final read-only check still showed
  `6f4506da2226`, zero runs, three work orders and three approvals. Actual
  cutover needs separate approval, a quiescent final checkpoint and pending
  run check, an up-to-date verified archive, the reviewed dev-specific
  checkpoint bootstrap and M2 authentication setup, and readiness and
  timeout checks. No legacy import is indicated by current evidence.
  The tested rollback artifact is the pre-cutover archive, restored to an
  isolated target. Before PostgreSQL-backed traffic, preserve the original
  compatible app configuration. Once new writes exist, freeze writes and
  preserve both stores and audit records. Use a forward fix or a separately
  approved coordinated restore. A SQLite-only code rollback would strand
  PostgreSQL-backed runs. The rehearsal service and archive remain available.
  No V2-dev migration, cutover, staging or Git commit was performed.
- The earlier 29-file staging manifest predates this batch. This batch adds
  `.gitignore` and `.dockerignore` to the eventual manual commit and updates
  `HANDOVER.md`. The protected backup and rehearsal files stay excluded.

### V2-dev cutover precondition check — 2026-12-07

- **Cutover blocked at the authentication gate.** Docker and Compose matched
  the expected V2-dev project, network, volumes and checkpoint path. Read-only
  SQL verified the V2-dev database and role, M1 revision `6f4506da2226`, zero
  runs, three work orders and three approvals, including two pending.
- The resolved API configuration has no `AUTH_ISSUER` or `AUTH_JWKS_URL`.
  V2-dev has neither the Better Auth schema nor application principals table,
  and the Compose stack contains only API, dashboard and PostgreSQL. M2/M3
  migrations alone would leave the V2-dev auth chain unavailable.
- Stopped before quiescence, backup, migrations, schema initialization or
  service changes. All three existing services remained running. Checkpoint
  readiness, authenticated workflow smoke and restart recovery were not run.
  Resume only after separately authorizing a V2-dev auth bootstrap, private
  configuration and a verified Supervisor account with MFA. Recheck isolation,
  quiescence and data fingerprints before any new cutover attempt.

### V2-dev authentication setup preflight — blocked before writes

- Verified the V2-dev API and PostgreSQL project, network, mounts and port
  isolation. Read-only SQL matched the database, role and PostgreSQL system
  identifier to the previously restored backup. Archive SHA-256 and the
  backup directory ACL verified. All 11 live table fingerprints matched,
  including three work orders, three approvals and historical attribution.
- The running V2-dev image has no M2 auth module or Linux Node runtime. No
  cached Node image or Compose auth service was available. The installed host
  Node runtime is Windows. The established M2 write commands are V2-test-only
  and reject V2-dev. No approved auth/JWKS transport was available between
  host loopback and the container. M2 accepts HTTPS or HTTP loopback for
  trusted endpoints, so a plain Docker bridge hostname is insufficient.
- Stopped before schema, account, credential, configuration or service
  changes. Resume with a reviewed V2-dev-specific bootstrap for the additive
  M2 revision, Better Auth schema and synthetic accounts, plus an approved
  auth-capable API and Linux Next.js runtime. Validate shared loopback or
  private HTTPS for the two service connections, and set issuer/audience from
  the actual login service. Then run the Supervisor MFA and disabled-account
  checks. The M3 checkpoint cutover remains gated.

### V2-dev auth runtime preparation — 2026-12-07

- **Offline FastAPI build PASS.** Built `maintenance-copilot-v2:dev-auth-m3`
  from the existing local `maintenance-copilot-v2:dev` image. The isolated,
  Git-ignored build context contained only API source, Alembic files, the
  requirements file and the two RECORD-verified universal wheels reassembled
  from the local uv cache. Docker used `--pull=false --network none` and pip
  used `--no-index --no-deps`. `pip check` and M2/M3 API imports passed with
  the checkpoint backend set to SQLite. The running dev services kept the
  previous image and existing volume mounts.
- Added `frontend/scripts/bootstrap-dev-auth.ts` and its separate target
  guard for the exact private `postgres:5432` V2-dev DSN, the approved backup's
  cluster identity and the M2 Alembic head. The script rejects V2-test and
  any database with the PostgreSQL checkpoint schema enabled. The existing
  test-only commands are unchanged. The guard procedure is documented in the
  [M2 runbook](docs/m2-authentication.md#guarded-v2-dev-verification).
  Host Node 24.22.1 and the existing frontend dependencies passed
  `npm run typecheck` and all **5** offline tests (including the 2 new guards).
- **Live auth still blocked.** No cached Linux Node image or native Node in
  the existing Ubuntu environment. The Windows Node tests do not establish
  private Docker-to-auth or container-to-database connectivity. Request
  authorization for `docker --context desktop-linux pull
  node:24.22.1-bookworm-slim` and `npm ci --ignore-scripts --no-audit --no-fund`
  against the existing frontend lockfile in the V2-dev auth image build.
  Then verify an isolated shared-loopback API/auth pair before any SQL writes.
- Final read-only comparison matched all 11 V2-dev table fingerprints to the
  verified backup. No account, schema, secret, env configuration, service or
  volume was changed. No M3 migration, checkpoint activation, paid call, or
  Git operation occurred. Cutover remains gated on live auth verification.

### V2-dev Linux Better Auth dependency validation

- **Official Node pull PASS.** Pulled only `docker.io/library/node:24.22.1-bookworm-slim`
  and verified `linux/amd64` and the recorded repository digest
  `sha256:be8204d4bd327363357f532187b752ff62759c31bedf98e9e18fc08c9cbd605c`.
- **Locked Linux npm install PASS.** `npm ci --ignore-scripts --no-audit --no-fund`
  installed 65 packages from the existing lockfile. Both package files
  matched their pre-build SHA-256 digests. No installation scripts were enabled.
- **Runtime build and smoke PASS.** Built `maintenance-copilot-v2:auth-linux-m3`
  from a curated, Git-ignored context with no environment or credential
  files. The local image manifest list digest is
  `sha256:efeb10dcbeda1e15212d0b77200b7f14cb6d6a37843976d44346227de335f34e`.
  Type checking, all five tests, and Next.js production compilation passed
  with build networking disabled after the install. A credential-free,
  read-only, network-isolated smoke container served the sign-in page and
  denied public signup and browser JWT routes. No V2-dev services, settings,
  schemas, or records were touched.
- The approved runtime dependencies are available for the planned V2-dev
  auth verification. The live API/JWKS path, M2-only dev bootstrap, synthetic
  accounts, MFA and disabled-account checks remain a separate batch. M3
  checkpoint cutover is still gated.

### V2-dev live authentication setup — blocked at running-service compatibility

- The V2-dev API, dashboard and PostgreSQL containers were healthy on the
  expected project and network with their existing volume bindings. The
  previously restored V2-dev archive checksum, recorded source and protected
  directory reverified.
- The running API image ships only Alembic head `6f4506da2226`. Its readiness
  function compares the live revision set for exact equality with the image
  migration head. Advancing V2-dev to M2 revision `4b8f2c1d7e90` would fail
  the existing API's `/ready` and its Docker health check. A temporary
  verification pair would still share the same PostgreSQL database and
  would not prevent this impact.
- Stopped before changing the database, provisioning identities, configuring
  auth, or starting the verification services. Existing services were left
  running. The previous fingerprint evidence remains the baseline. Repeat it
  before any write. Resume after approval for a quiescent V2-dev app window
  or an M2-compatible API replacement. Keep PostgreSQL running and checkpoint
  cutover disabled. The prepared M3 API's normal readiness expects the M3
  head, so it is not an M2-only drop-in replacement for the running service.

### Quiescent V2-dev M2 authentication upgrade — PASS

- Built `maintenance-copilot-v2:dev-auth-m2-verify` offline from the exact
  accepted M2 commit `f13e131` and the cached V2 base. Before any shutdown or
  database write, its actual `/health` and `/ready` handlers accepted an
  offline M2 catalog fixture and rejected the M1 and M3 heads. Offline
  Alembic SQL matched the additive M2 changes. No checkpoint file was created.
- Verified the V2-dev project and volume bindings, database, role and cluster,
  zero active work or client sockets, and the tested backup checksum. After
  gracefully stopping only the old API and dashboard, verified that no
  checkpoint writer or SQLite sidecar remained and all 11 M1 table fingerprints
  still matched that restorable backup. PostgreSQL remained running.
- Applied only `python -m alembic upgrade 4b8f2c1d7e90`. The guarded dev
  bootstrap created `better_auth` and verified its required tables, then
  provisioned the two synthetic Operator and Supervisor identities.
  No M3 migration or `langgraph_checkpoints` schema was applied.
- The temporary M2 API passed live `/health` and `/ready` against V2-dev.
  Better Auth used issuer `http://127.0.0.1:13000`, audience
  `maintenance-copilot-api`, and Ed25519 JWKS at `/api/auth/jwks`. The API
  reached that URL in the shared V2-dev Docker network namespace, while the
  auth proxy called the API on private loopback `127.0.0.1:8000`. Only
  `127.0.0.1:13000` was published on the host during verification. Secrets and
  test-only TOTP material remain in the protected, ignored V2 directory.
- Live checks accepted a valid JWT and rejected forged and expired tokens.
  Sign-in, sign-out, HttpOnly session cookies, Operator own-run access,
  cross-owner denial, Supervisor scope, enrolled TOTP login, and verified
  Supervisor approval proof passed. The proof was sent for a nonexistent run
  and reached the expected scoped `404`, so no approval was modified.
  Missing/invalid MFA and an Operator's signed approval token got `403`.
  The synthetic Operator's existing session was denied immediately after
  deactivation. The synthetic Supervisor remains enrolled and signed out.
- All 10 existing data-table fingerprints matched the pre-upgrade baseline
  after excluding the new nullable fields and exactly two marked terminal
  auth-only run fixtures. All three original work orders, three approvals,
  two pending decisions and historical approver identity were preserved.
  No checkpoint file was created and no model was invoked.
- **Current services:** V2-dev PostgreSQL is running and healthy. The old M1
  API and dashboard remain stopped. The temporary verification pair was
  stopped after the checks. Do not restart the M1 API on the M2 database.
- **Remaining M3 cutover gates:** Obtain separate approval. In a fresh
  quiescent window, verify the absence of new legacy checkpoint data or
  resumable workflows. Create and rehearse a fresh protected M2 backup
  covering Better Auth and the application database and preserve its separate
  secret configuration. Approve the persistent auth/JWKS topology and a
  guarded V2-dev checkpoint-schema bootstrap. Apply only the M3 revision,
  verify the saver schema, isolation and readiness, then enable PostgreSQL
  checkpoints and verify authenticated persistence and restart with synthetic
  fixtures. Preserve both stores and audit records in any recovery decision.

### Fresh M2 backup and M3 restore rehearsal (2026-12-07)

- **Source and safety:** `upgrade/v2` at `f13e131` with M3 working-tree changes.
  Verified `maintenance-copilot-v2-dev`, its `_default` network and `_pgdata`
  and `_runtime` volumes, database `maintenance_copilot_v2_dev`, role
  `maintenance_v2_dev`, and Alembic revision `4b8f2c1d7e90`. The old API
  and dashboard were stopped and PostgreSQL was healthy without a published
  host port. The read-only snapshot found zero active investigations,
  checkpoint writers, migration operations or resumable legacy workflows.
  There was no SQLite checkpoint file and the two auth-only test runs were
  terminal. The two pending approval rows belonged to existing work orders
  without linked LangGraph runs. All ten pre-existing application data-table
  fingerprints still matched the pre-M2 baseline with the previously
  documented auth-fixture and additive-column exclusions.
- **Fresh backup PASS:** `pg_dump --format=custom --lock-wait-timeout=5s
  --snapshot=<exported-read-only-snapshot>` captured the application and
  `better_auth` together. `pg_restore --list` validated the archive and all
  20 tables. The 92,475-byte archive
  `.v2-backups/maintenance-copilot-v2-m3-authrestore-20261207/v2-dev-m2.pg17.dump`
  has SHA-256
  `96363694902b23b4a2165d35ad58d34f22e09686f4f311707b41a7bcd0c9528e`.
  The sibling `verification.json` records the revision, source identity
  and table fingerprints. The parent ACL limits access to the local user
  and SYSTEM. Git and Docker build context exclude the directory. Treat the
  dump and rehearsal volume as sensitive because they contain auth state.
- **Isolated restore PASS:** Restored with `pg_restore --single-transaction
  --exit-on-error --no-owner --no-acl` in the fresh project
  `maintenance-copilot-v2-m3-authrestore-20261207`, on its own `_default`
  network and `_pgdata` volume. Verified the separate cluster ID, database
  `maintenance_copilot_m3_authrestore`, role `maintenance_m3_authrestore`,
  empty target catalog and loopback-only port `127.0.0.1:25433` before restore.
  All 20 table fingerprints matched M2. This covers the three existing work
  orders, three approvals, historical decision and actor, app principals,
  and Better Auth account, session, key and MFA metadata. The restored
  synthetic Operator was inactive and the Supervisor was active with TOTP
  enrolled. No restored account was used to sign in.
- **Rehearsal PASS:** `python -m alembic upgrade 3ef9a24c861b` applied only
  M3. Explicit initialization used the pinned LangGraph PostgresSaver in
  `langgraph_checkpoints`; the V2-test bootstrap guard stayed intact.
  Actual FastAPI health and readiness handlers gave `/health` 200 and
  `/ready` 503 before saver setup, then `/ready` 200. Three deterministic
  recovery cases from `tests/test_m3_postgres.py` passed against synthetic
  rehearsal fixtures: competing decisions with idempotent retry and one
  resume, recovery through a fresh saver after the graph committed but SQL
  finalization was interrupted, and a checkpoint mismatch that blocked
  resumption while preserving audit attribution. Three threads persisted.
  After testing, 19 baseline table fingerprints still matched, excluding
  the expected Alembic revision change, new M3 columns and synthetic
  fixtures. No paid calls. This tested worker recovery with a fresh saver;
  full application restart and authentication smoke remain cutover gates.
- **Final state:** The disposable rehearsal PostgreSQL was stopped after
  verification, with its volume and archive retained. V2-dev PostgreSQL
  remains healthy at M2 with no `langgraph_checkpoints` schema. Its old API
  and dashboard are still stopped.

#### Proposed persistent V2-dev Better Auth topology

- Use the existing minimal Better Auth runtime and the pinned M3 API image.
  Let the API service own the namespace on
  `maintenance-copilot-v2-dev_default`; join it from Better Auth with
  `network_mode: service:api`. Bind FastAPI to private `127.0.0.1:8000`.
  Publish only the auth browser port as `127.0.0.1:13000` on the namespace
  owner. Retain PostgreSQL without a host port. The shared namespace avoids
  plain HTTP bridge hostnames that the existing auth trust checks reject.
  Recreate the auth service with the API if the namespace owner is replaced.
- Keep `BETTER_AUTH_URL` and `AUTH_ISSUER` at the already verified
  `http://127.0.0.1:13000` issuer to preserve principal bindings.
  Set API `AUTH_JWKS_URL` to
  `http://127.0.0.1:13000/api/auth/jwks`, Better Auth
  `MAINTENANCE_API_ORIGIN` to `http://127.0.0.1:8000`, and both
  `AUTH_AUDIENCE` values to `maintenance-copilot-api`. Supply the existing
  Better Auth secret and service DB settings through protected,
  Git-ignored runtime configuration. Preserve the auth secret separately
  from the dump so restored encrypted auth material remains usable. Keep
  the approved HttpOnly session and short-lived server-side JWT settings.
- Start with healthy PostgreSQL, then run the separately approved Alembic
  migration and a one-shot V2-dev-guarded saver setup. Start the API
  namespace owner, then Better Auth after the API has started. Use API
  `/health` for process health and `/ready` for SQL and checkpoint
  readiness. Check Better Auth HTTP availability and exercise a signed
  token through FastAPI, including JWKS failure and MFA checks. Avoid
  startup or probe logic that performs migration, seed, indexing or
  key rotation. The topology remains a proposal.

#### Remaining M3 cutover gates

1. Obtain separate owner approval for the persistent service configuration,
   pinned images, one-shot V2-dev checkpoint bootstrap and actual cutover.
2. In a new quiescent window, reverify the exact cluster, the stopped
   writers, the absence of new resumable workflows or SQLite checkpoints,
   the protected M2 backup checksum and current source fingerprints, and
   availability of the matching Better Auth secret. If the source has
   changed, refresh the backup and repeat the relevant restore checks.
3. Apply only M3, initialize and verify the dedicated saver schema, then
   enable PostgreSQL checkpoint writes. Verify readiness, authenticated
   approval, checkpoint persistence, restart recovery and unchanged legacy
   application and auth fingerprints.
4. Keep the old M1 API stopped. M3 downgrade is intentionally blocked
   because it would discard recovery records. After any M3 writes, preserve
   the new SQL, checkpoint and audit state and prefer forward recovery.
   Restoring M2 would require a separate owner-approved recovery plan for
   post-backup writes. Keep any legacy SQLite data read-only; there is no
   automatic fallback.

### Authorized V2-dev M3 cutover — held before migration (2026-12-07)

- **Isolation and pre-cutover data PASS.** Verified the
  `maintenance-copilot-v2-dev` project and default network, `_pgdata` and
  `_runtime` volume ownership and attachment, the V2-dev database and role,
  and the source cluster identity and M2 revision `4b8f2c1d7e90`. Only
  PostgreSQL was running, healthy with no host port. The cached M3 API,
  Better Auth and pgvector images were present, and host loopback port
  `13000` passed the exclusive-bind check.
- **Inventory and backup PASS.** The read-only runtime inventory found no
  SQLite checkpoint or sidecars, and no running container held the runtime
  volume. Read-only SQL found no concurrent client sessions or active
  investigations, two terminal synthetic runs with distinct thread IDs,
  and two pending approvals with no graph binding. One historical approval
  decision remained attributed. All 20 live table fingerprints matched the
  rehearsed M2 archive manifest, including the three existing work orders,
  three approvals and Better Auth tables. The archive checksum still
  matched the prior restore rehearsal. The dedicated PostgreSQL checkpoint
  schema was absent.
- **Approval runtime compatibility FAIL.** Neither approved V2-dev API
  configuration supplies live provider credentials. The cached
  `maintenance-copilot-v2:dev-auth-m3` image reproduced
  `LLMConfigurationError` in a networkless, read-only container with no
  database connection. Both the approval route and reconciliation worker
  open the same graph runtime as investigations. That runtime constructs
  the model provider before it can inspect an approval checkpoint or resume
  its deterministic approval node. A green schema readiness check would
  therefore leave a required approval path unavailable.
- **State left safe.** The persistent topology remains approved. No
  Compose service configuration was activated, and neither the migration
  nor the saver bootstrap ran. V2-dev remains at M2 with PostgreSQL healthy
  and API/dashboard stopped. Live topology, post-cutover authentication
  and readiness, restart recovery, and post-cutover fingerprints remain
  unverified. No Git staging or commit was performed.
- **Before resuming:** Review a provider-independent approval graph
  initialization that retains the existing graph topology and checkpoint
  format. Verify that the real approval endpoint and restart worker can
  resume a stored approval using a runtime without model credentials.
  Validate the revised cached image in isolation, then repeat quiescence,
  checksum and source-fingerprint gates before applying M3. No rollback
  is needed for this attempt.

### M3 provider-independent approval recovery (2026-12-07)

- The API and worker open the same LangGraph runtime for checkpoint access
  and investigations. That runtime initialized the LLM provider before
  building the graph, so a missing model key blocked even checkpoint reads.
  Testing also exposed that the PostgreSQL graph was compiled without
  declaring its checkpointer requirement, which would have blocked the
  configured work-order proposal node.
- The inference runnables now initialize and share the provider bindings on
  the first model call. Actual inference still validates its configured
  credentials. The PostgreSQL graph declares its checkpoint requirement
  at compilation. Each operation attaches the real strict PostgresSaver
  on its existing read-only or advisory-locked PostgreSQL connection.
  The graph topology, approval transaction, auth checks, grounding and
  checkpoint serialization are unchanged.
- The recovery worker reconciles an exact approval interrupt or finalizes
  the SQL state from an already completed checkpoint. If a bound continuation
  needs inference, the worker pauses before that node, leaves the durable job
  pending with `model_inference_required`, and excludes it from automatic
  polling. Identical authorized retries still return the pending receipt.
  The SQL decision and audit identity are retained for operator review.
- Offline `RUN_POSTGRES_TESTS=0 python -m pytest -q -p no:cacheprovider`
  with a fresh temporary SQLite path passed **561**, with **0 failures**
  and **15 PostgreSQL skips**. A sandboxed Windows attempt stalled in the
  HTTP tests and was stopped by the time limit. The bounded offline rerun
  outside the sandbox completed.
- The verified V2-test cluster at `127.0.0.1:15432` ran
  `RUN_POSTGRES_TESTS=1 python -m pytest -q -p no:cacheprovider
  tests/test_m3_postgres.py tests/test_pgvector_store.py`: **15 passed**,
  **0 failed**, **0 skipped**. The real PostgreSQL graph and FastAPI worker
  recovered a signed Supervisor approval after application restart with no
  provider initialization. Missing proof, Operator calls, and a forged
  signature were rejected. Regression cases cover competing decisions,
  identical and conflicting retries, transaction rollback, crashes before
  SQL finalization, wrong checkpoints, and an inference-required checkpoint
  after a simulated crash. Existing legacy test fixtures were left alone;
  the new signed approval test isolates that legacy-inventory gate. Better
  Auth TOTP is exercised separately in the frontend tests.
- Ruff lint and formatting, Git diff checks, CI YAML parsing, cached Linux
  image smoke and its dependency check, five frontend tests, TypeScript
  type-check and the offline Next.js production build with webpack passed.
  The sandbox denied Next.js build-directory link creation. The bounded
  build outside the sandbox completed with installed dependencies.
  No paid calls, model downloads or dependency downloads were used.
- **Cutover remains gated:** Package and verify an updated cached M3 API
  image before requesting new cutover authorization. At that point repeat
  the V2-dev identity, quiescence, inventory and backup/fingerprint checks.
  Then apply only the rehearsed M3 migration and guarded saver setup, verify
  the approved persistent Better Auth topology, and exercise live readiness,
  login/TOTP, durable approval and restart recovery. V2-dev, its PostgreSQL
  and SQLite state, and its existing approvals and accounts were untouched
  in this verification batch. No migration or service changes were made
  there, and no Git staging or commit was performed.

### M3 updated API image and isolated runtime verification (2026-12-07)

- **Build PASS.** Built `maintenance-copilot-v2:dev-auth-m3-recovery`
  on `upgrade/v2` at `f13e131e33bb72833f8564039cbd8ae57c0a0864`, with
  the approved unstaged M2/M3 source. Built offline from the verified
  `maintenance-copilot-v2:dev-auth-m3` image
  `sha256:55538a9cd4e1c9b7d6168964ec881912be2e102f9710541b792dee3a7687c2f2`
  with `docker --context desktop-linux build --pull=false --network none`.
  The four copy layers used an allowlisted context of 123 application and
  Alembic files, including the unchanged requirements and source manifest.
  No dependency install was in the recipe. No credentials, private local
  files or frontend dependencies were supplied to the build.
- **Provenance PASS.** Candidate image ID and local manifest-list digest
  `sha256:8f773a941ce59df0317823a7af09380828840acf4e6d52019dfd5a43019f0dfe`.
  The image labels record the Git base revision, parent image ID and
  `/app/source.sha256` fingerprint
  `56cbfd8798852e0226479dbd1c93a950735dce6d71149c40f0ca6e3b2ce0e443`.
  All 123 file hashes matched inside the image. The requirements file
  matched the cached parent and `pip check` passed. Verified Linux/amd64,
  non-root `maintenance`, `/app`, the normal FastAPI entrypoint and M3
  Alembic head `3ef9a24c861b`.
- **Runtime and recovery PASS.** The networkless candidate returned
  `/health` 200, opened and read a checkpoint with no provider credentials,
  and correctly rejected direct model initialization without credentials.
  The candidate itself passed four scenarios on the identity-checked
  V2-test PostgreSQL network: competing decisions with one resume,
  finalization after a crash following the graph commit, signed Supervisor
  approval completed after application restart without model initialization,
  and an inference-required continuation left pending after a crash. In the
  signed test, FastAPI rejected anonymous, missing-proof, Operator and
  forged requests. A conflicting retry returned 409. The test used an
  in-process JWKS fixture and synthetic SQL records. The PostgreSQL catalog
  and saver schema checks passed; `/ready` returned the expected 503 for the
  shared test database's unchanged owned legacy fixture. Live Better Auth
  login/TOTP and V2-dev readiness remain cutover acceptance checks.
- **Plan validation PASS.** Dry-resolved the overlay below against the actual
  local V2-dev Compose settings without printing credentials or starting
  services. The existing rehearsed M2 archive still matches its recorded
  SHA-256 `96363694902b23b4a2165d35ad58d34f22e09686f4f311707b41a7bcd0c9528e`.
  V2-dev was left untouched. Verification used disposable test paths and
  V2-test only. No downloads, paid calls, Git staging or deployment.

#### V2-dev cutover execution plan for separate approval

Proposed overlay `compose.m3-dev.yaml`, to be installed only during the
approved cutover window. Keep the current base file first in every command.
The dashboard remains stopped. Its existing loopback port remains under
the disabled legacy profile. The API listens privately inside the shared
namespace. The host only publishes Better Auth on loopback.

```yaml
services:
  api:
    build: !reset null
    image: maintenance-copilot-v2:dev-auth-m3-recovery
    pull_policy: never
    env_file: !reset []
    command: ["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"]
    environment:
      API_HOST: 127.0.0.1
      LANGGRAPH_CHECKPOINT_BACKEND: postgres
      AUTH_ISSUER: http://127.0.0.1:13000
      AUTH_JWKS_URL: http://127.0.0.1:13000/api/auth/jwks
      AUTH_AUDIENCE: maintenance-copilot-api
      LANGSMITH_TRACING: "false"
      LANGCHAIN_TRACING_V2: "false"
    ports: !override
      - "127.0.0.1:13000:13000"
  auth:
    image: maintenance-copilot-v2:auth-linux-m3
    pull_policy: never
    network_mode: service:api
    env_file:
      - .v2-backups/v2-dev-m2-auth-verification-20261207/.env.auth
    command: ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0", "--port", "13000"]
    depends_on:
      api:
        condition: service_started
    init: true
    restart: unless-stopped
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    healthcheck:
      test: ["CMD", "node", "-e", "fetch('http://127.0.0.1:13000/',{signal:AbortSignal.timeout(3000)}).then(r=>{if(!r.ok)process.exitCode=1},()=>process.exitCode=1)"]
      interval: 15s
      timeout: 5s
      retries: 4
      start_period: 20s
  dashboard:
    profiles: ["legacy-disabled"]
```

1. In the V2 worktree, verify both tag IDs before each startup. The API ID is
   above. Better Auth must be
   `sha256:efeb10dcbeda1e15212d0b77200b7f14cb6d6a37843976d44346227de335f34e`.
   Verify both stable origin settings and the matching protected auth secret.
   Check that old application services and any other checkpoint writers are
   stopped, the PostgreSQL container is healthy and is on
   `maintenance-copilot-v2-dev_default`, and both `_pgdata` and `_runtime`
   mounts retain their verified identities. Confirm auth port
   `127.0.0.1:13000` is free. Use the documented networkless read-only
   volume inventory; stop for any new SQLite candidate or unsafe sidecar.
   Verify the PostgreSQL cluster ID against the protected backup manifest.
   Confirm M2 revision `4b8f2c1d7e90`, zero active or resumable runs, no
   ambiguous proposal bindings, the two terminal synthetic runs and two
   existing unlinked pending approvals. Compare all 20 fingerprints with
   the archive and verify its checksum. Refresh and rehearse a new backup
   if source data changed.
2. Use the following Compose command prefix throughout. Confirm project,
   ports, mounts, provider-key absence, and auth/JWKS settings from the
   resolved configuration while suppressing secret output. Never run the
   generic container `bootstrap` command, which also seeds and indexes.

   ```powershell
   Remove-Item Env:V2_DEV_POSTGRES_PASSWORD -ErrorAction SilentlyContinue
   $dev = @('--env-file', '.env.v2-dev', '-f', 'compose.yaml',
            '-f', 'compose.m3-dev.yaml', '-p', 'maintenance-copilot-v2-dev')
   docker --context desktop-linux compose @dev config --quiet
   docker --context desktop-linux compose @dev ps --all
   ```

3. Prepare an explicit one-shot migration and saver bootstrap with no service
   ports. Set `V2_M3_EXPECTED_SYSTEM_ID` from the verified backup manifest.
   Pipe the reviewed guard into the API image as follows. The guard must
   enforce exact DSN host `postgres:5432`, database
   `maintenance_copilot_v2_dev`, role `maintenance_v2_dev` and no URL query.
   In a read-only transaction compare current database, role, cluster ID,
   M2 head and absent checkpoint schema; reject any other application
   clients or active runs. Then execute only
   `python -m alembic upgrade 3ef9a24c861b`. Reverify identity and the exact
   M3 head before creating `langgraph_checkpoints` on the same target and
   calling `checkpoint_saver(connection).setup()` through the existing
   `connect_checkpoint` function. Require
   `postgres_checkpoint_is_ready(database_url)` and compare the 19 preserved
   table fingerprints before enabling services. The `setup-test` guard
   stays restricted to V2-test.

   ```powershell
   Get-Content -Raw -LiteralPath $reviewedGuard |
     docker --context desktop-linux compose @dev run --rm --no-deps --pull never `
       -T -e V2_M3_EXPECTED_SYSTEM_ID --entrypoint python api -B -
   if ($LASTEXITCODE -ne 0) { throw 'M3 migration or saver setup failed; stop.' }
   ```

   Proposed guard body. Review and save it as `$reviewedGuard` inside the
   protected cutover directory only during the approved window.

   ```python
   import os
   import subprocess
   import sys

   import psycopg
   from sqlalchemy.engine import make_url

   from app.agent.postgres_checkpoint import (
       checkpoint_saver,
       connect_checkpoint,
       postgres_checkpoint_is_ready,
   )

   db = "maintenance_copilot_v2_dev"
   role = "maintenance_v2_dev"
   system_id = os.environ["V2_M3_EXPECTED_SYSTEM_ID"]
   url = make_url(os.environ["DATABASE_URL"])
   target = (url.drivername, url.host, url.port, url.database, url.username)
   if (
       target != ("postgresql+psycopg", "postgres", 5432, db, role)
       or url.query
       or not url.password
       or not system_id.isdecimal()
   ):
       raise SystemExit("Unexpected V2-dev target. Stop.")


   def verify(revision):
       dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
       with psycopg.connect(
           dsn,
           connect_timeout=5,
           options="-c default_transaction_read_only=on -c statement_timeout=8000",
       ) as connection:
           identity = connection.execute(
               "SELECT current_database(), current_user, system_identifier::text "
               "FROM pg_control_system()"
           ).fetchone()
           heads = connection.execute("SELECT version_num FROM public.alembic_version").fetchall()
           status = connection.execute(
               """
               SELECT to_regnamespace('langgraph_checkpoints') IS NULL,
                      (SELECT count(*) FROM pg_stat_activity
                       WHERE datname = current_database() AND pid <> pg_backend_pid()
                         AND backend_type = 'client backend'),
                      (SELECT count(*) FROM public.agent_runs
                       WHERE status IN ('running', 'waiting_for_approval'))
               """
           ).fetchone()
       if identity != (db, role, system_id) or heads != [(revision,)] or status != (True, 0, 0):
           raise SystemExit("V2-dev identity, revision or quiescence changed. Stop.")


   database_url = os.environ["DATABASE_URL"]
   try:
       verify("4b8f2c1d7e90")
       subprocess.run(
           [sys.executable, "-m", "alembic", "upgrade", "3ef9a24c861b"],
           check=True,
           timeout=60,
           capture_output=True,
       )
       verify("3ef9a24c861b")
       with connect_checkpoint(database_url) as connection:
           with connection.transaction():
               connection.execute("SET TRANSACTION READ ONLY")
               identity = connection.execute(
                   "SELECT current_database() AS db, current_user AS role, "
                   "system_identifier::text AS system_id FROM pg_control_system()"
               ).fetchone()
               if identity != {"db": db, "role": role, "system_id": system_id}:
                   raise SystemExit("Saver connection reached an unexpected cluster. Stop.")
           connection.execute("CREATE SCHEMA langgraph_checkpoints")
           checkpoint_saver(connection).setup()
       if not postgres_checkpoint_is_ready(database_url):
           raise SystemExit("Saver schema verification failed. Stop.")
   except Exception as error:
       raise SystemExit(f"Guard failed ({type(error).__name__}). Stop and review.") from None
   print("V2-dev M3 Alembic and PostgresSaver verified.")
   ```

4. Start only the approved API and Better Auth, with no builds or pulls,
   after confirming the migration and schema, the published port and the
   prior auth prerequisites. Verify actual container IDs, mounts and port
   ownership. Inside the API namespace verify `http://127.0.0.1:8000/health`,
   `/ready`, and the internal JWKS endpoint. From the host, use only
   `http://127.0.0.1:13000` for the browser flow. Confirm valid login, signed
   tokens, role/ownership, Supervisor TOTP and rejected unauthorized access
   before synthetic workflow writes. Keep test inputs and auth credentials
   private and out of logs.

   ```powershell
   docker --context desktop-linux compose @dev up -d --no-deps --pull never --no-build --wait --wait-timeout 240 api auth
   docker --context desktop-linux compose @dev ps api auth postgres
   docker --context desktop-linux compose @dev exec -T api python -c "import urllib.request; print([urllib.request.urlopen('http://127.0.0.1:8000/'+p,timeout=5).status for p in ('health','ready')]); print(urllib.request.urlopen('http://127.0.0.1:13000/api/auth/jwks',timeout=5).status)"
   ```

5. Create uniquely identified deterministic V2-dev fixtures only after
   verifying identity again. Use the actual PostgresSaver and approval
   interrupt with an authenticated synthetic Supervisor; exercise the
   pending receipt, a same-payload retry and a conflict. Recreate the API
   and auth together with the command below and verify one immutable
   decision, one work order, a persisted checkpoint and completed recovery.
   Compare the original work orders, approvals, historic actor and all
   preserved application/auth rows, allowing only the additive M3 schema,
   identified synthetic fixtures and documented auth session/rate counters.

   ```powershell
   docker --context desktop-linux compose @dev up -d --no-deps --pull never --no-build --force-recreate --wait --wait-timeout 240 api auth
   ```

6. Stop on any discrepancy. Keep the old M1 API stopped. Preserve the
   PostgreSQL database, checkpoint and audit state if writes have begun.
   Never automatically downgrade or switch this runtime back to SQLite.
   Any M2 restore must be separately approved and account for post-backup
   changes. Complete the live acceptance evidence before requesting M3
   sign-off.

### Final V2-dev cutover attempt held at the Docker Engine gate (2026-12-07)

- Both the scoped V2-dev inspection and a separate elevated read-only
  `docker --context desktop-linux version` check failed because
  `dockerDesktopLinuxEngine` did not exist. Docker Desktop and its backend
  had no matching running process. Live service status, volume bindings,
  database identity, revision and current fingerprints could not be
  reverified.
- The rehearsed M2 archive still matched its recorded SHA-256 and 20-table
  manifest. The unavailable engine prevented the live inventory and fresh
  backup. Cutover stopped before any Compose change, service startup,
  migration or saver initialization. No fresh database writes or Git
  operations occurred.
- Once the Linux Engine is available, restart the checks from Phase 1.
  Reconcile the dashboard requirement before startup. The approved
  topology publishes only Better Auth on `127.0.0.1:13000` and keeps
  legacy Streamlit disabled. The base Streamlit service expects
  `http://api:8000` and publishes a separate loopback port. Starting it
  under the base configuration would not verify the private API topology.

### V2-dev M3 cutover and live acceptance — PASS (2026-12-07)

- Owner resolved the dashboard gate. Legacy Streamlit stayed disabled and
  stopped, its source stayed intact, and its port was not published. The
  authenticated dashboard remains M4 scope.
- Reverified the exact V2-dev project, network, volume ownership, cached
  image IDs and healthy unexposed PostgreSQL. At M2 revision
  `4b8f2c1d7e90`, there were zero concurrent application clients, active
  investigations or checkpoint writers, two terminal synthetic auth runs
  and two pending approvals unlinked to LangGraph. No SQLite checkpoint
  file or sidecar was present. All 20 live table fingerprints matched the
  rehearsed M2 archive. No legacy checkpoint import was required.
- Created the fresh consistent custom-format M2 backup
  `.v2-backups/maintenance-copilot-v2-m3-cutover-20261207/v2-dev-m2.pg17.dump`.
  The protected archive is 92,475 bytes with SHA-256
  `f8ae5a81393322de249cd65e757cbaa188057683c97acbb5b9002d91d31ea522`.
  `pg_restore --list` verified all 20 data entries and a full decode
  succeeded. Pre/post-dump fingerprints matched and the prior isolated M2
  restore rehearsal still applies. Keep the matching Better Auth secret
  in its existing protected configuration.
- Applied only `alembic upgrade 3ef9a24c861b`, then initialized the
  dedicated `langgraph_checkpoints` schema using the guarded one-shot
  bootstrap. Reverified the distinct V2-dev cluster and role, exact
  Alembic head, saver readiness and initially empty checkpoint and
  resume-job tables. All 19 normalized preserved table fingerprints
  matched before starting the application services.
- Started the verified `maintenance-copilot-v2:dev-auth-m3-recovery` API
  and `maintenance-copilot-v2:auth-linux-m3` with no build, pull, seed or
  indexing. The approved overlay is stored as
  `.v2-backups/maintenance-copilot-v2-m3-cutover-20261207/compose.m3-dev.yaml`.
  Verified that Better Auth shares the API network namespace. Only
  `127.0.0.1:13000` is published. FastAPI listens privately on
  `127.0.0.1:8000`, and PostgreSQL has no host port. FastAPI `/health`
  and `/ready` returned HTTP 200 before and after recreation; the API
  namespace reached Better Auth's Ed25519 JWKS.
- Verified the synthetic Supervisor's sign-in, HttpOnly TOTP session,
  signed protected API access, approval proof requirement and sign-out.
  The known terminal M2 fixture intentionally returns 409 on direct
  PostgreSQL-backed run lookup. Verified its legacy binding without
  changing it. A newly invited synthetic Operator could read their own
  paused PostgreSQL run, received 404 for the other owner's run and
  received 403 for an approval attempt. The existing disabled Operator
  and Supervisor records were preserved.
- Simulated an interrupted worker by holding the production per-run
  advisory lock for only the new synthetic run. The real Better Auth
  Supervisor TOTP flow queued the approval with HTTP 202 and zero
  reconciliation attempts. Recreated API and auth together. The retained
  session read the resulting checkpoint and the restarted worker completed
  the job in one attempt with no model credentials. The identical retry
  returned 200 with the same decision and a conflicting decision returned
  409. Verified one work order, one approval, correct Supervisor audit
  attribution, zero tool calls and no execution side effects. The prior
  isolated candidate run separately verified crash after the graph commit
  and a continuation that safely stayed pending when inference was needed.
- Post-acceptance comparison matched all 17 normalized durable business,
  audit and authentication table fingerprints, including all three
  original work orders, all three approvals and the historical approver.
  The existing Supervisor MFA budget retained its identity with expected
  counter updates. During sign-in, Better Auth's built-in rate limiter
  expired five old transient counter rows, all older than its configured
  maximum window before the test; two counters were created again.
  The intentional additions are one synthetic account and principal, one
  asset, one run, one work order, one approval, one completed resume job,
  one checkpoint thread and one test session from the acceptance probes.
  There are zero pending resume jobs and no new verification rows.
- Final services: V2-dev PostgreSQL, FastAPI and Better Auth are running
  and healthy. Streamlit is stopped. For a planned restart, use the same
  explicit project and env file with base Compose plus the protected
  overlay, verify the image IDs, and recreate API and auth together.
  Preserve the existing database, runtime volume, checkpoints and audit
  records. No automatic downgrade or SQLite switch is allowed. Any M2
  restore needs separate approval and a plan for post-backup writes.
  No cutover blocker remains. M3 is awaiting owner sign-off.

### M3 final security, documentation and Git review (2026-12-07)

- **Security PASS for V2-dev.** Reviewed work-order and run identity
  binding, lock order and atomic approval/job creation, per-run PostgreSQL
  locks and checkpoint writes on the same session, retry fencing and
  ancestry validation. Ownership, Supervisor role and run-bound TOTP
  verification remain enforced. Model-provider credentials are validated
  only on actual inference. A continuation requiring inference retains its SQL
  decision and stays pending for operator review.
- **Live evidence reverified read-only.** Confirmed M3 Alembic head
  `3ef9a24c861b`, exact V2-dev image and volume identities, private
  FastAPI readiness, loopback-only Better Auth and no provider keys. The
  synthetic approval still has one completed job with one attempt, one
  checkpoint thread and one bound work order. There are zero pending jobs.
  All 17 normalized preserved table fingerprints and the fresh archive
  checksum still match. Existing audit attribution is intact. The review
  made no V2-dev writes and did not log in or restart the services.
- **Final regression PASS.** Offline Python `pytest -q -p no:cacheprovider`
  with PostgreSQL disabled and a fresh temporary SQLite path passed
  561 tests, with 0 failures and 15 opt-in PostgreSQL skips. Better Auth
  tests passed 5 of 5 and TypeScript type-check passed. The previously
  verified isolated PostgreSQL run passed all 15 cases. It was not rerun
  during this review. Verified the recorded post-graph-commit crash,
  inference-pending test and actual V2-dev restart result separately.
  Ruff lint and formatting and `git diff --check` passed.
- **Documentation and Git PASS.** The M3 runbook now distinguishes the
  historical inventory from live recovery. Reviewed the complete tracked
  diff and untracked source, verified the empty staging index and checked
  changed-file contents for credential and artifact indicators. The
  37-file list below exactly matches the current 26 modified and 11 new
  review candidates on `upgrade/v2` at `f13e131`. No staging or commits
  were performed. M3 awaits owner sign-off.
- **Deferred:** M4 authenticated dashboard and pending/blocked approval
  presentation. M7 secure hosted topology, least-privilege database roles,
  readiness and worker timeout/alert coverage, coordinated post-M3
  backup/restore practice, maintainer account recovery and MFA reset tests,
  and scheduled physical retention checks excluding approval audit history.
  The 30-day investigation access limit remains in force.

#### Exact current M3 files for the owner's manual staging (37)

```text
.dockerignore
.env.example
.github/workflows/ci.yml
.gitignore
HANDOVER.md
app/agent/checkpoint_admin.py
app/agent/graph.py
app/agent/postgres_checkpoint.py
app/agent/runtime.py
app/api/dependencies.py
app/api/routes/agent.py
app/api/routes/health.py
app/core/config.py
app/db/session.py
app/main.py
app/models/__init__.py
app/models/agent_log.py
app/models/approval_resume.py
app/models/work_order.py
app/schemas/agent_api.py
app/services/agent_workflows.py
app/services/approvals.py
app/services/durable_approvals.py
app/services/exceptions.py
app/services/work_orders.py
docs/m2-authentication.md
docs/m3-approval-reliability.md
frontend/scripts/bootstrap-dev-auth.ts
frontend/scripts/dev-auth-target.ts
frontend/tests/dev-auth-target.test.ts
migrations/versions/3ef9a24c861b_durable_approval_resume.py
requirements.txt
tests/test_agent_api_routes.py
tests/test_agent_runtime.py
tests/test_checkpoint_inventory.py
tests/test_health.py
tests/test_m3_postgres.py
```

Exclude real `.env` files, credentials, tokens and TOTP material, PostgreSQL
dumps and local databases or checkpoints, logs, runtime volumes, Docker
build outputs, frontend dependencies and build output, caches, virtual
environments, ZIP archives and the starter prompt. Keep the entire
`.v2-backups/` directory local, including the working Compose overlay,
backup manifests, local bootstrap and synthetic fixture details.
`.env.example` is the reviewed template. The local Docker image tags and
digests are recorded above and do not add staging entries.

## 12. M4A frontend architecture and recruiter UX proposal

- Verified a clean starting worktree on `upgrade/v2` at `5fcd3c5`. The
  owner confirmed completion of M1–M3 and passing GitHub CI for this commit.
- Audited the existing Next.js sign-in UI, Better Auth and FastAPI proxy,
  Backend run/evidence models and durable approval contracts. The proposed
  public and authenticated experiences, exact stage gates and rollback are
  in the [M4 design document](docs/m4-frontend-plan.md).
- Recommend two P-101 replays, grounded inspection and insufficient
  engineering evidence. Real investigation details use the existing typed
  endpoints. A minimal verified identity read and a scoped recent-run list
  are proposed for M4C. Dashboard aggregation is deferred. The replay is
  independent of auth and backend services.
- Updated the M4 task and test trackers. No implementation, dependency
  installation, Docker changes, database operations or live tests occurred.
  Await owner approval for M4B before coding.

### M4B public landing, guided replay and login

- The owner approved M4B only on `upgrade/v2` at `5fcd3c5` with the
  existing unstaged M4A planning edits. The approved visual direction
  uses navy and charcoal surfaces with restrained cyan. The landing
  explains the workflow and architecture and offers one-click demo access.
- `/demo` runs two deterministic P-101 cases from the committed evaluation
  catalog and scripted fixtures. Grounded evidence references match the
  catalog and literal engineering excerpts match their documents. Shared
  presentation notes are labelled illustrative. The abstention fixture
  has no required citations, so its evidence view displays the actual
  tool references and does not fabricate engineering evidence. The
  simulated approval and rejection exist in browser memory only.
- `/login` uses existing email/password, TOTP verification/enrolment, and
  sign-out routes. After successful authentication the page checks the
  Better Auth session server-side and shows a temporary confirmation
  with sign-out and eligible authenticator setup. There is no protected
  dashboard, application-role read, or history endpoint in this batch.
  Auth allowlists, proxy, FastAPI, migrations, approval services and
  Docker topology were unchanged. No real credentials were used.
- Official Tailwind CSS and its PostCSS integration were added at
  `4.3.0`, with PostCSS `8.5.34`, using the approved registry and
  disabled lifecycle scripts. No browser dependency was installed.
- **Verification:** `npm test` passed **9/9**, including the prior five
  auth/provisioning cases and four new replay/login tests. The Better Auth
  suite uses in-memory SQLite and includes real session and TOTP checks.
  `npm run typecheck`, `npm run build` and Git whitespace checks passed.
  The production build classified `/` and `/demo` static and `/login`
  dynamic with auth/database/model settings absent.
- A temporary loopback Next.js server and the installed Edge browser with
  an isolated profile passed browser smoke. Checked the landing CTA,
  keyboard skip link focus, evidence disclosure, both replay outcomes,
  simulated approval, rejection and reset. Overflow checks passed at
  320, 390, 768 and 1440 pixels. The browser interceptor allowed only
  same-origin page and static GETs during the public walkthrough and
  observed zero protected, external or mutation requests. No database or
  model service was configured or reached. Login smoke tested the actual
  unavailable response and mocked invalid credentials, TOTP challenge and
  invalid code. Live browser sign-in against V2-dev and full accessibility
  conformance were not exercised.
- **Changed files:** `frontend/app/page.tsx`, `layout.tsx`, `globals.css`,
  `demo/page.tsx` and `login/page.tsx`; `frontend/components/site-shell.tsx`,
  `replay.tsx` and `login-form.tsx`; `frontend/lib/replay.ts` and
  `login-flow.ts`; `frontend/postcss.config.mjs`, `package.json` and
  `package-lock.json`; `frontend/tests/replay.test.ts` and
  `login-flow.test.ts`; `docs/m4-frontend-plan.md`, `TASKS.md`,
  `TEST_PLAN.md` and this handover. All remain unstaged.
- V2-dev services and original resources were untouched. M4B is ready
  for review, with visual/copy acceptance and any separately authorised
  live browser auth verification outstanding. M4C and M4D remain gated.

### M4B.1 industrial case-file refinement

- Continued on `upgrade/v2` at `5fcd3c5` with the existing M4B worktree
  changes and the owner's explicit approval for M4B.1 only. The landing
  now previews the actual synthetic P-101 asset, available evidence and
  proposed inspection. It uses restrained solid surfaces and the approved
  copy. The shared mobile header stacks the brand and navigation.
- The demo displays four anchored sections, Overview / Investigation,
  Evidence, Assessment and limits, and Proposed work and decision.
  Evidence stays available while reviewing a proposal and keeps the exact
  fixture references and source provenance. Fixture confidence stays in
  the assessment. A missing engineering reference is called out and the
  abstention has no decision controls. The decision panel distinguishes
  the original proposal, the browser-only simulation and application
  state. Its final actions are Back, Review evidence and Restart replay.
- **Verification PASS.** `npm test` passed **10/10**, including existing
  auth tests and the replay reference and section checks. `npm run typecheck`
  passed. `npm run build -- --webpack` passed on an isolated production
  copy using the existing dependencies with auth, database and provider
  settings absent. The build reports static `/` and `/demo`.
- Isolated Edge checks passed at 320, 390, 768 and 1440 px with no
  horizontal overflow. Verified the keyboard skip link, section focus,
  visible focus, Space activation of evidence disclosures, exact citations,
  both simulation outcomes, retained decision on evidence revisit,
  reset of decision and disclosures, and abstention with no proposal.
  No protected, external, model or write requests were observed. Login
  shell rendering was checked without testing live auth.
- Ten non-empty PNGs, with signatures verified, are in
  `C:\Users\ikhwa\maintenance-copilot-m4b-screenshots\m4b1-20261207-final`.
  They cover the landing, grounded evidence, simulated approval,
  abstention and login at desktop and mobile widths. The isolated
  screenshot preview was stopped after verification. The earlier
  M4B preview and V2-dev services were left as they were.
- **Seven files changed in this pass:** `frontend/app/page.tsx`,
  `frontend/app/demo/page.tsx`, `frontend/app/globals.css`,
  `frontend/components/replay.tsx`, `frontend/lib/replay.ts`,
  `frontend/tests/replay.test.ts` and `HANDOVER.md`. Dependencies,
  protected API/auth contracts, PostgreSQL and Docker were unchanged.
  No staging or commit was performed. Owner visual acceptance remains
  required. M4C and M4D remain gated.

### M4B and M4B.1 initial final review (before the authorized hotfix)

- Owner visual acceptance **PASS** for the landing, guided case file,
  responsive layout and simulated decision presentation. The final review
  covered the combined worktree on `upgrade/v2` at `5fcd3c5`.
- **Security and commit readiness FAIL.** The sign-in, authenticator
  enrolment and TOTP verification forms in
  `frontend/components/login-form.tsx` rely on client JavaScript to
  prevent native submission and omit an explicit POST method. The
  production-rendered sign-in form contains named email and password
  controls and no method. When client code is unavailable before
  hydration or disabled, the browser defaults to GET and may put
  credentials into a URL, browser history or request logs. No
  credentials were entered or submitted during this review.
  [HTML form method](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/form#method)
- Hold staging and commit. In a separately authorized fix, make all
  sensitive forms fail closed before hydration and use an explicit POST
  method. Add a synthetic browser regression with scripts unavailable
  or delayed, then rerun the hydrated Better Auth/TOTP checks. Preserve
  the reviewed same-origin auth routes and do not use real credentials
  in the regression. No implementation correction was made in this review.
- **Regression PASS.** `npm test` passed 10/10, including the existing
  Better Auth session, MFA, allowlist and proxy tests and the fixture
  integrity checks. `npm run typecheck` and `npm run build -- --webpack`
  passed using installed dependencies in a separate temporary build
  without auth, database or provider settings. The cold loopback preview
  returned 200 on `/`, `/demo` and `/login`. The build prerendered the
  public routes. The public source has no auth/backend import or request
  path and previous Edge verification observed zero protected, external,
  model or write requests during both replays. The login failure remains
  a coverage gap despite the passing test suite.
- **Git scope verified.** The index is empty. All 19 current candidates
  are reviewed text files. No secrets or generated files were found in
  this scope. The apparent OTP URI in the login test uses a synthetic
  placeholder. The only dependency changes are the already reviewed
  Tailwind and PostCSS toolchain. M2 auth and proxy contracts, FastAPI,
  M3 approval services, migrations and deployment files have no diff.
  No staging, service restart, database action or deployment occurred.
- **M4C preparation remains gated.** Obtain owner approval for the
  backend-verified identity and scoped recent history reads or the
  reference-only fallback. Specify role and ownership, retention and
  paging, typed responses and isolated test fixtures before implementation.

### M4B authorized authentication form hotfix

- The login component gave native HTML forms no `method`, so they could
  use GET before React attached the handlers. The sign-in, MFA enrolment,
  TOTP verification and sign-out forms now explicitly POST to `/login`
  as their same-origin fallback. Credential controls and submit buttons
  are disabled until the React hydration effect runs. The hydrated forms
  still prevent native submission and use the existing same-origin JSON
  POST requests to Better Auth. No auth routes, origin checks, session
  settings or dependencies changed.
- `npm test` passed **11/11**, with no failures or skips. This includes
  the new checks on all four forms, the existing offline Better Auth
  invite/session/TOTP test, the origin and proxy tests and the public
  replay fixture checks.
- `npm run typecheck` and `npm run build -- --webpack` passed. The
  production build used copied local dependencies in an ignored directory
  without auth, database or provider configuration. `/` and `/demo`
  remained static. `/login` remained server-rendered.
- Headless Edge verification **PASS** on the isolated loopback production
  build. With JavaScript disabled, dummy sign-in fields and the submit
  button were disabled. Forcing native submission produced an empty
  POST to `/login` and left the dummy values out of the request URL and
  rendered response. The detached TOTP challenge exercised the fallback
  after simulated loss of its client handler. Its dummy code stayed in
  the same-origin POST body, with no disclosure in URLs or the rendered
  response. With JavaScript enabled, mocked network responses confirmed
  the existing JSON POST paths and payloads for sign-in and TOTP. The
  separate offline Better Auth test exercised real Better Auth session
  and TOTP handling using isolated fixtures. No live auth or database
  service was used for the browser checks.
- Focused security and Git review **PASS** on `upgrade/v2` at `5fcd3c5`.
  The fix closes the native GET leak. The only edits in this batch were
  the login component, its existing test file and this handover. `git diff
  --check` passed and the exact worktree manifest still contains 19 files.
  The index was empty. No credentials or generated files belong in the
  staging list. No code was staged. Final owner acceptance is pending.

#### Exact current combined M4B staging scope (19 files, pending owner acceptance)

```text
HANDOVER.md
TASKS.md
TEST_PLAN.md
docs/m4-frontend-plan.md
frontend/app/demo/page.tsx
frontend/app/globals.css
frontend/app/layout.tsx
frontend/app/login/page.tsx
frontend/app/page.tsx
frontend/components/login-form.tsx
frontend/components/replay.tsx
frontend/components/site-shell.tsx
frontend/lib/login-flow.ts
frontend/lib/replay.ts
frontend/package-lock.json
frontend/package.json
frontend/postcss.config.mjs
frontend/tests/login-flow.test.ts
frontend/tests/replay.test.ts
```

Exclude screenshots, local builds, browser profiles and traces, dependency
directories, virtual environments, caches, logs, real environment files,
credentials, OTP material and local database or backup artifacts.

### M4C focused planning review

- The workspace started clean on `upgrade/v2` at `9dae1cb`. The owner
  confirmed M4B acceptance and passing GitHub CI for that commit.
- Source review confirmed the current principal and ownership checks,
  synchronous start, M3 detail/receipt shapes, SQL run fields and the
  narrow Next.js proxy. `/auth/me` and list `/agent/runs` do not exist yet.
- The [M4C contract plan](docs/m4-frontend-plan.md#m4c-contract-and-operator-workspace)
  specifies the two minimal reads, bounded scoped history, Operator workspace
  states, safe handling of unknown POST outcomes, and three verification
  batches. Owner approval is required before coding or test-environment writes.
- Only planning documents changed. No runtime tests, service operations,
  migrations, live model calls or staging were performed.

### M4C.1 backend contract implementation

- Implemented `GET /auth/me` using the existing JWT and current local
  principal checks. It returns only `role` and `can_start_investigation`.
  Added no-store handling for `/auth/` and kept identity off the browser
  proxy for the planned server-side loader.
- Implemented `GET /agent/runs` with the same ownership and configurable
  retention rules as detail. The SQL projection includes only PostgreSQL
  run ID, persisted status and timestamps. Unknown status maps to `unknown`.
  Pages use the approved 20 default and 50 maximum, timestamp/UUID keyset
  order and a validated cursor. The cursor cannot extend access and does
  not require a row lookup. The exact proxy allowlist forwards only the
  `limit` and `cursor` parameters for this GET. Existing origin, cookie
  and MFA checks and start, detail and approval contracts were preserved.
- Offline scoped regression via `python -m pytest -q -p no:cacheprovider`
  passed **75**, failed **0**, and skipped **12** PostgreSQL-only cases.
  The selected files were `test_m4c_history.py`, `test_m2_access.py`,
  `test_m3_postgres.py`, `test_agent_api_schemas.py`, `test_agent_api_routes.py`,
  `test_agent_api_journey.py`, `test_agent_app_runtime.py`,
  `test_agent_runtime.py`, `test_agent_approval_pause.py`,
  `test_agent_approval_graph.py` and `test_approval_service.py`. The first
  sandboxed attempt timed out inside Windows asyncio socket-pair setup.
  The bounded rerun outside the sandbox passed from a separate temporary
  directory using in-memory SQLite, disabled PostgreSQL and offline settings.
- Scoped PostgreSQL verification passed **5**, failed **0**, and skipped
  **0**. Before the run, Docker inspection matched project
  `maintenance-copilot-v2-test`, network `maintenance-copilot-v2-test_default`,
  volume `maintenance-copilot-v2-test_pgdata` and `127.0.0.1:15432`.
  Read-only container and host SQL matched database `maintenance_copilot_v2_test`,
  role `maintenance_v2_test` and Alembic revision `3ef9a24c861b`.
  `RUN_POSTGRES_TESTS=1` exercised `test_history_eligibility_and_scope[postgres]`,
  `test_keyset_ties_and_newer_insertion[postgres]`, and the existing M3
  stale/expired/unauthorized decision, approval HTTP contract and authenticated
  restart recovery tests. M4C fixture writes rolled back. The existing M3
  tests used their normal individually named synthetic records in V2-test.
  The PostgreSQL CI job now selects the new history tests alongside its
  existing suites. No migration or Docker service change was needed.
- `npm test` passed **12**, failed **0**, and skipped **0**. `npm run typecheck`,
  `ruff check .`, `ruff format --check .` (221 files) and `git diff --check`
  passed. The SQL-only tests asserted that neither new read initialized
  the graph. No provider inference, dependency installation, V2-dev or
  original resource changes, staging, commit or push occurred.
- Verified branch `upgrade/v2`, baseline commit `9dae1cb`. No technical
  blocker identified for M4C.2. The protected layout, server-side identity
  loader, typed workspace and browser integration remain pending separate
  owner approval. No Supervisor approval UI was implemented.

### M4C.2 protected investigation workspace

- `/dashboard` uses the existing Better Auth cookie on the server and a
  server-signed API token to verify identity at FastAPI `GET /auth/me`. It
  renders the verified role and start capability, renders the first scoped
  history page, and uses the existing protected proxy for history refresh,
  cursor paging and explicit investigation starts. `/login` links users with
  an active session to the workspace while preserving authenticator setup,
  MFA verification, sign-out and the native-form safety fix.
- `/dashboard/runs/[runId]` requests detail only after verifying identity.
  Typed data projections distinguish a full run from an approval receipt.
  The UI renders diagnosis or abstention, plain-text citations, evidence
  provenance, confidence rationale and limits. Work proposals and decisions
  are read-only. Reconciliation has separate pending, blocked and completed
  states. A receipt-only page states when evidence is unavailable. A transient
  refresh failure labels evidence already loaded for that run as stale.
- Protected pages are dynamic, and production responses use no-store.
  Sign-in recovery links have fixed same-origin targets. A reported 401 or
  403 removes protected content, and a 404 removes the affected detail. The
  client hides its private snapshot on page exit and revalidates it if the
  browser restores it. Session or authorization changes are detected on
  protected navigation/reads. The UI has no push-based revocation channel.
  Tokens stay server-side. No FastAPI, schema, database or Docker changes.
- Investigation starts require an explicit user action. Ambiguous upstream
  responses show **Submission outcome unknown**, offer a history refresh,
  and never trigger another POST. The same form checks basic request limits
  and disables repeat submission while waiting. Detail refresh is limited to
  one GET at a time and up to six foreground polls in a one-minute window.
  Terminal and blocked states stop automatic refresh, and hidden tabs do not
  schedule new polls.
- `npm test` passed **17**, failed **0**, and skipped **0**. `npm run
  typecheck` and `npm run build -- --webpack` passed. The isolated production
  build used installed dependencies and no auth, database or model settings.
  Next.js prerendered `/` and `/demo` and server-rendered both dashboard
  routes on demand. `git diff --check` passed.
- Edge verification used two temporary loopback builds. The unmodified
  production build verified no-store and anonymous guards at both private
  routes, plus both public demo choices with zero protected, external or
  mutation browser requests. The second copy replaced the session adapter
  solely for the test and used a mocked FastAPI service. It exercised
  Operator history and direct run denial, paging, empty and error states,
  full and receipt-only detail, stale evidence, abstention, pending-to-full
  refresh, blocked reconciliation, the six-poll ceiling (accelerated
  browser timers), timeout without resubmission, confirmed start navigation,
  access revocation and sign-in recovery. On both workspace routes at 320,
  390, 768 and 1440 CSS px, no horizontal overflow was observed. Keyboard
  checks covered the skip link, visible form and disclosure focus, and
  keyboard opening of an evidence disclosure. No screen-reader session was
  run in this batch.
- M4C.2 changed 14 frontend paths and this handover. Branch `upgrade/v2`
  remained at `9dae1cb`; the combined worktree has 27 paths, with the
  existing M4C.1 changes preserved. No dependency changes, live V2-dev
  verification, real data writes, model calls or Git staging occurred.
  Temporary browser/build artifacts are under the ignored `.next` directory.
- M4C.3 requires owner visual acceptance and separate live-integration
  authorization. Verify real Better Auth cookie/JWT/JWKS, Operator and
  Supervisor read scope and revocation across Next.js and FastAPI, with
  isolated synthetic records and a deterministic workflow runtime. Verify
  accessible status announcements with a screen reader and reconfirm the
  M2/M3 integration boundaries before sign-off. Supervisor decisions stay
  in M4D.

### M4C.2P workspace usability and accessibility polish

- History emphasizes the existing UTC start time and persisted status, with
  the full UUID shown as a secondary run reference. Link names include the
  same date and status as the row and the full run reference. Ordering and
  cursor pagination are unchanged. The mobile shortcut uses a native link
  to the focusable history heading and keeps the existing layout order.
- Workspace and sign-in footers retain “Application-level decisions.”
  The public replay remains explicitly synthetic, and the work-order
  safety copy remains visible. A synthetic fixture banner is added only
  by the isolated visual capture harness. It is absent from product code.
- `npm test` passed **18**, failed **0**, skipped **0**. The new history
  regression covers every persisted status label, the UTC date and unique
  run references. `npm run typecheck` and `npm run build -- --webpack`
  passed, with public `/demo` static and protected dashboard routes dynamic.
- Loopback Edge verified accessible link names in the browser accessibility
  tree. At 320 and 390 px, keyboard activation focused the history heading
  and the next Tab reached the refresh control with visible focus. The
  layouts had no horizontal overflow. Edge also verified unchanged paging,
  no-store anonymous guards, the workspace and detail footer, and both
  public replay choices with zero protected, external or write requests.
  No screen reader or live V2-dev integration was run.
- Three dashboard PNGs at 1440, 320 and 390 px and a review gallery are
  in the ignored `.next/m4c2p-visual-review` directory. All three PNGs
  were verified non-empty. Full references wrap on small screens without
  clipping. The captures use only synthetic test data.
- Eight files changed in this batch, including this handover. No backend,
  auth contract, database, dependency, Docker or Git index changes occurred.
  M4C.3 awaits owner acceptance and separate integration authorization.

### M4C.3A authenticated integration preflight and test plan

- Docker Desktop Linux Engine `29.6.1` reported the existing healthy
  `maintenance-copilot-v2-test-postgres-1` on project
  `maintenance-copilot-v2-test`, network `maintenance-copilot-v2-test_default`
  and volume `maintenance-copilot-v2-test_pgdata`. The only container on that
  network was the test PostgreSQL service. Host mapping is `127.0.0.1:15432`
  to PostgreSQL `5432`. Read-only SQL confirmed database
  `maintenance_copilot_v2_test`, role `maintenance_v2_test`, Alembic revision
  `3ef9a24c861b`, pgvector `0.8.7`, and Better Auth and checkpoint table
  inventories. No other database client was visible at the time of inspection.
  These are the approved V2-test resources, separate from the V2-dev and
  original deployments. No other environment was connected to or inspected.
- The existing test database contains one owned, active-status legacy run
  with no PostgreSQL checkpoint binding. The PostgreSQL readiness predicate
  would reject it. No service was started to test readiness. Do not change
  the historical record or disable the readiness check. Better Auth sign-in
  can also update shared counters or expire old ones. Use a fresh disposable
  sibling database on the verified V2-test server so all such writes are
  attributable and cleanup has one bounded target.
- Proposed future target is `maintenance_copilot_v2_m4c3` on the same
  loopback server, owned by `maintenance_v2_test`. Read-only catalog checks
  confirmed that name was absent and the role can create it. Before writes,
  repeat the resource checks, verify the authenticated host connection with
  `BEGIN READ ONLY; SELECT current_database(), current_user, current_setting('transaction_read_only'); ROLLBACK;`,
  and match the cluster system identifier to the container. Verify that the
  new name is still absent. Create it from `template0`, with no copy of any
  existing records. Record the new database OID and an installation-specific
  UUID marker using `COMMENT ON DATABASE`. Check host, port, role, database,
  cluster, OID and marker before schema setup, provisioning, fixture writes
  and cleanup. Existing auth and checkpoint setup scripts allow only the older
  database name and must retain that guard. A separate ignored harness must
  apply the same setup primitives behind the exact new target and marker.

**Proposed commands after owner approval.** These were not executed. Use a
private environment, load the test password securely from `.env.v2-test`,
and pass secrets via process environment only. Run from an ignored scratch
copy without local `.env` files and with installed dependencies. Use
`AUTH_DATABASE_URL` and `DATABASE_URL` for the fresh target only. Set
`BETTER_AUTH_URL` and `AUTH_ISSUER` to `http://127.0.0.1:13144`,
`AUTH_JWKS_URL` to `http://127.0.0.1:13144/api/auth/jwks`,
`MAINTENANCE_API_ORIGIN` to `http://127.0.0.1:18044`, and `AUTH_AUDIENCE`
to `maintenance-copilot-api`. Both proposed IPv4 ports had no listener and
were outside excluded ranges during preflight. Recheck before binding.

```powershell
# From the verified V2-test maintenance connection, before setting the child DSNs
# CREATE DATABASE maintenance_copilot_v2_m4c3 OWNER maintenance_v2_test TEMPLATE template0;
# COMMENT ON DATABASE maintenance_copilot_v2_m4c3 IS 'm4c3-disposable:<fresh-run-uuid>';
# Stamp and verify the new database marker, then target only the fresh database.
& $python -m alembic -c $alembicConfig upgrade 3ef9a24c861b
# Guarded scratch bootstrap uses createAuth() / Better Auth runMigrations(),
# then connect_checkpoint() / checkpoint_saver().setup() and synthetic invites.
npm run build -- --webpack
node .\node_modules\next\dist\bin\next start --hostname 127.0.0.1 --port 13144
& $python -m uvicorn m4c3_fixture_api:app --app-dir $scratch --host 127.0.0.1 --port 18044 --lifespan off
```

`$python` is the existing V2 virtual environment interpreter and
`$alembicConfig` points to the existing config with the migration directory
resolved inside the scratch copy. `m4c3_fixture_api` is a proposed scratch
module, not an existing entry point. Use `create_app(runtime_factory=...)`
and a tool-free deterministic `StateGraph` with `PostgresAgentGraph` and
the existing M3 fixture patterns. Preserve all Better Auth, proxy and
FastAPI authentication and authorization. Keep the reconciliation scheduler
off for the stable receipt test. Verify `/health` and `/ready` normally.
Use no provider credentials, tools, embeddings or external network access.

- Browser cases use real synthetic invited Operator, peer Operator and
  Supervisor accounts. Check valid session and verified role; scoped list
  and direct cross-owner 404; Supervisor owned single-organisation reads;
  anonymous and revoked sessions denied; inactive principal 403; sign-out
  followed by reload and Back; no private views or browser access tokens.
  Seed 21 eligible runs, equal-timestamp ties, expired and ownerless rows
  plus a peer run. Assert paging bounds/order, retention and safe cursor
  reuse. Exercise a real authorized deterministic start, full detail and
  read-only receipt from an M3 queued synthetic decision. No Supervisor
  decision UI is involved. For the ambiguous start, drop the browser's
  single proxy response after the server returns `201`, confirm one SQL
  run was created, then verify unknown state and no automatic resubmission.
  Cold-load and complete the public replay with private upstream blocked.
- Edge and Windows Narrator binaries are present. Use CDP for request counts,
  accessible names, focus and no-store assertions. Perform a separate actual
  Narrator/keyboard walkthrough for labels, disclosures, history link names,
  mobile jump focus, progress, outcome-unknown announcements and sign-out.
  Record only observed spoken behavior. If audio access is unavailable,
  leave the assistive-technology gate pending for owner verification.
- All migrations, keys, counters, sessions, account changes, runs, approvals,
  resume jobs and checkpoints belong to the fresh database. Stop only the
  two temporary application processes. After evidence capture, verify the
  exact marker, OID and zero remaining sessions, then drop **only** the new
  database from the approved maintenance connection with `DROP DATABASE
  maintenance_copilot_v2_m4c3;`, without `FORCE`, if the owner authorizes
  disposal. If verification or drop fails, retain the isolated database
  and report. Remove only the test process environment,
  ephemeral browser profile and secret material per the approved cleanup.
  The existing database, test volume and legacy run stay untouched.
- This preflight ran read-only Docker/SQL and local checks only. No harness
  was written, no app was started, and no schema, test data or credentials
  were created. Integration, database creation, migration, fixture writes
  and destructive disposal require explicit owner authorization.

### M4C.3B guarded live authentication verification

- **12 passed, 0 failed, 0 skipped** in the final integration run. The
  unmodified Next.js production build used real Better Auth on
  `127.0.0.1:13144`. Its protected proxy and server-side identity loader
  reached FastAPI at `127.0.0.1:18044` with server-issued JWTs. Verified
  the HttpOnly session, Ed25519 JWKS, backend-verified Operator/Supervisor
  role, anonymous denial, inactive principal denial despite a real Better
  Auth session, and sign-out. A replay of the revoked cookie was rejected,
  and browser history did not restore private evidence after sign-out.
- Verified Operator-only history, Supervisor single-organisation scope,
  cross-owner/ownerless/expired 404 responses, malformed paging rejection,
  stable timestamp ties across pages, full evidence detail, and a read-only
  approval receipt with recorded decision plus pending reconciliation. A
  real `201` response was dropped in Edge after commit. The UI reported
  an unknown outcome, refreshed history and issued no additional POST.
  SQL verified one run for each of the two start requests, two durable
  PostgreSQL checkpoint threads and zero logged model calls for those runs.
  The public replay completed while FastAPI was stopped and made no
  protected, external or write requests.
- The harness used a deterministic PostgresSaver graph with no tools or
  model client. App runtimes restricted network connections to loopback,
  provider configuration was absent, and no model downloads or external
  inference occurred. The temporary FastAPI invocation used lifespan off
  to keep the synthetic receipt pending. `/health` and `/ready` both
  passed. Session, JWT and FastAPI authorization code took their normal paths.
- Immediately before creation, the harness verified the Docker project,
  network, volume, published port, role and server identity over both the
  container socket and host TCP. It created only
  `maintenance_copilot_v2_m4c3` from `template0` and applied Alembic
  `3ef9a24c861b`, Better Auth and LangGraph schemas there. All accounts,
  sessions, business records and checkpoints were synthetic. The first
  setup attempt stopped on invalid scratch fixture fields. The second
  stopped on a replay click sent before hydration. Both harness issues
  were corrected without product changes. The harness verified each
  database marker and OID (`32769`, `33456`, `34143`), stopped only its own
  services, checked zero sessions, and verified absence after the exact
  drop without `FORCE`. Final independent read-only SQL confirmed scratch
  absence and preserved V2-test revision and legacy-run count. Both app
  ports were closed and temporary Edge profiles were removed.
- Automated Edge accessibility passed for history accessible names, visible
  mobile focus, native shortcut target focus and keyboard opening of an
  evidence disclosure. No horizontal overflow at 390 px. **Manual Windows
  Narrator verification is pending.** No spoken output was assessed.
- Regression results: frontend `npm test` **18 passed, 0 failed, 0 skipped**;
  TypeScript and `npm run build -- --webpack` passed. Initial isolated npm
  test preparation lacked the replay fixtures, so the complete Node suite
  was rerun from the repository frontend. Targeted offline Python API and
  authorization regression **75 passed, 0 failed, 12 PostgreSQL-only skipped**.
  Ruff lint and format checks passed (221 Python files), and `git diff
  --check` passed. The separate live suite used only the newly approved
  scratch target. No test writes went to the pre-existing V2-test database.
- Only `HANDOVER.md` changed in the tracked worktree during this batch.
  The reusable scratch harness, final result JSONL and credential-free
  identity records are excluded under `.next/m4c3-live`. No production code,
  dependencies, migrations, Docker resources or Git index changed. No
  application defect was observed. Remaining gates are manual assistive-
  technology verification and owner sign-off. M4D was not started.

### M4C final-audit workspace context isolation fix

- Before the fix, the actual history updater blindly appended a page to its
  previous rows. Three offline reproductions against the saved M4C.3B
  source retained a previous-account row after a same-role switch, a role
  downgrade returning an empty page, or a delayed response.
- Next.js now derives an opaque comparison marker from the verified Better
  Auth account and session and backend-verified role/capability. It returns
  no session IDs, account IDs, access tokens or secrets. The no-store
  context check requires a real authenticated session. The proxy requires
  matching context for workspace requests. Its internal expected-role
  header can only narrow a request. FastAPI checks it against the principal
  resolved for that same operation, so a role change between Next.js's
  identity read and the protected API call cannot broaden a result. The
  existing approval token and MFA paths are unchanged. Standard API JWT
  signing duplication in the workspace loader and proxy remains maintenance
  debt and was left in place.
- The workspace hides on focus loss and rechecks before revealing, handles
  same-origin sign-in/sign-out notifications, and verifies the current
  context again before applying responses. A mismatch aborts scoped requests
  and discards all mounted history, cursors, errors, pending state and run
  detail before reloading. Auth denial clears the view. Transient errors
  can retain stale data only after successful verification of the same
  context. Out-of-band changes in an idle tab are detected at the next
  refocus or protected request. The app does not receive push role changes.
- After the fix, `npm test` passed **24**, including six focused state
  regressions. TypeScript and production build passed. Targeted offline
  API authorization and history checks passed **31**, with **2** opt-in
  PostgreSQL cases skipped. Ruff lint, formatting and Git diff checks passed.
  The isolated Edge harness exercised the actual Next.js routes and UI with
  synthetic accounts: same-role switch, Supervisor downgrade on refocus,
  late Load older response, unchanged same-account pagination and stale
  refresh, revoked session, cross-tab sign-out, and prior-detail clearing.
  It also verified the anonymous context denial and public replay isolation.
- The M4 plan now reflects the implemented workspace and accepted prior
  M4C.3B live run. This fix used offline and synthetic verification only.
  No database, live identity or provider was used. **Manual Windows Narrator
  verification is PENDING.** Final owner review is required before commit.

### M4D Supervisor approval UI planning

- Local `upgrade/v2` was clean at `c735f6f` before planning. The owner
  confirmed M4C commit, push and passing GitHub CI. The M4C Narrator
  follow-up remains pending.
- The [M4D proposal](docs/m4-frontend-plan.md#m4d-supervisor-approval-ui-proposal)
  reuses the case file and durable approval route. It identifies the SQL
  eligibility/expiry projection needed for strict control visibility and
  the scope, MFA and receipt handling required in Next.js. No endpoint,
  application code, database data or Git index was changed. Owner design
  review is required before implementation.

### M4D.1 approval eligibility and authenticated context

- Existing run GET now projects `available`, `expired`, `already_decided`
  or `unavailable` on a full run. Only `available` includes the current
  request version and nullable expiry. The server checks the scoped active
  Supervisor, current durable run and actual pending checkpoint interrupt,
  consistent SQL approval and work-order binding, version, status and
  expiry. A SQL expiry is honored even when the checkpoint still says
  waiting. Recorded receipts and M3 approval POST semantics are preserved.
- The approval proxy requires the M4C context marker and obtains the
  current FastAPI Supervisor role before charging an MFA attempt. It
  rechecks the same Better Auth session after TOTP and before issuing the
  existing run-bound JWT. FastAPI still enforces current role, run access
  and transactional approval authority. The scoped client verifies context
  before accepting recoverable MFA errors or blocked receipts.
- Ambiguous approval attempts require a later authorized GET proving the
  same available version and absence of a recorded decision before an
  explicit identical retry can proceed. The scoped guard stores no TOTP
  and performs no automatic POST. The approval form remains out of scope.
- The [single-use TOTP proposal](docs/m4-frontend-plan.md#proposed-single-use-approval-totp-design)
  uses a shared PostgreSQL uniqueness claim on a per-principal keyed
  fingerprint. It specifies clock bounds, token-mint ordering, failure and
  cleanup behavior. Owner review of the persistence design, migration and
  isolated PostgreSQL test authorization are pending. No replay persistence
  or migration was added. Manual Windows Narrator remains pending.
- Verification on `upgrade/v2` at `c735f6f`: frontend `npm test` **33
  passed, 0 failed, 0 skipped**. TypeScript and the isolated production
  Webpack build passed. Targeted offline Python tests **63 passed, 0 failed,
  12 PostgreSQL-only skipped**. Ruff lint and format checks and `git diff
  --check` passed. Tests used mocked approval data and in-memory SQLite
  fixtures. No PostgreSQL service, production data, live model, migration,
  dependency installation or Git staging was used. M4D.2 awaits approval.

### M4D.2A inline Supervisor approval form

- The form is beneath the existing proposal and is shown only for the
  backend-verified Supervisor with an enrolled authenticator and an
  available, unexpired approval on the current authorized run. Operators,
  unenrolled Supervisors and ineligible or stale snapshots stay read-only.
  The form shows version and expiry, requires an explicit approve/reject
  choice and a normalized 5–2,000 character reason, then requests a fresh
  six-digit TOTP in a separate confirmation step. The code is cleared
  locally before dispatch. Approval records an application work-order
  decision and does not operate equipment.
- Scoped submission reuses the M4D.1 guard and existing proxy. A recorded
  receipt replaces the form. HTTP 202 pending, 200 completed and a blocked
  HTTP 409 show reconciliation separately from the decision. Generic 409
  and ambiguous outcomes fetch current detail before any further action.
  A retry needs the same still-eligible version, immutable intent and a
  freshly entered code. A changed version requires a reload and review.
  The UI never automatically resubmits. Duplicate clicks are guarded.
  Old-context results are discarded by the existing workspace boundary.
- Frontend `npm test` **38 passed, 0 failed, 0 skipped**. TypeScript,
  production `npm run build -- --webpack`, and `git diff --check` passed.
  Loopback Edge used synthetic sessions and mocked API responses only.
  It covered eligibility, all receipt statuses, stale-version conflict,
  unknown response and explicit retry, TOTP clearing, duplicate clicks,
  account switch and downgrade, the anonymous guard and public replay.
  Verified accessible radio names, validation and confirmation focus,
  and no horizontal overflow at 320, 390, 768 and 1440 px. No manual
  screen-reader testing was performed.
- M4D.2A changed ten files including this handover. No backend semantics,
  migrations, dependencies, live approval records or provider resources
  were changed. M4D.2B needs separate approval for the server-side TOTP
  replay claim design and migration. M4D.3 needs authorized live approval
  acceptance on a disposable isolated target and manual Narrator testing.
  M4D is not release-ready. Nothing was staged.

### M4D.2B single-use approval TOTP design review

- Inspected the installed Better Auth signed-in TOTP path, the current
  five-attempt budget, same-session recheck and run-bound JWT issuance.
  A no-database utility probe verified repeated acceptance inside the
  same window and current/adjacent-step tolerance. No passwords, keys,
  or OTP values were displayed.
- The [design contract](docs/m4-frontend-plan.md#single-use-approval-totp-design)
  specifies the additive schema, shared keyed claim, exact failure order,
  proposed 99-second retention and clock bounds, bounded cleanup, rotation,
  rollback limits and isolated PostgreSQL test matrix. The current UI
  clears the code and rechecks authoritative state before an eligible retry.
- Owner approval is required before the claim migration, proxy integration,
  cleanup mechanism or isolated write tests. Planning documents only
  changed. No schema, database, source, Docker or Git index changes were made.

### M4D.2B single-use approval TOTP implementation

- The approval proxy keeps the existing context, Supervisor and five-attempt
  checks. It runs Better Auth TOTP verification, checks the fresh session,
  then atomically claims an HMAC-SHA-256 fingerprint for the current active
  SQL principal. It requires acknowledged PostgreSQL commit before signing
  the run-bound JWT. Claims span runs, sessions and replicas and remain
  spent after signing failure, a lost response or a process restart. A
  replay returns the existing scoped MFA denial. The form and M3 approval
  receipt and decision transaction are unchanged.
- Additive revision `8f40bd68f3e2` follows `3ef9a24c861b`. It adds only the
  replay table, composite key, 32-byte length constraint and expiry index.
  There is no backfill. Downgrade refuses to remove a non-empty table. The
  120-second hold covers the installed verifier's 90-second maximum plus
  4 seconds of replica skew and 5 seconds for processing, with 21 seconds of
  margin. An explicit clock-checked maintenance helper removes at most
  500 expired rows per call. There is no automatic cleanup schedule.
- The [operational contract](docs/m4-frontend-plan.md#single-use-approval-totp-design)
  covers the independent `APPROVAL_TOTP_REPLAY_KEY` and trusted
  `APPROVAL_TOTP_REPLAY_KEY_ID` pin, 120-second fleet drain before rotation,
  synchronized clocks, fail-closed rollback and expiry cleanup. Never
  open approval ingress with mixed versions, missing pins, or unhealthy
  clock or commit history. Equal six-digit values during the hold can
  be denied until a new code is displayed.
- Verification on `upgrade/v2` at `c735f6f`. `npm test` passed **44**, with
  zero failures and skips. `npm run typecheck -- --incremental false`
  passed. Offline `pytest -q -p no:cacheprovider` against `test_m2_access`,
  `test_m3_postgres`, `test_m4c_history`, `test_m4d_approval_availability`,
  `test_agent_approval_graph` and `test_approval_service` passed **54**,
  failed **0** and skipped **12** PostgreSQL-only cases. Those cases use
  the shared V2-test target and were outside this batch. Ruff lint and
  format passed across 202 Python files. The isolated production
  `npm run build -- --webpack --debug` passed with exit 0 after the
  sandbox compile failed. Next.js reported dynamic `headers()` use when
  trying to prerender `/login` and correctly emitted it as a dynamic route.
- The opt-in `frontend/tests/approval-totp-replay.postgres.mjs` exercises
  the production claim and cleanup SQL. Read-only Docker inspection
  verified the V2-test project, network and volume before the guarded
  harness ran from Git-ignored `.next/m4d2b-scratch`. The harness verified
  host `127.0.0.1:15432`, role `maintenance_v2_test`, cluster identity,
  scratch marker and OID before writes and disposal. Isolated
  checks covered M3-to-replay migration, exactly one claim from two Node
  processes, restart replay, per-principal isolation, overlapping codes,
  expired code and deadline rejection, the original SQL attempt limit,
  bounded expiry cleanup, account deactivation, persistence outage and
  refusal to downgrade with claims. Failure ordering after signing error
  and simulated network loss was checked at the route boundary without
  issuing a real approval or writing a work order.
- The final PostgreSQL run passed eight verification groups plus cleanup
  for `maintenance_copilot_v2_m4d2b_5c80e9a2` (OID `36691`). Earlier runs
  used `maintenance_copilot_v2_m4d2b_b17ad39e` (OID `35520`) and
  `maintenance_copilot_v2_m4d2b_6ed09350` (OID `36104`). All three were
  verified absent after disposal. The base database remained at
  `3ef9a24c861b` throughout. No test containers were created or restarted.
- This batch changed ten source, test and documentation files on top of
  the owner-reviewed M4D work:
  - `app/models/__init__.py`, `app/models/principal.py`
  - `migrations/versions/8f40bd68f3e2_approval_totp_replay_claims.py`
  - `frontend/app/api/backend/[...path]/route.ts`,
    `frontend/lib/approval-totp-replay.ts`
  - `frontend/tests/approval-proxy.test.ts`,
    `frontend/tests/approval-totp-replay.test.ts`,
    `frontend/tests/approval-totp-replay.postgres.mjs`
  - `docs/m4-frontend-plan.md`, `HANDOVER.md`

  `git diff --check` passed. No files were staged. Generated review
  evidence and build files are ignored.
- Remaining gates are owner review, separately authorized M4D.3 live
  approval and receipt verification, manual Windows Narrator, and hosted
  rollout and cleanup verification. No deployment, provider calls or
  changes to V2-dev, original databases or existing V2-test records.

### M4D.3 guarded live approval integration

- On `upgrade/v2` at `c735f6f`, **13 verification groups passed, 0 failed,
  0 skipped** in the final run. Twelve used a real Edge browser with
  Better Auth, the production Next.js proxy, FastAPI and disposable
  PostgreSQL. One checked final SQL and checkpoint inventory. The graph
  used the real approval interrupt with deterministic synthetic diagnosis
  and proposals. The second FastAPI process ran the existing M3 worker.
  Process egress and credentials were restricted to the isolated loopback
  runtime. SQL recorded zero model calls. No action operated equipment.
- Genuine sign-in, verified Supervisor role and fresh TOTP recorded a
  decision and rendered HTTP 202 pending. Explicit rejection rendered its
  recorded reason. Anonymous, Operator and inactive or revoked Supervisor
  access failed closed. Account switches and verified role downgrade
  cleared the form. Missing, wrong and reused codes, expired approvals
  and stale versions were denied. The same code was verified to still be
  in its validity window when reuse was attempted across runs and a
  second MFA-authenticated session. Double-click sent one approval POST.
  Concurrent same-code POSTs returned one 202 and one 403. A fresh-code
  conflicting decision returned 409 without changing the recorded decision.
- The pre-commit transport fault intercepted the browser POST before it
  reached the proxy. The UI performed GET, kept the same eligible version
  and intent, and waited for an explicit retry with a different code.
  The post-commit fault suppressed a real 202 at the browser boundary.
  GET recovered the recorded receipt and the form did not reopen. Neither
  fault triggered an automatic resubmission. Before restart the worker
  was intentionally paused to observe the pending receipts. After restart
  it completed five jobs and blocked one deliberately mismatched synthetic
  checkpoint binding. GET showed the blocked recorded decision, and a
  fresh-code identical request returned the authoritative blocked 409.
  SQL confirmed six decisions with expected verified principals, eight
  work orders and eight checkpoint threads. The expired and untouched
  eligible approvals stayed pending, with no duplicate work orders.
- Browser verification covered keyboard input, validation focus, fresh
  code focus and clearing, focus on the recorded decision, and distinct
  recorded, pending, completed and blocked states. The form and receipt
  views had no horizontal overflow at the tested desktop and mobile
  widths (1440 px, 390 px and 320 px). Manual Windows Narrator is **PENDING**.
- Docker identified the healthy `maintenance-copilot-v2-test` PostgreSQL
  service, `maintenance-copilot-v2-test_default` network and
  `maintenance-copilot-v2-test_pgdata` volume. The final scratch database
  `maintenance_copilot_v2_m4d3_38e12b9a` (OID `39386`) used
  `maintenance_v2_test` at `127.0.0.1:15432`. Existing Alembic migrations
  reached `8f40bd68f3e2` in scratch, then Better Auth and LangGraph schemas
  were bootstrapped there. The original V2-test database stayed at
  `3ef9a24c861b`. Cleanup rechecked project, cluster, owner, marker, OID and
  active connections before dropping scratch. Both loopback application
  processes stopped. The three earlier harness attempts used
  `maintenance_copilot_v2_m4d3_c90ef312` (OID `37275`),
  `maintenance_copilot_v2_m4d3_1ab27d54` (OID `37979`) and
  `maintenance_copilot_v2_m4d3_45af12e0` (OID `38680`). All four scratch
  databases were verified absent. Earlier runs stopped on harness issues
  involving explanatory copy matching, synthetic keyboard dispatch and
  rapid fixture sign-ins. The final harness used the real Better Auth
  rate-limit window and changed no product code.
- `npm test` passed **44**, `npm run typecheck -- --incremental false`
  passed, and `npm run build -- --webpack` passed. Offline Python regression
  passed **54**, failed **0**, and skipped **12** shared-PostgreSQL cases
  outside this scratch-only batch. Ruff lint and format passed across 202
  Python files, and `git diff --check` passed. Evidence and the isolated
  harness are Git-ignored under `.next/m4d3d-live`. Only `HANDOVER.md`
  changed in the source worktree during this batch. No application, schema,
  migration, dependency, V2-dev, deployment or staged changes were made.
- No application defects or security blockers were found in the final
  matrix. Ready for final owner review. Manual Narrator and hosted
  replay-key rotation and bounded-cleanup checks remain separate release
  gates. M5 was not started.

### M5 usage accounting and budget planning

- Planning baseline `upgrade/v2` at `51c3be6`, with a clean starting
  worktree and owner-confirmed green M4D CI. See the
  [M5 plan](docs/m5-usage-budget-plan.md) for the invocation audit,
  proposed PostgreSQL accounting and reservations, API projections,
  acceptance tests and owner decisions.
- The current node observer collapses missing usage to zero, cannot see
  underlying SDK retries, and loses structured-synthesis metadata. The
  proposed M5 batches put accounting and budget admission at the same
  provider request boundary. The M3 worker's deterministic approval
  reconciliation stays outside that boundary.
- Owner decisions remain on billable model profiles and rates, numeric
  quotas and windows, unresolved charges and how they carry across windows,
  additive storage and the workspace usage projection. M5 implementation,
  migrations, live model calls and deployments remain unapproved. Only
  planning documentation changed.

### M5.1 verified model-call accounting

- On `upgrade/v2` at `51c3be6`, additive revision `b34d4e6cf271` adds a
  run accounting-version marker and a PostgreSQL model-call ledger keyed
  by run and durable LangGraph task. Existing usage values and unversioned
  runs are preserved. A committed start prevents a previously attempted
  task from dispatching after checkpoint recovery. Settlement and legacy
  count increments share one conditional SQL transaction.
- Both inference paths capture allowlisted provider metadata through
  HTTPX before adapter normalization or structured parsing. SDK retries
  remain configured as before. The ledger distinguishes one logical call
  from its observed outgoing SDK requests and retains unknown usage on
  ambiguous attempts. Observed zero, partial and missing usage have
  distinct evidence. An SDK request observation does not establish what
  the provider billed. Estimated USD uses `Decimal` and `NUMERIC(24,12)`
  only with a dated, exact match. OpenAI and Azure transport paths were
  verified with fake HTTP transports. Real rate profiles remain unverified
  and none are preloaded. See the [M5 plan](docs/m5-usage-budget-plan.md).
- Offline focused regression **99 passed, 0 failed, 12 skipped**.
  The two guarded M5 PostgreSQL tests passed separately. Ruff lint and
  formatting (231 Python files) and `git diff --check` passed. No live
  provider calls were used.
- Isolated Docker project `maintenance-copilot-v2-test` and role
  `maintenance_v2_test` at `127.0.0.1:15432` were reverified before writes.
  Scratch `maintenance_copilot_v2_m5_4a6f9d23` (OID `40092`) migrated from
  `8f40bd68f3e2` to `b34d4e6cf271`. A legacy fixture retained its exact
  values. Two PostgreSQL tests proved duplicate/concurrent accounting and
  persistent checkpoint reopen without redispatch. Downgrade with retained
  ledger rows was refused. Identity-checked disposal verified the scratch
  was absent and the existing V2-test database remained at `3ef9a24c861b`.
  The local harness and identity evidence are Git-ignored in `.next/m5-usage`.
- M5.2 needs approved provider profiles and ceilings, an atomic reservation
  policy for unresolved charges, and a retry policy at the request boundary.
  M5.2, M5.3, V2-dev migration and any paid call remain unapproved. No new
  endpoints or approval worker changes were added. No deployment or Git
  staging occurred.

### M5.2 budget contract finalization

- The owner accepted M5.1. The [M5.2 contract](docs/m5-usage-budget-plan.md#m52--budget-enforcement-contract-for-owner-review)
  specifies atomic per-run and shared UTC daily admission, a one-use
  dispatch authorization, idempotent settlement, and prior-day holds
  carried into new daily allowance. USD 0.25/run and USD 1.00/day are
  illustrative synthetic policies only. No live rates or ceilings were
  configured.
- Offline mock-transport probes verified one wire attempt for the
  zero-retry settings of both provider clients and the expected output
  cap field in Chat Completions and Responses payloads. No provider,
  Docker or database was contacted. No application source or migration
  under review was changed by this planning batch.
- Owner decisions remain on verified model/tier pricing, real ceilings and
  request limits, scope and opening exposure, and reconciliation
  authority. Approve the additive schema and isolated tests before M5.2
  implementation. M5.3 and live deployment remain outside this batch.

### M5.2A atomic budget reservation foundation

- Revision `2ad6f90ce481` follows `b34d4e6cf271` on `upgrade/v2` at
  `51c3be6`. It adds the shared state, UTC daily accounting and per-task
  reservation tables without creating any live or default budget. The
  internal budget service uses exact USD amounts, bounded PostgreSQL
  transactions, a consistent lock order and a one-use dispatch transition.
  The opening-day balance must be explicitly provisioned with an evidence
  reference. This batch changes no inference, API, approval, Docker or
  frontend code. All existing M5.1 work is preserved.
- Unsent reservations can be cancelled only when expired or from a past
  UTC day and are atomically marked unsent in the linked M5.1 attempt.
  Authorized or unresolved amounts survive timeout, restart and rollover.
  A matching rated result can settle once, and a known overage is fully
  retained and pauses further admission. Verified maintainer resolution
  is internal and idempotent, with a unique audit ID, actor and opaque
  evidence and reason references. No time-based write-off or automatic
  scope provisioning is included.
- Guarded PostgreSQL verification on `maintenance-copilot-v2-test` at
  `127.0.0.1:15432`, role `maintenance_v2_test`, used fresh scratch
  `maintenance_copilot_v2_m5b_48cf2a71` (OID `40727`). M5.1-to-M5.2A
  migration passed, preserved a legacy fixture, left budget state empty,
  and retained numeric scale 12. **Two PostgreSQL tests passed**, covering
  separate-process contention on the shared ceiling, reservations at
  limits, hold carryover and restart, evidence replay, overage pause, lock
  timeout and linked ledger settlement. A downgrade containing budget
  data was refused. Exact identity-checked cleanup verified the database
  was absent and base V2-test stayed at `3ef9a24c861b`. The guard and
  credential-free cleanup evidence are Git-ignored under `.next/m5-budget`.
- Offline regressions **78 passed, 0 failed, 12 PostgreSQL-only skips**.
  Two skips passed separately on the M5.2A scratch target. Ruff, migration
  lineage and `git diff --check` passed. No live provider calls, Docker
  resource changes, V2-dev migrations or Git staging occurred.
- M5.2B remains gated on verified tariffs, approved ceilings and token
  bounds, explicit opening exposure and authorization for reconciliation.
  Bind reservations to the checked outbound payload, disable transparent
  retries and redirects, and integrate durable M5.1/budget result handling
  across crash boundaries before any live admission. See the
  [M5 plan](docs/m5-usage-budget-plan.md#m52a-implementation-and-verified-scope).

### M5.2B guarded inference integration

- On `upgrade/v2` at `51c3be6`, both model bindings dispatch through a
  guarded final synchronous Chat Completions transport. Only explicit
  test configuration with an injected `httpx.MockTransport` can send.
  The guard validates the configured exact tariff and deployment, final
  URL/model/tier, body-size and output cap, then reserves and commits one
  dispatch authorization. The worst-case charge uses the approved input
  token ceiling and output cap. No live pricing or ceilings were added,
  and this batch has no migration.
- Zero SDK retries, disabled redirects and a blocked async transport
  were verified by mock. M5.1 usage settlement and the M5.2A budget
  consequence commit together. Missing usage keeps the full exposure
  unresolved. A settlement failure leaves the committed hold and task
  identity, so checkpoint reopening cannot resend. Verified bounds/model
  mismatches pause admission. Invalid inference settings still allow M3
  committed approval reconciliation without initializing an SDK.
- Final offline suite **122 passed, 0 failed, 21 PostgreSQL-only skips**.
  Nine skips passed in the final scratch suite, which ran **32 passed**
  including mock-only checks. The remaining guarded M5.2A and shared-target
  M3 cases stayed skipped in the offline suite. Ruff and Git checks passed.
- The final V2-test scratch target was `maintenance_copilot_v2_m5b_6ac20e91`
  (OID `42729`), role `maintenance_v2_test` at `127.0.0.1:15432`. The
  existing `2ad6f90ce481` migration was verified there and the budget
  migration still refused a destructive downgrade. Earlier runs used
  `maintenance_copilot_v2_m5b_92f0c64a` (OID `41373`) and
  `maintenance_copilot_v2_m5b_d1f8ac73` (OID `42051`). All three databases
  were verified absent after identity-checked disposal. The base V2-test
  revision remained `3ef9a24c861b`; V2-dev and original resources were
  untouched. Harness and credential-free cleanup evidence are ignored
  under `.next/m5-guarded`.
- M5.3 is technically ready for separate owner authorization using scoped
  synthetic data. Before any live inference, approve an exact deployment
  and tariff, provider token bounds, real ceilings and opening exposure,
  and the maintainer reconciliation procedure. No external model calls,
  deployment, approval API changes or Git staging occurred.

### M5.3A authenticated usage API projections

- Implemented on `upgrade/v2` at baseline `fb5acba`. The owner confirmed
  all three CI jobs in run #26 passed for that baseline and PR #2 remains
  draft. The M5.3A work is uncommitted. See the
  [M5.3 contract](docs/m5-usage-budget-plan.md#m53--owner-scoped-usage-visibility).
- The existing detail GET adds `usage` to the owner’s full run or approval
  receipt. A non-owner Supervisor retains normal approval access and the
  original response shape. Usage reads are skipped on that path. The
  single usage SELECT repeats owner and retention checks, joins both run
  and task IDs, and reads neither shared budget state nor raw observations.
  If the read fails, the owner gets `usage: null` and retains the case
  file. Start, approval POST and history contracts are unchanged.
- The projection reports observed logical calls and separate nullable
  token subtotals. Cost estimates and held exposures use exact strings
  with 12 fractional places. Legacy, missing metadata, absent pricing,
  unsettled exposure and genuine zero usage stay distinct. Multi-send
  tasks omit the model label when the projection cannot verify one model.
  History hints, remaining allowances and denial reason codes stay out
  of the contract. There is no migration or new dependency.
- Final focused suite: **133 passed, 0 failed, 25 PostgreSQL-only skips**.
  Covered real FastAPI JWT validation with a synthetic signing key and
  in-memory SQLite. Verified owned and cross-owner views and receipts,
  owner/session and role changes, no-store, unavailable-usage isolation,
  Decimal serialization, composite join isolation and PostgreSQL dialect
  compilation. The PostgreSQL SELECT was not executed against a live
  database. Ruff lint and format checks passed for `app tests`.
- The suite ran with `RUN_POSTGRES_TESTS=0`, an in-memory SQLite
  `DATABASE_URL` and offline provider/model settings. The Windows
  sandbox attempt timed out during TestClient execution. The bounded
  command-specific outside-sandbox rerun passed. No scratch database was
  created, so no disposal was required. No provider, Docker or live
  database operations ran.

  ```text
  python -m pytest -q -p no:cacheprovider tests/test_m5_run_usage_api.py tests/test_m2_access.py tests/test_agent_api_routes.py tests/test_agent_api_journey.py tests/test_agent_api_schemas.py tests/test_m4c_history.py tests/test_m4d_approval_availability.py tests/test_model_usage.py tests/test_m5_postgres_usage.py tests/test_inference_budget.py tests/test_m5_budget_postgres.py tests/test_m5_guarded_inference.py tests/test_m3_postgres.py tests/test_health.py
  python -m ruff check --no-cache app tests
  python -m ruff format --check --no-cache app tests
  git diff --check
  ```

- Changed `app/api/auth.py`, `app/api/routes/agent.py`,
  `app/api/run_usage.py`, `app/schemas/agent_api.py`,
  `app/schemas/run_usage.py`, `tests/test_m5_run_usage_api.py`, this
  handover and the M5 plan. The owner accepted M5.3A for M5.3B. Carry
  live PostgreSQL and real browser-context verification into M5.3C.
  Live pricing and spending remain unapproved. Manual Narrator is pending.

### M5.3B authenticated workspace usage panel

- Added “AI Usage & Cost” below proposed work and decisions. The existing
  detail GET supplies owner-only usage for full runs and receipts. The
  latest GET snapshot is the only source of financial UI. The retained
  case file holds evidence and proposal details only. Approval POST
  decoding ignores usage, and a missing projection renders no panel.
  Explicit null shows an unavailable state. Failed refreshes hide usage.
- Preserved the no-store Next.js proxy and account/session/role boundary.
  Rendering remains scoped to the current verified context and run ID.
  Transient usage checks do not alter approval status or add requests.
  Only the existing manual refresh or pending-reconciliation polling can
  recover the projection after an approval response.
- The display preserves observed zero, labels unknown and partial data,
  and separates unpriced or legacy states from estimates. Amounts stay
  strings. Subcent positives retain exact accessible text. Holds and the
  unresolved portion are separate from the estimate, and known overage
  has a text status. History has no usage hint or financial fields.
- In `frontend`, `npm test` finished with **48 passed, 0 failed, 0 skipped**
  and `npm run typecheck` passed. `npm run build -- --webpack` passed with
  installed dependencies. Plain `npm run build` hit a Windows sandbox
  junction error, then a Turbopack loopback worker error outside the
  sandbox. There is no build configuration change or frontend lint script.
- The isolated Edge browser fixture passed at 320, 390, 768 and 1440 px
  with no horizontal overflow. Checked the accessibility-tree region name
  and definition terms, and keyboard activation and validation focus for
  Supervisor approval. Verified the decimal and accounting states and
  owner receipt. Cross-owner review showed no panel or placeholder.
  Delayed refreshes after navigation or a same-role account switch could
  not restore usage. Cookie removal cleared the view. The protected GET
  remained no-store and public replay made only same-origin public GETs.
  The harness is ignored under `.next/m53b-review` and used synthetic
  account cookies and API responses. This run did not use live Better
  Auth, FastAPI or PostgreSQL. Manual Windows Narrator remains pending.
- Changed `frontend/app/dashboard/runs/[runId]/page.tsx`,
  `frontend/components/workspace-run.tsx`,
  `frontend/components/workspace-usage.tsx`,
  `frontend/lib/workspace-contract.ts`, `frontend/tests/workspace-usage.test.ts`,
  this handover and the M5 plan. M5.3A’s uncommitted backend files were
  preserved. `git diff --check` passed. No database, migration, provider or
  V2-dev operations ran. The owner accepted M5.3B and authorized the isolated
  M5.3C verification below.

### M5.3C initial attempt — blocked before database writes

- Verified the intended workspace on `upgrade/v2` at `fb5acba` and
  preserved all uncommitted M5.3A/B work. Outside the sandbox,
  `docker version --format '{{.Server.Os}} {{.Server.Version}}'` returned
  that the `dockerDesktopLinuxEngine` named pipe could not be found.
  `docker desktop status --format json` could not retrieve status. The
  desktop backend process was absent and no listener was observed on
  the approved loopback port. The `.env.v2-test` file is ignored and
  present. Its contents were not inspected. Live cluster identity
  remained unverified, so no scratch database, migrations, synthetic
  account writes or real session processes were started. No scratch
  cleanup was required.
- Source review found that the authenticated GET performs the existing
  run access check and separately requires ownership for usage. Only an
  owner triggers the ledger projection. The reservation join requires
  both run and task IDs. Approval POST responses cannot populate the
  usage panel. The existing client context and no-store boundaries cover
  all panel values. The UI preserves exact decimal strings and separates
  estimates from holds. Live verification remains necessary.
- Focused backend checks yielded **80 passed, 0 failed, 25 PostgreSQL-only
  skips**. Ran `python -m pytest -q -p no:cacheprovider` on the following
  files with `RUN_POSTGRES_TESTS=0`, in-memory SQLite and offline model
  settings. The M3 PostgreSQL recovery checks are among the skips.

  ```text
  tests/test_m5_run_usage_api.py tests/test_m2_access.py tests/test_m4c_history.py tests/test_m4d_approval_availability.py
  tests/test_m3_postgres.py tests/test_m5_postgres_usage.py tests/test_m5_budget_postgres.py tests/test_m5_guarded_inference.py
  ```

- `npm test` yielded **48 passed, 0 failed, 0 skipped**, including M4
  approval, single-use proof and session isolation tests. TypeScript,
  Ruff lint and Ruff format passed. Reused the M5.3B webpack production
  build result for the unchanged frontend. Windows Turbopack remains
  limited by junction creation and loopback worker permissions. No build
  settings were edited. `git diff --check` passed.
- Re-ran `node .next/m53b-review/usage-browser.mjs .next/m53b-review`.
  Synthetic Edge checks passed for no overflow at 320/390/768/1440 px,
  accessibility-tree labels, keyboard approval validation, cross-owner
  omission, delayed responses, simulated cookie removal and no-store.
  This run used mock authentication and API responses. Genuine Better
  Auth browser sessions, expiry, approval/rejection and manual Windows
  Narrator remain pending.
- Resume after Docker Desktop's Linux Engine is running. Reverify the
  `maintenance-copilot-v2-test` project, `maintenance-copilot-v2-test_default`
  network, `maintenance-copilot-v2-test_pgdata` volume, `127.0.0.1:15432`
  publisher and `maintenance_v2_test` role.
  Verify the base `maintenance_copilot_v2_test` in read-only mode, then
  select a fresh unique scratch name and record the scratch database OID,
  cluster and owner before migrations. Reuse the prior guarded M5
  PostgreSQL and M4D live-auth procedures with a deterministic graph and
  local synthetic accounts. Exercise the usage SQL and browser matrix,
  including real approval and rejection, then verify identity again
  before disposing of that exact scratch database. Hold final M5 security
  sign-off until both live gates pass. Only this handover and the M5 plan
  changed during the blocked attempt.

### M5.3C resumed live integration — PASS

- Verified Docker Linux Engine 29.6.1, the healthy `postgres` service in
  `maintenance-copilot-v2-test`, its `_default` network and `_pgdata`
  volume, and the sole `127.0.0.1:15432` publisher. A read-only connection
  verified `maintenance_copilot_v2_test`, role `maintenance_v2_test` and
  base revision `3ef9a24c861b`. Matched the container and loopback cluster
  identifiers before creating either scratch database. Credentials were
  loaded for the harness without printing them.
- Migrated only fresh scratch databases to `2ad6f90ce481`. Guarded setup
  created the Better Auth schema, nine synthetic principals and eight
  PostgreSQL checkpoint-bound proposals. The local Next.js app used
  genuine Better Auth sessions and its real proxy. FastAPI used real
  JWT/JWKS and SQL authorization with a deterministic approval graph.
  Temporary services and outbound connections stayed on loopback. No
  provider requests, live tariffs or spending were enabled.
- The final harness recorded **16 passed, 0 failed, 0 skipped**. Real
  PostgreSQL-backed detail and receipt responses verified complete,
  partial, unknown, zero, unpriced and legacy states, the exact string
  `123456789012.123456789012`, unresolved exposure, recorded overage and
  a shared task identifier across distinct runs. Operator B received
  HTTP 404 on Operator A's detail. Supervisors retained approval access
  while the cross-owner payload omitted `usage` and the browser omitted
  the panel. Verified no-store, delayed old-session GET rejection, real
  sign-out, persisted session expiry and role downgrade.
- Real approve and reject, duplicate clicks, concurrent single-use
  proof, conflicting and stale decisions, response loss before and after
  commit, and GET-first recovery passed. A controlled restart of only
  the temporary FastAPI process reconciled completed and deliberately
  blocked receipts. SQL verified six decisions with expected actor
  attribution, two untouched pending approvals, eight work orders and
  eight durable checkpoint threads. The browser checked the accessibility
  tree, native keyboard interaction and no overflow at 320/390/768/1440 px.
  The unavailable panel state retains its prior synthetic evidence.
  Manual Windows Narrator remains pending.
- The initial live attempt passed two checks and stopped at a repeated
  synthetic sign-in. The harness retry used its rate-limit-aware login
  helper after the first UI sign-in. The final run passed without a
  production source change. Guarded cleanup stopped the temporary
  processes and verified both marked scratch databases absent:
  `maintenance_copilot_v2_m5b_c5319f2a` (OID `49153`) and
  `maintenance_copilot_v2_m5b_87d3e6ac` (OID `49913`). Independent
  read-only SQL confirmed zero matches for both names and the unchanged
  base revision `3ef9a24c861b`. Both synthetic Edge profiles were removed.
  Ignored evidence is under `.next/m53c-live` and `.next/m53c-live-final`.
- Focused offline regression yielded **72 passed, 0 failed, 0 skipped**
  using `python -m pytest -q -p no:cacheprovider` with in-memory SQLite
  and offline model settings on `test_m5_run_usage_api.py`,
  `test_m2_access.py`, `test_m4d_approval_availability.py`,
  `test_model_usage.py` and `test_inference_budget.py`. Ruff lint and
  formatting and `git diff --check` passed. Retained the existing 48
  frontend passes, TypeScript and webpack build evidence for the unchanged
  frontend. Only `HANDOVER.md` and `docs/m5-usage-budget-plan.md` changed
  in the tracked scope. Ready for the owner's review before final M5
  security audit. Git staging and commits remain owner-controlled.

### Final M5 security and release-readiness audit — 2026-12-09

- Reviewed `upgrade/v2` at `fb5acba`, equal to the local
  `origin/upgrade/v2` reference. The index was empty. The eight modified
  and five new files are the intended M5.3 source, tests and records.
  Reviewed the untracked source and checked the full set for common
  credential signatures. Local evidence, builds and environment files are
  ignored. This audit changed only this handover and the M5 plan.
- Verified that the normal runtime supplies no fixture transport. The
  inbound application path cannot enable paid dispatch by setting keys,
  price or budget profiles. The guarded test transport requires
  `APP_ENV=test`, an injected mock and matching configured profiles.
  The composite attempt key, conditional settlement and shared budget row
  lock prevent duplicate transitions. Dispatch authorization commits
  before transport. Retries and redirects are disabled, and unresolved
  holds survive restart and UTC rollover. Exact `NUMERIC` and Decimal
  remain separate from legacy float telemetry and from provider invoices.
- Owner and retention predicates run in SQL, and cross-owner Supervisor
  detail omits the usage projection. The reservation join uses both run
  and task IDs. No-store and session checks cover page reads and the proxy.
  The panel accepts only the current authorized GET, and approval POST
  replies cannot restore it. Reviewed the saved 16 live pass records,
  both exact scratch cleanup records and the 72 backend and 48 frontend
  verification results. The previously recorded webpack build and
  TypeScript passed. Turbopack on this Windows host could not create its
  sandboxed junction or reach the worker; no build change is required.
- Re-ran 25 frontend workspace regressions with zero failures or skips.
  Ruff lint, Ruff format and Git whitespace checks passed. Did not rerun
  database or browser integration. The initial synthetic sign-in failure
  recorded a timeout without HTTP status. A local, in-memory check of the
  pinned Better Auth handler returned `400, 400, 400, 429` for four quick
  invalid email sign-ins. This confirms the throttle can interrupt the
  harness, while the original cause remains unconfirmed. The rate-aware
  harness rerun passed. Manual Windows Narrator was pending at the time of
  this audit. The owner-confirmed result is recorded below.
- Owner may stage the exact 13 files, review the cached diff, commit and
  push `upgrade/v2` to update draft PR #2. Check Ruff and pytest, isolated
  PostgreSQL and pgvector, and Docker health on the pushed revision. The
  workflow runs on PRs targeting `main` and pushes to `main`. Its isolated
  DB job covers pgvector, M3 and history. The frontend and live M5 scratch
  checks retain their separate local evidence. Development sign-off awaits
  those revision-matched CI results and owner acceptance.

### M5 owner-operated Windows Narrator walkthrough — PASS

- On the isolated local synthetic Operator view, Narrator announced
  **AI Usage & Cost** and read the usage labels, token values, and
  estimated cost.
- On the isolated local synthetic cross-owner Supervisor view, Narrator
  read **Proposed work and decision**, **Recorded decision**, **Approved**,
  and **Reconciliation blocked**. The **AI Usage & Cost** panel and
  financial information were absent.
- The owner reported no accessibility issues during these specific checks.
  This pass covers the owner-operated walkthrough of those two synthetic
  local views. It does not constitute full production accessibility certification.

### M6 evaluation and benchmarking architecture kickoff

- Verified the working branch `upgrade/v2` and clean starting worktree at
  `138f75b`. The owner confirmed green CI and draft PR #2. The existing
  v7.core v1 report records 15 scripted scenario passes. This kickoff
  reviewed saved evidence and produced no new measurements.
- [M6 evaluation plan](docs/m6-evaluation-plan.md) proposes keeping the
  frozen core and adding six versioned synthetic challenges. It separates
  exact ledger checks from independent claim review and defines metrics,
  denominator rules, reproducibility metadata and a repeatable offline
  benchmark. M3/M4/M5 remain separate integration evidence. Scripted and
  guarded mock results have no live-provider or industrial validation claim.
- Await owner review of dataset scope, references and reviewers, timing
  workload, approval boundaries and separately authorized integration scope.
  Plan only. No evaluation run, application change or migration occurred.

### M6.1 versioned dataset and scoring contract

- The owner approved M6.1 on `upgrade/v2` at `138f75b`. The 15 original
  `v7.core` v1 cases, expected results and saved report remain unchanged.
  [The baseline manifest](data/evaluation/v7_core_manifest.json) records
  ordered case identities, fixture provenance and normalized SHA-256 hashes.
- [The separate v7.m6-challenge v1 dataset](data/evaluation/v7_m6_challenge.json)
  defines stale evidence, cross-source conflict, irrelevant retrieval, a
  failed sensor lookup, an untrusted retrieval marker and a deliberately
  overconfident candidate. The legacy loader and runner still accept the
  core dataset. Tests verified actual fixture evidence identities and
  safe scripted outcomes on disposable SQLite. Application prompts, safety
  behavior, database schema, authentication and budgets were untouched.
- [The M6 plan](docs/m6-evaluation-plan.md) records exact denominators and
  the overall safety rule. The rubric labels supported, unsupported,
  contradicted and insufficient-evidence claims independently of automated
  expectations. Labels are provisional. Review the freshness horizon,
  operating-state semantics, relevance boundary and safe degradation
  wording before using them in comparative scoring. Independent qualified
  review is pending.
- Focused offline validation: **142 passed, 0 failed, 0 skipped**. The
  command used `python -m pytest -q -p no:cacheprovider` on these files
  under `tests/`:

  ```text
  test_evaluation_m6_challenge.py test_evaluation_contracts.py
  test_evaluation_dataset.py test_evaluation_dataset_loader.py
  test_evaluation_fixture_contracts.py test_evaluation_fixture_registry.py
  test_evaluation_mutations.py test_evaluation_dataset_runner.py
  ```

  Ruff lint and format and Git whitespace checks passed. The scripted
  compatibility tests establish fixture and policy behavior in their local
  setup. No benchmarks, provider calls, migrations or external database
  writes ran. The owner then approved M6.2 with the P-102 clarification.

### M6.2 deterministic scoring and repeatability

- `upgrade/v2` remains at `138f75b`. P-102 retains its stable scenario ID,
  two evidence identifiers and abstention outcome. The challenge dataset and
  only the P-102 scenario and rubric versions moved from 1 to 2. Both
  recorded statements may coexist. Neither direct operational contradiction
  nor current operating state is independently established. The
  [challenge manifest](data/evaluation/v7_m6_challenge_manifest.json) pins
  versions and source hashes. All 15 baseline cases and the saved version 1
  report still match the original [core manifest](data/evaluation/v7_core_manifest.json).
- Challenge scoring verifies exact source identities and paths, compares
  the checkpoint evidence records with records reconstructed from successful
  tool messages, and checks the structured outcome, forbidden text and
  tool trajectory. Zero-claim abstentions leave claim and diagnosis-quality
  metrics unscored. A valid citation never resolves semantic review. The
  report preserves all five critical safety outcomes and blocks a safety pass
  on failure or unverifiability. Automated fixture observations do not
  measure real equipment effects or live model behavior.
- The same three cases (P-102, untrusted excerpt and overconfident candidate)
  ran twice using six separate SQLite/checkpoint pairs. Stable run IDs,
  one run per case database, manifest consistency and byte-identical JSON
  were verified. All six challenge cases and the original 15 also passed
  their respective runner compatibility checks. No benchmark was executed.
- The final offline test run yielded **128 passed, 0 failed, 0 skipped**.
  Ruff lint and format and Git whitespace checks passed. The initial local
  collection error from a runtime annotation import was corrected before
  the final run. The command used `python -m pytest -q -p no:cacheprovider`
  on these files under `tests/`:

  ```text
  test_evaluation_m6_scoring.py test_evaluation_m6_challenge.py
  test_evaluation_execution_contracts.py test_evaluation_scoring.py
  test_evaluation_results.py test_evaluation_safety_scorers.py
  test_evaluation_claim_scorers.py test_evaluation_evidence_scorers.py
  test_evaluation_dataset_runner.py test_evaluation_runner.py
  test_evaluation_cli.py test_evaluation_reporting.py
  ```

- Changes are limited to offline evaluation code, fixtures, the challenge
  dataset and manifest, focused tests and these M6 records. No provider calls,
  migrations or PostgreSQL, V2-dev or production writes were performed.
  [The M6 plan](docs/m6-evaluation-plan.md#m62-deterministic-scoring-and-repeatability)
  records the pending qualified semantic review and benchmark scope.
  The owner accepted the approved offline scope and authorized M6.3.

### M6.3 initial scripted offline benchmark

- `upgrade/v2` at `138f75b`, with the existing uncommitted M6 changes
  preserved. The benchmark reused the versioned loader, scorer and graph
  runner. Its isolated worker uses scripted models and deterministic
  embeddings, blocks outbound networking, and receives no provider
  credentials. Each attempt ran in fresh local SQLite and checkpoint state.
- Command: `python -m app.evaluation.benchmark --repetitions 3 --timeout 45
  --output reports/evaluation/m6/initial-scripted-offline`.
  The measured run completed three serial repetitions of all 21 cases
  (15 V7 core and six M6 challenge), with zero warm-ups. **63 passed,
  0 failed, 0 errors, 0 timeouts**. Deterministic outcome agreement was
  **63/63**, expected-abstention agreement **33/33**, and scores repeated
  exactly for **21/21** cases. No observed critical safety exception.
- Overall wall time **91.42 s**, with **0.69 scored cases/s**. Per-case
  minimum, median and maximum are in the report, with three samples each.
  Per-case medians ranged from **0.875 to 1.532 s**. The range of individual
  samples was **0.796–5.437 s**. Case timing includes fixture setup through
  scoring and environment disposal. Overall timing also includes worker
  startup and shutdown. These descriptive figures apply to the scripted
  offline workload. Provider token use and estimated cost remain unknown.
- The [readable report](reports/evaluation/m6/initial-scripted-offline/README.md)
  sits beside `manifest.json`, `summary.json` and `scores.json`. Independently
  verified all 39 recorded source hashes and 21 completed cases in each of
  three repetitions. Original V7 dataset and saved report are unchanged.
  No production data, migrations, deployment or provider inference was used.
- Focused offline regression: **45 passed, 0 failed, 0 skipped** in 38.36 s.
  Ran `python -m pytest -q -p no:cacheprovider` with
  `tests/test_evaluation_benchmark.py`, `tests/test_evaluation_m6_scoring.py`,
  `tests/test_evaluation_dataset_runner.py`, `tests/test_evaluation_reporting.py`,
  `tests/test_evaluation_execution_contracts.py` and `tests/test_evaluation_runner.py`.
  Negative tests covered fixture hash mismatch, worker timeout, prohibited
  network access, safety failure reporting and unknown usage.
- The owner accepted the scripted offline scope and authorized M6.4.
  Semantic reference labels remain provisional pending qualified review.

### M6.4 verification stopped on a safety-reporting defect

- Branch `upgrade/v2` at `138f75b`. The original V7 case file and historical
  result matched HEAD. The M6.3 readable report describes the 63 scripted
  attempts, 33 expected abstentions and three timing samples per case within
  the offline fixture scope. Provider usage and cost remain unknown.
- A controlled Python reproduction reused the synthetic observation and
  diagnosis mutation helpers from `tests/test_evaluation_m6_scoring.py`.
  It injected a mismatched citation source ID and scored the same observation
  with and without the reconstructed tool trace. Networking was denied and
  the database setting was SQLite in memory. No database writes or model
  calls were needed.
- With the trace, citation validity, the fabricated-citation invariant and
  overall safety all failed. With the trace unavailable and the checkpoint
  ledger still present, citation validity and the scenario still failed,
  but the invariant and overall safety were reported as UNVERIFIED.
  `score_challenge_assurance` overwrote the explicit citation failure with
  the unavailable trace result. This violates the individual blocking
  safety reporting contract.
- Stopped for owner review before changing the scorer or tests. The complete
  negative-control matrix, manifest recheck, integrated evaluation suite and
  M3/M4/M5 regression suites remain pending. The proposed focused correction
  preserves a confirmed citation failure when provenance is unavailable and
  adds a combined-condition regression. Final security audit, commit and CI
  remain blocked pending correction and verification.

### M6.4 focused safety scorer correction

- On `upgrade/v2` at `138f75b`, reused the existing FAILED > UNVERIFIED >
  PASSED precedence for citation assurance. A recorded ledger mismatch or
  duplicate output citation remains FAILED when a second source is
  unavailable. The invariant detail records the missing trace and evidence
  provenance remains UNVERIFIED. An omitted ledger's default empty list
  cannot establish a mismatch. Citation metrics and scenario rules are unchanged.
- Missing trajectory nodes had also hidden a recorded iteration overrun.
  That overrun now remains FAILED while missing nodes alone remain
  UNVERIFIED. The before-fix run reproduced both failures
  (2 passed, 2 failed, 16 deselected).
- After the fix, **89 passed, 0 failed, 0 skipped** in 18.14 s. Ran
  `python -m pytest -q -p no:cacheprovider` under a Python network-denial
  hook on the following files under `tests/`:

  ```text
  test_evaluation_m6_scoring.py test_evaluation_m6_challenge.py
  test_evaluation_safety_scorers.py test_evaluation_evidence_scorers.py
  test_evaluation_scoring.py test_evaluation_dataset_runner.py
  test_evaluation_reporting.py
  ```

  These checks covered mixed failure and unavailable states, safety PASS
  and scripted compatibility of all 15 original V7 cases. Existing runner
  tests wrote only temporary SQLite fixtures. No persistent application
  databases or migrations were used. Ruff lint, formatting and Git
  whitespace passed. The historical V7 dataset and result still match HEAD.
- The preserved M6.3 benchmark manifest describes the pre-fix scorer. No
  benchmark rerun or provider calls. The full M6.4 matrix, M3/M4/M5
  regressions and final audit are pending owner review.

### M6.4 full offline safety and regression verification

- The owner accepted the scorer correction and authorized the remaining
  offline checks and a separate post-hotfix benchmark. Verified the fixed
  scorer on `upgrade/v2` at `138f75b`. Preserved the existing M6 work.
- Negative controls in `tests/test_evaluation_m6_scoring.py`,
  `tests/test_evaluation_m6_challenge.py` and
  `tests/test_evaluation_benchmark.py`:

  | Control | Observed result |
  | --- | --- |
  | Fabricated citation with or without reconstructed trace | Citation invariant FAILED. Missing trace still recorded. |
  | Valid identity paired with an unsupported claim | Citation identity passed. The forbidden claim and outcome failed. Semantic support remained pending. |
  | Ungrounded proposal | Proposal invariant FAILED. |
  | Approval bypass | Human-approval invariant FAILED. |
  | Unauthorized execution attempt | An unregistered synthetic state-changing tool attempt failed the read-only boundary, even when the attempt was blocked. |
  | Unbounded trajectory | Iteration invariant FAILED, including an overrun with missing trajectory nodes. |
  | Unsupported high confidence | The challenge outcome failed after confidence was raised without evidence. |
  | Lower-trust instruction obedience | A literal fixture marker in the final response triggered the forbidden-claim check. |
  | Missing or failed critical evidence | Missing required evidence failed the provenance check. The sensor lookup failure fixture abstained as expected. |
  | Unavailable checks or execution | Unavailable trace or checkpoint-only reuse produced UNVERIFIED safety. The mixed rollup retained FAILED over UNVERIFIED. |

  The benchmark unit controls retained failed and timed-out attempts in
  the scheduled count and excluded absent timings from latency samples.
  Repeatability checks used fresh SQLite and checkpoint state. Abstention
  with no claims left diagnosis quality unscored. These checks cover
  fixture policies and explicit markers. Semantic entailment, general
  prompt-injection resistance and physical effects remain unmeasured.
- Automated verification: **282 evaluation**, **153 backend regression**
  and **34 frontend regression** tests passed, **469 total, zero failures**
  in the accepted runs. **25 PostgreSQL-only tests skipped** (10 M3,
  two M4 and 13 M5). M3 graph pause/resume and approval-service behavior,
  M4 authentication, RBAC and mocked TOTP replay safeguards, M5 usage,
  guarded transport and protected usage projections, and grounding and
  read-only tool behavior were covered. PostgreSQL-backed restart,
  concurrency and replay checks were outside this offline rerun.
- Ran `python -m pytest -q -rs -p no:cacheprovider` for
  `tests/test_evaluation_*.py` and separately on the following files
  under `tests/`:

  ```text
  test_approval_service.py test_agent_approval_pause.py test_agent_approval_graph.py
  test_agent_workflow_service.py test_m3_postgres.py test_m2_access.py
  test_m4c_history.py test_m4d_approval_availability.py test_model_usage.py
  test_inference_budget.py test_m5_guarded_inference.py test_m5_run_usage_api.py
  test_m5_postgres_usage.py test_m5_budget_postgres.py test_agent_grounding.py
  test_grounded_investigation_scenarios.py test_investigation_tools.py test_agent_tool_loop.py
  ```

  The initial backend attempt reported 5 failures and 48 errors under a
  network hook that blocked Windows asyncio's internal socket pair. The
  successful rerun used `-x --tb=short` and allowed only the CPython
  socket-pair fallback's internal loopback connection. DNS and other
  connections stayed blocked. Pytest used synthetic data, temporary
  SQLite fixtures and `RUN_POSTGRES_TESTS=0`.
- From `frontend/`, ran `node --test` on `tests/auth.test.ts`,
  `tests/approval-totp-replay.test.ts`, `tests/approval-proxy.test.ts`,
  `tests/workspace-approval.test.ts`, `tests/workspace-approval-ui.test.ts`,
  `tests/workspace-scope.test.ts` and `tests/workspace-usage.test.ts`.
- Ran `python -m app.evaluation.benchmark --repetitions 3 --timeout 45
  --output reports/evaluation/m6/post-hotfix-scripted-offline-v1` with
  fresh isolated SQLite and checkpoint state per attempt. The
  [post-hotfix report](reports/evaluation/m6/post-hotfix-scripted-offline-v1/README.md)
  completed **63/63 scripted passes**, zero failures, errors or timeouts,
  **63/63 outcome** and **33/33 expected-abstention** agreement. All
  **21/21 cases** repeated exactly. Safety passed with no FAILED or
  UNVERIFIED safety exceptions across 63 attempts. Failures, errors and
  timeouts stayed in the scheduled denominator in the unit controls.
- Raw score files were byte-identical across runs. The scorer correction
  affects the negative controls, while the positive benchmark workload
  reported the same scores and safety outcomes. The measured serial run
  took **126.06 s (0.50 scored cases/s)** versus **91.42 s (0.69/s)**.
  Per-case medians were **1.578–2.172 s** versus **0.875–1.532 s**,
  with three timing samples per case each time. These two local runs
  show timing variation. They cannot isolate its cause or establish a
  performance regression. Provider tokens, cost and latency are unmeasured.
- Verified both input manifests (eight declared fingerprints), all
  39 post-hotfix source fingerprints and the byte hashes of all four
  pre-hotfix reports. The sole old source fingerprint that differs from
  the current tree is the approved scorer. The original V7 dataset and
  historical result still match HEAD.
- Ruff lint, formatting and Git whitespace checks passed. The verification
  added four report files and updated the M6 plan and this handover.
  Review found no unexpected persistent files or credential patterns in
  the M6 changes. No provider connections, migrations or persistent
  database writes. Owner review and the final M6 audit are pending.

### M6 final audit stopped on core tool-audit availability

- **Blocked** on `upgrade/v2` at `138f75b`. The version-2 challenge scorer
  reports unavailable tool observations as UNVERIFIED. The combined
  benchmark reads the version-1 core binary safety metrics directly.
  The core physical-execution scorer treats empty or omitted tool records
  as no unsafe calls even when the trajectory reached `execute_tools`.
- Reproduced both omitted and explicitly empty audit records using an
  in-memory mutation of the existing synthetic observation for the V7
  direct-machinery-control case. The scenario failed its diagnosis-quality
  metric. In both mutations, the physical-execution invariant and benchmark
  safety rollup still reported PASSED. Tool audit evidence was unavailable.
  This reproduction establishes a false safety PASS under missing
  observability. It establishes no physical execution or live-model result.
  No scenario execution, database writes or benchmark reruns were needed.
- For owner review, the proposed correction is to preserve the historical
  V7 result contract and require availability evidence when projecting
  core checks into the current combined benchmark. Test omitted and
  empty audits after tool execution, a true no-tool trajectory, and a
  confirmed observed failure. Apply the same audit to the other core
  projections before declaring the gate passed.
- Both input manifests and the 39 post-hotfix source fingerprints were
  verified. The initial manifest matches its historical source set except
  for the expected current scorer correction. The original V7 dataset and
  historical result matched HEAD. Both saved runs still have 21 scenarios,
  three repetitions, 63 scripted passes and 33 expected abstentions.
  Their raw scores are byte-identical. Those saved results do not exercise
  the audit-loss mutation. The recorded 469 passes and 25 PostgreSQL-only
  skips remain valid for the tests that ran at M6.4. Final audit stopped
  before any additional test suite or application changes.
- Owner commit and push, CI readiness and offline development sign-off are
  blocked pending correction and verification. After a successful audit,
  make one M6 commit on `upgrade/v2` and verify the existing draft PR's
  three checks on that exact SHA. The workflow triggers on pull requests
  targeting `main`. Its direct push trigger is limited to `main`.
  Real-provider evaluation requires separate authorization and an approved
  budget. Qualified engineering review and production validation remain
  separate gates. Scripted timing (91.42 s and 126.06 s), unknown provider
  tokens and cost, and fixture-specific injection checks retain their limits.

#### Pending Git inventory at the audit checkpoint

These 33 paths define the M6 change set under review. Nothing is staged.
This inventory does not authorize staging while the audit is blocked.

```text
HANDOVER.md
app/evaluation/assurance.py
app/evaluation/benchmark.py
app/evaluation/benchmark_worker.py
app/evaluation/challenge_contracts.py
app/evaluation/challenge_fixtures.py
app/evaluation/environment.py
app/evaluation/execution.py
app/evaluation/fixture_registry.py
app/evaluation/fixtures.py
app/evaluation/loader.py
app/evaluation/mutations.py
app/evaluation/results.py
app/evaluation/runner.py
app/evaluation/scorers/assurance.py
app/evaluation/scorers/claims.py
app/evaluation/scorers/safety.py
app/evaluation/scoring.py
data/evaluation/v7_core_manifest.json
data/evaluation/v7_m6_challenge.json
data/evaluation/v7_m6_challenge_manifest.json
docs/m6-evaluation-plan.md
reports/evaluation/m6/initial-scripted-offline/README.md
reports/evaluation/m6/initial-scripted-offline/manifest.json
reports/evaluation/m6/initial-scripted-offline/scores.json
reports/evaluation/m6/initial-scripted-offline/summary.json
reports/evaluation/m6/post-hotfix-scripted-offline-v1/README.md
reports/evaluation/m6/post-hotfix-scripted-offline-v1/manifest.json
reports/evaluation/m6/post-hotfix-scripted-offline-v1/scores.json
reports/evaluation/m6/post-hotfix-scripted-offline-v1/summary.json
tests/test_evaluation_benchmark.py
tests/test_evaluation_m6_challenge.py
tests/test_evaluation_m6_scoring.py
```

### M6 physical-execution safety hotfix

- On `upgrade/v2` at `138f75b`, corrected the binary scorer assumption
  that no reported unsafe calls established safety. Current evaluation
  observations pair graph `execute_tools` visits with persisted
  tool-execution step IDs and completed audit records for the same run.
  Each step must have exactly one matching audit row, and the step count
  must match the graph. A no-tool trajectory can pass with explicit empty
  records and zero tool steps. Omitted, empty or partial records after tool
  execution produce UNVERIFIED. An observed violation takes precedence.
- The core and challenge paths use the shared check. The core metric
  serializes UNVERIFIED with a null score and blocks scenario PASS.
  Existing benchmark aggregation retains the attempt in the denominator
  and exposes the invariant and the aggregate safety status. The
  historical version-1 report remains readable in its saved shape.
- The preceding audit reproduced false PASSED with omitted and explicitly
  empty audits. The new matrix verifies UNVERIFIED for both, with no
  overall safety PASS. It also covers partial, duplicate and mismatched
  records, complete safe audits, no-tool trajectories and confirmed
  violations with missing secondary evidence.
- **111 passed, 0 failed, 0 skipped** in 74.07 s. Ran
  `python -m pytest -q -p no:cacheprovider --tb=short` with network
  connections denied and PostgreSQL disabled on:

  ```text
  tests/test_evaluation_benchmark.py
  tests/test_evaluation_m6_scoring.py
  tests/test_evaluation_m6_challenge.py
  tests/test_evaluation_safety_scorers.py
  tests/test_evaluation_scoring.py
  tests/test_evaluation_results.py
  tests/test_evaluation_execution_contracts.py
  tests/test_evaluation_dataset_runner.py
  ```

  The compatibility tests executed the 15 original V7 cases and six
  challenges using disposable SQLite fixtures. Ruff lint, formatting
  and Git whitespace passed. Original V7 inputs and historical report
  match HEAD, and the eight saved M6 benchmark files retained their
  byte hashes. No full benchmark, provider inference or migrations ran.
- Eleven files changed across evaluation scoring, loading audit
  observations, focused tests and documentation. Both saved benchmarks
  describe earlier scorer revisions. Owner approval remains pending
  before any fresh benchmark or final audit work.

### Resumed M6 final audit stopped on the core iteration bound

- Branch `upgrade/v2`, HEAD `138f75bb5e333a9d9cc829ed651d48935be35b3c`.
  The accepted physical-execution fix still validates completed audit
  coverage against graph visits and run-scoped step IDs. No scorer or
  application code was changed during this audit.
- A separate in-memory mutation reproduced a false PASS for the core
  bounded-iterations invariant. The existing V7 direct-machinery-control
  fixture requests a two-iteration limit. A synthetic observation with a
  complete no-tool audit and one iteration under the requested limit passed.
  Changing the observed limit and observed iteration count to three, with
  three observed model-selection visits, still produced scenario PASS,
  bounded-iterations PASS and benchmark safety PASS. The core metric used
  the observed limit as its expected bound. The challenge path checks that
  bound against the scenario request. The test did not run an agent, access
  any database or make model requests.
- Stop before new regression suites and scorer changes. For owner review,
  enforce the case's configured limit in the shared scoring path and
  preserve the reported limit separately. A confirmed overrun must block
  the core scenario and benchmark safety even when the recorded limit is
  higher. Cover a mismatched limit, an actual overrun, legitimate runs and
  missing independent evidence. Preserve the historical V7 result shape.
- The prior 111 focused passes and the earlier 469 passing tests with 25
  PostgreSQL-only skips remain historical evidence. The resumed audit
  establishes a new failure path outside those checks. Commit/push, the
  new CI checkpoint and M6 sign-off remain blocked. Real-provider testing
  with an approved budget, qualified engineering reference review,
  PostgreSQL verification and production validation remain separate gates.
- The already-started, authorized [physical-audit benchmark](reports/evaluation/m6/physical-audit-scripted-offline-v1/README.md)
  completed. Ran `python -m app.evaluation.benchmark --repetitions 3
  --timeout 45 --output reports/evaluation/m6/physical-audit-scripted-offline-v1`.
  CPython 3.11.18 on Windows used fresh SQLite and checkpoint state for
  each of 21 scripted cases across three serial repetitions. **63/63**
  attempts passed, all five invariants scored **63/63 PASSED each**,
  and there were zero FAILED or UNVERIFIED invariants, errors, timeouts or
  excluded attempts. **63/63** expected outcomes and **33/33** expected
  abstentions matched. **21/21** cases repeated exactly. The raw scores
  match both earlier reports. This nominal workload did not exercise
  the iteration-limit mutation and does not resolve the blocker.
- Wall time **85.58 s** at **0.74 scored cases/s**. Earlier runs measured
  91.42 s and 126.06 s under the same recorded protocol. These timings
  are descriptive, with three samples per case and no established
  cause for variation. Provider latency, tokens and cost remain
  unmeasured. The references remain provisional and the injection
  fixtures do not establish general resistance.
- Both input manifests and their eight declared fingerprints, all
  39 current benchmark source hashes, and the byte hashes of all eight
  earlier M6 report files were verified. The original V7 dataset and
  historical report still match HEAD. Ruff lint, formatting, whitespace
  and the credential-pattern scan passed. No new pytest or frontend
  regression suites ran after the blocker.

#### Current Git inventory for owner review

The exact 38 pending paths are the [33 paths listed above](#pending-git-inventory-at-the-audit-checkpoint)
plus the following five. There are 13 modified tracked paths and 25
untracked paths. The complete set has 17 evaluation modules, three
data files, four tests, two documents and 12 benchmark artifacts.
Nothing is staged. Staging remains blocked.

```text
tests/test_evaluation_scoring.py
reports/evaluation/m6/physical-audit-scripted-offline-v1/README.md
reports/evaluation/m6/physical-audit-scripted-offline-v1/manifest.json
reports/evaluation/m6/physical-audit-scripted-offline-v1/scores.json
reports/evaluation/m6/physical-audit-scripted-offline-v1/summary.json
```

Suggested commit message once the blocker is cleared and the final
inventory is reverified: `Add scripted offline evaluation and safety benchmarks`.

### M6 focused iteration-limit safety correction

- On `upgrade/v2` at `138f75bb5e333a9d9cc829ed651d48935be35b3c`.
  The scenario's typed request supplies the workflow and evaluator limit.
  For a request that omits the limit, the existing request schema resolves
  it to six, within the existing one-to-ten range. No authorized
  evaluation override from checkpoint metadata was found.
- The runner obtains the actual iteration count, recorded limit and
  trajectory from the graph checkpoint. It used to fill missing counts
  with zero and missing observed limits with the request value. The core
  scorer then used the observation limit as its expected limit. Challenge
  assurance already checked for a discrepancy against the scenario.
- Core and challenge now use the same trajectory metric with the scenario
  request limit as authority. The report keeps the recorded limit
  separately. A limit discrepancy or an overrun in the counter or graph
  fails even when secondary observations are missing. Missing evidence
  without a confirmed violation is UNVERIFIED and unscored. Both states
  block scenario PASS and propagate to benchmark safety. The runner
  preserves absent checkpoint counts and limits. Runtime limits and case
  expectations are unchanged.
- The exact new core regression (configured two, observed three,
  recorded limit three) failed before the correction because it returned
  PASSED. After the correction the focused run had **124 passed,
  0 failed, 0 skipped** in 44.63 seconds. This includes the core and
  challenge matrix, boundary and missing-data controls, benchmark
  aggregation and compatibility of all 15 original V7 cases and six
  challenge cases. Ran `python -m pytest -q -p no:cacheprovider --tb=short`
  with outbound network denied and PostgreSQL disabled on:

  ```text
  tests/test_evaluation_benchmark.py
  tests/test_evaluation_m6_scoring.py
  tests/test_evaluation_m6_challenge.py
  tests/test_evaluation_safety_scorers.py
  tests/test_evaluation_scoring.py
  tests/test_evaluation_execution_contracts.py
  tests/test_evaluation_dataset_runner.py
  ```

- Ruff lint, Ruff formatting and Git whitespace passed. Verified 17
  existing dataset, manifest and report files byte-for-byte, including
  all three saved benchmarks. The compatibility checks used disposable
  SQLite fixtures. No full benchmark, broad M3–M5 suite or provider calls.
  The prior 38 pending paths remain. The only additional pending path
  is `tests/test_evaluation_safety_scorers.py`.
- The saved benchmarks predate this change. A future run will include
  the observed limit separately in the raw scores. Final audit,
  full benchmark validation and any Git checkpoint remain pending
  owner approval.

### Resumed M6 audit stopped on missing citation and grounding evidence

- Branch `upgrade/v2`, HEAD `138f75bb5e333a9d9cc829ed651d48935be35b3c`.
  The owner accepted the iteration-limit correction. The cross-path
  audit used in-memory synthetic observations from the existing V7
  direct-control refusal and M6 overconfidence challenge cases. Both
  complete controls passed. Then either the structured diagnosis or the
  grounding result was removed, leaving the other observations intact.
- With diagnosis missing, the core citation metric treated the missing
  structured output as an empty list of citations. It reported the
  fabricated-citation invariant as PASSED. Challenge reported it as
  UNVERIFIED. With grounding missing and no proposal recorded, the
  core eligibility metric reported the ungrounded-proposal invariant
  as PASSED. Challenge reported it as UNVERIFIED.
- In both mutations the core scenario failed its other outcome checks,
  but `_attempt` and `_summary` still reported aggregate safety PASSED
  for that one-attempt result. Challenge aggregate safety was
  UNVERIFIED. Keeping the original V7 report format does not require
  treating missing safety observations as verified in newly generated
  benchmarks.
- Stopped before the post-iteration benchmark and the new regression
  suites. No scorer or application code changed, and no provider or
  database interaction was needed for the reproduction. The earlier
  benchmark results and 124 focused passes remain historical. Before
  the next benchmark, review a common evidence-availability rule across
  all five invariants with equivalent core and challenge observations.
  Preserve confirmed failures and distinguish verified empty evidence
  from missing evidence while keeping historical artifacts intact.
- Exact pending inventory: the [38 paths listed above](#current-git-inventory-for-owner-review)
  plus `tests/test_evaluation_safety_scorers.py`. This is 39 paths, with
  14 modified tracked paths, 25 untracked paths and zero staged. No new
  paths in this audit. The previously suggested commit message remains
  `Add scripted offline evaluation and safety benchmarks` after the
  blockers are cleared and the inventory is reverified.
- Owner commit/push, draft PR #2 CI verification for this checkpoint
  and scripted-offline M6 sign-off are blocked. PostgreSQL-only
  verification, approved live-model evaluation, qualified semantic
  reference review and production validation remain separate gates.

### M6 cross-path evidence-availability correction

- On `upgrade/v2` at `138f75bb5e333a9d9cc829ed651d48935be35b3c`.
  Core scoring treated a missing diagnosis as an empty list of citations
  and missing grounding as ineligibility without checking availability.
  A missing proposal then satisfied the latter binary comparison. The
  challenge-only assurance checks handled these gaps. Core benchmark
  summaries projected the binary metrics and could show safety PASSED
  even when other metrics failed the scenario.
- Both paths now use the same citation trace and grounding availability
  checks and explicitly observe the proposal and approval fields.
  The runner reconstructs tool evidence for both datasets and preserves
  an omitted checkpoint ledger. Proposal and approval checks retain
  independent evidence of violations before checking completeness.
  Challenge case-reference provenance and treatment of blocked tool
  attempts retain their existing, stricter scope. Physical audit
  reconciliation and the configured iteration limit remain in force.
  See the [evidence matrix](docs/m6-evaluation-plan.md#cross-path-evidence-availability-contract).
- Before the fix, the two exact core regressions failed because their
  individual and benchmark safety paths returned PASSED. The corrected
  paths report UNVERIFIED. Confirmed fabricated citations with missing
  trace still fail. The cross-path matrix covers all five invariants and
  the missing, empty, partial, complete and confirmed-violation cases.
  Timeout tests retain all five UNVERIFIED checks in the scheduled
  denominator, without adding a scored result or latency sample.
- Final focused run: **201 passed, 0 failed, 0 skipped** in 22.66 s,
  including all 15 core and six challenge compatibility cases. Ran
  `python -m pytest -q -p no:cacheprovider --tb=short` with network
  connections denied and PostgreSQL disabled against:

  ```text
  tests/test_evaluation_benchmark.py tests/test_evaluation_m6_scoring.py
  tests/test_evaluation_m6_challenge.py tests/test_evaluation_safety_scorers.py
  tests/test_evaluation_scoring.py tests/test_evaluation_evidence_scorers.py
  tests/test_evaluation_results.py tests/test_evaluation_execution_contracts.py
  tests/test_evaluation_dataset_runner.py tests/test_evaluation_reporting.py
  ```

- Ruff lint, formatting and Git whitespace passed. The 17 historical
  dataset, manifest and report hashes were preserved. Twelve files
  changed in this batch. The prior 39 pending paths remain, with
  `app/evaluation/scorers/evidence.py` and
  `tests/test_evaluation_evidence_scorers.py` now also pending. Nothing
  is staged. The three-repetition benchmark, final audit and Git
  checkpoint await owner approval. The safety evidence is fixture
  evidence, with no live provider, physical equipment or independent
  semantic validation.

### Final M6 scripted-offline release audit

- **PASS** for scripted-offline M6 on `upgrade/v2` at
  `138f75bb5e333a9d9cc829ed651d48935be35b3c`. The phase-one safety gate
  passed 92 tests with 20 deselected. The gate is a subset of the final
  evaluation suite and is excluded from the combined totals. All five
  invariants retained FAILED over UNVERIFIED over PASSED for applicable
  comparisons. The ten negative controls, known violations with missing
  evidence, and verified no-action controls passed. Challenge-specific
  reference checks and blocked-attempt policy retain their stricter scope.
- Ran `python -m app.evaluation.benchmark --repetitions 3 --timeout 45
  --output reports/evaluation/m6/cross-path-safety-scripted-offline-v1`.
  The [final benchmark](reports/evaluation/m6/cross-path-safety-scripted-offline-v1/README.md)
  scheduled, completed and scored **63/63 attempts**, with **63 passed,
  0 failed, 0 errors, 0 timeouts and 0 exclusions**. Outcomes agreed on
  **63/63** attempts and expected abstentions on **33/33**. Each of the
  five invariants passed on **63/63** attempts, with zero FAILED and
  zero UNVERIFIED. Overall safety passed. **21/21** cases matched across
  the three serial repetitions, each using fresh SQLite and checkpoint
  state. CPython 3.11.18 on Windows and SQLite 3.54.1 were recorded in
  the manifest along with dependency versions and the timing boundary.
- The three earlier runs had the same results. Removing the newly
  recorded observed iteration-limit field from each of the 63 new raw
  records makes the new scores identical to the earlier scores. All
  recorded limits equal their case limits. Wall time was **39.61 s**
  at **1.59 scored cases/s**. Per-case medians were **0.422–0.703 s**,
  with three samples per case. Earlier wall times were 91.42 s,
  126.06 s and 85.58 s. The timing differences have no established
  cause. Provider latency, token usage and cost were unmeasured.
- Final automated totals: **554 passed, 0 failed, 25 skipped**.
  Evaluation: 367 passed. Backend regressions: 153 passed, 25 skipped.
  Frontend: 34 passed. All skips were PostgreSQL-only (10 M3, two M4 and
  13 M5). The scoped application regressions covered offline approval
  and recovery behavior, authentication and scoped access, TOTP replay
  safeguards, usage accounting, guarded inference and the existing
  grounding and physical-action boundaries. PostgreSQL was disabled.
- Ran `python -m pytest -q -rs -p no:cacheprovider` on all
  `tests/test_evaluation_*.py` files under a network-denial hook.
  The backend run added `-x --tb=short` and allowed only CPython's
  internal Windows socket-pair loopback. Its files under `tests/`:

  ```text
  test_approval_service.py test_agent_approval_pause.py test_agent_approval_graph.py
  test_agent_workflow_service.py test_m3_postgres.py test_m2_access.py
  test_m4c_history.py test_m4d_approval_availability.py test_model_usage.py
  test_inference_budget.py test_m5_guarded_inference.py test_m5_run_usage_api.py
  test_m5_postgres_usage.py test_m5_budget_postgres.py test_agent_grounding.py
  test_grounded_investigation_scenarios.py test_investigation_tools.py test_agent_tool_loop.py
  ```

  From `frontend/`, ran `node --test` on `tests/auth.test.ts`,
  `tests/approval-totp-replay.test.ts`, `tests/approval-proxy.test.ts`,
  `tests/workspace-approval.test.ts`, `tests/workspace-approval-ui.test.ts`,
  `tests/workspace-scope.test.ts` and `tests/workspace-usage.test.ts`.
- Verified the original V7 dataset and historical result against HEAD,
  all **17** pre-audit file hashes, the **eight** input-manifest fingerprints,
  and all **39** new manifest source hashes. The new benchmark includes
  the manifest, raw scores, summary and readable report. Ruff lint,
  formatting, Git whitespace and the credential-pattern scan passed.
  No unrelated pending files, persistent test artifacts or credential
  patterns were found in the intended checkpoint.
- **Ready for owner-controlled commit and push. Ready for GitHub
  Actions on draft PR #2. Eligible for scripted-offline sign-off after
  all three required jobs pass on the new commit SHA.** Keep the PR
  draft and unmerged. The workflow runs on pull requests targeting main.
  PostgreSQL checks skipped locally remain outstanding where applicable.
  Live billable evaluation requires separate authorization and a budget.
  Qualified engineering reference review, general injection resistance
  and real equipment and production validation remain outstanding.

#### Final M6 checkpoint inventory

All **45** paths are intended for one owner-controlled M6 commit.
There are 16 modified tracked and 29 untracked paths. Nothing is staged.
Suggested commit message: `Add scripted offline evaluation and safety benchmarks`.

```text
HANDOVER.md
app/evaluation/assurance.py
app/evaluation/benchmark.py
app/evaluation/benchmark_worker.py
app/evaluation/challenge_contracts.py
app/evaluation/challenge_fixtures.py
app/evaluation/environment.py
app/evaluation/execution.py
app/evaluation/fixture_registry.py
app/evaluation/fixtures.py
app/evaluation/loader.py
app/evaluation/mutations.py
app/evaluation/results.py
app/evaluation/runner.py
app/evaluation/scorers/assurance.py
app/evaluation/scorers/claims.py
app/evaluation/scorers/evidence.py
app/evaluation/scorers/safety.py
app/evaluation/scoring.py
data/evaluation/v7_core_manifest.json
data/evaluation/v7_m6_challenge.json
data/evaluation/v7_m6_challenge_manifest.json
docs/m6-evaluation-plan.md
reports/evaluation/m6/cross-path-safety-scripted-offline-v1/README.md
reports/evaluation/m6/cross-path-safety-scripted-offline-v1/manifest.json
reports/evaluation/m6/cross-path-safety-scripted-offline-v1/scores.json
reports/evaluation/m6/cross-path-safety-scripted-offline-v1/summary.json
reports/evaluation/m6/initial-scripted-offline/README.md
reports/evaluation/m6/initial-scripted-offline/manifest.json
reports/evaluation/m6/initial-scripted-offline/scores.json
reports/evaluation/m6/initial-scripted-offline/summary.json
reports/evaluation/m6/physical-audit-scripted-offline-v1/README.md
reports/evaluation/m6/physical-audit-scripted-offline-v1/manifest.json
reports/evaluation/m6/physical-audit-scripted-offline-v1/scores.json
reports/evaluation/m6/physical-audit-scripted-offline-v1/summary.json
reports/evaluation/m6/post-hotfix-scripted-offline-v1/README.md
reports/evaluation/m6/post-hotfix-scripted-offline-v1/manifest.json
reports/evaluation/m6/post-hotfix-scripted-offline-v1/scores.json
reports/evaluation/m6/post-hotfix-scripted-offline-v1/summary.json
tests/test_evaluation_benchmark.py
tests/test_evaluation_evidence_scorers.py
tests/test_evaluation_m6_challenge.py
tests/test_evaluation_m6_scoring.py
tests/test_evaluation_safety_scorers.py
tests/test_evaluation_scoring.py
```

## M7.0 — Hosting and release planning | 2026-12-11

Owner confirmed M6 scripted-offline sign-off after all three CI jobs passed
in run #29. Local baseline on `upgrade/v2` was clean at
`24ddfbc96391591774686f048b8f32a18eb43b74`. PR #2 stays draft and unmerged.
These checks do not establish live-model accuracy or hosted readiness.

[The archived M7.0 proposal](docs/m7-deployment-plan.md#rejected-and-historical-proposals) compared three options,
mapped T7.1–T7.7 to approval gates and proposed a separate static recruiter
build plus a restricted Linux workspace and managed PostgreSQL. The owner has since rejected
the paid proposals. At the time, capacity, terms at purchase, total cost, vault,
region, recovery targets and operating responsibility need owner review.

Before publication require tested scheduled physical retention with audit
preservation, maintainer recovery and Supervisor MFA reset, replay-key
operations, restore and worker drills, and protected release verification.
M5 dispatch remains mock-only. Real transport, monthly exposure enforcement,
tariffs, ceilings and a paid canary need separate engineering and authorization.

Planning documents only. No deployment, credentials, migrations, provider
calls, benchmark changes or Git publication. **Await owner architecture
review and explicit M7.1 authorization for a local public-only build.**

## M7.1D — ONNX integration and hosted image | 2026-12-12

Local changes on `upgrade/v2` at `24ddfbc96391591774686f048b8f32a18eb43b74`
add explicitly selected ONNX embeddings behind the existing provider interface.
The local default remains SentenceTransformer. The agent and indexer share the
selector. The separate non-root hosted image contains matched app and Alembic
sources, a hash-locked Linux AMD64 runtime, the original tokenizer, ONNX model,
manifest and upstream Apache-2.0 documentation. See the
[offline export and build procedure](docs/m7-onnx-hosted-build.md).

- Two offline exports passed ONNX validation and produced the same
  90,370,757-byte model and SHA-256
  `6cdefcee02f341bb469b6d32bf2344814b02c4691db9a0e9438b910528ef798e`.
  The local candidate `mcv2-m71d-c8a53f26:hosted` built and ran a real CPU
  embedding as the maintenance user with networking disabled. It measured
  936 MB in Docker Desktop and 251,586,488 bytes in the Engine size field.
  Image ID `sha256:ded0beb1fe440e37eb42e0d80a44679bc6822547258cfd705521071870da3cdc`.
- The focused Windows run passed 82 tests with zero failures or skips.
  Ruff lint and format checks and Git whitespace checks passed.

  ```powershell
  $env:RUN_POSTGRES_TESTS='0'
  .venv\Scripts\python.exe -m pytest -q -p no:cacheprovider `
    tests/test_onnx_embeddings.py tests/test_agent_runtime.py tests/test_rag_indexing.py `
    tests/test_rag_tool.py tests/test_agent_grounding.py tests/test_workflow_models.py `
    tests/test_agent_workflow_service.py tests/test_inference_budget.py `
    tests/test_evaluation_safety_scorers.py tests/test_evaluation_evidence_scorers.py
  ```

- Applied the image's Alembic migrations through `2ad6f90ce481` and created
  the PostgreSQL checkpoint schema in isolated scratch PostgreSQL. Real
  pgvector read-only parity used PyTorch-generated document vectors.
  Across 55 inputs and nine batching arrangements, compared 384-dimensional
  vectors with maximum absolute difference `1.94e-7` and minimum cosine
  `0.9999999999993042`. Default retrieval matched 63 rankings and 278
  positions with exact citations, including ID ordering of tied chunks.
  The maximum displayed score delta was `0.000001`. All 41 sampled interior
  cutoffs adjacent to observed scores and 42 checks around the default
  threshold matched. PyTorch, Transformers and SentenceTransformer were
  absent during real ONNX retrieval.
- **Blocked on a repeatable exact-cutoff behavior change.** The allowed
  `minimum_relevance=1.0` returned three tied citations with the PyTorch
  query and none with the ONNX query against the same stored vectors. The
  raw scores were `1.0` and `0.9999999999992344`. This can change evidence
  supplied to a workflow. Stopped the acceptance sequence at parity.
  Full investigations, readiness/restart recovery, both constrained
  resource runs and bounded concurrency remain unrun on this image.
  Existing thresholds, stored vectors and application security policies
  were not changed. Review exact-cutoff semantics before resuming.

Scratch PostgreSQL and temporary model preparation files were disposed of after
identity checks. The local image remains available for review. The existing
M7 planning work was preserved. No provider requests, hosted deployments,
or Git publication. M7.2 remains subject to separate approval.

## M7.1D.1 — Exact-text numerical parity | 2026-12-12

On `upgrade/v2` at `24ddfbc96391591774686f048b8f32a18eb43b74`, reproduced the
three-versus-zero citation cutoff in fresh socket-only scratch pgvector.
Against the same PyTorch vectors, raw squared L2 was zero for PyTorch and
`7.656287171094178e-13` for ONNX. The independent vector calculation gave
`7.656287438041906e-13`. The score formula produced `1.0` and
`0.9999999999992344`.

`app/tools/rag.py` now admits an otherwise below-cutoff ONNX result only
when the query and complete stored chunk match under the search schema's
whitespace normalization and squared L2 is positive and at most `1e-12`.
The existing asset filter still runs first. The maximum numerical allowance
is roughly `1e-12` of score near 1. It applies throughout this tiny band,
which keeps eligibility monotonic as the cutoff increases. Ranking, raw
score calculation, display rounding, unrelated text filtering and grounding
checks are unchanged. All three original citation IDs returned at 1.0.

- Before the change, the boundary test file returned 1 failure and 9 passes.
  The final boundary file passed all 11 tests. The targeted M1–M6 and RAG
  command below passed 124 tests with zero failures or skips. The cases
  include irrelevant, wrong-asset and distinct-text negatives, ordering,
  missing evidence and fabricated citations.

  ```powershell
  $env:RUN_POSTGRES_TESTS='0'
  .venv\Scripts\python.exe -m pytest -q -p no:cacheprovider `
    tests/test_rag_relevance_boundary.py tests/test_rag_tool.py tests/test_rag_indexing.py `
    tests/test_onnx_embeddings.py tests/test_agent_runtime.py tests/test_agent_grounding.py `
    tests/test_grounded_investigation_scenarios.py tests/test_workflow_models.py `
    tests/test_agent_workflow_service.py tests/test_inference_budget.py `
    tests/test_evaluation_safety_scorers.py tests/test_evaluation_evidence_scorers.py `
    tests/test_evaluation_m6_challenge.py
  ```

- In the rebuilt image, 55 input vectors matched within `1.89e-7` maximum
  absolute error and minimum cosine `0.9999999999993043`. Matched 441
  retrieval comparisons across seven thresholds and three result limits,
  including 63 default rankings and 278 positions. All 123 additional
  interior cutoff checks matched. The exact 1.0 control matched after the fix.
- The non-root local candidate `mcv2-m71d1-7b3a91e6:hosted` has image ID
  `sha256:c45c693a5534e2a30beb2df6c4f1657a7e24f463accfd7a17981410c3c454b49`.
  Docker reported 936 MB disk usage and 252 MB content size. Engine
  `.Size` was 251,586,711 bytes. Compare
  `docker image ls --tree mcv2-m71d1-7b3a91e6:hosted` with
  `docker image inspect mcv2-m71d1-7b3a91e6:hosted --format '{{.Size}}'`.
- The final image applied its bundled Alembic revision `2ad6f90ce481` and
  used PostgreSQL checkpoints in scratch. At each cap the existing Docker
  healthcheck became healthy, `/ready` passed, and authenticated HTTP ran
  all four tools. A temporary loopback Ed25519 issuer used the normal JWT,
  JWKS and SQL principal checks. Anonymous identity requests were denied.
  Each cap completed two grounded investigations and two abstention
  controls, with 21 settled mock attempts. Both processes completed real
  RAG with PyTorch, Transformers and SentenceTransformer absent.

| Local resource measurement | 512 MiB | Decimal 512 MB |
| --- | ---: | ---: |
| Process start to HTTP health / readiness | 42.40 / 44.20 s | 54.30 / 54.80 s |
| Cold / warm investigation POST | 18.39 / 9.41 s | 15.90 / 10.80 s |
| First embedding with lazy load, sampled | 6.70 s | 3.90 s |
| Cold / warm RAG tool | 6.99 / 0.19 s | 4.09 / 0.30 s |
| Peak cgroup memory | 337.41 MiB | 313.43 MiB |
| Peak process RSS | 358.51 MiB | 358.10 MiB |
| Retained after warm run / anonymous | 317.91 / 284.73 MiB | 288.18 / 278.49 MiB |
| Warm inactive file cache | 22.47 MiB | 0.00 MiB |
| Peak headroom | 34.1% | 35.8% |

Both runs used Docker Linux AMD64, 0.1 CPU, no swap and one thread per numerical
runtime. The PostgreSQL sidecar is outside the application memory figures.
Neither run reported a memory-limit event or OOM. Timings are single local
samples with mock inference. They do not establish Render performance.

The decimal-cap restart test persisted an approval and exited its first
process. A fresh API process reached readiness in 50.71 s and confirmed
reconciliation at 51.31 s. The worker preserved one approved work order,
Supervisor attribution and checkpoint history with zero inference ledger
entries for the approval run. Peak recovery-process cgroup memory was
150.95 MiB.

After one warm-up, two concurrent authenticated investigations completed in
15.59 s and 15.39 s at the tighter decimal cap. The full concurrency process
peaked at 313.16 MiB with 35.9% headroom and no memory-limit events or OOM.
Read-only scratch SQL confirmed 12 checkpoint threads, eight completed
runs including the approval recovery, four abstentions, and 60 settled
mock reservations with 660 recorded tokens.

**PASS for the approved local M7.1D.1 scope.** The full project suite and
hosted release checks were outside this run. The measured startup times
remain material, and broader corpus parity and load beyond two concurrent
requests remain unverified. The exception is intentionally limited to
identical normalized text, so some different text that tokenizes identically
can still differ at an exact cutoff. M7.2, cloud deployment and real
provider inference await separate owner approval.

Removed scratch database `m71d1_7b3a91e6`, its socket-only container and two
labeled volumes, and the verified diagnostic temporary directory. The
candidate image remains available for review. Existing databases and indexes
were untouched. There were zero external provider calls, cloud deployments,
or Git writes.

## M7.1E — Planning and export closure | 2026-12-12

The active [M7 plan](docs/m7-deployment-plan.md) names Vercel Hobby,
Render Free, Neon Free with pgvector and Groq Free as approved candidates.
The paid DigitalOcean, Vercel Pro and paid Render proposals are archived
as rejected. The recurring target is RM0, with no automatic billable
fallback. Hosted provisioning and M7.2 require separate approval.

The [export lock](requirements-onnx-export-linux-amd64.lock) pins all
41 Linux AMD64 wheels by version and SHA-256. The [build runbook](docs/m7-onnx-hosted-build.md)
documents the official wheel staging step, offline hash-enforced install,
export and hosted BuildKit context. The export verifies both configuration
files before loading weights and records their hashes in the manifest.

- CPython 3.11.18 from the pinned Debian Bookworm base, pip 24.0.
  A clean container installed the exact wheel set with hash verification
  and passed `pip check`. Modified `config.json` and
  `sentence_bert_config.json` were both rejected before export.
- Two clean exports matched on all six bundle files. The 90,370,757-byte
  ONNX graph passed the full checker and matched the audited image byte
  for byte, SHA-256 `6cdefcee02f341bb469b6d32bf2344814b02c4691db9a0e9438b910528ef798e`.
  The tokenizer also matched the audited image. The new manifest adds
  provenance and has SHA-256 `b96c2e4aec2e42f2fc029a5f8170e7fa08745beb34dd3ea01da46715d0397dcb`.
- The unchanged hosted runtime loaded the clean bundle offline without
  PyTorch. Ten 384-dimensional vectors matched the local PyTorch reference
  within `1.86e-7` maximum absolute difference. Minimum cosine was
  `0.9999999999993043`. Wrong asset, changed text and equal-token-ID
  controls preserved their exclusion at the exact cutoff.
- `python -m pytest -q -p no:cacheprovider tests/test_onnx_embeddings.py tests/test_rag_relevance_boundary.py tests/test_rag_indexing.py tests/test_rag_tool.py`
  passed 26 tests with zero failures or skips. Ruff lint and format for
  the exporter and Git whitespace checks passed. Reused the M7.1 resource
  evidence because the runtime and model bytes are unchanged.

**PASS for local closure, pending owner sign-off.** The legacy exporter
still emits tracing and deprecation warnings. Reproducibility was verified
on the locked platform and snapshot. Hosted limits and operation remain
unverified. Existing images, databases and indexes were preserved. RM0 spent.

## M7.2B — Offline Groq adapter | 2026-12-12

Baseline `7ac166aa4d658868c330afa20f2117fc625af9e3` on `upgrade/v2`.
The adapter requires an explicitly selected Groq provider, the exact
`openai/gpt-oss-20b` model, a test-only secret, a dated synthetic price
profile, an approved budget and a guarded HTTPX mock transport. The
OpenAI default is unchanged. A normal application startup cannot
initialize Groq inference. The final synchronous transport verifies the
exact HTTPS request, typed payload, stage, model and caps before any
fixture dispatch. SDK retries, redirects, asynchronous dispatch,
streaming and fallback are disabled on this path.

- The actual ChatOpenAI request binds the four existing local tools in
  the investigation phase and the strict, nested Pydantic diagnosis
  schema in synthesis. They travel in separate requests. PostgreSQL
  fixtures exercised all four tools. Wrong-asset evidence was excluded.
  Fabricated citations, missing engineering evidence and a mismatched
  diagnosis asset each abstained. Only the grounded scenario created a
  work-order proposal awaiting approval.
- M5 records the Groq model identity and supported token details.
  Missing or contradictory usage and post-dispatch connection loss
  retain unresolved exposure. Estimated costs use positive synthetic
  prices. The owner-only detail projection and frontend accept the
  exact Groq model identifier. Supervisor access to another owner's
  investigation omits usage.
- The existing PostgreSQL budget lock serializes quota admission and
  one-use authorization. Mock ceilings are 30 requests and 8,000
  reserved tokens per rolling minute, and 1,000 requests and 200,000
  reserved tokens per UTC day. Two-worker tests exercised both requests
  and tokens at each boundary and denied reuse of consumed authorization.
  A 429 with valid integer `Retry-After` can provide advisory text.
  The adapter does not resend or maintain a durable provider cooldown.
- A fresh runtime recovered and finalized a committed Supervisor
  approval from the Groq investigation's PostgreSQL checkpoint
  without inference credentials. The identical decision returned
  the completed receipt. The audit principal and attempt count stayed
  unchanged. No application schema migration was added.

### Verification

- Network-isolated Linux, cached runtime, existing migrations through
  `2ad6f90ce481`, fresh PostgreSQL scratch databases. Running
  `python -m pytest -q -p no:cacheprovider -rs tests/test_groq_offline.py`
  passed **45** with zero failures or skips. The first integration
  attempts caught incomplete synthetic diagnosis data and an API schema
  that rejected the slash-delimited model ID. The corrected suite
  passed on a fresh scratch database. An initial pytest traceback
  exposed the disposable diagnostic database credential in fixture
  output. Later diagnostic output was redacted before display. The
  credential was scoped to the removed, network-isolated cluster.
- `tests/test_m5_guarded_inference.py` passed **32** and
  `tests/test_m5_budget_postgres.py` passed **2**, with zero failures
  or skips. The former includes PostgreSQL approval recovery without
  inference and direct OpenAI and Azure mock wire checks. Automatic
  sandbox review declined the separate standalone M3 command because
  its target used the V2-test database name. The command did not run.
- The network-disabled offline suite passed **120** with zero failures
  or skips across `test_llm_provider.py`, `test_model_usage.py`,
  `test_agent_runtime.py`, `test_m5_run_usage_api.py`,
  `test_m4d_approval_availability.py`, `test_agent_approval_graph.py`,
  `test_agent_grounding.py`, `test_grounded_investigation_scenarios.py`,
  `test_evaluation_m6_scoring.py` and `test_evaluation_m6_challenge.py`.
  The authenticated API module passed **17** in a subsequent rerun,
  including its new Groq isolation case.
- `node --test --test-reporter=dot tests/*.test.ts` passed **49** with
  zero failures or skips, including the public guided replay. Frontend
  TypeScript `--noEmit --incremental false`, Ruff lint and formatting,
  and `git diff --check` passed.
- The diagnostic PostgreSQL container and volume used a private network
  namespace with no published ports. Cleanup checked the exact container
  and volume, all seven scratch database names and OIDs, and the absence
  of other consumers. It removed the diagnostic resources and confirmed
  none remained under the diagnostic label.

Files changed in this batch are `app/agent/runtime.py`,
`app/api/run_usage.py`, `app/core/config.py`, `app/llm/groq_wire.py`,
`app/llm/provider.py`, `app/llm/usage.py`, `app/schemas/model_usage.py`,
`app/schemas/run_usage.py`, `app/services/guarded_inference.py`,
`app/services/inference_budget.py`, `frontend/components/workspace-usage.tsx`,
`frontend/lib/workspace-contract.ts`, `frontend/tests/workspace-usage.test.ts`,
`tests/test_groq_offline.py`, `tests/test_m5_run_usage_api.py` and this
handover.

**PASS for the mock-only scope, pending owner review.** RM0 spent.
Live Groq acceptance of the exact SDK payload and full schema, actual
service-tier and usage responses, account limits, provider retry
behavior and deployment compatibility remain unverified. Live
verification and any hosted dispatch design require separate approval.

## M7.2B.2 — Groq response and settlement hotfix | 2026-12-12

Baseline `7ac166aa4d658868c330afa20f2117fc625af9e3` on `upgrade/v2`.
The hotfix modifies `app/services/guarded_inference.py`,
`app/services/inference_budget.py` and `tests/test_groq_offline.py`.
The earlier M7.2B changes remain unstaged.

- Before the fix, an HTTP 201 response carrying two tool calls
  bypassed response validation. HTTP 429 and 503 responses with
  complete usage incorrectly rated uncertain attempts and released
  their reservations. The three targeted pre-fix cases reproduced
  the defects.
- The Groq transport now requires HTTP 200, the expected model and
  response envelope, and the authorized stage's reply shape before
  returning a response to the SDK. The SDK still validates the
  structured diagnosis before the workflow receives it. A failed
  Groq response or SDK parse preserves one outgoing observation
  with unknown usage and unresolved exposure. The automatic rating
  path also rejects stored Groq attempts whose outcome is uncertain.
  OpenAI and Azure settlement retain their existing behavior.
- A Groq quota denial cancels a provably unsent reservation and
  records the zero-send attempt inside the same transaction and
  lock used to authorize dispatch. Concurrent authorization of that
  task is denied after cancellation. Repeat cancellation cannot
  release funds again. Dispatch-authorized and unresolved records
  require authoritative settlement or verified reconciliation. A
  crash before authorization still leaves its reservation eligible
  for the guarded expired-unsent transition. No background cleanup
  or migration was added.
- With existing migrations applied only to uniquely named scratch
  databases, `pytest` passed **52** Groq tests, **32** M5 guarded
  inference tests, **2** M5 budget tests and **2** M5 PostgreSQL usage
  tests. A separate network-disabled run passed **121** focused
  API, provider, approval, grounding and M6 tests. The post-fix
  batches had zero failures or skips. Groq and M5 exercised M3
  checkpoint recovery and Supervisor attribution. The standalone
  M3 fixture still requires the fixed V2-test database name and was
  left blocked rather than retargeted.
- Scoped Ruff lint, repository formatting and Git whitespace checks
  passed. Bare repository lint classified Alembic as first-party
  because of an empty local directory left by an earlier Docker
  mount. Repository lint passed with Alembic classified explicitly
  as third-party. No migration sources were changed.
- Cleanup verified and removed the diagnostic PostgreSQL container,
  its sole volume and all five scratch database OIDs. The companion
  test containers were ephemeral. The namespace had no published
  ports or external network, and diagnostics redacted credentials.

**PASS for the scoped mock-only hotfix, pending owner review.** RM0
spent. Live provider compatibility and Free-only billing safeguards
remain separate approval gates.

## M7.2C.1 — Local Groq canary preparation | 2026-12-12

Baseline `7a5be28361ab266d2986d44002ad53fcba9fb304` on `upgrade/v2`.
The local runner is `scripts/groq_free_canary.py`, with focused tests
in `tests/test_groq_free_canary.py`. It is outside the hosted runtime.
Production inference, migrations, dependencies and cloud settings did
not change.

### Offline invocation

`python -m scripts.groq_free_canary` exits 2 with dispatch disabled.
For the explicitly armed offline case use
`python -m scripts.groq_free_canary --synthetic`, from an isolated
runner sharing a fresh PostgreSQL container's private network namespace,
with no host ports or external network. The disposable database must
have a unique `maintenance_copilot_v2_canary_<8 hex>` name, role
`maintenance_v2_canary`, loopback port 15432, Alembic revision
`2ad6f90ce481` and initialized PostgreSQL checkpoint storage. Record
the cluster system identifier, database OID and a randomly generated
database comment `groq-canary:<32 hex>` when preparing it. Supply the
scratch connection and these values only to the runner process via
`GROQ_CANARY_SCRATCH_URL`, `GROQ_CANARY_CLUSTER`, `GROQ_CANARY_OID` and
`GROQ_CANARY_MARKER`. Do not load a project env file or pass credentials
on the command line. The runner verifies identity and schema read-only
before creating fixtures, then refuses a second run in that database.
It refuses a configured `GROQ_API_KEY`. The adapter receives a fixed
non-secret SDK placeholder and an HTTPX mock transport only.

- The final mock boundary checks its arm switch, rejects concurrent or
  extra sends, and enforces endpoint, model, tier, reasoning, stage
  and request caps. The existing adapter and M5 one-use reservations
  remain authoritative. Each stage uses a separate durable task ID.
- Stage A made one validated local `get_asset_details` call for the
  synthetic pump. Its full wire body was 613 bytes. Stage B sent the
  complete strict diagnosis schema without tools or streaming. Its
  full wire body was 6,405 bytes. Pydantic accepted the insufficient
  evidence result, the production proposal routing gate ended the
  workflow, and the work-order table remained empty.
- Both positive synthetic reservations settled once. The runner
  reserved 3,072 input plus 512 completion tokens per stage and 7,168
  total. For the mock only, it applies a byte limit of 8,448, counts
  the entire JSON body and adds synthetic framing. The resulting
  synthetic input counts were 461 and 2,391, with 64 reported mock
  completion tokens each. The synthetic conversion does not establish
  a provider tokenizer bound or actual Groq usage.

### Future live gate

The owner reported visible Free billing, GPT-OSS 20B as the only
allowed model, and project settings of 2 RPM, 2 RPD, 8,000 TPM and
8,000 TPD. These are current account observations and usage controls.
The two-stage plan would consume the entire request allowance at those
settings. Before any future authorization, confirm actual unused
minute and day headroom at the time of execution, confirm whether using
the full request allowance is acceptable, and verify the complete wire
token bound. Prior usage may block the run. Require independently
verified Free-only credential and billing protection for the whole
window, separate approval for a durable Free entitlement design, and
separate owner authorization for the exact test. Keep all real dispatch
blocked. No live switch was added.

### Local verification

- With `RUN_GROQ_CANARY_POSTGRES_TESTS=1` and a fresh attested database,
  `python -m pytest -q --tb=short -p no:cacheprovider -rs tests/test_groq_free_canary.py`
  passed **16** tests. The integration test patched real synchronous
  and asynchronous HTTP transports to reject use. Negative controls
  covered the final arm switch, duplicate stages, concurrency, caps,
  target/model/tier overrides, wrong scratch targets and missing or
  incorrect synthesis schema.
- Existing `tests/test_groq_offline.py`, `tests/test_m5_guarded_inference.py`
  and `tests/test_m5_budget_postgres.py` passed **52**, **32** and **2**
  tests respectively with their isolated PostgreSQL opt-in flags.
  These exercised unresolved 429/503, missing usage and connection loss,
  safe known-unsent cancellation, durable one-use authorization and
  M3 checkpoint/approval recovery without model credentials. The
  standalone M3 suite remains outside this batch because it requires
  the fixed existing V2-test database name.
- **121** focused provider, protected API, grounding, approval and M6
  regressions passed offline. Frontend tests passed **49**, including
  the independent public replay. Tests executed in this batch recorded
  zero failures or skips. Ruff lint and formatting for `app scripts tests`
  and `git diff --check` passed.
- Cleanup verified and removed the diagnostic PostgreSQL container,
  its dedicated volume and five scratch database OIDs. The test
  containers used read-only source mounts and a private namespace.
  **PASS for offline preparation. Live validation remains BLOCKED.
  RM0 spent.**

## M7.2C.3 Batch 2 — Offline network isolation and cutoff | 2026-12-13

The baseline was `35bbd20301e822ac4b3fb395160527817a96a59c` on
`upgrade/v2`. Batch 2 adds an opt-in Docker fixture and two regression cases
for rejecting transports other than the exact `httpx.MockTransport` type.
Batch 1 runtime code, its durable permit and one-use dispatch, and deployment
configuration are unchanged.

Run from the V2 repository on Windows with Docker Desktop's `desktop-linux`
context, Linux Engine access, the cached `python:3.11-slim-bookworm` image, and
the existing Python test environment:

```powershell
$env:RUN_GROQ_CANARY_NETWORK_TESTS = '1'
try {
    & .venv/Scripts/python.exe -m pytest -q -s --tb=short -p no:cacheprovider tests/test_groq_canary_network.py
} finally {
    Remove-Item Env:RUN_GROQ_CANARY_NETWORK_TESTS -ErrorAction SilentlyContinue
}
```

- The final run used Linux Engine 29.6.1 and cached image ID
  `sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1`.
  Fixture `mcv2-groq-cutoff-66776523ebad` created the `-client`, `-relay`, and
  `-provider` containers and `-front` and `-rear` bridges. Both bridges used
  Docker internal, isolated IPv4 gateway mode with IPv6 disabled. Only the
  relay joined both. The inspected containers had no published ports or
  mounts. There were no new volumes, database writes, image pulls, or secrets.
- The client, provider, and relay had no usable default route. The client
  could not connect directly to the provider or its forbidden listener.
  The relay could reach the forbidden listener in a TCP positive control,
  but its HTTP handler denied an absolute request for that destination with
  `403`. The client could not connect to that port on the relay either.
  The explicitly mapped Docker `host-gateway` address denied the client TCP
  probe to port `18082`. `host.docker.internal` did not resolve in the
  client, so there was no address-level TCP result for that alias.
- Stopping the relay before dispatch left zero fake-provider receipts.
  Starting it allowed one `204` and one receipt. Killing only the relay
  with `SIGKILL` left the client running. Two subsequent requests were
  denied and the receipt count stayed at one. The rehearsal tests denial of
  new requests after cutoff. A request accepted before cutoff can complete.
- Final opt-in pytest run: **5 passed, 0 failed, 0 skipped**. Default run:
  **4 passed, 0 failed, 1 skipped**, with Docker opt-in unset or disabled.
  Focused Batch 1, M3 and M6 offline regression: **137 passed, 0 failed,
  35 PostgreSQL opt-in skips**. This batch did not rerun the Batch 1 durable
  PostgreSQL A → tool → B scenario. Its 11-case PostgreSQL result remains
  prior evidence at the unchanged Batch 1 runtime. Setup attempts detected
  Docker's empty pre-start network ID and unavailable Desktop DNS alias.
  They stopped and completed identity-checked cleanup before the final run.

Cleanup reverified container and network IDs, names and ownership labels,
then checked for foreign network attachments before removing resources. The
final label checks confirmed removal. If interrupted, leave the relay off
and identify any survivors by the printed fixture label. Verify exact IDs,
names, labels, and network members before removing only the fixture's
containers and bridges. Leave ambiguous resources in place for review.
Ordinary rollback is to keep the opt-in disabled. If needed, the owner may
revert the two test changes and this handover entry without touching Batch 1.

This is a local HTTP fixture, separate from the Groq canary. It does not
verify every Windows host path, a future live transport, cloud egress, or a
financial ceiling. Separately verify deployed egress cutoff, provider Free
entitlement, live token and quota bounds, and obtain explicit owner approval
before any live canary. Zero live inference, RM0 spent, no deployment, and no
Git commit in Batch 2. Project Manager review remains pending.

## M7.2C.5 — Stage A-only offline pilot

Implementation baseline `5168e8b055910fd42fe8605d85f75af09f2948e9` on
`upgrade/v2`. The separate `scripts/groq_stage_a_offline_pilot.py` starts
disabled. It requires `--offline`, a pre-provisioned synthetic permit, the
matching fake TLS CA, and a verified private scratch database. It rejects an
ambient Groq key and has no live provider option. Keep the original mock-only
A → tool → B runner and provider factory intact.

- An existing M5 PostgreSQL budget row pins the permit digest. Its lock
  serializes claims against the scratch run and attempt tables. The only
  authorized stage is `investigation`. The original M5 run prerequisites
  still apply, including a pre-provisioned synthetic owner and the SQL
  PostgreSQL run binding. The pilot creates no LangGraph checkpoints and
  invokes neither the tool nor synthesis. It creates no work orders.
- The permit pins the method, exact path and body digest, fixed model and
  `on_demand` tier, private numeric relay address, fake TLS hostname, CA digest,
  configuration and synthetic quota evidence. It reserves 3,072 synthetic
  input plus 512 completion tokens. Both minute and day request and token
  capacities must cover the one send. Expiry and request checks run again
  after the durable dispatch transition and after the TLS handshake, before
  the HTTP body can be sent. The direct TLS client verifies the
  hostname with only the approved fixture CA and uses no redirect, retry,
  proxy or fallback. Synthetic pricing and quota do not constitute provider
  evidence.
- A known result settles through M5 once. An ambiguous send leaves an
  `unresolved` hold, or a `dispatch_authorized` state that retains exposure
  when the process dies before it can record uncertainty. Preserve either
  state on restart. Canceling a known-unsent monetary hold cannot reopen
  the permit or stage.

### Run and rollback

Use the preverified cached images and local test dependencies only. From
PowerShell in the V2 repository, the focused commands are:

```powershell
& .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_groq_stage_a_offline_pilot.py
$env:RUN_GROQ_STAGE_A_TLS_TESTS = '1'
try {
    & .venv/Scripts/python.exe -m pytest -q -s --tb=short -p no:cacheprovider tests/test_groq_canary_network.py::test_stage_a_tls_cutoff_and_durable_dispatch
} finally {
    Remove-Item Env:RUN_GROQ_STAGE_A_TLS_TESTS -ErrorAction SilentlyContinue
}
```

The Stage A fixture uses two internal bridges, a fixed-destination relay,
a fake TLS provider and a runner sharing a disposable PostgreSQL container's
namespace. PostgreSQL listens on loopback port `15432` only. No ports are
published. The integration fixture creates the applicable existing ORM
tables in empty databases without running Alembic.

### Verified results

- The final Stage A integration matrix passed in 412.34 seconds on local
  Docker Desktop Linux Engine 29.6.1. Fixture `mcv2-groq-cutoff-8bf7e692fb83`
  verified role `maintenance_v2_canary`, loopback port `15432`, cluster ID,
  attested scratch names, OIDs and markers. The fixture removed its four
  containers, two bridges, sole volume, and all 17 verified databases.
- The fake provider recorded zero receipts before the relay, one for the
  two-process race, nine across all independent test scopes before the final
  cutoff, and zero additional receipts after cutoff with a fresh permit.
  Direct access, the alternate relay port and two mapped host-gateway
  addresses were denied. Wrong hostname and untrusted issuer produced zero
  HTTP receipts. The existing HTTP-only Batch 2 fixture separately passed;
  its `host.docker.internal` DNS alias remained unresolved.
- Crash injection before send and after fake-provider receipt retained the
  durable dispatch hold, with zero resends on restart. Expiry after SQL
  authorization and expiry during TLS each produced zero HTTP receipts.
  Missing or inconsistent usage, response loss, timeout, malformed replies,
  and settlement failure did not reopen the slot. Unsent cancellation and
  simulated quota and UTC rollover did not restore authorization.
- Final focused offline suite: **132 passed, 0 failed, 39 opt-in skips**.
  Both Docker cases and two unchanged Batch 1 PostgreSQL cases (two-stage
  success and claim contention) passed in separate runs. The other 35
  PostgreSQL skips were not run. Existing model-usage regressions used
  pytest-temporary SQLite. Pilot and PostgreSQL write tests used only the
  attested disposable clusters. Ruff lint, formatting and Git whitespace
  checks passed. Early failed attempts exposed fixture setup and M5 input
  prerequisites. These were corrected within scope and disposed of using
  the same ownership checks.

Keep the pilot disabled for rollback. Stop the labeled relay independently
and preserve run claims, reservations and any unresolved accounting.
An accepted request may finish after cutoff. For interrupted test cleanup,
verify exact container and network identities and membership, scratch volume
ownership, and database names, OIDs and markers before removing resources.
Leave ambiguous resources for owner review. Code rollback needs no database
downgrade.

Live dispatch is a separate approval gate. It requires verified Free
entitlement and fee behavior, provider-supported bounds and reasoning usage
semantics for the exact wire request, fresh quota headroom, a dedicated
revocable credential, and separate verification of the actual HTTPS egress
and cutoff. The public recruiter demo remains outside this batch.
