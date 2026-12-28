# Maintenance Copilot V2

An evidence-grounded AI investigation assistant for industrial maintenance. It brings asset context, service history, sensor analysis, and engineering references together so a maintenance team can decide whether a proposed inspection is justified.

## Explore the demo

**[Explore the full application showcase](https://jextra-maintenance-demo.pages.dev/full-application)** for genuine application screenshots and the recorded walkthrough. The [Cloudflare Pages homepage](https://jextra-maintenance-demo.pages.dev/) introduces the project.

Open the [public P-101 case replay](https://jextra-maintenance-demo.pages.dev/demo). It runs in your browser and requires no account. The [recruiter demo guide](docs/demo-guide.md) gives a two-minute walkthrough.

To run the same replay from a local checkout with the frontend dependencies already installed, run from the repository root:

```powershell
Set-Location frontend
npm run dev -- --port 13140
```

Open the [local P-101 replay](http://127.0.0.1:13140/demo). If the port is occupied, choose another free loopback port and update the URL. The demo is a **recorded synthetic replay**. It needs no FastAPI, PostgreSQL, model credentials, or live inference. Its approve and reject buttons simulate a review in the browser without creating work orders or operating equipment.

The first P-101 case shows evidence that supports a controlled coupling-alignment inspection while leaving the root cause uncertain. The second uses the same asset to show why the copilot abstains when it lacks relevant engineering guidance.

The public site serves static pages, screenshots, video, and a browser-based synthetic replay. The operational application was validated separately in an isolated local HTTPS rehearsal using synthetic data and scripted AI. That journey exercised real sign-in, investigation creation through the production graph, persisted proposals, and authorized Supervisor decisions with durable reconciliation. Recruiter Supervisor Demo is read-only. The recorded privileged Supervisor approval belongs to a separate authorized investigation.

![P-101 diagnosis and evidence in the actual application](frontend/public/full-application/04-p101-diagnosis-evidence.png)

[Watch the application walkthrough](https://jextra-maintenance-demo.pages.dev/full-application/maintenance-copilot-v2-full-application-walkthrough.mp4) or browse the [showcase source](frontend/app/full-application/page.tsx).

## What V2 implements

| Component | Role |
|---|---|
| Next.js, React, and TypeScript | Primary interface. Public landing and replay, plus an invite-only investigation workspace. |
| Better Auth and FastAPI | Server-side session handling and independently verified API identity. Operators access their scoped investigations. Eligible Supervisors review and decide on proposed work using TOTP. |
| LangGraph and typed tools | Bounded investigations that gather asset data, maintenance history, sensor analysis, and engineering references. Grounding checks gate work-order proposals. |
| PostgreSQL and pgvector | Application records and document retrieval. PostgreSQL-backed LangGraph checkpoints support durable approval recovery. |
| Usage and evaluation | Owner-only usage views, durable inference reservations, and repeatable scripted evaluation. |

The engineering work includes bounded tool orchestration, citation and grounding validation, evidence-based abstention, account/session isolation, backend ownership checks, single-use TOTP protection, idempotent SQL decisions, and checkpoint-backed reconciliation after interruptions. A recorded decision and pending reconciliation are represented separately in the workspace.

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
npm run typecheck -- --incremental false
npm run build -- --webpack
```

For the authenticated application, follow the linked runbooks for database identity checks, migrations, protected local configuration, and synthetic account provisioning. The [local offline rehearsal runbook](ops/recruiter-offline/README.md) describes the isolated combined runtime and HTTPS ingress. This setup requires separately prepared resources and private local secrets.

## Public showcase source and release process

The [Next.js pages](frontend/app), [shared components](frontend/components), and [Tailwind/CSS styles](frontend/app/globals.css) provide the public presentation and authenticated workspace. Six genuine screenshots and the walkthrough MP4 are committed under [showcase media](frontend/public/full-application).

From `frontend/`, build and verify the isolated static candidate:

```powershell
npm run build:public -- --self-test
npm run check:public -- '<verified build directory>'
npm run check:public -- '<verified build directory>' --preview
```

The [export builder](frontend/scripts/build-public.mjs) copies explicitly approved public sources and media into a temporary build. The [artifact checker](frontend/scripts/check-public-artifact.mjs) verifies routes, compiler inputs, private-data exclusions, and a SHA-256 inventory. The candidate exposes `/`, `/demo`, and `/full-application`. Retain its matching `public-inventory.json` separately and publish only that candidate's `out/` through the existing manual Cloudflare Pages Direct Upload process after owner approval. The [demo guide](docs/demo-guide.md) explains preview, integrity checks, and release boundaries. The deployed site's exact source commit has not been independently established.

## Repository and validation evidence

- [V2 architecture](ARCHITECTURE.md) and [test plan](TEST_PLAN.md)
- [Frontend architecture and verification](docs/m4-frontend-plan.md)
- [Usage accounting and budget safeguards](docs/m5-usage-budget-plan.md)
- [M6 scripted-offline benchmark](reports/evaluation/m6/cross-path-safety-scripted-offline-v1/README.md). Its 63 attempts across 21 scenarios used scripted inputs and measured deterministic behavior. Live model accuracy and provider latency were outside its scope.
- [CI workflow](.github/workflows/ci.yml). It covers frontend tests, TypeScript, ordinary and public-export builds, Python quality, isolated PostgreSQL/pgvector tests, and an API container smoke test. Its current branch filters run on pushes to `main` and pull requests targeting `main`. Passing evidence applies to the tested commit. It does not establish verification of later local commits.
- [Handover](HANDOVER.md) and [deployment planning](docs/m7-deployment-plan.md) for scope, evidence, and release gates.

## Current limits and project history

The evidence and industrial records are synthetic. The protected app records an application-level work-order decision. It does not control machinery or perform maintenance. The authenticated interactive workflow was verified in a local rehearsal. Public access to that workflow is deferred. Groq integration and the Stage A pilot have offline evidence. Live Groq execution requires separate approval and verification.

Streamlit, SQLite checkpoints, Azure-hosted screenshots, and the Telegram, n8n, and MCP demonstrations document earlier stages. The current recruiter path is Next.js. For the original screenshots, integrations, and deployment evidence, see the [development history](docs/development-history.md) and [historical integrations](docs/integrations.md).

The earlier MCP server exposes structured maintenance lookups, while Telegram/n8n demonstrate maintenance-history queries and sensor notifications through FastAPI. Those integration demonstrations have their own documented setup and evidence. The current public export runs independently of those services. Scripted local validation and M6 evaluation establish reproducible software behavior using synthetic inputs. Live-provider quality, production deployment, and industrial field validation remain separate verification work.
