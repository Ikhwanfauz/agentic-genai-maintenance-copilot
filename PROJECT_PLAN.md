# Project Plan — Agentic GenAI Maintenance Copilot V2

**Planning baseline:** 2026-12-01  
**Status:** Milestone 0F product scope, architectural direction and M1–M7 roadmap **approved by owner**; provider, budgets, hosting, exact numeric thresholds, and some mechanisms remain gated decisions. No V2 code implementation has been approved by this document alone.

## 1. Product vision

Build a **secure, evidence-grounded AI maintenance investigation platform with role-based human approval, operational observability, and a production-minded web application**. It must be an explainable AI engineering portfolio piece with a safe recruiter-friendly live experience, while reusing existing working capabilities.

Proposed hero tagline: **“Evidence-Grounded Intelligence. Human-Approved Decisions.”** Supporting description may use the vision above once the security claims have been implemented and verified. This is project branding, not a registered trademark.

### Users and experiences

- **Public visitor / recruiter** (not an authenticated role): sees a public landing page and **clickable guided demo** built entirely on curated synthetic, pre-generated cases. No credentials, live LLM requests, or shared operational writes; clearly mark outputs as demo replay.
- **Operator** (authenticated): creates real AI investigations within the authorised scope, sees own investigations, evidence and usage; **cannot** approve/reject work orders.
- **Supervisor** (authenticated): has Operator capabilities plus appropriate organisation-level visibility and authority to approve/reject proposed work orders with verified identity.
- **Single organisation:** synthetic industrial demonstration; **not** multi-tenant enterprise SaaS. No public self-registration by default. Interactive demo account/session mechanism is still to be chosen and must be safe and easy for recruiters.

### Exclusions

No physical maintenance execution, machinery control, PLC write commands, interlock bypass, multi-tenant billing, enterprise IAM suite, custom cryptography/password implementation, Kubernetes requirement, AI-agent proliferation for appearance, or unsupported real-data claims.

## 2. Approved architecture principles

1. New frontend: **Next.js + React + TypeScript + Tailwind CSS**; responsive public landing/guided demo and protected dashboard.
2. Keep **FastAPI**, existing API contracts where practical, **LangGraph**, investigation tools, grounding/abstention, human-in-the-loop work orders, **PostgreSQL + pgvector**.
3. Browser interaction with protected operations via a **secure Next.js server layer**; **FastAPI independently verifies** identity, role and record ownership. The Next.js layer must not become the sole authorization boundary.
4. Use an established authentication library/provider, not custom password machinery. Exactly two authenticated roles initially: Operator and Supervisor.
5. Data privacy by design: synthetic-only, data minimization, access scope, secrets/redaction, configurable retention and deletion/cleanup design covering SQL/checkpoints/logs.
6. Durable hosted LangGraph state: prefer PostgreSQL-backed checkpoints if compatible and validated; preserve isolated SQLite-based tests where useful.
7. Strengthen approval concurrency, replay idempotency and DB/checkpoint recovery without rewriting valid HITL business logic.
8. Extend existing token observability with measured usage, fair unknown-state reporting, provider-aware cost estimation, preflight budgets, per-run and aggregate limits, context optimization and evaluation.
9. Deliver an always-accessible public landing/guided experience where hosting allows; live inference is authenticated, constrained and can degrade safely.
10. Separate hosted V2 app, database, secrets and volumes from all original local worktrees and backups.

## 3. Success criteria (not optional)

- Anyone with a link can open a responsive landing page and explore a meaningful guided AI investigation with evidence, citations, and a **clearly simulated** approval flow, without a login or billable AI call.
- Operator can authenticate, investigate and retrieve only permitted records. Backend rejects an Operator's direct approval API request and other unauthorized access.
- Supervisor can perform a verified, audited decision. Conflicting concurrent approvals cannot create contradictory final states; retry and restart behaviors are defined and tested.
- Existing deterministic grounding, abstention and tool behavior remains intact; original regression tests pass plus new tests.
- Hosted data is synthetic, isolated, minimizes sensitive fields; logs don't reveal secrets or sensitive tool payloads; retention/cleanup behavior is documented and tested.
- Live AI requests respect practical per-run and shared spend safeguards; unknown usage does not appear as $0; public guide cannot consume paid tokens.
- Key quality, latency, token and cost metrics derive from repeatable measurements. No fabricated benchmark percentages or performance claims.
- CI, safe migrations, readiness/restart checks, documentation, rollback plan and public demo URL are verified before declaring release.

## 4. Implementation roadmap — approved order, not permission to code

| Milestone | Goal | Depends on | Exit gate summary |
| --- | --- | --- | --- |
| **M1 Foundation** | Docker/resource isolation, repeatable startup, readiness, PostgreSQL CI test strategy | Baseline | Restart safely; no original resource collision; all baseline tests green |
| **M2 Identity & privacy** | Established auth, backend RBAC/ownership, secrets/log redaction, retention design | M1 | Role, ownership, misuse and privacy tests green |
| **M3 HITL reliability** | Concurrency-safe decisions, durable checkpoints, identity/replay/recovery | M1–M2 | Parallel approvals and restart/failure-injection tests green |
| **M4 Frontend & recruiter UX** | Next.js, guided demo, authenticated dashboard, role-safe flows | M2–M3 contracts | Guided demo works with API/model unavailable; protected E2E flows green |
| **M5 Usage & costs** | Token budgets, realistic cost monitoring, context optimization, shared live caps | M1–M4 observability surface | Budget/overrun/error tests green; usage metrics trustworthy |
| **M6 AI quality & benchmarks** | Adversarial/semantic evaluations, prompt versioning, reproducible latency/quality comparisons | M5 | Measured report with no critical grounding/approval regression |
| **M7 Secure public release** | Isolated hosting, CI/CD, monitoring, demo reliability, docs, rollback | M1–M6 | Public demo and restricted live path demonstrated safely |

M4 can be developed against typed mocks and synthetic demo fixtures, but **never publicly enable unrestricted live AI before M5/M6 safeguards**. Do not merge milestones or reorder without discussing dependencies with owner.

## 5. Risk and priority register

| Risk | Priority | Mitigation owner gate |
| --- | --- | --- |
| Shared Docker project/volumes/image may impact original data | P0 | M1 isolation before starting any V2 containers |
| Public API has no verifiable caller or approver identity | P0 | M2 auth/RBAC enforcement before interactive demo |
| Concurrent/partial approval can diverge DB and graph state | P0 | M3 atomicity/reconciliation with tests |
| Normal startup can re-seed and fail on existing legitimate data | P0 | M1 separate bootstrap/migration/seed from standard restart |
| Async/model delay and token spend | P1 | M5 limits + M6 benchmarks; bounded service resources |
| Sensitive fields appear in errors/tool logs | P1 | M2 logging redaction + access tests |
| Demo hosted availability, model RAM/cold-start costs | P1 | M7 hosting compatibility and budget review |
| Overengineering distracts from clear portfolio story | P1 | Preserve/enhance before replacing; defer optional P2 work |

## 6. Open decisions — resolve before affected milestone, not by guessing

| Decision | Gate | Default decision process |
| --- | --- | --- |
| Auth provider/library; verified session-to-FastAPI trust model | Before M2 coding | Compare a small shortlist on price, deploy compatibility, secure server verification, testing |
| Identity ownership model / demo account provisioning | Before M2 coding | Single organisation; Operator own records, Supervisor relevant organisation records; deny by default |
| Investigation access and physical retention | Owner locked at M2 review | Keep the 30-day access limit. Implement and verify scheduled SQL, log and checkpoint cleanup after M3 persistence stabilizes and before M7 public release. Exclude approval audit history. Keep backup retention separate. |
| Hosted account recovery | Owner locked at M2 review | Maintainer-controlled recovery, verified identity for Supervisor MFA reset, and securely handled single-use codes if enabled. Public registration and unrestricted password reset stay disabled. Test before M7 public release. |
| Approval failure boundary and source-of-truth reconciliation | Before M3 | Design state machine and compare retry/lock/checkpoint mechanisms |
| Exact guided interactions, synthetic cases and design polish | Before M4 | 1–3 curated meaningful scenarios, accessible responsive UX; no fake live status |
| Model/provider, price table, per-run and shared budgets | Before M5/live tests | Explicit owner budget; price source/date; no unbounded usage |
| Benchmark workload, minimum quality/latency targets | Before M6 | Measure baseline first, then agree achievable quality gates |
| Host providers, monthly spend ceiling, cold-start SLO | Before M7 | Compare frontend (Vercel candidate), backend runtime and PostgreSQL/pgvector support; terms, free-tier limits, uptime |

**M7 hosting candidates:** the owner approved Vercel Hobby, Render Free, Neon Free with pgvector, and Groq Free for the RM0 plan. Verify portfolio-use eligibility and service limits before requesting deployment approval. See the [active M7 plan](docs/m7-deployment-plan.md).

## 7. Change control and reviewer protocol

- M0G delivers handover docs outside the Windows repo; it does **not** change source code or deploy anything.
- At the start of M1, Codex reads docs, verifies state, presents a concise M1 execution plan and stops for owner authorization.
- During each authorized milestone: small increments, evidence-based design choices, scoped tests, full regression gate and documentation update; no silent infrastructure modifications.
- At completion: owner/reviewer examines code diff, exact tests/limits, secret/data safety, acceptance criteria and outstanding concerns. Owner explicitly approves proceeding to next milestone.
- Revisit documented choices if actual repo/runtime evidence disproves assumptions. Update docs rather than silently changing the architecture.
