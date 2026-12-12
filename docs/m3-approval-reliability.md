# M3 approval reliability and checkpoint persistence

## Approval API for M4

In PostgreSQL checkpoint mode, `POST /agent/runs/{run_id}/approval` uses the
existing request shape. Next.js still verifies TOTP and supplies a fresh,
run-bound server-side JWT for every submission, including retries. FastAPI
checks the M2 identity, role, account, run access, and 30-day access limit.

| Result | Meaning |
| --- | --- |
| `202` with `approval_sync: pending` | The SQL decision is final and recorded. Graph reconciliation is pending. Poll the authorized run GET. |
| `200` with `approval_sync: completed` | An identical authorized retry returned the recorded and reconciled decision. |
| `409` | Stale/expired version, conflicting payload or actor, mismatched checkpoint, or blocked reconciliation. A blocked receipt contains the original SQL decision. |

The retry identity is the run, verified Supervisor and normalized, redacted
decision payload, including version and scope. Preserve the same payload on
retry. GET returns the SQL receipt while reconciliation is pending or blocked.
After reconciliation it returns the existing full run representation with
`approval_sync: completed`. Do not prompt for a second decision when the receipt
says SQL already recorded it. Legacy SQLite mode keeps its local synchronous
path. Approvals record a work-order disposition in the application only.

## Persistence and recovery

Alembic revision `3ef9a24c861b` adds nullable run and proposal bindings, plus
`approval_resume_jobs`. The job references the immutable approval record and
records the checkpoint and interrupt IDs. No historical owner or audit values
are backfilled. The pinned LangGraph PostgreSQL saver owns its separate
`langgraph_checkpoints` schema. The API never invokes schema setup at startup.

The approval transaction locks the current Supervisor principal, run, work
order and approval in that order. The work-order disposition, verified audit
identity and durable job commit together. The worker polls bounded batches and
uses one PostgreSQL session advisory lock per run, on the same physical session
as the checkpoint writer. A disconnected writer cannot use that connection to
save. A fenced attempt prevents an old worker from finalizing SQL after a newer
attempt starts. The worker invokes only the exact approval interrupt and uses
synchronous checkpoint durability. It never repeats the proposal action or
starts a new investigation. If the latest checkpoint already contains the
matching final outcome, the worker finalizes SQL without invoking the graph.

Attempts use bounded backoff. Mismatched or missing checkpoint state is blocked
for review. An exhausted job remains available for read-only inspection. For M7,
monitor the oldest due job and blocked count, retain PostgreSQL backups for both
schemas, rehearse restoration and monitor session and statement limits. Use
session-capable connections for advisory locks. Never use a transaction-mode
pooler for the checkpoint writer. Review blocked jobs against SQL, the bound run
and exact interrupt before authorizing any retry. Keep SQL decisions and audit
history unchanged during recovery. The graph opens for checkpoint reads and
approval recovery without provider credentials. Only an inference node
initializes the model bindings, and the normal provider validation still applies.

The worker pauses before either inference node if a verified continuation
requires inference. It retains the recorded SQL decision and checkpoint, logs
the requirement, and leaves the job in `pending` with
`error_code = 'model_inference_required'`. Automatic polling skips that job.
Identical authorized retries still receive the pending receipt. Review the
continuation separately before enabling any inference. Preserve the existing
approval and audit history throughout.

An approval request can use a matching pause saved before the initial run
status update. The worker then reconciles the recorded decision.
If a proposal committed but no matching approval interrupt is recoverable,
prevent approval and require operator review. Automatic investigation restart,
pending-legacy imports, and physical cleanup are outside this change.

## Isolated setup and cutover gate

Verify the disposable V2 project, test volume, loopback port, database and role
with the [PostgreSQL runbook](postgresql-pgvector.md). Only then run the existing
test Alembic upgrade and `python -m app.agent.checkpoint_admin setup-test` with
the verified private test database URL. `RUN_POSTGRES_TESTS=1 python -m pytest
-q tests/test_pgvector_store.py tests/test_m3_postgres.py` uses identifiable
synthetic fixtures. Startup stays in SQLite mode unless
`LANGGRAPH_CHECKPOINT_BACKEND=postgres` is explicitly selected. PostgreSQL
mode checks migrations, saver schema, and unresolved owned legacy runs in
readiness. Never switch a live database by changing only the environment flag.

Before a real cutover, inventory owned legacy SQL `running` and
`waiting_for_approval` runs and their pending work orders. Use
`python -m app.agent.checkpoint_admin sqlite-inventory <frozen-v2-copy>` on an
owner-authorized frozen copy inside the V2 workspace. The count-only command
does not read checkpoint contents or modify the file. Reconcile the inventory
with the SQL rows under the separate cutover approval. Drain resumable pending
SQLite workflows first. Stop for approval if an import is needed. Keep the
old store read-only and preserve legacy audit records. Completed legacy graph
history remains in the archive when PostgreSQL mode is enabled.

### Historical V2-dev pre-cutover inventory procedure

This procedure is for a quiescent M1 or M2 source. V2-dev is now on M3.
Use the current health and recovery procedure below for the live deployment.

Run from the V2 worktree. Use `desktop-linux` and explicitly load
`.env.v2-dev` only via Compose. Read inspection output limited to labels and
mounts. Stop on any unexpected project, image, attachment or resource.

```powershell
if ((Get-Location).ProviderPath -ne 'C:\Users\ikhwa\maintenance-copilot-v2') { throw 'Open the V2 worktree first.' }
Remove-Item Env:V2_DEV_POSTGRES_PASSWORD -ErrorAction SilentlyContinue
$dev = @('--env-file', '.env.v2-dev', '-f', 'compose.yaml', '-p', 'maintenance-copilot-v2-dev')
docker --context desktop-linux compose @dev config --quiet
docker --context desktop-linux compose @dev ps --all api postgres
docker --context desktop-linux container inspect --format '{{.Name}} {{.State.Status}} {{.Config.Image}} {{index .Config.Labels "com.docker.compose.project"}} {{json .HostConfig.PortBindings}} {{json .Mounts}} {{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}' maintenance-copilot-v2-dev-api-1 maintenance-copilot-v2-dev-postgres-1
docker --context desktop-linux volume inspect --format '{{.Name}} {{index .Labels "com.docker.compose.project"}}' maintenance-copilot-v2-dev_runtime maintenance-copilot-v2-dev_pgdata
docker --context desktop-linux image inspect --format '{{index .RepoTags 0}}' maintenance-copilot-v2:dev
```

Expected network `maintenance-copilot-v2-dev_default`. The API uses
`maintenance-copilot-v2:dev` and mounts `maintenance-copilot-v2-dev_runtime`
at `/app/runtime`. PostgreSQL mounts `maintenance-copilot-v2-dev_pgdata` at
`/var/lib/postgresql/data` and has no published port. Confirm the configured
legacy file is `/app/runtime/langgraph_checkpoints.sqlite`.

Use a stable window with approval and investigation writers already quiesced.
Quiescing a running service and creating frozen copies require separate owner
authorization. Prefer a previously approved, verified frozen copy. To inspect
the existing volume, first confirm no running container still mounts it, and
obtain permission for the transient reader container. Its root and volume are
read-only, it has no network or environment file, and it uses the existing
local image. The code reads identifiers and counts only. It refuses a WAL,
journal or shared-memory sidecar instead of opening an incomplete snapshot.

```powershell
$runtimeOwner = docker --context desktop-linux volume inspect --format '{{index .Labels "com.docker.compose.project"}}' maintenance-copilot-v2-dev_runtime
if ($LASTEXITCODE -ne 0 -or $runtimeOwner -cne 'maintenance-copilot-v2-dev') { throw 'Unexpected volume. Stop.' }
$writers = @(docker --context desktop-linux ps --filter volume=maintenance-copilot-v2-dev_runtime --format '{{.Names}}')
if ($LASTEXITCODE -ne 0 -or $writers.Count -ne 0) { throw 'Volume still attached to a running container. Stop.' }
@'
from pathlib import Path
import sqlite3

path = Path('/app/runtime/langgraph_checkpoints.sqlite')
if not path.is_file() or path.is_symlink():
    raise SystemExit('Expected SQLite file missing or unexpected link. Stop.')
if any(Path(str(path) + suffix).exists() for suffix in ('-wal', '-shm', '-journal')):
    raise SystemExit('SQLite sidecar present. Stop and request a consistent frozen snapshot.')
with sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True) as db:
    db.execute('PRAGMA query_only=ON')
    print('thread_id|checkpoints')
    for thread, count in db.execute('SELECT thread_id, count(*) FROM checkpoints GROUP BY thread_id ORDER BY thread_id'):
        print(f'{thread}|{count}')
'@ | docker --context desktop-linux run --rm -i --name maintenance-copilot-v2-dev-checkpoint-inventory --pull never --network none --read-only --mount 'type=volume,src=maintenance-copilot-v2-dev_runtime,dst=/app/runtime,readonly,volume-nocopy' --entrypoint python maintenance-copilot-v2:dev -B -
```

In the same quiescent window, use the existing PostgreSQL container's local
socket. This requires neither a host DB port nor a printed connection string.
The query aborts before inspecting rows on a mismatched identity or unexpected
Alembic head. It supports the M1 and M2 schemas. Keep identifiers private and
record aggregate results for sign-off.

```powershell
@'
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '10s';
SELECT current_database() = 'maintenance_copilot_v2_dev'
   AND current_user = 'maintenance_v2_dev'
   AND current_setting('transaction_read_only') = 'on' AS target_ok \gset
\if :target_ok
\else
  \echo Unexpected database or role. Stop.
  SELECT 1/0;
\endif
SELECT count(*) = 1 AND bool_and(version_num IN ('6f4506da2226', '4b8f2c1d7e90')) AS head_ok
FROM public.alembic_version \gset
\if :head_ok
\else
  \echo Unexpected migration head. Stop and review the inventory query.
  SELECT 1/0;
\endif
SELECT version_num FROM public.alembic_version;
SELECT current_database(), current_user, current_setting('transaction_read_only');
SELECT CASE WHEN EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema='public' AND table_name='agent_runs' AND column_name='owner_id'
) THEN '(r.owner_id IS NOT NULL)' ELSE 'false' END AS owned_test \gset
\echo Active SQL runs
SELECT r.id AS run_id, r.thread_id, r.status, :owned_test AS owned
FROM public.agent_runs r WHERE r.status IN ('running', 'waiting_for_approval')
ORDER BY r.thread_id, r.id;
\echo Duplicate SQL thread bindings
SELECT thread_id, count(*) FROM public.agent_runs GROUP BY thread_id HAVING count(*) > 1;
\echo Pending approvals or approval rows tied to active runs
SELECT a.id AS approval_id, w.id AS work_order_id, a.request_version,
       a.decision, w.status AS work_order_status, r.id AS run_id, r.thread_id,
       coalesce(a.expires_at <= CURRENT_TIMESTAMP, false) AS expired
FROM public.approvals a
JOIN public.work_orders w ON w.id = a.work_order_id
JOIN public.assets asset ON asset.id = w.asset_id
LEFT JOIN public.agent_runs r ON w.idempotency_key = 'agent-proposal:' ||
    left(encode(sha256(convert_to(r.id || ':' || asset.asset_code || ':work-order-proposal:v1',
                                'UTF8')), 'hex'), 32)
WHERE a.decision='pending' OR w.status='pending_approval' OR r.status IN ('running','waiting_for_approval')
ORDER BY a.id, r.id;
ROLLBACK;
'@ | docker --context desktop-linux compose @dev exec -T postgres psql -X -qAtw -v ON_ERROR_STOP=1 -U maintenance_v2_dev -d maintenance_copilot_v2_dev -f -
```

Match SQL thread IDs to the SQLite metadata. The proposal-key join identifies
proposals created by the known graph code. An unmatched seed or legacy row
requires classification, and a checkpoint row only proves a thread exists.
Treat duplicates, absent files, unexplained orphans, SQL-final/graph-pending
cases and any resumability uncertainty as cutover holds. This inventory
cannot certify interrupt compatibility or decide whether to import a workflow.

Before approving cutover, verify a restorable PostgreSQL backup and consistent
read-only SQLite archive, including checksums and an isolated restore rehearsal.
Reconcile or drain pending workflows. Agree how recent completed histories are
retrieved from the legacy archive. Approve and rehearse the exact dev migration
chain from the verified head, dedicated checkpoint-schema bootstrap, runtime
permissions and M2 auth configuration. The `setup-test` command rejects dev.
Check readiness, audit fingerprints, replica locking and a restart on synthetic
test data before switching writers. Confirm production-like PostgreSQL lock,
statement and connection timeouts. A rollback may roll back code before any
new PostgreSQL-backed traffic. Once writes occur, pause writes and preserve
both stores, and use a compatible forward fix or tested coordinated recovery.

Rollback pauses approval traffic and preserves both stores, PostgreSQL jobs
and audit evidence. An old binary using SQLite alone cannot resume PostgreSQL
threads. The data-bearing Alembic revision rejects destructive downgrade.
Use an explicitly reviewed forward fix or coordinated recovery from backups.
The 30-day access limit still applies. Scheduled physical cleanup follows M3
persistence stability and must be tested before M7, with routine cleanup
excluding approval audit history.

## V2-dev cutover and recovery

V2-dev cut over to Alembic revision `3ef9a24c861b` and the dedicated
`langgraph_checkpoints` schema on 2026-12-07. The backup comparison
preserved the three original work orders, three approvals and historical
approver. No legacy SQLite import was needed. The original unlinked pending
approvals remain outside the LangGraph resume queue. The live acceptance
recreated the API and auth pair while the synthetic job was pending. It
verified a single session-authenticated Supervisor approval, one resume
attempt, one work order, durable attribution and 200/409 retry outcomes
without model credentials. The isolated test runs also covered a crash after
the graph commit, unexpected checkpoints and an inference-required job that
stays pending.

Use the pinned local images and the protected overlay recorded in
[HANDOVER.md](../HANDOVER.md#v2-dev-m3-cutover-and-live-acceptance--pass-2026-12-07).
FastAPI and Better Auth share a network namespace. Better Auth publishes
only `127.0.0.1:13000`, FastAPI listens on private `127.0.0.1:8000`, and
PostgreSQL has no published port. The dashboard stays disabled. Keep
`AUTH_ISSUER`, `BETTER_AUTH_URL`, the private JWKS endpoint and audience
aligned, and use the original protected auth secret. The overlay and real
credentials are local deployment artifacts.

1. For an interrupted operation, first record the deployed image IDs,
   service health, Alembic head, logical backup checksum and resume-job
   counts by state and reason using read-only queries. Keep run identifiers,
   checkpoint contents, credentials and TOTP material out of shared logs.
2. When an authorized restart is appropriate, use the explicit V2-dev
   project, `.env.v2-dev`, base Compose file and protected M3 override.
   Recreate API and Better Auth together with no builds, pulls or dependency
   recreation. Verify private `/health`, `/ready`, JWKS reachability and the
   original public loopback issuer before retrying the same decision.
3. The worker reconciles ordinary due jobs after restart. Retry only the
   exact normalized decision using a fresh, run-bound Supervisor TOTP
   proof. A 202 receipt represents a committed SQL decision waiting on
   reconciliation. A 409 may mean a conflicting decision or a blocked
   job. Inspect the verified run binding, approval, interrupt and
   checkpoint ancestry before any manual action. Leave inference-required
   jobs pending until an explicitly authorized inference path exists.
4. For data recovery, pause writers and preserve the SQL and checkpoint
   schemas, auth material and audit history together. Before choosing a
   restore, rehearse it on an isolated target and account for post-backup
   decisions. The pre-cutover M2 archive contains no M3 checkpoints.
   Use a compatible forward fix or an explicitly approved coordinated
   restore. The old M1 image, automatic SQLite fallback and destructive
   downgrade cannot recover M3 runs.

### Deferred requirements

- **M4** owns the authenticated dashboard. Use the documented response
  shapes for polling, distinguish pending from blocked, retain the exact
  retry payload, and request new Supervisor MFA for each submission.
  Treat 409 on an old checkpoint backend as unavailable history.
- **M7** still requires HTTPS and secure cookies, deployment-level network
  policy and least-privilege database roles, a session-capable checkpoint
  writer, tested SQL lock/statement/connection limits, job-age and blocked
  job alerts, and a post-cutover backup-and-restore rehearsal including
  PostgreSQL checkpoints and separately protected Better Auth secrets.
  Test controlled maintainer account recovery and Supervisor MFA reset.
  Verify scheduled physical retention cleanup for SQL, logs and
  checkpoints while excluding approval audit history. The 30-day
  investigation access limit is already enforced. No hosted rollout or
  physical investigation retention cleanup was verified in M3.
