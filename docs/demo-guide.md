# Maintenance Copilot V2 — Recruiter demo guide

Maintenance Copilot helps a team evaluate an equipment issue from sensor trends, service history, and engineering guidance. This local walkthrough follows a recorded synthetic investigation of a centrifugal pump. It does not invoke a live model.

## Open the public replay

With the frontend dependencies already installed, run from the repository root:

```powershell
Set-Location frontend
npm run dev -- --port 13140
```

Open [P-101 investigation case file](http://127.0.0.1:13140/demo). You can also follow **Open public demo** from the [landing page](http://127.0.0.1:13140/). If the port is in use, select a free loopback port and use that in the URL. The replay needs no account, backend service, database, or model credentials. **Invite-only sign-in** opens a separate protected workspace and is optional for this walkthrough.

## Two-minute walkthrough

1. **0:00–0:20 · Start with Grounded proposal.** P-101 has rising vibration. The question is whether the available evidence warrants a controlled inspection.
2. **0:20–0:50 · Open Evidence.** Expand the sensor analysis and engineering guidance. The vibration trend shows why the issue deserves attention. The references explain why alignment is worth checking. Each card shows its provenance and exact reference.
3. **0:50–1:15 · Read Assessment and limits.** The case supports inspecting P-101 coupling alignment. The evidence leaves the root cause uncertain and does not establish a failed bearing.
4. **1:15–1:40 · Explore Proposed work and decision.** Simulate an approval or rejection. A human reviews the work-order proposal before a decision. In this replay, the selection stays in the browser and no application work order or physical action occurs.
5. **1:40–2:00 · Switch to Insufficient evidence.** The second case has no relevant engineering reference. Follow the assessment to see why the copilot abstains and proposes no work order.

The times are a suggested pace. Both cases support keyboard navigation, expandable evidence, and a replay reset.

## What the walkthrough demonstrates

- **Evidence-grounded decisions.** LangGraph coordinates the investigation tools. FastAPI applies the workflow and grounding rules. PostgreSQL and pgvector support evidence retrieval. [V2 architecture](../ARCHITECTURE.md)
- **Human review and durable state.** In the separate invite-only workspace, Better Auth and FastAPI enforce identity and roles. Eligible Supervisor decisions require TOTP and use durable PostgreSQL reconciliation. [Authentication](m2-authentication.md) · [Approval reliability](m3-approval-reliability.md)
- **Reproducible checks.** The cases use committed synthetic fixtures. The evaluation report covers scripted behavior and safety checks. [Frontend evidence](m4-frontend-plan.md) · [M6 scripted benchmark](../reports/evaluation/m6/cross-path-safety-scripted-offline-v1/README.md)

## Limits

The recorded cases demonstrate how evidence, uncertainty, and human review are presented. They do not validate a diagnosis on real equipment, measure live model performance, or demonstrate public hosting. The protected workspace and live provider execution have separate access, spending, and release gates. [Handover and verification record](../HANDOVER.md)
