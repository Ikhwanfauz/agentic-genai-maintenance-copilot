# M2 authentication and data privacy

The minimal Next.js app handles Better Auth sign-in, TOTP enrolment and a
same-origin proxy for protected API routes. Browser cookies are HttpOnly and
SameSite=Lax, with Secure enabled for HTTPS. HTTP origins are restricted to
loopback for local tests. Sessions expire after 8 hours by default without
sliding renewal. Public account creation and credential management are absent.

Next.js signs Ed25519 bearer tokens server-side. Ordinary tokens expire after
at most 10 minutes. Approval tokens expire after at most 2 minutes, are bound
to one run, and are issued after the current Supervisor verifies a Better Auth
TOTP code. The database limits authenticated attempts to five per principal per
five minutes. The browser sends the authenticator code to Next.js, and sees the
setup data during enrolment only. JSON responses omit backend JWTs and session
tokens. Configure HTTPS
and keep FastAPI behind a private ingress for hosted use. Better Auth uses a
shared per-route sign-in rate limit until an ingress can supply a verified
client address. Browser-supplied forwarding headers cannot select a new bucket.

FastAPI uses its independently configured JWKS URL to verify signature,
issuer, audience, subject and times. It checks active account and role against
`public.auth_principals`, then scopes the run before graph or checkpoint access.
Operators access their own investigations and Supervisors can access owned
investigations in the single organisation. Lookup routes require authentication.
The API supplies the run and thread identifiers and derives approval identity
from the authenticated principal. Legacy ownerless runs remain inaccessible and
historical decision attribution is preserved. Streamlit has no protected forms.
Anonymous Telegram, n8n and MCP requests cannot use protected actions.

## Isolated test setup

Follow [the V2 PostgreSQL runbook](postgresql-pgvector.md) to verify the Compose
project `maintenance-copilot-v2-test`, its test volume, host `127.0.0.1:15432`,
database `maintenance_copilot_v2_test` and role `maintenance_v2_test` before any
writes. Run the existing Alembic upgrade procedure against that verified test
target first. It creates the application principals and MFA counter and adds
nullable ownership and decision attribution. Existing rows require no backfill.

Configure the following in untracked `frontend/.env.local` or a private environment.
Use the verified test DSN and a locally generated Better Auth secret. Keep
values out of terminal transcripts, Git, links and screenshots.

| Next.js setting | Purpose |
| --- | --- |
| `BETTER_AUTH_URL` | Exact browser origin, e.g. `http://127.0.0.1:3000` locally |
| `BETTER_AUTH_SECRET` | Random secret with at least 32 characters |
| `AUTH_DATABASE_URL` | Verified V2 test PostgreSQL DSN for migrations and synthetic accounts |
| `MAINTENANCE_API_ORIGIN` | FastAPI origin, e.g. `http://127.0.0.1:18000` for a separately started M2 API |
| `AUTH_AUDIENCE` | Shared API audience, default `maintenance-copilot-api` |
| `AUTH_SESSION_HOURS`, `AUTH_TOKEN_SECONDS` | Defaults 8 hours and 600 seconds |

FastAPI requires `AUTH_ISSUER` equal to `BETTER_AUTH_URL`, `AUTH_JWKS_URL`
pointing to that app's `/api/auth/jwks`, and the same `AUTH_AUDIENCE`.
`AUTH_TOKEN_MAX_SECONDS` defaults to 600. The API fails closed when
verification is unavailable.

From `frontend`, use `npm ci`, `npm run typecheck`, `npm test` and
`npm run build` for local verification. `npm run migrate:test` creates and
checks the Better Auth schema after a read-only identity query. For each
synthetic account privately set `TEST_INVITE_EMAIL` (ending in `.invalid`),
`TEST_INVITE_PASSWORD`, and `TEST_INVITE_ROLE` (`operator` or `supervisor`), then
run `npm run invite:test`. Both scripts reject any other database target.
After signing in with `npm run dev`, a Supervisor can enrol by adding the
displayed setup key to a local authenticator and confirming a current code.
Enter a current code in the `totp` field on the same-origin approval proxy
request. Do not save the enrolment URL or code in test evidence.

## Historical M2 V2-dev verification and provisioning

V2-dev now runs M3. The M2 schema and invite bootstrap below is retained for
the pre-cutover procedure and deliberately refuses the current M3 schema.
See the [M3 runbook](m3-approval-reliability.md#v2-dev-cutover-and-recovery)
for the live topology and restart procedure.

Run a separate V2-dev verification pair on `maintenance-copilot-v2-dev_default`.
Preserve the existing PostgreSQL and runtime volumes. The temporary API and
Better Auth service can share a network namespace and use loopback for both
internal requests. Publish only the browser port on host loopback. Keep the
database without a host port. Verify routing before database writes. Use the
verified browser origin as `BETTER_AUTH_URL` and `AUTH_ISSUER`, and the actual
internal endpoints as `AUTH_JWKS_URL` and `MAINTENANCE_API_ORIGIN`. Use the same
`AUTH_AUDIENCE`. Plain HTTP bridge hostnames fail the existing trust checks.

Verify the project, database role, backup checksum, cluster identity, and
pre-change row fingerprints. Supply `V2_DEV_AUTH_EXPECTED_SYSTEM_ID` from the
verified backup manifest and the private V2-dev DSN as `AUTH_DATABASE_URL`.
The dev provisioner permits only `postgres:5432`, database
`maintenance_copilot_v2_dev` and role `maintenance_v2_dev`. It checks the live
cluster ID in a read-only transaction. Apply only the reviewed M2 Alembic
revision `4b8f2c1d7e90` to prepare the application principal and MFA tables.
Keep the checkpoint backend set to SQLite during auth verification.

In the verified Linux auth runtime, run from its frontend directory:

```sh
node scripts/bootstrap-dev-auth.ts schema
node scripts/bootstrap-dev-auth.ts invite
```

For each invite, privately set `DEV_INVITE_EMAIL` to a unique
`m3-v2-dev-…@example.invalid` address and set `DEV_INVITE_PASSWORD` and
`DEV_INVITE_ROLE` to a randomly generated password and the intended role.
The command refuses to reuse an account or replace an existing schema. If
schema setup or a principal link stops partway, review before retrying. The
V2-test commands retain their separate target guards.

The temporary M3 API's full `/ready` check still expects the M3 Alembic head.
Use the verification pair for M2 auth checks while cutover is gated. Valid
Supervisor MFA proof for a random nonexistent run must reach the scoped
lookup and return `404`. Invalid or missing MFA and an Operator approval
attempt must return `403`. This needs no new run, work order, or approval.
Verify disabled-account denial with an existing session and compare
pre-existing row fingerprints after the batch.

## Hosted account recovery policy

Hosted recovery will use a controlled maintainer process. Public self-registration
and unrestricted password reset remain disabled. A maintainer must verify the
requester's identity before resetting Supervisor MFA. If recovery codes are
enabled, handle them as credentials, store and deliver them securely, and
enforce single use. The M2 browser routes expose neither backup-code recovery
nor MFA reset. Implement and test hosted recovery before M7 public release.

## Retention and cleanup

Keep the 30-day application access limit for temporary investigations.
`INVESTIGATION_RETENTION_DAYS` defaults to 30. Daily rotation with `LOG_FILE`
set keeps prior files. Application validation, tool failures and provider
errors omit raw inputs and tracebacks. The redaction patterns cover common
credential formats and email addresses before ordinary graph logging or prompts.

For a physical cleanup rehearsal, use a disposable test database and its
checkpoint store. First inventory expired finished runs, related read-only
tool payloads and the corresponding server-generated checkpoint threads.
Keep active or interrupted runs, shared/legacy threads, approvals, decision
identities, audit events, work orders and state-changing tool records. Review
counts and check the SQL/checkpoint correlation before applying any cleanup.
Verify that only selected temporary payloads disappear and compare approval and
work-order records before and after. Build and verify scheduled physical SQL,
log and checkpoint cleanup after M3 persistence is stable and before M7 public
release. M2 implements the access limit and rotation only. Exclude approval
audit history from routine cleanup. Keep backup retention under its separate
operational policy.
