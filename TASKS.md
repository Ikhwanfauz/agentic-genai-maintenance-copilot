# Codex Implementation Tasks — Milestones M1–M7

**Status:** work breakdown approved at milestone level, **implementation must still be explicitly authorized one milestone at a time**. Use `AGENTS.md` for safety and `TEST_PLAN.md` for test matrix. These are desired outcomes, not claims that tasks are already done.

## M1 — Engineering & deployment foundation

**Goal:** an isolated, reproducible local/test environment with safe application startup.

### Tasks
- [ ] T1.1 Verify workspace/branch/clean tree and identify all Compose project, volume, port, image and network collisions with original V1/integration; propose a zero-collision naming/config strategy for approval **before** any Docker execution.
- [ ] T1.2 Implement safe V2-only Compose/dev/test configuration with namespaced database/runtime volumes and image; preserve original artifacts. No `down -v`, shared data mounts or reusing backup volumes.
- [ ] T1.3 Separate normal server startup from one-time DB migration, demo seeding and RAG indexing. Make bootstrap explicit, rerunnable where appropriate and idempotent on legitimate changed demo records.
- [ ] T1.4 Add meaningful dependency-readiness check distinct from lightweight liveness; do not make readiness invoke paid LLMs.
- [ ] T1.5 Design and wire isolated PostgreSQL/pgvector test service/DB into local checks and CI without risking real data; document test environment variables and deterministic teardown.
- [ ] T1.6 Document startup, restart, bootstrap, recovery and safe rollback; keep original regression green.

**Acceptance:** no resource collision; repeat restart does not reject valid mutable demo records; app/DB test environment survives health checks; migrations/seed are not run unpredictably on ordinary restart; PostgreSQL integration tests pass in isolated environment; Ruff + baseline tests pass; no source data touched. **Never claim `531+5` unless both paths actually run.**

## M2 — Authentication, RBAC & data privacy

**Pre-code decisions:** shortlist + owner-approved established auth provider/library, session-to-API verification scheme, demo credential/access distribution, user ownership rules, data-retention policy.

### Tasks
- [ ] T2.1 Introduce minimal users/identity metadata required for single-org Operator and Supervisor roles; avoid building an admin console and custom password subsystem.
- [ ] T2.2 Integrate authentication and secure server-side sessions with backend-verifiable identity; keep secrets out of browser and logs.
- [ ] T2.3 Apply deny-by-default authorization to all relevant FastAPI run create/read, approval, asset lookup and usage routes. Enforce `Operator: own` / `Supervisor: permitted org` scopes at data layer.
- [ ] T2.4 Bind approval attribution to verified Supervisor principal; never trust `decided_by` text or client-provided role, user ID, headers alone.
- [ ] T2.5 Address service/machine caller identity for Telegram/n8n and MCP, or safely disable those integrations pending a separate controlled adapter.
- [ ] T2.6 Minimize sensitive fields sent to the model, sanitize API errors and logs, verify the 30-day investigation access limit, and document the deferred physical cleanup and hosted recovery policies.
- [ ] T2.7 Add misuse tests: unauthenticated, wrong role, wrong owner, stale/forged claims, expired sessions, direct API bypass, integration caller scope, public path isolation.

**Acceptance:** unauthorized reads/writes denied by **FastAPI**; Operator cannot approve via crafted request; verified Supervisor audit identity; scoped access; safe log/error surface; no public self-registration by default; privacy policy demonstrably implemented and tested.

## M3 — Reliable HITL & durable persistence

**Pre-code decisions:** authoritative approval state/transaction semantics, checkpoint database and migration strategy, retry/recovery design, thread ID binding and expiry.

### Tasks
- [ ] T3.1 Define approval state machine and repeat/conflict/error response contract. Preserve existing proposal idempotency, schema and audit trail.
- [ ] T3.2 Enforce single-winner final decision using PostgreSQL row locking or atomic conditional update, with appropriate transaction isolation/retry handling.
- [ ] T3.3 Make approval/run/checkpoint lifecycle resilient when DB decision commits but graph resume fails; design durable reconciliation/replay with no duplicate execution.
- [ ] T3.4 Ensure checkpoint key identity is bound to authorized run, prevent ambiguous user-supplied thread ID reuse, and validate request ownership.
- [ ] T3.5 Introduce/verify PostgreSQL-backed LangGraph checkpoints for hosted stack; keep safe isolated SQLite tests if suitable; migration plan must preserve outstanding approval state or document a controlled demo reset.
- [ ] T3.6 Add concurrency, crash-boundary, restart, replay, stale-approval, interrupted checkpoint, replica replacement and idempotency tests.

**Acceptance:** competing decisions cannot both finalize; identical replays follow documented contract; durable state survives normal restarts; crash reconciliation resolves to authoritative state; no false approval or physical actions; all existing HITL/regression tests pass.

## M4 — Next.js frontend & recruiter experience

**Pre-code decisions:** curated synthetic demo examples (recommend 1–3), login UX, responsive design/story, API types and error behavior.

**M4A review:** See the [frontend and recruiter UX proposal](docs/m4-frontend-plan.md).
Owner approval is required before M4B. The proposed delivery gates are M4B
for public landing, replay and login, M4C for the protected investigation
workspace, and M4D for Supervisor decisions and integrated acceptance.

M4B was implemented under separate owner approval and is pending acceptance.
Keep the M4C and M4D tasks open.

### Tasks
- [ ] T4.1 Set up Next.js + React + TypeScript + Tailwind in contained frontend project; establish typed API client/contracts and lint/type/build/test tools.
- [ ] T4.2 Implement responsive public landing page with accurate project positioning and hero tagline: “Evidence-Grounded Intelligence. Human-Approved Decisions.” Avoid claiming completed security controls before they are tested.
- [ ] T4.3 Implement publicly accessible `/demo` with **clickable** synthetic replay (asset choice, evidence/citations, diagnosis, uncertainty, proposed action and clearly simulated approval). It must work without backend/model access and make zero shared writes.
- [ ] T4.4 Implement login/session-aware `/dashboard` and Operator/Supervisor experiences: investigation, run polling/refresh, evidence and approval; API verifies roles and ownership.
- [ ] T4.5 Correct stale status UX and clearly distinguish pending/approved/rejected/failed/abstained. Avoid showing a past decision as newly executed.
- [ ] T4.6 Add accessibility/mobile tests, API contract tests, role UX tests, public-demo offline/no-cost tests and protected E2E flows. Preserve the legacy Streamlit source and keep its service disabled.

**Acceptance:** public demo starts in one click, no login, no paid LLM calls or shared record writes; authenticated functions operate under backend enforcement; tests for unauthorized access, page states and responsive behavior pass; no regression of existing API.

## M5 — AI token & cost controls

**Pre-code decisions:** live model/provider, price source/date, numeric per-run/per-user/shared quotas, timeout behavior, expected concurrency and allowable spending.

### Tasks
- [ ] T5.1 Trace existing usage capture and distinguish zero from unreported usage; preserve existing run/step/tool telemetry.
- [ ] T5.2 Add configurable provider-aware estimated cost calculation with stored model + price version; show accurate units and unknown/estimated status.
- [ ] T5.3 Implement output caps, bounded input/context, pre-call budget/admission checks, run deadlines, rate limiting and shared hosted demo guard; handle concurrent admissions atomically where relevant.
- [ ] T5.4 Optimize prompt/context retrieval conservatively while preserving exact citations, evidence completeness, structured output and abstention.
- [ ] T5.5 Add useful AI usage dashboard view and a polite live AI usage notice with remaining allowance from trusted server-side counters; keep operations detail secondary to diagnosis.
- [ ] T5.6 Add unit/integration tests for unknown usage, budget exhaustion, concurrent requests, retries, provider failures, cost estimation and no-overspend claims.

**Acceptance:** no uncontrolled request fanout; live demo bound by enforced configurable guardrails; model cost shown as estimated, not billed fact; failures and missing metadata handled honestly; required evidence remains intact; existing regressions pass.

## M6 — AI quality, guardrails & benchmarking

**Pre-code decisions:** representative dataset/cases, metric definitions and baselines, minimum acceptable quality, optional paid evaluation budget.

### Tasks
- [ ] T6.1 Version prompt templates and record evaluation configuration so results are reproducible.
- [ ] T6.2 Extend 15 scripted evaluation scenarios with semantic support checks, prompt injection, out-of-scope requests, tool failures, incomplete/contradictory evidence and approval bypass attempts.
- [ ] T6.3 Maintain deterministic no-cost CI evaluation as default; make live-model eval opt-in under a fixed approved spend ceiling.
- [ ] T6.4 Measure before/after latency, model calls, token counts, abstentions, supported citations and error rates on matched workloads. Identify environment/provider variability.
- [ ] T6.5 Generate concise measured quality/performance report and summary artifacts for recruiter README/portfolio; clearly separate actual data from illustration.
- [ ] T6.6 Fix material regressions only with evidence, tests and explicit scope; avoid an unnecessary multi-agent or MLOps rewrite.

**Acceptance:** reproducible eval, critical negative/adversarial cases pass, no bypass of human approval, benchmark methods recorded, measurements traceable and honest; quality does not degrade relative to agreed baseline.

## M7 — Secure deployment & portfolio release

**Pre-code decisions:** frontend/backend/DB hosting options, provider terms, monthly ceiling, HTTPS/domain, demo reliability expectations, secret management and rollback strategy.

### Tasks
- [ ] T7.1 Compare approved cloud stack options (Vercel shortlist for frontend only) for terms, price, memory/embedding cache, PostgreSQL+pgvector, cold starts and downtime. Owner authorizes any spend.
- [ ] T7.2 Provision **isolated** hosted V2 synthetic database and app services with managed secrets, HTTPS, protected API/network paths and authenticated model access.
- [ ] T7.3 Configure safe seed/bootstrap, migrations as controlled jobs, checkpoint durability, health/readiness probes, logs/monitoring, alerting and rollback/backup documentation.
- [ ] T7.4 Add/verify CI/CD build, tests, deploy gates, integration security checks and operational smoke checks. Do not push/deploy without explicit authorization.
- [ ] T7.5 Verify publicly linked landing/guided demo, authenticated role flows, controlled paid model usage, concurrency and safety barriers. Optionally validate Telegram/n8n/MCP with separate credentials and explicit permission.
- [ ] T7.6 Publish documentation only after review: README, architecture, threat boundaries, demo walkthrough, limitations, tested performance metrics and portfolio links.
- [ ] T7.7 Before public release, implement and verify scheduled SQL, log and checkpoint cleanup after M3 persistence is stable. Exclude approval audit history. Exercise maintainer-controlled account recovery, verify Supervisor identity before MFA reset, and require secure single use if recovery codes are enabled.

**Acceptance:** reachable verified live URL; public guided demo responds without login/paid calls; no exposed secrets or shared original resources; restricted live AI runs within approved limits; secure role enforcement, monitoring, rollback and written runbook. If real deployment cannot be validated, mark M7 **incomplete** rather than claiming success.

## Universal acceptance/review checklist

For each milestone, report: `git branch`, commit and clean/changed status; concise change summary; file list; security and data effects; migrations and rollback; exact commands, results and skipped tests; artifacts/screenshots where meaningful; open issues; recommendation `PASS / BLOCKED / INCOMPLETE`. Update `HANDOVER.md`, stop, and await owner sign-off.
