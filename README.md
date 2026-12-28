# Maintenance Copilot V2

**Evidence-grounded AI for industrial maintenance, with traceable investigations and human-approved work orders.**

Maintenance Copilot V2 is a full-stack AI engineering project that combines asset records, maintenance history, sensor observations, and engineering-document retrieval. A bounded LangGraph workflow evaluates the available evidence, produces a referenced assessment or abstains, and proposes an application-level work order only when its grounding checks permit it. A separate, authenticated Supervisor decision controls the approval workflow.

**[Full Application Showcase](https://jextra-maintenance-demo.pages.dev/full-application)** · **[Interactive P-101 Replay](https://jextra-maintenance-demo.pages.dev/demo)** · **[Recorded Application Walkthrough](https://jextra-maintenance-demo.pages.dev/full-application/maintenance-copilot-v2-full-application-walkthrough.mp4)** · **[Recruiter Demo Guide](docs/demo-guide.md)**

> The full application was validated in an isolated local HTTPS rehearsal using synthetic data and scripted AI. The public Cloudflare Pages website presents a static showcase with a browser-based synthetic replay, genuine application screenshots, and a walkthrough recording. Protected application access is demonstrated in the local rehearsal.

![Real local application: P-101 diagnosis and evidence](frontend/public/full-application/04-p101-diagnosis-evidence.png)

## Why this project exists

A maintenance recommendation should not rely on a convincing LLM response alone. It should be grounded in relevant asset evidence, show missing information, respect user permissions, and preserve an auditable human decision. V2 implements these requirements across the investigation workflow, APIs, database, and user interface.

## AI Engineering — investigation, grounding, and evaluation

| Capability | Engineering implementation |
|---|---|
| **Agent orchestration** | LangGraph state machine with bounded model/tool iterations, typed tool interfaces, controlled proposal routing, and interruption/resumption. |
| **Multi-source investigation** | Read-only tools gather asset context, maintenance history, sensor analysis, and engineering guidance for the target asset. |
| **Document RAG** | Pinned `all-MiniLM-L6-v2` embeddings with SentenceTransformer and optional ONNX backends, plus PostgreSQL `pgvector` retrieval for engineering documents. |
| **Grounding and abstention** | Evidence coverage, asset scope, citation/reference checks, and insufficient-evidence paths constrain diagnosis and work-order proposals. |
| **Model usage safeguards** | Attempt-level usage accounting, explicit unknown/partial usage states, and durable inference-budget reservations. These controls do not imply that every provider was live-validated. |
| **AI evaluation** | Deterministic offline scenario tests for normal, degraded, apparently conflicting, missing-evidence, and adversarial inputs. See [M6 evaluation evidence](reports/evaluation/m6/cross-path-safety-scripted-offline-v1/README.md). |

The central design choice is **evidence before action**: a diagnosis may be grounded, uncertain, or insufficiently supported. Grounding and validation rules gate proposal creation.

## Software Engineering — the system around the AI

| Area | Technology and implemented responsibility |
|---|---|
| **Frontend** | Next.js, React, TypeScript, and Tailwind CSS; public presentation, synthetic replay, protected investigation workspace, run history, and role-aware UI. |
| **Backend and APIs** | Python, FastAPI, Pydantic, and structured REST contracts; server-side investigation, identity, authorization, and approval enforcement. |
| **Authentication and security** | Better Auth sessions, server-issued Ed25519 JWTs, independent FastAPI verification, Operator/Supervisor role checks, investigation ownership rules, and TOTP for privileged approvals. |
| **Data and migrations** | PostgreSQL, pgvector, SQLAlchemy, Psycopg, and Alembic for application records, retrieval, identity/approval data, and schema evolution. |
| **Reliable human approval** | Application-level decisions committed to SQL, idempotency checks, durable resume jobs, PostgreSQL-backed LangGraph checkpoints, and reconciliation that distinguishes *decision recorded* from *workflow completed*. |
| **Quality and infrastructure** | pytest, frontend Node tests, TypeScript checks, Ruff, Docker/Compose, isolated PostgreSQL tests, GitHub Actions, and a scoped static export pipeline. |

The **backend** enforces identity, role, and record scope independently of the interface. A public replay decision is only a browser simulation; a privileged local approval requires an eligible authenticated Supervisor. The recruiter-facing Supervisor Demo is read-only and distinct from the authorized Supervisor workflow.

## End-to-end maintenance workflow

1. **Investigate:** An authenticated Operator starts a synthetic asset question (for example, rising vibration on pump P-101).
2. **Gather evidence:** LangGraph calls bounded asset, history, sensor, and engineering-reference tools.
3. **Evaluate grounding:** The application applies asset-scope, evidence-coverage, citation, and grounding checks. Semantic diagnosis quality still requires qualified review. Missing support can result in abstention.
4. **Propose controlled work:** A supported assessment may create a persisted application-level inspection proposal, not a command to physical equipment.
5. **Require human authority:** An eligible Supervisor verifies their identity and TOTP before approving or rejecting the proposed work.
6. **Recover reliably:** The recorded SQL decision and checkpoint reconciliation have separately visible states, so a pending resume is not misrepresented as completion.

The local walkthrough demonstrates the Operator investigation and a read-only Supervisor Demo. Its **privileged Supervisor decision is a separate authorized investigation**, not a claim that the recruiter demo account approved the Operator's proposal.

## System architecture

```mermaid
flowchart TB
  subgraph LOCAL["Locally validated full application"]
    UI["Next.js / React workspace"] --> AUTH["Better Auth sessions + JWT"]
    AUTH --> API["FastAPI identity and RBAC"]
    API --> GRAPH["LangGraph investigation"]
    GRAPH --> TOOLS["Asset / history / sensor / document tools"]
    TOOLS --> STORE[("PostgreSQL + pgvector")]
    GRAPH --> GATE["Evidence grounding + proposal gate"]
    GATE --> APPROVAL["Supervisor TOTP + durable approval"]
    APPROVAL --> STORE
    APPROVAL --> CHECKPOINT[("PostgreSQL checkpoints")]
  end
  subgraph PUBLIC["Cloudflare Pages — static public showcase"]
    SHOWCASE["Next.js static output"] --> REPLAY["Synthetic P-101 replay"]
    SHOWCASE --> MEDIA["Genuine screenshots + recorded video"]
  end
```

The public showcase has **no runtime connection** to the locally hosted authentication/API/database boundary.

## V1 → V2 engineering evolution

| Earlier project stage | V2 engineering progression |
|---|---|
| Streamlit-led maintenance dashboard | Next.js frontend with a protected, role-aware workspace and separate public replay. |
| Earlier application-level human review | Backend-authorized Operator/Supervisor access, MFA-gated decisions, and replay safeguards. |
| Local SQLite graph checkpoints | PostgreSQL-backed checkpoints and durable approval reconciliation for V2 workflows. |
| Initial grounding and retrieval demonstrations | Expanded deterministic evaluation, usage accounting, scoped run history, and failure-path handling. |
| Historical Azure-hosted application evidence | A safe public Cloudflare showcase alongside a separately validated local full application. |

This is an evolution of the original project. Historical Azure, Streamlit, Telegram/n8n, and MCP demonstrations remain documented; they should not be mistaken for publicly live V2 services.

## Verification and engineering evidence

| Evidence | Verified scope | Important boundary |
|---|---|---|
| **GitHub Actions: 4/4 jobs passed** | [Validated commit `8a04618`](https://github.com/Ikhwanfauz/agentic-genai-maintenance-copilot/actions/runs/52336683151): frontend/public export, Python quality, PostgreSQL integration, Docker API smoke. | Automated checks of the cited commit, not production deployment. |
| **Frontend: 53 tests passed** | Frontend job on the cited CI run, alongside TypeScript and ordinary Next.js builds. | Does not by itself exercise every browser or hosted workflow. |
| **M6: 63/63 scripted attempts passed** | 21 synthetic scenarios repeated three times, including 33 expected-abstention checks. | Not a measurement of real-world diagnosis accuracy or provider latency. |
| **Local HTTPS rehearsal** | Authentication, production graph with scripted AI, persisted proposals, scoped views, authorized Supervisor decisions, and durable reconciliation. | Synthetic data and controlled local accounts; not a public production backend. |
| **Public artifact verification** | Three public routes, seven media assets, integrity/allowlist checks, and negative security checks in the static build pipeline. | Verifies a candidate artifact, not the exact deployed source commit. |

GitHub currently defaults to `upgrade/v2`. The [CI workflow](.github/workflows/ci.yml) runs on pushes to `main` and `upgrade/v2`, and pull requests targeting either branch. The cited successful run #35 applies to commit `8a04618`. Later changes require their own verification.

Supporting references: [Architecture](ARCHITECTURE.md) · [Frontend architecture](docs/m4-frontend-plan.md) · [Approval reliability](docs/m3-approval-reliability.md) · [Usage/budget safeguards](docs/m5-usage-budget-plan.md) · [Test plan](TEST_PLAN.md) · [Offline rehearsal runbook](ops/recruiter-offline/README.md).

## Public website — source, build, and deployment

The public presentation is built from the same repository's [Next.js pages](frontend/app), [React components](frontend/components), [Tailwind/CSS](frontend/app/globals.css), [recorded replay fixtures](frontend/lib/replay.ts), and [full-application page](frontend/app/full-application/page.tsx). Six genuine local screenshots and a walkthrough MP4 are tracked in [frontend/public/full-application](frontend/public/full-application).

The [public export builder](frontend/scripts/build-public.mjs) copies only reviewed public inputs and media into an isolated build directory. The [artifact checker](frontend/scripts/check-public-artifact.mjs) validates the expected three routes (`/`, `/demo`, `/full-application`), approved assets, absence of private routes/modules and sensitive markers, compiler inputs, and a SHA-256 file inventory. The approved static `out/` directory was deployed using **manual Cloudflare Pages Direct Upload**, not an automatic GitHub-to-Cloudflare pipeline.

From `frontend/`, use the existing public build and verification commands:

```powershell
npm run build:public -- --self-test
npm run check:public -- '<verified build directory>'
npm run check:public -- '<verified build directory>' --preview
```

Use the directory printed by the build. Retain its matching `public-inventory.json` separately and publish only that candidate's `out/` after owner review. Windows and Linux require different generated segment filenames, which the checker validates explicitly. Separate builds can produce different generated identifiers, so keep each candidate and its own inventory together.

The existing public website is live. **The exact deployed artifact-to-source-commit provenance has not been independently established.** Do not infer that a passing later commit was redeployed. See [demo guide and release steps](docs/demo-guide.md) and the [export checker](frontend/scripts/check-public-artifact.mjs).

## Run locally and explore the code

For the public replay (no backend or model credentials required), with Node.js and the frontend dependencies installed:

```powershell
cd frontend
npm ci --ignore-scripts --no-audit --no-fund
npm run dev -- --port 13140
```

Open the [local P-101 replay](http://127.0.0.1:13140/demo). If the port is occupied, choose another free loopback port. The browser's simulated approval does not change any database record.

The **full authenticated application** requires isolated local database/services, approved synthetic accounts, migrations, and private configuration. Follow the [PostgreSQL/Compose runbook](docs/postgresql-pgvector.md#v2-local-bootstrap-and-restart), [authentication guide](docs/m2-authentication.md), and [approval guide](docs/m3-approval-reliability.md); do not use the public replay as proof that protected endpoints are hosted.

## Integrations and project history

The earlier MCP server supplies structured maintenance lookups through FastAPI. Telegram/n8n demonstrations cover maintenance-history queries and sensor notifications. These demonstrate integration work with their own documented setup and evidence. The public showcase operates independently of those services. See the [integration guide](docs/integrations.md), [development history](docs/development-history.md), and [handover evidence](HANDOVER.md).

## Limitations and historical integrations

- All industrial records and presented evidence are **synthetic**. The system does not control machinery, modify PLCs, or perform physical maintenance.
- The local V2 interactive experience was verified in a controlled rehearsal with scripted AI. Public authenticated access, industrial field validation, and live-model quality/accuracy remain unverified.
- Groq integration and its Stage A pilot have **offline preparation/testing evidence** only; live provider requests require separate approval and verification. Model usage and monetary cost remain explicitly unknown when reliable provider measurements are unavailable.
- Earlier Azure-hosted screenshots, Streamlit, Telegram/n8n notifications, and MCP lookup demonstrations belong to earlier project stages. Current V2 protections for privileged investigation and approval routes are documented separately from the historical integration setup. Read [development history](docs/development-history.md) and [historical integrations](docs/integrations.md).

This project demonstrates **AI application engineering plus software engineering safeguards**: grounded reasoning, human oversight, scoped access, durable state, testable failure modes, and a safe public presentation.
