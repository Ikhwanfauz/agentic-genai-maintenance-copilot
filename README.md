# Maintenance Copilot V2

An evidence-grounded AI investigation assistant for industrial maintenance. It brings asset context, service history, sensor analysis, and engineering references together so a maintenance team can decide whether a proposed inspection is justified.

## Try the two-minute demo

Start with the [recruiter demo guide](docs/demo-guide.md). On a local checkout with the frontend dependencies already installed, run from the repository root:

```powershell
Set-Location frontend
npm run dev -- --port 13140
```

Open the [public P-101 demo](http://127.0.0.1:13140/demo) or the [landing page](http://127.0.0.1:13140/). If the port is occupied, choose another free loopback port and update the URL. The demo is a **recorded synthetic replay**. It needs no sign-in, FastAPI, PostgreSQL, model credentials, or live inference. Its approve and reject buttons simulate a review in the browser without creating work orders or operating equipment.

The first P-101 case shows evidence that supports a controlled coupling-alignment inspection while leaving the root cause uncertain. The second uses the same asset to show why the copilot abstains when it lacks relevant engineering guidance.

## What V2 implements

| Component | Role |
|---|---|
| Next.js, React, and TypeScript | Primary interface. Public landing and replay, plus an invite-only investigation workspace. |
| Better Auth and FastAPI | Server-side session handling and independently verified API identity. Operators access their scoped investigations. Eligible Supervisors review and decide on proposed work using TOTP. |
| LangGraph and typed tools | Bounded investigations that gather asset data, maintenance history, sensor analysis, and engineering references. Grounding checks gate work-order proposals. |
| PostgreSQL and pgvector | Application records and document retrieval. PostgreSQL-backed LangGraph checkpoints support durable approval recovery. |
| Usage and evaluation | Owner-only usage views, durable inference reservations, and repeatable scripted evaluation. |

```mermaid
flowchart LR
    Visitor --> Replay[Next.js public replay]
    Fixtures[Recorded synthetic fixtures] --> Replay
    Operator[Invited Operator or Supervisor] --> Workspace[Next.js workspace and Better Auth]
    Workspace -->|Server-side identity| API[FastAPI]
    API --> Graph[LangGraph investigation]
    Graph --> Tools[Asset, history, sensor and document tools]
    Tools --> Store[PostgreSQL and pgvector]
    Graph --> Decisions[Work-order proposal and human decision]
    Decisions --> Store
    Graph --> Checkpoints[PostgreSQL checkpoints]
```

## Setup and verification

The replay is the quickest local entry point. For separately authorized authenticated work, use the [V2 PostgreSQL and Compose runbook](docs/postgresql-pgvector.md#v2-local-bootstrap-and-restart), [authentication guide](docs/m2-authentication.md), and [approval reliability guide](docs/m3-approval-reliability.md). Use isolated V2 resources and authorized accounts. The replay needs none of that setup.

With development dependencies installed, the frontend checks run from `frontend/`:

```powershell
npm test
npm run typecheck
npm run build
```

- [V2 architecture](ARCHITECTURE.md) and [test plan](TEST_PLAN.md)
- [Frontend architecture and verification](docs/m4-frontend-plan.md)
- [Usage accounting and budget safeguards](docs/m5-usage-budget-plan.md)
- [M6 scripted-offline benchmark](reports/evaluation/m6/cross-path-safety-scripted-offline-v1/README.md). Its 63 attempts across 21 scenarios used scripted inputs and measured deterministic behavior. Live model accuracy and provider latency were outside its scope.
- [CI workflow](.github/workflows/ci.yml). It covers Python quality, isolated PostgreSQL and pgvector tests, and an API container smoke test. Frontend checks are currently run separately.
- [Handover](HANDOVER.md) and [deployment planning](docs/m7-deployment-plan.md) for scope, evidence, and release gates.

## Current limits and project history

The evidence and industrial records are synthetic. The protected app records an application-level work-order decision. It does not control machinery or perform maintenance. Groq integration and the Stage A pilot have offline evidence. Live Groq execution and public V2 deployment require separate approval and verification.

Streamlit, SQLite checkpoints, Azure-hosted screenshots, and the Telegram, n8n, and MCP demonstrations document earlier stages. The current recruiter path is Next.js. For the original screenshots, integrations, and deployment evidence, see the [development history](docs/development-history.md) and [historical integrations](docs/integrations.md).
