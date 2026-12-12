# M7 | Hosting and portfolio release plan

## Active direction approved by the owner

| Layer | Approved candidate | Scope and verification gate |
|---|---|---|
| Frontend | Vercel Hobby | Keep the public synthetic replay independent of backend availability and live inference. Verify portfolio-use eligibility and protected Next.js sessions and proxy behavior before any release. |
| API | Render Free | Use the lean ONNX FastAPI image with PostgreSQL checkpoints. Verify startup, readiness, protected HTTPS access and recovery on the actual service before publishing. |
| Database | Neon Free PostgreSQL with pgvector | Use a fresh synthetic-only environment. Verify extension availability, TLS, role grants, connection limits, and session behavior for advisory locks and checkpoint recovery. |
| Inference | Groq Free | A future separately approved integration must verify account eligibility, quotas, fail-closed dispatch, and the offline demo when inference is unavailable. |

These are architecture candidates. M7.1 verified an image and workflow locally with mock inference. None of the candidate services has been provisioned or deployed as part of M7.1.

The recurring hosting and infrastructure target is **RM0/month**. Paid subscriptions, VPSs, managed upgrades, paid add-ons, trials, and promotional credits are excluded from the active design. Exhausted free quotas, provider failures, or eligibility changes leave live inference unavailable. The public replay stays available independently. Existing Azure OpenAI code remains available for a future separately approved spending decision and cannot serve as an automatic fallback. Free-tier sleep, cold starts, rate limits, and temporary downtime are accepted constraints and must be described accurately to users.

### Approval sequence

1. **M7.1 local feasibility and closure.** Qualify the existing MiniLM model with ONNX, package the lean API image, verify retrieval and safety, run constrained workflow and recovery checks, and close the planning and export audit. The measured memory headroom is local evidence. Actual hosted capacity and latency remain open.
2. **M7.2 Groq Free integration.** Requires separate approval. Start with local deterministic transport and quota tests. Live provider verification requires its own authorization. Keep retries bounded, usage guarded, and paid fallback disabled.
3. **Hosted staging and release.** Seek separate approval for specific free resources and identities after terms, limits, and no-billing behavior have been verified. Rehearse controlled migrations, synthetic-only initialization, real TLS and JWT/JWKS boundaries, PostgreSQL recovery, retention, account recovery, monitoring, and rollback before publication. The governing acceptance requirements in TASKS.md and TEST_PLAN.md still apply.

Keep privileged traffic server-side through the existing Next.js proxy and FastAPI authorization. Do not assume Vercel and Render share private networking. Verify the actual HTTPS trust path and enforce access controls on the backend. Preserve application approval boundaries, checkpoint continuity, owner-only usage views, and the offline public demo during provider or database downtime.

## Rejected and historical proposals

The prior paid DigitalOcean, Vercel Pro, and paid Render options below were rejected. This archive records the earlier analysis. Its prices, topology, approval requests, and milestone numbering have no operational authority.

<details>
<summary>Rejected M7.0 proposal from 11 December 2026</summary>

### Original hosting and portfolio release decision

11 December 2026 · Proposal only · Owner review required before M7.1

The archived proposal recommended a static recruiter experience followed by a restricted workspace on an always-on Linux host with managed PostgreSQL. Its paid-host recommendation was rejected.

## Baseline and readiness

Local `upgrade/v2` at `24ddfbc96391591774686f048b8f32a18eb43b74` was clean. Owner confirms all three jobs green in CI #29 and M6 scripted-offline sign-off. Keep PR #2 draft against main. Older baseline descriptions of SQLite, Streamlit and unchecked tasks are historical. Use the implemented M2–M6 contracts and the acceptance requirements in TASKS.md and TEST_PLAN.md.

| Component | Reuse | Required before hosting |
|---|---|---|
| Public Next.js | `frontend/app/page.tsx`, `app/demo/page.tsx` under frontend, SiteShell, Replay and local P-101 fixtures | Extract a public-only build entry sharing these components. Both sign-in links currently target relative /login. Replace in public build with an approved fixed workspace link or omit until ready. Verify direct /demo reload. |
| Protected Next.js | Node, Better Auth, pg, workspace context, allowlisted proxy and server-side signing | Build a separate non-root production image from frontend lockfile. Root .dockerignore excludes frontend. No production start script in package.json. Test pinned Linux Node, production build and explicit Next start. No dev server. |
| FastAPI | Non-root Python 3.11 image, CPU Torch, Uvicorn, /health and /ready, in-process reconciliation in app/main.py | Override bind address for private loopback. Require PostgreSQL explicitly. Default settings permit SQLite. Local compose.yaml includes Streamlit and local resources. Never deploy it or legacy Azure templates. |
| Durable data | Alembic, pgvector, Better Auth, strict PostgresSaver, SQL decisions and durable jobs | Hosted identity guards, role grants, direct sessions, TLS, connection caps and recovery rehearsal. Existing setup-test and dev/test auth scripts are target-specific. Never relax their checks. |
| Retrieval | app/rag/embeddings.py lazily loads SentenceTransformer, indexer and pgvector exist | Approve model license, revision, checksum and packaging separately. Prepackage read-only cache, force offline at runtime, verify cold load, index counts, dimensions and known retrieval. Missing cache blocks RAG acceptance. |
| Usage | M5 Decimal ledger, reservations, owner-only detail, run and UTC daily controls | GuardedInference explicitly requires httpx.MockTransport. Real transport, aggregate monthly and cumulative token controls, concurrency and live calibration require engineering. Credentials alone cannot authorize activation. |
| Delivery | .github/workflows/ci.yml checks Python, selected PG suites, Bicep compilation and container /health | Add frontend, hosted image pair, full scratch security/accounting checks, release approvals and post-deploy checks. CI #29 establishes none of the hosted gates. |

## Recommended topology

```text
Visitor -> HTTPS portfolio origin -> static CDN -> / and /demo + local assets
                                      |
                            ordinary link only
                                      v
Invitee -> HTTPS workspace origin -> TLS ingress -> Next.js + Better Auth
                                                     | signed JWT via loopback
                                                     v
                                               FastAPI + M3 worker
                          Next and API -> private TLS PostgreSQL + vector
                          scoped jobs -> public / better_auth / langgraph_checkpoints
                          API -> model network DENIED until separate live gate
```

**Public:** use a separate [Next static export](https://nextjs.org/docs/app/guides/static-exports) route tree containing only approved pages, assets and fixture data. Do not export the mixed application. No auth modules, runtime secrets, API rewrite, cookies, cross-origin fetch, privileged forms, analytics or live dependencies. Display synthetic provenance, abstention and simulated decisions. Reject unknown paths including /api and /dashboard. Test HTML, client chunks and network with workspace, database and providers unreachable. Disable automatic cross-origin prefetch. Keep a previous immutable static artifact for rollback.

**Restricted:** suggested names `mcv2-stage` and `mcv2-showcase` with distinct projects, VPCs, DB clusters, registries, hostnames, secret versions, log sinks and backup keys. No local snapshots or V1 credentials. Stage can be temporary. On each VM run separate non-root Next and API containers sharing an isolated network namespace, as in the M3 loopback pattern. Bind API to 127.0.0.1:8000 inside it. Publish only Next to host loopback behind a host TLS proxy. Expose 443, allow 80 only for redirection or certificate validation, restrict administration to approved private access. Test namespace recreation and paired restart. No Streamlit, generic API ingress, public docs, Telegram, MCP or n8n.

Set BETTER_AUTH_URL and AUTH_ISSUER to the exact workspace HTTPS origin, AUTH_JWKS_URL to its /api/auth/jwks, matching explicit AUTH_AUDIENCE, MAINTENANCE_API_ORIGIN to internal http://127.0.0.1:8000. Test JWKS reachability from API, unknown keys, rotation overlap and outage. Non-loopback HTTP fails frontend/lib/auth.ts. Overwrite forwarded headers at trusted ingress, reject unknown Host/Origin, enforce TLS, host-only Secure HttpOnly SameSite cookies, no-store private pages/API and no CDN cache there. Test CSP, HSTS, framing denial, request size, session revocation and browser back navigation. Never forward JWTs to clients.

## Hosting options and budget

Official sources checked 2026-12-11. USD per month, one small environment, before taxes. Rates below are published inputs. Totals are planning arithmetic, not quotes, bill caps or measured capacity. Confirm terms, account eligibility, region, capacity and checkout totals again before ordering.

| Option | Monthly scenario | Operational assessment |
|---|---|---|
| **A. DigitalOcean static App Platform + Droplet + managed PostgreSQL** | Static within allowance $0 + Basic 4 GiB/2 shared vCPU $24 + Standard 2 GiB/1 vCPU $30.45 = **$54.45**. 8 GiB/4 vCPU $48 instead gives **$78.45**. | Former recommendation, rejected. Static HTTPS/CDN survives VM downtime. Existing Linux containers can share loopback, worker stays running. Owner patches VM, manages TLS, secrets delivery, logs and rollback. Single host and single DB node mean downtime risk. |
| **B. Vercel Pro public frontend only + A's restricted stack** | $20 platform + $54.45 = **$74.45** before excess usage. | Static preview and separate rollback. No DB, API, worker or auth secrets on Vercel. Same compute, DB, backup and operational limits as A, extra vendor. Avoid Hobby unless eligibility confirmed. |
| **C. Render static + paid web + private API + managed PostgreSQL** | Pro workspace $25 + Next 2 GB/1 CPU $25 + API 2 GB/1 CPU $25 + DB 1 GB/0.5 CPU $19 = **$94** before storage. 4 GB/2 CPU API at $85 gives **$154**. | Managed deploys, TLS, secret files and logs reduce host work. Private service keeps worker in API. Require verified internal TLS with trusted hostname/certificate or equivalent reviewed loopback design before selection. Private DNS alone is insufficient. Rehearse paired release reversal and external log retention. |

- [DO static pricing](https://docs.digitalocean.com/products/app-platform/details/pricing/) explicitly suggests portfolios, up to three static-only apps, 1 GiB outbound per app then $0.02/GiB. A 6 GiB month adds $0.10. [Features](https://docs.digitalocean.com/products/app-platform/details/features/) include HTTPS, CDN and rollback. Static-only has no Python or worker capacity. Review [terms](https://www.digitalocean.com/legal/terms-of-service-agreement) and [AUP](https://www.digitalocean.com/legal/acceptable-use-policy) for intended showcase.
- [Droplet rates](https://www.digitalocean.com/pricing/droplets) and [PostgreSQL calculator](https://www.digitalocean.com/pricing/managed-databases) use regular Basic and default storage. [DB pricing guide](https://docs.digitalocean.com/products/databases/postgresql/details/pricing/) rounds starting rates and lists additional Standard storage at $0.215/GiB. [Limits](https://docs.digitalocean.com/products/databases/postgresql/details/limits/) list 22/47 usable connections at 1/2 GiB, no superuser and new Standard standby restrictions. Avoid assuming HA. [pgvector](https://docs.digitalocean.com/products/vector-databases/postgresql/), [TLS and trusted sources](https://docs.digitalocean.com/products/databases/postgresql/how-to/secure/), [daily backups and seven-day recovery](https://docs.digitalocean.com/products/databases/postgresql/how-to/restore-from-backups/). Verify exact extension version and privileges before migration. Optional [weekly VM backup](https://www.digitalocean.com/pricing/backups) adds 20% ($4.80 on $24). Prefer rebuilding stateless hosts.
- [Vercel terms](https://vercel.com/legal/terms) restrict Hobby to personal or non-commercial use. Recruiter-facing eligibility is **unverified**. [Pro](https://vercel.com/docs/plans/pro-plan) includes $20 usage credit, with seats and overages chargeable. Use Pro for comparison without assuming permission for every use.
- [Render pricing](https://render.com/pricing), [plan change](https://render.com/changelog/updated-plans-for-render-workspaces), [terms](https://render.com/terms), [free limits](https://render.com/docs/free). Free web sleeps after 15 idle minutes and free DB expires after 30 days. Exclude both. Budget $0.30/GB for expandable DB storage subject to checkout. Verify [private service](https://render.com/docs/private-services), [secret files](https://render.com/docs/configure-environment-variables), [vector support](https://render.com/docs/postgresql-extensions) and [Pro seven-day PITR](https://render.com/docs/postgresql-backups). Confirm intended use and regional terms before purchase.

**Unverified extras:** domain, managed vault, registry, logging/alerting, encrypted independent backup storage, build minutes, staging and restore overlap, transfer, taxes, currency conversion and all inference. Two full A environments at base size would be $108.90 before extras. No funds approved. Set separate host and inference ceilings, billing alerts and an explicit stop procedure. Alerts alone cannot cap a bill.

**Sizing gate:** measure idle, first load after replacement, warm retrieval, peak RSS/CPU, disk, DB sessions, worker lag and concurrent request latency under synthetic load. Benchmark indexing separately. One API process initially. Budget SQLAlchemy pool plus overflow, Node pool, probes, saver sessions, maintenance and rollout overlap below the actual connection quota. Require measured headroom or resize with approval. No cold-start or uptime guarantee. Decide tolerable maintenance downtime, target latency, RPO and RTO before provisioning.

## Security and operations acceptance

1. **Identity and secrets.** Managed vault with audited per-service access and protected runtime injection, never build args, client variables, repo files or logs. Select vault and cost before cloud work. Separate deploy, DDL, auth, API/checkpoint, operator job, cleanup and backup credentials. Grant Next only better_auth plus necessary principal read/lock, attempt and replay operations. Test row-lock privileges without permitting role edits. API cannot administer auth. Require CA and host verification from Node and Python, private trusted sources and direct session connections for advisory locks. Validate cross-role denials. Keep synthetic data only.
2. **Controlled initialization.** Match project, network, cluster ID, DB, role and TLS peer against approved inventory before writes. Freeze writers, inventory pending jobs and holds, take and verify recovery point for populated targets. One locked job per step, pinned revision, stop on drift. Enable vector with authorized role, apply reviewed Alembic chain, prepare better_auth and dedicated PostgresSaver schema with new hosted guards, grant runtime privileges, seed only verified fresh synthetic target, index once, invite test identities. Verify counts, hashes, migration heads, checkpoint schema and retrieval. Never use bundled bootstrap on startup. Set LANGGRAPH_CHECKPOINT_BACKEND=postgres and INVESTIGATION_RETENTION_DAYS=30. No SQLite fallback.
3. **Access and safety.** Preserve invite-only default eight-hour sessions, server-only Ed25519 proof up to 600s, approval proof up to 120s bound to run, current active role, ownership, expiry and version. Operators own runs, Supervisors review eligible organisation runs, only owners see usage. Keep approval reason and verified attribution. Test stale context, POST loss, GET-first explicit retry, duplicate decisions and 200/202/409 receipts. No physical action. Apply ingress abuse limits with trusted addresses, shared per-principal and global admission, concurrency and deadlines below the 120s proxy timeout. Preserve five MFA attempts per five minutes. Deny inference independently of durable decision recovery.
4. **Recovery and replay.** Maintainer verifies identity out of band, records evidence reference and authorizer, disables access, revokes sessions, drains outstanding proofs, resets only approved factors, forces fresh enrollment and validates old factors fail before reactivation. No public reset or registration. Require separate verified Supervisor identity check. Disable recovery codes unless securely delivered and atomically single-use. Test impersonation, lost factor, revoked sessions and repeated recovery. Follow M4 rotation on every replica, pause and drain, wait at least 120s after last possible claim or issuance, synchronize replay key and derived ID, verify clocks and replay denial, same gate on rollback. Schedule bounded expired-only replay pruning (maximum 500 per call) with backlog alerts.
5. **Physical retention.** Keep 30-day access cutoff independent of deletion. Daily UTC dry-run counts then separately approved bounded, locked, resumable cleanup. Review foreign keys first. Work orders, resume jobs and usage records restrict run deletion. Preserve minimal linked audit/financial identifiers and immutable decisions, remove eligible temporary payloads, steps and logs, delete only matched terminal checkpoint threads including blobs/writes. Hold active, ambiguous, pending, blocked and financially unresolved dependencies for review without extending user access. Approve field map and any schema adjustment separately. Enforce log expiry at every sink and backup expiry separately. Test cutoff edges, interruption, duplicate jobs, audit fingerprints, restore-time reapplication and zero collateral loss.
6. **Monitoring.** Probe public demo externally, protected login and JWKS, API /health and /ready internally. Readiness checks DB, vector, Alembic and checkpoint storage. Add worker heartbeat and oldest due job, blocked jobs, retrieval canary, failed cleanup, clock skew, authentication failures, 5xx, saturation, backup age and budget alerts. Record opaque correlation IDs, sanitized outcomes and timings only. Exclude bodies, query strings, personal data, cookies, evidence, keys and tokens across edge, app and tracing. Test alert delivery and name incident owner before launch.
7. **Recovery drill.** Disable new traffic and provider egress, drain writers, preserve incident evidence. Revert static artifact independently. Roll back signed image pair only if schema and security compatible, otherwise forward fix. Restore all schemas to a new isolated cluster, protect matching key versions separately, verify fingerprints, replay windows, sessions, decisions, pending jobs and liabilities against post-backup events. Revoke stale access, reconcile missing events before reopening. Prove crash/restart resumes exactly once without inference, measure recovery and verify approved RPO/RTO. Never downgrade blindly, overwrite source, reset holds or replay ambiguous sends. Retire only identified rehearsal resources after approval.

## Live inference decision sheet — all entries pending

| Owner approval required | Acceptance evidence before access |
|---|---|
| Provider, account, endpoint, exact model/version, deployment, tier, region/SKU, permitted data and dated official tariff URL | Match exact profile and currency including input, cached, output/reasoning and extra fees. No substitution or assumed discounts. Unknown price or unbounded category denies admission. |
| Per-request and cumulative per-run input/output caps, maximum calls, timeouts, concurrency and user quotas | Verify framing, tools and structured synthesis bounds, enforce output cap, zero hidden SDK retries or redirects, one dispatch per durable authorization. Approve new task and reserve again for any explicit retry. |
| USD per run, shared UTC day and calendar month, billing scope and opening exposure | Add monthly enforcement in the same atomic admission transaction. Count outstanding liabilities across boundaries. Exercise simultaneous requests, restart, month rollover, overage pause and DB outage. No synthetic limits as defaults. |
| Named reconciler, evidence requirements, lease and pause-clear authority | Verify opening balance, never assume zero. Release only provably unsent work or reconcile against auditable evidence. Uncertain dispatch remains held. Preserve owner-only financial visibility and distinguish estimates from invoices. |
| Vault, key rotation, authorized users, egress allowlist, kill-switch operator and trial cap | Review real transport separately. Test disabled mode, fail closed and independent network cutoff first. Only then approve a bounded synthetic canary, compare provider records, stop on mismatch, revoke credential and preserve holds. Expand only by another decision. |

## Approval sequence and exact proposed change boundaries

Paths below include proposed new files. Each row requires separate owner approval. No resource creation, schema action, credential issue or spend is implied by approving a design.

| Batch and dependency | Proposed work and authorization | Automated acceptance and manual check | Rollback |
|---|---|---|---|
| M7.1 · T7.1/T7.5 after architecture decision | Local public build only. Proposed `frontend/public-build/app/{layout,page,demo/page}.tsx`, `frontend/public-build/next.config.ts`, `frontend/components/site-shell.tsx`, `frontend/package.json`. No cloud, secrets, DB or spend. | Inspect output allowlist and network with dependencies down. Manually replay both stories, keyboard, Narrator, mobile and direct links. | Discard candidate output, retain M4 routes. |
| M7.2 · T7.2/T7.4 after M7.1 | Local `frontend/Dockerfile`, `frontend/.dockerignore`, `deploy/hosted/compose.yaml`, `deploy/hosted/Caddyfile`, `.github/workflows/ci.yml`. Approve isolated CI fixtures only, no hosted secrets. | Node tests/type/build, Python checks, scratch PG M3–M5 and auth E2E, image scans, secret scan, offline cache proof. Inspect ports and hostile Host/Origin tests manually. | Reject candidate, keep previous images and CI evidence. |
| M7.3 · T7.2/T7.3 after sizing and cost approval | `docs/hosted-runbook.md`, `app/agent/checkpoint_admin.py` separate hosted command, `frontend/scripts/bootstrap-hosted-auth.ts`, `app/db/seed.py` and `app/rag/indexer.py` as controlled jobs. Explicit stage provisioning, vault, DNS, migrations, cache and spend approval. | Verify isolation, negative target tests, TLS, /ready, roles, replay and restart. Manually restore to fresh target and test alerts. | Close ingress, revoke new grants, retain backup, approve itemized stage disposal. |
| M7.4 · T7.7/T7.3 after isolated staging | Proposed `app/ops/retention.py`, `frontend/scripts/recover-hosted-account.ts`, `frontend/scripts/prune-replay.ts`, scheduler and sink policies. Approve destructive fixture tests, factor changes and any DDL separately. | Automate hold, cutoff, replay, identity denial and recovery tests. Witness scheduled cleanup, rotation and restore manually. | Pause jobs and approvals, lock accounts, investigate before approved recovery. |
| M7.5 · T7.5 after security gates | `app/services/guarded_inference.py`, `app/services/inference_budget.py`, `app/{models,schemas}/inference_budget.py`, `app/api/routes/agent.py`, reviewed migration if needed. Offline controls first. Separate live decision sheet and canary approval required. | Test both paths, contention, transport, timeout, unknowns and kill switch. Witness capped provider reconciliation and M3 recovery. | Disable dispatch and egress, preserve unresolved exposure. |
| M7.6 · T7.4/T7.5 after all rehearsals | Proposed `.github/workflows/release.yml` and hosted runbook. Explicit showcase infra, secrets, DB, spend, DNS and publication approvals. Protected manual promotion of exact reviewed image digests and static artifact. No PR credentials or auto-deploy. | Require green SHA, migration review, hosted browser RBAC, no-store, outage, backup and smoke checks. Owner witnesses public URL and restricted flow. | Close affected surface, revert compatible release or follow restore drill. |
| M7.7 · T7.6 after actual verification | `README.md`, `docs/demo-guide.md`, `ARCHITECTURE.md`, `HANDOVER.md`. Owner approves public wording and links. No new infrastructure. | Link and secret checks, manual claims review and final acceptance. | Withdraw inaccurate links or revert documentation. |

**Superseded review request:** the proposal asked the owner to choose A/B/C and review sizing, spend, downtime, and operations. No archived option is eligible for selection in the active plan.

</details>
