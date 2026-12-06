# Architecture Blueprint — Maintenance Copilot V2

**Document type:** approved *direction*, not a detailed vendor/implementation contract.  
**Reference system:** `0a62e5a` / `upgrade/v2`  
**Status:** high-level boundaries locked; open choices listed below remain gates.

## 1. Logical component map

```mermaid
flowchart TD
    Visitor[Public visitor / recruiter] --> Web[Next.js / React / TypeScript / Tailwind]
    Operator[Authenticated Operator] --> Web
    Supervisor[Authenticated Supervisor] --> Web
    Web --> Replay[Curated, read-only synthetic guided demo]
    Web --> BFF[Secure Next.js server layer]
    BFF -->|authenticated scoped request| API[Existing FastAPI + auth/RBAC]
    API -->|investigation, approval| Flow[Existing LangGraph agent]
    Flow --> Tools[Asset, maintenance, sensor, RAG tools]
    Tools --> DB[(Isolated PostgreSQL + pgvector)]
    Flow --> CP[(Durable LangGraph checkpoints)]
    API --> DB
    API --> Log[Redacted telemetry / run metrics]
    Flow --> LLM[Hosted model provider; budget-guarded]
    Tele[Telegram / n8n / MCP read-only integration] -->|service-authorized lookup| API
```

**Implementation note:** labels express intended trust boundaries. This diagram does not assert that security, PostgreSQL checkpoints, or usage limits already exist at the baseline. Hosted infrastructure must be wholly separate from the original laptop backups, databases and Docker volumes.

## 2. Current V1 path to preserve

1. `app/ui/dashboard.py` captures investigation input and sends typed requests through `app/ui/api_client.py` to `app/api/routes/agent.py`.
2. FastAPI creates/persists run metadata and invokes LangGraph (`app/services/agent_workflows.py`; `app/agent/runtime.py`, `app/agent/graph.py`).
3. The graph calls typed deterministic tools defined in `app/agent/tool_adapters.py` for asset details, maintenance history, sensor analysis and engineering-document search.
4. RAG uses local embedding model and PostgreSQL/pgvector search in Docker (`app/rag/*`, `app/tools/rag.py`).
5. The diagnosis model produces structured output; `app/agent/grounding.py` checks source coverage, asset identity and citations and abstains on unsupported evidence identity.
6. A grounded, eligible state-changing action may create a **proposed** work order. Human decision resumes a LangGraph interrupt; the app records approved/rejected status only. No machinery control.
7. SQL tables persist runs, steps, tool calls and usage; LangGraph checkpoint saver is presently **SQLite**, separate from the Postgres app data.

## 3. Required V2 trust boundaries

### Public recruiter experience

- `/` public landing with concise project description, demonstrated tech stack, architecture explanation, GitHub/portfolio links and clear call to explore.
- `/demo` guided **interactive** replay of curated synthetic investigation(s), with selectable asset/case and tabs/expanders for evidence, citations, diagnosis, proposed work order and simulated decision. This may be implemented as static data in Next.js; must not invoke real LLMs, access private users' runs, or write to shared backend records. Label pre-generated/simulated state truthfully.
- Public pages should continue to function when protected API, database or model provider is down, to the practical extent supported by chosen hosting.

### Authenticated app

- `/login`: established authentication library/provider; no custom password/crypto stack; provider choice remains open.
- `/dashboard`: server-side session handling via Next.js layer. Its privileged operations forward a **verifiable** identity to FastAPI. The backend must independently validate the forwarded token/claims through a securely specified trust mechanism; never trust arbitrary client headers for role claims.
- **Operator:** create runs and view own authorized records; cannot approve/reject. **Supervisor:** Operator functions, relevant org-wide visibility and approval/rejection.
- Single-organisation synthetic demo; no public self-registration by default. Easy recruiter access can use short-lived, constrained demo credentials or controlled sessions. Role changes cannot be performed by the untrusted client.
- Protect reads **and** writes: investigation start/read, approval, asset lookups, usage metrics, and integration endpoints. Record ownership and role checks belong in FastAPI data-access layer/service checks, not only frontend routing.
- For write requests consider CSRF, session fixation, expiry, replay and rate limits; exact provider/session design needs M2 sign-off.

### Agent and approval

- Reuse existing LangGraph/typed tools and API schemas; changes to requests/responses must be versioned/tested and coordinated with UI.
- Agent model/tool calls use server-only provider credentials. An investigation is associated with immutable verified principal and scope.
- **Approval authorization** must use verified Supervisor identity, not the `decided_by` free-text assertion. Keep decision reason, time, immutable audit fields, version and idempotency.
- Concurrent decisions: exactly one authoritative transition; duplicates should return a consistent replay result or explicit conflict according to documented contract. Competing decisions must not both succeed.
- Persist/reconcile states spanning approval SQL transaction, LangGraph checkpoint resume and final run status. Define recovery for crash between stages, stale threads, repeated requests and replica replacement.
- Replace hosted ephemeral/SQLite checkpoint dependency with durable PostgreSQL checkpointer **after** migration/restart tests; isolated SQLite tests may remain. Treat call-supplied `thread_id` collisions carefully (identity binding/uniqueness).

### Data and secrets

- PostgreSQL application data + pgvector retrieval stay authoritative for persisted industrial data. Use migrations via Alembic; no automatic re-seeding of existing mutable data on routine restart.
- Synthetic-only industrial records for public hosted demo. Minimize operator/technician personal fields; restrict queries/tools/results to user's scope. Do not send secrets or unnecessary personally identifying fields to LLM provider.
- Apply redaction to exceptions, logs, prompt metadata, usage traces and errors; do not expose raw internal exception strings to unauthorised clients.
- Set configurable retention and controlled cleanup for runs, tool payloads, logs, checkpoints and demo records. Protect backup access and document separate backup retention; do not silently delete legally/audit-relevant approval history.
- Keep the M2 30-day investigation access limit. Defer physical SQL, log and checkpoint cleanup until M3 persistence is stable, then implement and verify scheduled cleanup before M7 public release. Exclude approval audit history from routine cleanup.
- Use a controlled maintainer process for hosted account recovery. Disable public registration and unrestricted password resets. Verify identity before resetting Supervisor MFA. Securely handle any recovery codes and enforce single use. Test hosted recovery before M7 public release.
- Keep all provider keys, DB passwords and integration secrets on server-side environment/secret stores; no `.env` in git or generated handover.

## 4. AI reliability, observability and budgets

- Preserve schema-validated diagnosis, evidence allowlist, exact reference matching, multi-source coverage and abstention. Citation identity checks do **not** prove every narrative claim; evaluate semantic support separately.
- Preserve four-tool scope and bounded iteration loop. Add controlled prompt versioning, adversarial/prompt injection tests and quality comparisons without inventing new agent roles unnecessarily.
- Record real provider usage where available; show `unknown` for missing metadata rather than false $0. Cost estimates require provider/model-specific, dated rate tables and uncertainty handling.
- Enforce practical per-invocation output caps, pre-call token estimates/budgets, per-user/run quotas, request deadline, rate limiting and **aggregate hosted demo spend cap**. Reservations/atomic counters may be needed for concurrent users; specify in M5.
- Optimization must preserve evidence traceability; measure before/after on equivalent cases. Return safe limit-reached responses without approving work orders or bypassing grounding.
- Show a friendly notice inside live AI dashboard, e.g. “This live AI demo has a limited usage allowance to keep the experience available to everyone.” Provide remaining-allowance indicator if supported by true server-side counters.

## 5. Integrations

- Existing n8n/Telegram and MCP use maintenance-history/temperature lookups. Preserve their **read-only** nature; do not silently give them Supervisor powers or use user cookies/credentials.
- Once endpoints require auth, decide separate machine/service identity and minimally scoped permissions. Rotate/secure integration tokens and test unauthorized and authorized access. No Telegram/personal webhooks during routine development without permission.
- If live integrations are costly/unreliable for public release, document them as optional demos; do not let their absence break the guided visitor path.

## 6. Deployment and operational boundaries

- Three isolated environments: **original V1/integration** (protected), **local V2 development/test**, and **hosted V2 demonstration** (separate DB, secrets, logs, state, hostname).
- M1 fix: local Compose project/resource names, DB volume, runtime volume, ports and image tag must not collide with original Compose's `maintenance-copilot` naming. Plan before running containers.
- Normal app startup should not attempt seeding/indexing/migration that can reject mutable data or perform unplanned schema writes; distinguish bootstrap/admin jobs from readiness.
- Distinguish liveness (`/health`) from readiness (DB/checkpointer critical dependencies); avoid paid model calls in basic health checks.
- CI uses deterministic lint, unit, FastAPI/UI and isolated PostgreSQL tests; later add Next.js typecheck, lint/build, auth/security E2E, migration and container smoke.
- Public frontend hosting: **Vercel is shortlisted**, not committed; verify current plan terms and website use. Backend and PostgreSQL/pgvector capacity, cold-start behavior and cost must be evaluated independently. Deployment should support HTTPS, rollback, secrets, monitoring and synthetic-only fixtures.

## 7. Open architectural gates

Before M2: auth library/provider, verified identity format, token verification, server-to-server trust, machine identity for integrations, demo account distribution and CSRF strategy.  
Before M3: PostgreSQL checkpoint implementation compatibility, single authoritative approval record, atomic transitions, reconciliation algorithm and rollback/migration path.  
Before M4: exact guided demo cases/UX and API contract additions, public vs authenticated path separation.  
Before M5: provider/model, pricing source, hard/soft limits, usage reservation strategy and alert semantics.  
Before M6: benchmark dataset/target metrics and live-model opt-in budget.  
Before M7: hosting vendors, fees/terms, minimum uptime, DB backup policy, staging and release procedures.

No open gate may be silently decided by a coding agent when it materially affects cost, access, safety or deployment architecture.
