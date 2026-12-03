# V2 Handover — Current State and Session Protocol

**Last handover update:** 2026-12-03 (Asia/Kuala_Lumpur)  
**Phase:** M1 local acceptance checks passed. Owner sign-off is pending.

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

**Current status:** M1 is ready for owner sign-off. M2 requires explicit owner approval.
