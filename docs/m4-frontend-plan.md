# M4A architecture and UX proposal

**Status:** Planning complete for owner review. M4B implementation requires explicit approval.

**Baseline:** Clean `upgrade/v2` at `5fcd3c5` at audit start. The owner confirmed M1–M3 sign-off and passing GitHub CI. The M4A audit was read-only before the planning edits.

## A. Scope and current-state audit

| Area | Verified in the repository | M4 implication |
| --- | --- | --- |
| Frontend | The App Router currently has a minimal sign-in, TOTP setup and sign-out page at `/`, a root layout, and the two auth/proxy catch-all routes. Next.js, React, TypeScript, Better Auth and the PostgreSQL adapter are present. Typecheck, Node tests and build scripts exist. | Move the sign-in experience to `/login` and keep its reviewed auth flow. Add a genuine landing page, static replay, protected routes, a design system and browser acceptance coverage. Tailwind is absent. |
| Authentication and authorization | The auth route allowlists sign-in, sign-out, MFA enrolment and verification, and JWKS. The proxy validates the session and exact Origin for writes, uses JWTs server-side and checks TOTP before signing an approval token. FastAPI independently verifies the token, active principal, role, ownership and access window. | Reuse the boundary. A browser session alone cannot establish an active application role. Provide a minimal server-verified identity lookup for the dashboard. Keep account recovery and registration off the public routes. |
| Investigations | `POST /agent/investigations` returns a run directly. `GET /agent/runs/{run_id}` returns the authorized run or a durable approval receipt. The protected asset endpoints expose only the latest temperature and most recent service for a supplied code. | Support starting a run and opening a known run. The repository has no run-list/history or dashboard-aggregate HTTP endpoint. There is no asset catalog endpoint, live progress stream or investigation-start idempotency key. |
| Evidence | `MaintenanceDiagnosis` includes evidence references with `source_type`, `source_id`, `summary` and `citation`, plus causes, qualitative confidence/rationale, actions, safety notes and an abstention reason where applicable. A persisted typed proposal and decision are available when applicable. | Show the evidence summaries already on the run. There is no supported full document/chunk endpoint, complete sensor series, per-run tool trace, claim-to-citation mapping beyond the returned result, or raw evidence download. Keep optional current asset lookups visually separate from run-time evidence. Render citation strings as reference text unless a local fixture has a vetted citation target. |
| Approvals | M3 persists a decision and its resume job atomically, then reconciles in a worker. The POST and GET models intentionally differ by response shape and state. | Show recorded decision, reconciliation and investigation outcome as separate facts. A decision changes an application record and never represents equipment operation. |

Audit sources include [the frontend manifest](../frontend/package.json), [the current sign-in page](../frontend/app/page.tsx), [the proxy allowlist](../frontend/lib/auth-boundary.ts), [FastAPI agent routes](../app/api/routes/agent.py), [run and approval types](../app/schemas/agent_api.py), [diagnosis and evidence types](../app/schemas/diagnosis.py), [asset lookup routes](../app/api/maintenance_lookup.py), [the M2 trust boundary](m2-authentication.md) and [the M3 approval contract](m3-approval-reliability.md).

M4 covers the three experiences below. The established Better Auth and PostgreSQL checkpoint decisions supersede older pre-M2 and pre-M3 planning language. Usage limits and cost analytics remain M5, evaluation and benchmark claims remain M6, and public hosting and recovery infrastructure remain M7. Streamlit stays disabled and its source is retained.

## B. Information architecture and navigation

| Route | Experience and primary action |
| --- | --- |
| `/` | Product overview with the hero “Evidence-Grounded Intelligence. Human-Approved Decisions.” Primary action **Try guided demo** opens the first replay in one click. Secondary action **Sign in** opens the invite-only flow. Explain the sequence from question and evidence to diagnosis or abstention, then to proposed work and human decision. Show a compact architecture diagram naming Next.js, Better Auth, FastAPI, LangGraph and PostgreSQL/pgvector. Use owner-confirmed repository or portfolio links when available. |
| `/demo` | Launch the default replay at its first step. Show a case selector and a keyboard-accessible stepper, with Back, Next, Restart and citation controls. Keep the badge **Synthetic replay** visible. A secondary **Sign in** link stays optional. |
| `/login` | A focused invite-only sign-in form. Switch to the authenticator step only when Better Auth requests it. Explain external maintainer contact if access is unavailable. Offer a return to the guided demo. |
| `/dashboard` | Protected workspace with a primary **New investigation** action for the Operator, and a scoped recent run list if approved. Use compact status labels, timestamps, a genuine empty state and an **Open run by reference** fallback. Supervisor navigation opens the same scoped workspace and reviewable runs. |
| `/dashboard/runs/[runId]` | Investigation detail with decision/reconciliation alert, evidence, conclusion and proposal. Supervisor decision controls appear only on an eligible run. Keep the same deep-link route for loading, refresh and recovery. No private data in public navigation or search metadata. |

Keep public navigation to Product, Guided demo and Sign in. In the workspace use Investigations and Sign out. Do not create a separate approval inbox or operational analytics screen in M4. “Dashboard” here is a working review surface, with status from actual records.

## C. Design system

- Use a light diagnostic workspace with white cards on an off-white canvas, graphite copy, restrained teal for actions, and a dark navy landing hero. Candidate tokens are canvas `#F4F7F8`, ink `#142631`, secondary ink `#405463`, hero `#0D202B` and action `#006B60`. Use semantic amber, red and green treatments with text and icons, and verify contrast for the actual combinations.
- Use a readable local system sans font stack with tabular numerals. Use a system monospace stack for citations, asset codes and run IDs only. Set a 16 px body baseline and reserve the larger type scale for product and page headings. Default to no externally loaded font or image. If an industrial photograph is later approved, ship it locally with an accurate caption and text alternative where meaningful.
- Keep content in ordered sections with a generous reading width. On wider screens the detail view pairs evidence with proposal and decision status. At narrow widths order status, diagnosis, evidence, then proposal and decision. Preserve the same reading and focus order. Use cards or a simple semantic list for recent runs, with no horizontal page overflow at 320 CSS pixels.
- Prefer reusable native buttons, links, forms and disclosures. Share typography, spacing, surfaces, status labels and empty/error components. Replay and real workflows may share rendering primitives while retaining separate state machines and actions.
- Target WCAG 2.2 AA. Provide visible focus, keyboard operation, labelled forms, accessible inline validation, status announcements for meaningful transitions, reduced motion, and text alternatives to any meaningful graphic. Avoid announcing each poll. Allow paste and password managers for email/password and TOTP. Test with keyboard, zoom and a screen reader. [W3C WCAG overview](https://www.w3.org/WAI/standards-guidelines/wcag/)

## D. Guided demo storyboard and fixtures

Use two curated P-101 cases from [the committed deterministic scenario catalog](../data/evaluation/v7_core.json). The catalog establishes expected outcomes. Public copy and any compact sensor excerpt are a reviewed synthetic presentation of those outcomes.

| Case | Steps and outcome |
| --- | --- |
| **Pump vibration review**, default. `v7.normal.p101-proposal-awaiting-approval` | Introduce the P-101 asset and rising vibration question. Reveal asset context, recent maintenance, vibration analysis and applicable engineering references. Selecting a citation reveals its labelled evidence item. Present coupling-related vibration as a likely contributor with uncertainty and a qualified inspection proposal. Then offer **Simulate approval** and **Simulate rejection**. Show the chosen simulated disposition and allow restart. |
| **Missing engineering guidance**. `v7.degraded.p101-empty-rag-results` | Show the available asset, maintenance and sensor evidence, followed by the engineering search returning no usable reference. Present **Insufficient evidence**, describe what is missing and suggest gathering an applicable reference. The flow ends without a proposal or simulated decision. |

Use a small, independently reviewed public fixture module containing a case slug, source scenario/version, asset and evidence entries, stable local citation identifiers, outcome, confidence/rationale and optional proposal. Copy public-safe summaries and author any additional presentation data as synthetic. Record provenance next to each field group. Avoid pulling material from a live run, private backup, raw tool record or generated reports. Verify that each citation resolves to an evidence entry and an abstention has no approval action. The only state changes are replay step and selected simulation in browser memory. Refresh resets the simulation. The route does not read or set session cookies or use backend requests, tracking, external assets or operational writes. Serve from the Next.js app using static public content. The browser fetches only its same-origin page and bundled assets. Test it with auth settings absent and the API, PostgreSQL and model provider stopped or unreachable.

## E. Authenticated journeys and application states

**Operator.** Sign in, see only permitted recent runs, enter a maintenance question and optionally an asset code, then explicitly start the investigation. Show an indeterminate submission state while the existing POST runs. On success open the server-issued run ID, review evidence and uncertainty, and see a pending proposal or an abstained/failed result. The run is in scope for its configured access window of 30 days by default, regardless of any browser selection. Operator sees the Supervisor decision as read-only.

**Supervisor.** Sign in with enrolled TOTP as required. The same workspace supports investigation creation and permitted organisation-level review. Open a run, inspect cited evidence and proposed work, choose approve/reject, enter a reason and supply a fresh TOTP code. Preserve the decision draft in component memory while it is relevant. Clear the code immediately after submission and clear the draft on completion, sign-out or leaving the run. Show the recorded decision and current reconciliation state from FastAPI. Use the same payload with a new proof only when an explicit retry is appropriate. Keep MFA enrolment behind an authenticated setup view or a controlled onboarding flow using existing endpoints. No public reset or recovery.

**States.** Provide conventional empty, loading and retry views. Use safe language for missing or out-of-scope runs, and clear protected data from the page on identity loss or access revocation. Preserve previously loaded evidence for the same run and session during a transient refresh error, with a visible stale indicator. On receipt-only GET after a reload, show the decision receipt and that run detail is temporarily unavailable. Never fabricate missing evidence. Provide a deliberate sign-out action, then navigate to a public route. A direct link after session expiry can return only to an allowlisted same-origin route after sign-in.

## F. Typed API contract and server-side authentication

Use dedicated typed request and view models based on the committed Pydantic schemas, with small runtime validators for external JSON and contract fixtures checked against backend OpenAPI. Avoid introducing a second auth client or exposing a generic proxy. Server-only modules may use the existing Better Auth session and a narrow server-side signing helper. Browser mutations continue through the same-origin allowlist, with cookies and Origin checks. Protected layouts and reads use fresh/no-store data. FastAPI remains authoritative for active role, account, ownership and eligibility. Test direct backend denial irrespective of UI visibility. Keep cookies HttpOnly, existing session and JWT lifetimes, fresh run-bound approval proof, and the existing TLS requirement for hosted use. Separate public static imports from auth and private modules. [Next.js server/client component boundary](https://nextjs.org/docs/app/getting-started/server-and-client-components)

| Contract | UI behavior |
| --- | --- |
| **Existing** POST `/agent/investigations` via `/api/backend/agent/investigations` | Send trimmed `user_query` (1–4,000 chars) and optional normalized `asset_code`. Leave `max_iterations` at the backend default of 6 unless a later requirement warrants a control. Send no owner or thread ID. On 201 use the returned run. The call is synchronous and can run up to the proxy timeout. On lost response, report an unknown result, check recent runs if available and never auto-resubmit a start. |
| **Existing** GET `/agent/runs/{run_id}` | 200 can be a full run or an approval receipt. Use shape validation: full run has lifecycle `status` and timestamps; a receipt has no full run `status` and includes `approval_sync` and `approval_decision`. A completed full run can also include `approval_sync: completed`. For known active or pending IDs, poll GET at roughly 2–10 seconds with backoff, one request in flight, and pause when hidden. Stop on terminal, blocked or unauthorized states. After a bounded window, offer manual refresh. No streaming or invented percent-complete. |
| **Existing** POST `/agent/runs/{run_id}/approval` | Send the current `request_version`, approve/reject decision, reason (5–2,000 chars) and TOTP to Next.js. Existing source/scope defaults are server contract values. Next.js removes TOTP and FastAPI derives the actor. **202 pending:** SQL decision recorded, wait for reconciliation and poll GET. **200 completed:** recorded result replayed. **409 with a blocked receipt:** keep the recorded decision visible and stop polling. **409 with an error body:** refresh before taking any action; a stale or conflicting decision, unavailable legacy checkpoint or other state conflict is possible. |
| **Existing** GET `/assets/{asset_code}/last-service` and `/assets/{asset_code}/latest-temperature` | Optional current context only. Keep labels, timestamps and units. Temperature 409 means poor reading quality for this endpoint. M4 does not need new asset lookup endpoints. |
| **Proposed, M4C** GET `/auth/me` | Minimal FastAPI capability response, such as `{role, can_start_investigation, can_review_approval}` tied to the verified principal. Capabilities are presentation hints and do not imply a specific run is eligible. Use a server-side loader or one exact allowlist entry as needed. Keep identifiers, account metadata, sessions, signing material and MFA secrets out of the UI response. |
| **Proposed, M4C** GET `/agent/runs` | A small SQL-only, bounded recent-history read so a confirmed user can recover across reloads or ambiguous submissions. Only eligible owned PostgreSQL runs within the retention cutoff. Apply existing Operator/Supervisor scope before pagination. Sort by `started_at DESC, id DESC`, default 20/max 50, and return an opaque next cursor. Return run ID, start/completion time and safe persisted status. Query approval-sync metadata only if needed within the same scope. No user query, private actor fields, model data, checkpoint load or aggregate endpoint. No schema migration planned. Empty list is a real state. |

Handle 401 with sign-in recovery, 403 with active-role/MFA versus scope-safe denial where the route supports that distinction, and 404 without exposing ownership. Use safe 422 validation feedback and generic 5xx/timeout errors. Handle throttled auth responses without promising the exact wait unless provided. After an ambiguous approval POST, GET the run first. A receipt that already records a decision takes precedence over the old form. Never auto-submit a decision or reuse a TOTP. Display “Decision recorded” separately from “Reconciliation complete”. A parked inference-required job currently looks pending in the public API contract. Use a bounded wait and safe support message. Do not claim that a specific failure occurred without a supported response field.

For owner-approved history, check scope before cursor use, clamp page size, validate timestamp/tie-break ID and return only minimized data. Where a persisted status could lag the checkpoint, run detail takes precedence. A truly empty workspace lists no fake items. If history is deferred, fall back to the run just returned and a validated reference entry. This fallback cannot recover an unknown run ID after a lost response.

## G. Proposed structure and dependencies

```text
frontend/
  app/
    (public)/page.tsx
    (public)/demo/page.tsx
    (public)/login/page.tsx
    (workspace)/dashboard/layout.tsx
    (workspace)/dashboard/page.tsx
    (workspace)/dashboard/runs/[runId]/page.tsx
    api/auth/[...path]/route.ts                 existing boundary
    api/backend/[...path]/route.ts              existing boundary
    globals.css
  components/
    ui/                                         forms, status, error and empty states
    replay/                                     case/step/citation controls
    investigations/                             run form, evidence, proposal, decision
  lib/
    auth.ts                                     existing integration
    auth-boundary.ts                            existing allowlist and guards
    contracts/                                  types and response validators
    server/                                     private session and FastAPI access
    replay/                                     static public fixtures and validation
  tests/                                        existing auth tests and new contracts
```

Retain existing Next.js, React, TypeScript, Better Auth and Node test runner. Add Tailwind CSS and its PostCSS integration under separate implementation approval, with versions checked against the current lockfile and runtime then. Add one browser test runner, preferably Playwright as a dev-only dependency, if the owner approves installing an isolated browser binary for repeatable tests. Use native elements and small local utilities for the first pass. No chart, component framework, data cache or animation library is required. [Tailwind Next.js integration guide](https://tailwindcss.com/docs/installation/framework-guides/nextjs)

## H. Sequenced implementation gates

| Stage | Implementation | Sign-off tests and acceptance |
| --- | --- | --- |
| **M4B — Public site, replay and login** | Create the design tokens, responsive landing and two local case replays. Move the auth UI to `/login` while retaining route protections. | A recruiter can open the first case in one click. Both stories complete via keyboard and on mobile. All citations resolve and abstention has no decision control. Cold-load and replay with unconfigured auth/backend and blocked outgoing requests. Fail the test on protected API, cross-origin or mutation calls. Existing auth checks, Node tests, typecheck and build pass. |
| **M4C — Protected investigation workspace** | Add the server-only session/capability loader and approved identity/history reads, scoped list/reference UI, start form, typed evidence detail and resilient bounded GET polling. | Direct private routes and endpoints reject anonymous/deactivated users. Operator sees own records only. Supervisor scope excludes ownerless and out-of-window runs. If shipped, history proves cursor stability, limits and isolation. Deterministic E2E covers start, evidence, abstention, empty workspace, permissions, offline errors, stale data and unknown POST outcome. |
| **M4D — Supervisor decisions and integrated UX** | Add TOTP-confirmed approval and rejection, receipt states, explicit retry and reversal prevention, and final usability/polish. | Test missing/wrong MFA, direct Operator denial, stale version, evidence visibility after refresh, 202 → GET → completion, 200 replay, blocked 409, conflicting 409, timeout recovery, one recorded decision, restart while pending and inference-required timeout messaging. Preserve existing API and isolated PostgreSQL reliability suites. Run desktop/mobile checks, keyboard and screen-reader review, and a short recruiter walkthrough. |

Plan to use a deterministic fake runtime or isolated fixtures for protected browser tests and the previously approved V2-test database only where required by a later verification batch. A real provider is an optional separately authorised acceptance path after the applicable usage safeguards. Keep any test login fixtures, Playwright traces and private screenshots out of Git and out of public assets.

## I. Risks, owner decisions and rollback

| Decision or risk | Recommendation |
| --- | --- |
| Approve the public product story | Approve the two P-101 stories, synthetic evidence excerpts and decision labels. Approve the palette and static public entry point. Keep public claims limited to demonstrated behavior. Required before M4B. |
| Approve the minimal backend scope | Approve backend-verified identity and scoped recent history before M4C, or explicitly choose the reference-only fallback with its timeout/reload limitations. Defer aggregation, full document access and streaming. |
| Confirm invite and test access | Keep Operator and Supervisor roles as implemented, retain invite-only access and controlled MFA onboarding, and leave Streamlit disabled. Approve the isolated browser-test dependency/browser setup before it is used. Decide later when protected provider-backed starts may be enabled. |
| Accidental public dependency or private caching | Make public pages independent of any session lookup, auth env or provider. Protect private layout and proxied requests independently, clear data on access loss, and use no-store private responses. Boundary tests catch unsafe imports, cross-origin requests and public mutations. |
| M3 response ambiguity or restart | Render by response shape and enforce the server state on every refresh. Use bounded GET polling; preserve the original decision through conflict/recovery. No optimistic approval/execution status or automatic POST retry. |
| Rollback | Keep stages reviewable and keep live M3 storage and credentials separate from frontend artifacts. Roll the frontend back to a prior compatible image/build and restore its matching issuer/JWKS and proxy configuration. Keep FastAPI/M3 data, approval jobs and checkpoints in place. Preserve Streamlit source while keeping its service disabled. If frontend rollback cannot maintain compatible auth, pause protected writes and retain static public replay where available. Use the M3 forward-recovery or coordinated restore procedure for a backend incident. |

M4A ends at this proposal. Validation was limited to source, fixture and documentation checks. Approve M4B before coding.

## Owner-approved M4B implementation

The owner selected the two P-101 replays and updated the visual foundation to
navy and charcoal with restrained cyan. The landing uses an illustrative CSS
pump schematic. Grounded evidence excerpts and scripted conclusions are
cross-checked against the source documents and fixture registry. The
abstention case presents tool references because its scenario specifies no
required citations. Simulated outcomes are local and disposable.

The former root login has moved to `/login`. Its server-verified session
confirmation is a temporary authenticated destination. The existing auth
and proxy endpoints and token policy remain the integration boundary. This
batch added Tailwind CSS and its PostCSS integration at 4.3.0 with no
browser or UI dependency installation. [Official Tailwind integration](https://tailwindcss.com/docs/installation/framework-guides/nextjs)

See the [M4B handover](../HANDOVER.md#m4b-public-landing-guided-replay-and-login)
for browser and offline verification results. The owner accepted M4B and
M4B.1. Commit `9dae1cb` passed CI per the owner. M4C implemented the
backend contract, Operator workspace and accessibility polish. M4C.3B
completed live integration against a disposable scratch database. The
commit remains subject to final security review and owner sign-off.

## M4C contract and Operator workspace

### Verified pre-implementation baseline

- At the M4B baseline, FastAPI had no identity or history read. `require_principal`
  requires an `api`-purpose JWT with verified EdDSA signature, issuer,
  audience and time claims, then loads the active Operator or Supervisor
  by issuer and subject. Run access uses the current role, a non-null
  owner and the configured `started_at` retention cutoff (30 days by
  default). Operators are restricted to their own runs. Supervisors see
  eligible owned runs in the single-organisation scope. Missing, expired,
  ownerless and out-of-scope run lookups return the same 404.
- `agent_runs` has the fields needed to project history directly. Its
  primary key is the run ID, and M2 indexed `owner_id`. It stores checkpoint
  backend, timestamps, status and private workflow fields. It has no
  persisted asset-code column. An owned run from a different checkpoint
  backend can pass the ownership check and then return 409 on detail.
- Next.js checks the Better Auth session before signing a server-only
  JWT. Browser POST requests require the exact configured Origin. The
  allowlist already covers investigation start, UUID run detail, run
  approval and two asset reads at baseline. M4C added the exact history
  GET and forwards only its approved query parameters. Approval keeps its
  run-bound MFA proof and separate token purpose. FastAPI now covers
  `/agent/`, `/assets/` and `/auth/` with no-store responses.

### Implemented API contracts

| Route | Contract |
| --- | --- |
| **New** `GET /auth/me` | `200 { "role": "operator" \| "supervisor", "can_start_investigation": true }` for both currently permitted active roles. Use `require_principal`. No IDs, email, display name, MFA metadata, sessions or tokens. The capability is a UI hint. Keep this read server-side for workspace entry. |
| **New** `GET /agent/runs?limit=20&cursor=…` | `200 { "items": [{ "run_id", "status", "started_at", "completed_at" }], "next_cursor": string \| null }`. Timestamps are UTC ISO 8601 and `completed_at` can be null. Status is `running`, `waiting_for_approval`, `completed`, `failed` or `abstained`. A newer persisted value maps to `unknown`. Return an empty array for an eligible account with no matching rows. Exclude query text, asset guesses, owner/thread IDs, evidence, approval bodies, diagnostics and model metadata. Status reflects the persisted SQL row and can lag detail. |
| **Existing** `POST /agent/investigations` | Synchronous `201 AgentRunResponse`. Send `{user_query, asset_code?}`. The query contains 1–4000 characters after whitespace normalization. Optional asset code is uppercased and matches `^[A-Z][A-Z0-9]*-\d{3}$` with length 5–20. The backend defaults `max_iterations` to 6 and accepts 1–10. Leave it at the default in the UI. The server generates run/thread IDs and sets the owner. |
| **Existing** `GET /agent/runs/{run_id}` | `200 AgentRunResponse` or `200 ApprovalReceipt` in PostgreSQL mode. A full run has `status` and timestamps, nullable diagnosis/proposal/interrupt/decision, and optional `approval_sync: completed`. A receipt has `run_id`, `approval_sync: pending \| blocked` and a recorded decision, without `status`, diagnosis or evidence. Validate each shape at the boundary. The current detail route can return 409 on checkpoint conflicts. Approval POST 202/200/409 semantics stay in M4D. |

Use one shared eligibility predicate for role, owner and rolling retention.
For V2 PostgreSQL history also filter on `checkpoint_backend = 'postgres'`
so the list only offers links for the supported runtime. Leave existing
detail authorization and compatibility checks in place. Read only projected
SQL columns, ordered by `started_at DESC, id DESC`. Default to 20, permit
1–50, and fetch one extra row to determine whether another page exists.
Reject invalid, repeated or unsupported parameters with the existing safe
422 shape. Use a versioned base64url cursor of at most 256 characters
containing the final returned row's UTC timestamp at database precision
and canonical run UUID.
Treat it as untrusted position data. Validate its shape and types and bind
both values as SQL parameters in the descending keyset predicate. Do not
look up the cursor row or inherit any permissions from it. Recheck current
role and retention on every page, even for a copied cursor. Newer rows
appear on refresh. Rows may age out during paging. Check representative
PostgreSQL query plans before proposing any index or migration.

### Workspace flow and client boundaries

- `/dashboard` verifies the session and backend identity on the server,
  shows the verified role, recent history and an explicit new investigation
  form. The first page uses a fresh server-side read. Load more uses one
  exact GET history entry on the existing proxy and forwards only validated
  `limit` and `cursor`. Keep the workspace and protected data private and
  no-store at the page, proxy and API layers. Use server-only token signing
  through the existing Better Auth configuration. Preserve the public
  landing and replay's static independence.
- `/dashboard/runs/[runId]` opens by server-generated UUID. Put current
  status, diagnosis or abstention, evidence citations, confidence rationale
  and limitations first. Render citations and model text as text, with
  source type and reference. Display the proposal and decision as read-only
  state. Never infer work execution from a receipt. Use narrow UI view
  models and runtime checks against the existing wire schemas. Omit thread
  and internal actor IDs, raw diagnostic payloads and absent evidence from
  the view. A receipt-only reload explains that evidence is temporarily
  unavailable. Preserve evidence previously loaded for the same run and
  session during a transient refresh, clearly marked stale, and replace the
  decision state with the authoritative receipt.
- During start, show indeterminate progress and disable repeat submission.
  A timeout, disconnect or ambiguous server error can follow a committed
  run. Show “Submission outcome unknown” and let the user refresh recent
  history. Never pick a run automatically, infer uniqueness from timestamps,
  or resend the POST. A server error may also precede run creation. Even an
  empty refreshed list does not establish that a retry is safe.
- Use one cancellable GET at a time for known running runs and pending
  reconciliation. Proposed foreground delays are 2, 4, 8, 12, 16 and 18
  seconds, with an overall one-minute budget including requests. Pause
  when hidden. Stop on navigation, terminal outcomes, blocked receipts or
  loss of access. Waiting for a human decision can use manual refresh.
  An early checkpoint 409 for a known running row can use the same bounded
  budget. No graph resume or mutation from polling. After the budget,
  show a refresh action and the last permitted state.
- An expired session returns to sign-in. A 403 clears private state and
  shows access denied. A 404 clears the affected detail and shows a single
  unavailable state. Use generic validation/upstream messages and offer
  manual retry for safe reads. Clear private UI on sign-out, account or
  role change, and revalidate on navigation or restored history. Keep
  questions and evidence out of URLs, persistent browser storage and logs.

### Implementation batches and owner gates

1. **Backend contract.** Add the two guarded GET routes and typed response
   schemas. Test verified identity, invalid and approval-purpose tokens,
   immediate deactivation and role changes, ownership, Supervisor scope,
   ownerless/expired/mismatched-backend rows, cursor tampering and reuse,
   timestamp ties, new rows between pages, page bounds, response field
   minimization and no-store on success and denial. Assert the two new
   reads never access the graph, checkpoints or model.
2. **Frontend workspace.** Add the private routes, shared server-only
   session/signing path, exact proxy entry, typed decoders and evidence-first
   views using existing components and design tokens. Test the full-run
   and receipt shapes, malformed results, empty/history states, start
   validation, lost responses without resubmission, bounded polling and
   privacy after sign-out or revoked access. Preserve M4B login form
   safeguards and the existing proxy Origin and MFA contracts.
3. **Integration and review.** Exercise both roles with deterministic
   runs and isolated fixtures. Run FastAPI authorization tests, targeted
   isolated PostgreSQL paging and M2/M3 regression tests, Ruff, frontend
   tests, typecheck and production build. Verify responsive keyboard use,
   focus, cold public replay and authenticated navigation with existing
   Edge tooling. Intercept calls or use an isolated fake graph for starts.
   No live provider, V2-dev write, package installation or migration is
   part of this plan.

The owner approved the two GET contracts, PostgreSQL-compatible history,
Supervisor read access, and history-based recovery after an unknown start
outcome. The existing proxy now adds only the exact history GET and its two
paging parameters. The identity route serves the server-side loader.
M4C.2 implemented bounded refresh, typed history and detail, and explicit
unknown submission handling. M4C.2P added descriptive history link names
and the mobile history shortcut. Start idempotency and asynchronous jobs
remain outside M4C. Approval UI remains M4D.

The workspace owns private state per verified session, account and role.
Next.js derives an opaque, non-authenticating marker from the Better Auth
session and FastAPI role. The private context check, focus revalidation
and same-origin sign-in/sign-out notification prevent sharing retained state
between contexts. Workspace requests also require FastAPI's role on the
same authorization check to match the verified role. Stale results may
appear only after the browser has reverified the same context. Standard
API JWT signing remains duplicated in the server loader and existing proxy
as maintenance debt. The approval token path stays unchanged.

The owner accepted the [12 M4C.3B live checks](../HANDOVER.md#m4c3b-guarded-live-authentication-verification),
including genuine Better Auth/JWKS, cross-owner denial, pagination, a
recorded-but-pending receipt, and no repeat POST after a lost response.
The scratch database was disposed of after identity checks. Manual Windows
Narrator verification remains **PENDING**.

## M4D Supervisor approval UI proposal

### A. Verified contracts and gaps

- M4C already displays diagnosis, evidence, uncertainty, the original
  proposal and recorded decisions. The detail page verifies workspace
  identity on the server, but currently does not pass the role or
  authenticator readiness to its run view. The frontend projects away
  the approval interrupt and proposal request version. The existing wire
  schema already supplies the interrupt and its bound proposal version.
  Reuse the verified backend role and expose only a scoped Better Auth
  `twoFactorEnabled` boolean to the detail view.
- An eligible-looking checkpoint is insufficient to show a decision
  control. The current run GET reads checkpoint state and any recorded
  receipt. It does not expose SQL expiry or confirm the pending SQL
  version and binding. A checkpoint can still show `waiting_for_approval`
  after its SQL deadline. The approval transaction would reject submission.
  To meet the strict visibility requirement, approve a minimal, additive
  `approval_availability` projection on the existing authorized run GET.
  An available Supervisor view carries the verified version and nullable
  expiry. Missing or unavailable means read-only. Use current SQL state
  and the existing checkpoint binding checks without locks, mutations or
  new migrations. The approval transaction remains authoritative if the
  state changes after the read. No new route is needed.
- The existing Next.js approval route already enforces same-origin POST,
  enrolment, TOTP verification, and the attempt budget, then strips the
  code and signs a short-lived run-bound approval JWT. Its approval branch
  currently skips M4C's workspace context comparison. Bind the M4D form
  to the verified session and Supervisor role before consuming a TOTP
  attempt. Resolve role using an ordinary API-purpose proof from the same
  session. Keep the separate run-bound token and all FastAPI object checks.
  Missing or mismatched workspace context fails closed for this UI.
- The M4C client treats all 403 responses as access loss and reads bodies
  only on success. The approval UI needs a narrow Next.js indication for
  a recoverable MFA denial and an approval-specific decoder for a typed
  blocked 409 receipt. Keep a real authorization denial fail-closed.
  Distinguish limited or invalid proof only after rechecking context.
  Leave the existing FastAPI approval response shapes in place.

### B. Supervisor journey and response states

Keep the M4C case file and place the decision form below the proposal.
Display it only for the current verified Supervisor with enrolled TOTP
and a fresh, available matching proposal and interrupt. A stale snapshot,
expired window, missing or mismatched version, receipt or access change
removes the actions. Supervisors without MFA may use existing account
enrolment. Operators and other viewers stay read-only.

Require an explicit, initially unselected approve or reject choice, a
whitespace-normalized 5–2,000 character reason, and the current six-digit
TOTP. Show the work-order reference and explicit confirmation. Send only
`request_version`, `decision`, `decision_reason`, and `totp` to the existing
Next.js route. The proxy removes the code. FastAPI derives the actor and
applies existing defaults. Use a hydration-safe POST form, one in-flight
submit, and a clearly labeled read-only result. Keep the draft only in
memory for the same session, role, run and version. Clear TOTP on every
attempt and clear all draft state on context change. Every explicit retry
requires a newly displayed code. Existing TOTP verification checks code
validity and attempts but does not consume a verified TOTP time step for
the signed-in path. System-wide single-use enforcement would be a separate
security change if the owner requires it.

| Result | Interaction |
| --- | --- |
| `202` pending receipt | Show **Decision recorded** and **Reconciliation pending** independently. Remove decision actions. Poll the existing run GET with M4C's bounded foreground policy, then offer manual refresh. |
| `200` completed receipt or authorized completed detail | Show the recorded decision and completed reconciliation. An identical retry displays the same record. Stop polling. |
| `409` with valid blocked receipt | Show the recorded decision and blocked reconciliation. Offer read-only refresh or maintainer review. Stop polling and keep actions unavailable. |
| `409` with generic error | Clear the TOTP and fetch current detail. Report a stale or conflicting state without guessing which occurred. A new version requires fresh review and explicit confirmation. |
| Lost response or transient error | Treat the outcome as unknown and perform an authorized GET. A receipt takes precedence. Permit an explicit retry only after fresh detail confirms the same actionable version and no recorded decision. Use the same normalized decision and reason with a newly displayed TOTP. If refresh cannot resolve eligibility, keep the form locked. |
| Unauthorized, revoked or MFA rejected | Clear the workspace on access denial. A recoverable MFA denial keeps the draft only after the same context is reverified and requires a new code. Never retry automatically. |

Completed reconciliation describes workflow state. Every decision remains
an application-level work-order disposition. A pending receipt does not
expose whether the worker requires inference, so the UI must keep generic
pending copy after the bounded wait. Use the existing layout, visible
keyboard focus, labeled inputs, a fieldset and legend for decision choice,
inline errors and state announcements. Keep evidence and form reachable at
320 and 390 px. Avoid repeating an announcement on every poll.

### C. Minimal implementation batches

1. **Eligibility and boundary.** Add the approved read-only eligibility
   projection and typed draft/receipt decoders. Pass only verified context
   and MFA readiness to the detail view. Add the approval-specific proxy
   context check and response handling while preserving current MFA and
   FastAPI authorization.
2. **Case-file interaction.** Add the inline Supervisor form, explicit
   confirmation and read-only receipt states. Reuse M4C context invalidation,
   evidence sections and bounded GET polling. Keep Operators read-only.
3. **Verification.** Run offline frontend, authorization and M3 regression
   tests first. After separate approval, verify real Better Auth, TOTP and
   durable decisions on a fresh isolated synthetic PostgreSQL target with
   deterministic graph fixtures. Keep the M4C Narrator follow-up pending
   until an actual assistive-technology walkthrough is documented.

### D. Security, MFA and recovery test matrix

| Area | Required checks |
| --- | --- |
| Eligibility and authorization | Operator, anonymous, inactive, downgraded, revoked and out-of-scope callers. Expired SQL approval with apparently pending checkpoint, missing/mismatched approval, valid Supervisor, same-role account switch, and late response after scope change. No token, actor or TOTP in browser-visible responses or logs. |
| TOTP and input | No selection, short or oversized normalized reason, malformed/missing/wrong code, expired code and attempt budget. Correct proof from the same enrolled Supervisor. No attempt consumed on mismatched context. No default selection, reused client code, stale draft or duplicate click request. |
| Durable decision and uncertainty | Synthetic approve and reject; `202` to GET completion; identical authorized retry `200`; stale version and competing decision `409`; blocked receipt kept distinct from generic `409`; drop response before and after commit, use GET before any explicit retry, assert one recorded decision and audit actor. |
| Accessibility and boundaries | Keyboard and actual Narrator checks for order, labels, errors and status announcements. Narrow viewports, public replay independence and existing M4C state-isolation regressions. No live model calls or original/V2-dev data. |

### E. Owner decisions before coding

1. Approve the minimal existing-GET eligibility projection and the Next.js
   approval-specific context/MFA handling to meet strict action visibility.
2. Confirm the retry policy: identical explicit retry only after fresh GET
   proves the same version is available, with the next authenticator code.
   Decide whether server-enforced single-use across devices or requests is
   required. The existing verifier does not provide that guarantee.
3. Authorize M4D implementation separately. When ready for live acceptance,
   authorize synthetic receipt and MFA tests on a fresh isolated database,
   with identity-checked disposal and no provider calls.

### M4D.1 implemented contract and scope

- Authorized full-run reads now include `approval_availability.state` as
  `available`, `expired`, `already_decided` or `unavailable`. Only
  `available` includes `request_version` and nullable `expires_at`.
  The projection requires a scoped active Supervisor, a current durable
  run and matching checkpoint interrupt, the bound SQL work order and
  approval, the current version, and an unexpired pending SQL approval.
  A recorded SQL result takes precedence. The separate receipt payload
  and approval POST response contract are unchanged.
- Approval POSTs require the M4C workspace context marker. Next.js checks
  the Better Auth session and FastAPI role before spending an MFA attempt.
  It rechecks the session without its cookie cache before issuing the
  existing run-bound approval proof, and never forwards TOTP to FastAPI.
  The approval transaction still checks current role and run access. A
  context change discards the workspace. A scoped MFA failure is distinct
  from access denial, and the existing blocked receipt remains available
  to the scoped frontend transport even when returned with HTTP 409.
- The scoped request guard retains only the normalized decision intent in
  memory. After an ambiguous POST, a later authorized GET must confirm the
  same available version and no recorded decision. A receipt locks out
  further attempts for that view. A retry requires that same intent and a
  newly supplied proof. The guard never issues a POST by itself. The form
  and visible decision interaction remain for M4D.2.

### Single-use approval TOTP design

**Verified gap.** The installed Better Auth signed-in TOTP path reads the
enrolled factor, checks validity and returns a result without a matched
counter or durable consumption marker. Its sign-in challenge handling is
a different path. The underlying verifier accepts the current and adjacent
30-second steps and returns a boolean. An offline probe using only its
utility verified the same synthetic code twice and checked all five offsets
from −2 through +2. The existing SQL budget allows five attempts in five
minutes for the verified principal. It stores no code identity. Reusing a
single last-code field would miss A/B/A replay when two codes overlap.

**Schema and key.** Revision `8f40bd68f3e2` adds only
`public.approval_totp_replay_claims` after `3ef9a24c861b`. Columns are `principal_id`
(`varchar(36)`, FK to `public.auth_principals.id`, `ON DELETE CASCADE`),
`fingerprint` (32-byte `bytea`, with a length check), and `expires_at`
(`timestamptz`). All are non-null. Use primary key `(principal_id,
fingerprint)` and an index on `expires_at` for bounded cleanup. No backfill
or alteration to M2/M3, Better Auth, or checkpoint tables. Keep matching
ORM metadata and a schema declaration compatible with existing offline
SQLite migration checks. Only PostgreSQL serves approval claims.

Use Node's HMAC-SHA-256 over an unambiguously encoded tuple of an approval
protocol label, immutable principal ID, and the six digits. Use a dedicated,
environment-specific 32-byte random key generated by a cryptographic RNG.
Store its canonical unpadded base64url encoding as `APPROVAL_TOTP_REPLAY_KEY`
in a protected server secret store separate from Better Auth and JWT keys.
Pin `APPROVAL_TOTP_REPLAY_KEY_ID` in trusted deployment configuration to the
first 32 lowercase hex characters of SHA-256 over the raw key bytes. Supply
the same pin and key version to every approval replica. The proxy refuses
approval processing if either value is missing or the key does not match
the pin. Keep key material out of Git, logs, command arguments and browser
configuration. Compare only the approved pin in deployment checks.
The claim spans sessions and run IDs. It omits the time bucket because the
same code crosses verifier buckets. Store no raw code, seed, run ID, session
ID, or key in the table. Never log the code, seed, key or fingerprint.

**Failure ordering.** Keep same-origin, current workspace context,
enrolment, verified Supervisor, and attempt checks before Better Auth
verification. A well-formed invalid code spends its existing attempt and
creates no claim. After successful verification and the fresh-session
recheck, re-resolve the active Supervisor by issuer and subject within
the claim transaction and hold a shared row lock briefly. Conditionally
insert or replace the *expired* matching claim with `INSERT ... ON
CONFLICT ... DO UPDATE ... WHERE expires_at <= clock_timestamp() RETURNING`.
Use PostgreSQL time for the new expiry and bound lock/transaction waits.
Only one concurrent request can commit an unexpired claim. The transaction
uses synchronous commit and the proxy waits for its acknowledgement before
signing. Treat a replay
as the existing generic scoped MFA denial. A database, clock, or uncertain
commit failure returns a safe unavailable result and mints no approval JWT.
Durable claim commit is the acceptance point. If commit succeeded, a later
signing error, network loss, downstream rejection or process restart leaves
the claim consumed. An uncommitted claim cannot authorize a request. Keep
the run-bound proof lifetime, FastAPI authorization and M3 idempotency
unchanged. After ambiguous submission, existing GET-first recovery applies.
Any permitted explicit retry needs the next authenticator code.

**Clock and retention.** The implementation allows a 2-second maximum
replica offset from a trusted PostgreSQL clock and a 5-second
verify-to-claim deadline. Measure clock offset conservatively over a
bounded clock sample, account for sample round-trip time, and check
elapsed time with a monotonic timer and a DB-side deadline before commit.
Fail closed if timestamp bounds or clock health cannot be established.
Use a 120-second claim lifetime. A verifier at the start of step `k` can
first accept the code generated for `k+1`. That code remains valid until
the end of `k+2`, bounding nominal exposure at `3 × 30 = 90` seconds.
Two replicas can differ by at most `2 × 2 = 4` seconds and the checked
sample-to-claim interval adds at most 5 seconds. The 99-second bound leaves
21 seconds of retention margin. The regression test checks both ends of
the installed verifier window. Recalculate the bound if Better Auth or
its verifier settings change. Maintain synchronized clocks and pause
approval admission and cleanup if a clock steps or failover makes the time
or acknowledged-commit history uncertain. Resume only after the last
possible acceptance window has drained and clock health is confirmed.
Equal six-digit values during the hold can be conservatively denied.

Expired claims cease blocking at the specified deadline. The maintenance
helper `pruneExpiredApprovalTotpClaims` takes a target-verified PostgreSQL
pool and deletes up to 500 expired replay rows per invocation. It uses the
expiry index, skips locked rows, rechecks expiration and uses the same
clock-health guard. There is no scheduled cleanup or public route. Hosted
operations still need a separately approved invocation and backlog
monitoring. A delayed purge leaves keyed fingerprints present until the
next successful invocation. Approval audit, identity and checkpoint
records are outside this cleanup.

**Rollout and rollback.** Deploy schema first while approval admission
is paused. All live replicas must enforce claims with the same key before
approval traffic resumes. During rotation, pause approval admission on
every replica, drain in-flight submissions, and wait at least 120 seconds
after the last possible claim or token issuance. Then switch the key and
pin across the fleet as one paused rollout. Check every replica uses the
same pinned version and enforcement before opening admission. The same
drain applies when restoring a previous key. On application rollback,
keep the table and the claiming signer where compatible. Otherwise, keep
approval admission disabled. A downgrade refuses to remove a non-empty
claim table. Any later table removal requires its own approval, paused
ingress, drained tokens and a verified empty table after bounded expiry
cleanup. Hosted operations must verify pause, clock and cleanup procedures
before enabling approval traffic.

**Required isolated PostgreSQL tests.** Use a fresh, separately authorized
scratch database and synthetic enrolled principals. Keep the base test
database read-only, verify scratch identity before writes, and dispose of
only the verified scratch database after testing.

| Case | Acceptance evidence |
| --- | --- |
| First use, duplicate, different run/session, A/B/A | The first claim commits and issues one proof. Repeated digits for the same principal yield no proof across runs or sessions, including after a different valid code. Another principal remains independent. |
| Two service instances | Two DB connections race on the same key. Exactly one commits and signs. The losing request receives the generic MFA denial. |
| Boundaries, skew and expiry | Both adjacent steps are checked, including the farthest future step. Replay stays blocked across the boundary with opposite permitted skew. Excess drift or delay fails closed. Expired codes fail before claiming. Expired rows can be purged or replaced safely without reopening a still-valid claim. |
| Invalid input and budget | Invalid usable-format code creates no claim and consumes the existing budget. Exhausted budget prevents verification/claim. Replay consumes the attempt budget. |
| Restart, outage and signing failure | A restarted instance sees the committed claim. Persistence/uncertain commit errors yield no proof. An intentional signing or network failure after commit cannot reopen the claim. Rotation and rollback admission gates are rehearsed. |
| Uncertain decision and new code | A committed decision remains one M3 record and GET returns its receipt. If no decision exists and the recorded version is still eligible, the same explicit intent can proceed with the next code. |

**M4D.2B implementation boundary.** The M4D.2A UI still clears the OTP
and requires a newly displayed code after authorized recovery. The proxy
returns the existing scoped MFA denial for reuse. The model, migration,
helper and route changes leave the FastAPI wire contract, M3 decision
transaction and dependencies unchanged. Live approval acceptance and
manual Windows Narrator verification remain M4D.3 gates.
