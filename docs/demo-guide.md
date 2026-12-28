# Maintenance Copilot V2 — Recruiter demo guide

Maintenance Copilot helps a team evaluate an equipment issue from sensor trends, service history, and engineering guidance. This walkthrough follows recorded, deterministic cases using synthetic centrifugal-pump data. It does not invoke a live model or connect to industrial equipment.

## Open the public replay

Open the [P-101 investigation case file](https://jextra-maintenance-demo.pages.dev/demo) or select **Open public demo** from the [landing page](https://jextra-maintenance-demo.pages.dev/). No account is required.

The [Full Application showcase](https://jextra-maintenance-demo.pages.dev/full-application) includes genuine screenshots and a recorded local walkthrough. Its Operator and read-only Supervisor Demo views use recruiter access. The authorized Supervisor approval shown uses a separate account and investigation record. The public website serves this presentation and replay; interactive authenticated application access is arranged separately with the maintainer.

## Run the replay locally

With the frontend dependencies already installed, run from the repository root:

```powershell
Set-Location frontend
npm run dev -- --port 13140
```

Open the [local P-101 case file](http://127.0.0.1:13140/demo). If the port is in use, select a free loopback port and update the URL. The replay needs no backend service, database, or model credentials. **Invite-only sign-in** in the full local frontend opens the separate protected workspace.

## Verify the public-only release candidate

From `frontend/`, using the installed, lockfile-matched dependencies:

```powershell
npm run build:public -- --self-test
npm run check:public -- '<verified build directory>'
npm run check:public -- '<verified build directory>' --preview
```

Replace the placeholder with the directory printed by the build. Open the printed loopback preview URL. The preview serves `/`, `/demo`, `/full-application`, and the verified static assets. Absent routes, including `/login`, `/dashboard`, `/demo-experience`, and `/api`, return 404. Requests that could write data return 405. Use Ctrl+C to stop the preview.

Only the verified directory's `out/` is the static artifact. Retain the source commit and `public-inventory.json` separately. The inventory records each output file's size and SHA-256, plus a checksum of the inventory. Keep `.next`, compiler diagnostics, and the temporary sources outside the artifact. The artifact has no protected workspace or live inference. The ordinary frontend build and invite-only workspace use their existing commands and routes.

Verify checksums against the inventory from the same build. In repeated Windows builds, Next.js kept the same build ID but emitted different module IDs in two Webpack chunks, changing their hashes and the replay files that reference them. Byte-for-byte reproducibility across separate builds is still open.

If a check fails, discard only the identified temporary build and rebuild from the last accepted commit. Do not serve a rejected output. Treat a newly generated export as a local release candidate. Publishing it or replacing the existing Cloudflare deployment requires separate CEO approval.

### Approved public media

The seven referenced media files are committed in `frontend/public/full-application/` and explicitly listed by the [artifact checker](../frontend/scripts/check-public-artifact.mjs). Their public paths start with `/full-application/`.

| File | Content |
|---|---|
| [02-choose-demo-experience.png](../frontend/public/full-application/02-choose-demo-experience.png) | Operator and Supervisor Demo selection |
| [04-p101-diagnosis-evidence.png](../frontend/public/full-application/04-p101-diagnosis-evidence.png) | Diagnosis and supporting evidence |
| [05-p101-assessment-proposal.png](../frontend/public/full-application/05-p101-assessment-proposal.png) | Assessment and proposed work |
| [07-supervisor-demo-contact-maintainer.png](../frontend/public/full-application/07-supervisor-demo-contact-maintainer.png) | Read-only review and protected decision guidance |
| [10-approved-reconciliation-complete.png](../frontend/public/full-application/10-approved-reconciliation-complete.png) | Authorized approval and completed reconciliation |
| [11-authorized-supervisor-decision-form.png](../frontend/public/full-application/11-authorized-supervisor-decision-form.png) | Authorized decision form |
| [maintenance-copilot-v2-full-application-walkthrough.mp4](../frontend/public/full-application/maintenance-copilot-v2-full-application-walkthrough.mp4) | Recorded local application walkthrough |

### Manual Cloudflare Pages Direct Upload

After owner approval, verify the chosen build directory again with `npm run check:public`. In the existing Cloudflare Pages project's dashboard, create a Direct Upload deployment and upload the contents of that verified candidate's `out/` directory. Use the project's root for `index.html`, `demo.html`, `full-application.html`, `_next/`, and approved media. Keep the inventory, temporary source, secrets, and compiler diagnostics outside the uploaded artifact. Follow the [Cloudflare dashboard upload instructions](https://developers.cloudflare.com/pages/get-started/direct-upload/).

Retain the exact artifact and its matching SHA-256 inventory as release evidence. Verify the three public routes, referenced images, video playback, and protected-route exclusions after an approved upload. Record the deployment identifier and candidate inventory together. A matching source commit for the currently deployed site has not been independently verified. Avoid combining outputs from separate builds, whose generated identifiers can differ.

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

The recorded cases demonstrate how evidence, uncertainty, and human review are presented. They do not validate a diagnosis on real equipment or measure live model performance. [Handover and verification record](../HANDOVER.md)

The Cloudflare replay is the public deliverable. The authenticated interactive workflow passed a local HTTPS rehearsal with deterministic scripted inputs and a read-only recruiter Supervisor view. Public interactive access is deferred because RM0 Funnel eligibility for this use was not established and the verified ingress accepts only a loopback origin. The replay remains available independently of the local rehearsal host. [Local rehearsal runbook](../ops/recruiter-offline/README.md)
