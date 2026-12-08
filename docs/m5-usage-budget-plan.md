# M5 usage accounting and budget plan

Planning baseline `51c3be6` on `upgrade/v2`, 2026-12-08. The owner accepted
M5.1 and M5.2A and approved isolated M5.2B implementation. M5.2B awaits
owner review. M5.3 and any live provider enablement remain separate gates.

## Repository findings

| Path | Current behavior and gap |
| --- | --- |
| [Investigation model](../app/agent/nodes.py) and [graph wiring](../app/agent/graph.py) | Each tool-selection iteration invokes the model once at the application layer, until its iteration guard exits. The node observer reads one `AIMessage` after the step commits. This is a useful telemetry hook, but it counts at node level and turns missing fields into zero. |
| [Structured synthesis](../app/agent/synthesis.py) | A separate model request includes evidence context and uses `with_structured_output` without `include_raw`. The graph counts the call without an `AIMessage`, so real synthesis tokens become zero. Usage should survive a parse, schema-validation or grounding outcome. |
| [Provider setup](../app/llm/provider.py) and [settings](../app/core/config.py) | OpenAI and Azure OpenAI use the same `ChatOpenAI` factory. Azure uses a deployment alias. `llm_max_retries` defaults to two and falls below the application counter, and an exception does not establish whether a request was billed. The installed adapter can also normalize missing token fields to zero. No explicit model output cap or cost admission is wired in. |
| [Usage writes](../app/services/observability.py) and [run model](../app/models/agent_log.py) | The observer increments a read-modify-write run total in a transaction separate from the agent step and checkpoint. No attempt identity prevents duplicate accounting after repeated execution, concurrent writes can lose increments, and failures before observation can lose usage. Failed nodes can count even if model initialization failed before dispatch. Run model fields describe configured identity, while estimated cost is an unwritten float defaulting to `0.0`. |
| [Recovery](../app/services/durable_approvals.py) and [runtime](../app/agent/runtime.py) | Models initialize lazily. The PostgreSQL worker interrupts before the two named inference nodes and leaves `model_inference_required` pending. Deterministic approval finalization is model-free. The legacy SQLite resume delegates to the same graph. Any inference it reaches needs the same guard. Tool execution and local SentenceTransformer retrieval/indexing are outside remote model spend. |
| [M4 API and workspace](../app/api/routes/agent.py) | The server already checks the active principal, run visibility and retention. `GET /agent/runs` is a bounded SQL-only history read. Run details return full runs or approval receipts. Neither currently projects usage. The workspace has server-side auth, context-isolated client state and reusable case-file panels. |

## M5.1 — Model attempts and estimated cost

- Route both model bindings through one trusted inference boundary that
  receives the run and logical operation from the workflow. Keep existing
  step and tool telemetry, and remove duplicate node-level usage writes
  when the boundary owns accounting. Capture raw usage before synthesis
  parsing or grounding and normalize only validated fields. Prefer the
  installed adapter's raw result/callback capability and verify both
  request paths with canned provider responses. If a binding normalizes
  away field presence, capture selected raw provider usage fields at the
  client boundary. Never persist raw responses, prompts, tool payloads,
  credentials, deployment endpoints or private evidence in this ledger.
- Add one PostgreSQL `model_call_attempts` ledger with a run FK, unique
  logical operation and attempt key, purpose, lifecycle, timestamps,
  configured profile and optional observed model identity, nullable token
  counts/category details, pricing version, nullable exact USD estimate
  and a limited outcome classification. Give new runs an explicit nullable
  accounting-version marker. Verify operation keys are stable across
  checkpoint replay before relying on them. If the pinned graph cannot
  supply a stable task identity, persist a workflow-owned operation ID
  before dispatch. Use conditional state changes and idempotent settlement.
  An optional provider request ID can aid reconciliation but cannot serve
  as the sole idempotency key. Retain `AgentRun` and the old columns for
  compatibility. Derive authoritative summaries from the ledger or update
  compatible projections in the same transaction. Historical fields remain
  historical and usage/cost is unknown where provenance is absent.
- Distinguish tracked no calls, complete usage, partial usage and unknown
  usage. Explicit provider zero is measured zero. A known subtotal may
  be shown with a partial label. Missing metadata on any potentially
  billed call prevents a complete total. No price match or insufficient
  category data means the estimate is unavailable, even when tokens are
  known. Record the outcome independently from token completeness.
- Keep an operator-reviewed, versioned config of USD per million tokens
  by provider, canonical billable model/version, service tier and, for
  Azure, billing region and deployment SKU. Map aliases explicitly. Store
  the official source and rate effective date. Use `Decimal` and bounded
  PostgreSQL `NUMERIC` with fixed-scale serialization, then round display
  separately. Price mutually exclusive input portions at the appropriate
  rates, including verified cache-read/cache-write categories when
  applicable. Reasoning already billed within output stays inside output.
  Never silently apply Standard rates to an unknown tier or turn an
  unpriceable call into $0. The UI labels the result as an estimate.
  [OpenAI pricing](https://developers.openai.com/api/docs/pricing),
  [OpenAI reasoning usage](https://developers.openai.com/api/docs/guides/reasoning),
  [Azure OpenAI pricing](https://azure.microsoft.com/en-us/pricing/details/azure-openai/).
- Verify both model bindings, raw usage during parsing failure, no-call
  short circuits, known zero versus omitted/invalid data, category
  partitioning, precision and frozen rate versions. Test duplicate
  settlement, crashes between dispatch/settlement/checkpoint, concurrent
  updates and accounting failure after a possible charge.
  Keep paid test access closed while M5.2 is pending. Require each retry
  to re-enter the future budget guard with a distinct reservation before
  enabling a budget-enforced live demo.

### M5.1 implementation evidence

- Revision `b34d4e6cf271` adds `model_call_attempts` and nullable
  `AgentRun.usage_accounting_version`. The ledger uses `NUMERIC(24,12)`
  for the optional USD estimate. Existing rows remain unversioned, and
  the historical float is neither repriced nor used as the new estimate.
- Both inference nodes use the same idempotent start and settlement
  operations. The key is the persisted run ID and LangGraph task ID. A
  committed start prevents dispatch of the same task on checkpoint retry,
  including when the earlier response cannot be retrieved. One SQL
  transaction settles the ledger and atomically increments compatible
  run counters. A failed settlement leaves the started row unresolved.
  The paid transport remains lazy and the M3 worker is unchanged.
- HTTPX observes the synchronous SDK request/response boundary before
  the adapter fills missing fields or parses structured output. A logical
  attempt may contain several outgoing SDK requests. The ledger records
  those observations separately, including unknown response usage. This
  does not establish provider receipt or reconcile actual invoices. The
  existing SDK retry setting is preserved in M5.1. M5.2 needs per-request
  admission or disabled internal SDK retries before enforcing spend.
- Configure an explicit JSON list in `LLM_PRICE_PROFILES` if rates have
  been verified. Azure also needs `AZURE_OPENAI_BILLING_REGION` and
  `AZURE_OPENAI_BILLING_SKU` matching the configured deployment. Each
  profile pins version, official HTTPS source, effective date, exact raw
  model and reported service tier. Cache writes require explicit
  replacement or surcharge treatment. No real rates are configured by
  default. A complete token record with no exact rate is `unpriced` and
  the estimate stays null. Missing usage keeps the cost `unknown`.
- Focused offline regression **99 passed, 12 skipped**. Two skipped
  cases were run separately and passed on scratch PostgreSQL. Ten cases
  guarded for the shared V2-test database stayed skipped. Scratch
  migration preserved a historical run and its totals, confirmed decimal
  column precision, and exercised concurrent starts and settlement and
  PostgresSaver reopen without redispatch. A downgrade with ledger rows
  was refused. Cleanup verified the marked scratch database was absent.

## M5.2 — Budget enforcement contract

### Admission and bound

- Gate every billable outbound request at the same FastAPI inference
  boundary that records M5.1 usage. Require explicit enablement, approved
  positive per-run and shared UTC daily USD ceilings, request limits, and
  an exact dated provider profile before allowing SDK transport. Pin the
  billable model/version, endpoint/deployment, region/SKU where relevant,
  and a tier that the request can reliably select. Require a reviewed
  effective date and approval-through date. Missing, expired, ambiguous
  or unmatched rates fail closed.
  Use only verified official rates for the matching billing configuration.
  **USD 0.25 per run and USD 1.00 per UTC day are synthetic test fixtures
  only.** Configuration has no live price or ceiling defaults. Account
  quotas and other limits require separate scope approval.
- At the final serialized request, bound billable input including the
  system prompt, message history, evidence, tool schemas, structured
  output schema and provider framing. The profile must identify a
  validated offline counter with conservative overhead, or a verified
  provider input ceiling. If neither is defensible, deny the request.
  Bound generated tokens with the configured cap and the verified
  provider-supported field. Enforce a request timeout and run inference
  deadline without treating either as a refund. Restrict the initial
  guarded profile to bounded text requests and one completion, with no
  unpriced paid tools, media or implicit previous-response context.
- Reserve with `Decimal`, rounding up at the `NUMERIC(24,12)` quantum.
  Use the maximum supported input treatment, with no assumed cache
  discount and any applicable cache-write replacement or surcharge, plus
  the full output cap at the verified rate. Reasoning included in billed
  output uses that same cap and is counted once. Reject unknown billable
  categories and unverified tiers. This bounds admitted exposure under
  the approved request and tariff assumptions. It does not guarantee
  provider invoice amounts or eliminate possible overage.

### PostgreSQL transaction contract

Use three additive tables. `inference_budget_state` supplies one lock for
the authorised spending scope, its active policy version, outstanding
hold total and pause latch. `inference_budget_days` stores settled USD by
scope and UTC date. `inference_budget_reservations` has a unique FK to the
M5.1 run/task, an index by run and state, amount, original UTC day, policy
and profile versions, input/output bounds, timestamps, expiry, lifecycle,
and write-once terminal reconciliation fields. Use exact nonnegative USD
amounts. Compute run utilization from its reservations under the verified
run row lock. Do not backfill historical runs or change approval data.

1. For admission and every mutation, acquire locks in the same order:
   shared scope, attributed day, run, reservation. Use PostgreSQL UTC
   time and recheck the day after acquiring locks. Within one transaction,
   compute run exposure as its settled charges plus active and unresolved
   holds. Compute daily exposure as today's settled charges plus **all**
   outstanding holds in the scope, including previous days. Admit only
   when both totals plus the new reserve are at or below their ceilings.
   Insert the M5.1 attempt and its reservation together, increase
   outstanding holds, and commit. Verify the same run/task has never
   obtained a reservation. Policy/version disagreement between replicas
   or a failed commit denies dispatch. Release all database locks before
   network I/O.
2. Immediately before transport, atomically move `reserved` to
   `dispatch_authorized` and wait for commit acknowledgement. Require a
   matching active policy, unused hold, unexpired lease and the same UTC
   day. A reservation that crosses midnight before authorization can be
   cancelled only by atomically preventing dispatch; a later request
   requires a fresh admission. Attribute any actual send to the UTC day
   of committed authorization, even if the response arrives later. The
   outbound boundary permits one send; duplicate transport, replay and
   a lost commit acknowledgement cannot reuse the reservation.
3. Settle idempotently using the frozen tariff and complete trustworthy
   usage. In the same transaction, record the known charge on the original
   day and run, retire the hold, and persist one terminal resolution. Label
   settlement from observed tokens as rated usage and settlement from
   provider billing evidence separately.
   If actual cost exceeds the reserve, book the full charge and pause
   guarded admissions for investigation. A database or settlement failure
   leaves the last committed hold in place. A reservation denied before
   dispatch is not a provider attempt. Usage aggregation remains owned by
   M5.1; guarded settlement links to that attempt without counting twice.

### Retries, output caps and workflow behavior

Set `max_retries=0` on the guarded OpenAI and Azure clients. Disable HTTP
redirect following and transport retries there as well. No graph retry
policy, proxy or UI may resend a guarded task. If a retry is separately
authorized, it needs a new durable task identity, a link to the original
attempt and a fresh reservation. An unresolved original remains charged
to exposure. Initial implementation has no same-task retry or retry UI.

Chat Completions uses `max_completion_tokens` for tool selection and
structured synthesis; Responses uses `max_output_tokens` if that path is
approved for the exact deployment. Validate the field, cap and attempt
count at the actual outbound payload. Keep application-side structured
validation and evidence grounding. A model response cut short by its
cap is still accountable and may yield a safe incomplete result.
[OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create),
[OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/methods/create),
[Azure OpenAI reasoning](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/reasoning).

The installed `langchain-openai` 1.4.1 and `openai` 2.54.0 forwarded a
zero retry setting in offline probes. With fake HTTP 429 responses,
OpenAI and Azure each emitted one request for tool-bound selection,
structured synthesis and the Responses path. The expected cap field
was present on each payload. This checks local serialization and retry
behavior. Live deployment acceptance still requires the exact cap and
pricing profile to be verified before guarded admission.

Budget exhaustion or unavailable budget state stops new inference with
existing safe workflow states and a stable reason. Keep collected evidence
and withhold a proposal if grounding is incomplete. M3 SQL decisions,
receipts and deterministic reconciliation do not depend on budget storage.
If a recovery job would require inference, preserve its existing
`model_inference_required` pending state. M4 authentication, owner scope
and no-store behavior remain authoritative.

### Unknown charges and recovery

Treat dispatch authorization as potentially billable. A timeout,
crash, ambiguous commit, uncertain provider error, mismatched pricing or
missing usage leaves the hold outstanding. Expiry can free only an
unambiguously unsent `reserved` row whose dispatch is atomically barred.
UTC rollover changes the settled-day bucket while retaining outstanding
holds against new admissions. A crashed replica cannot free a hold by
starting over. For example, a synthetic unresolved USD 0.25 reservation
leaves at most USD 0.75 for the next synthetic USD 1.00 day.

Use an operator-controlled, separately authorized reconcile command with
no public API. Review the run/task and pinned profile against securely
obtained provider evidence. Resolve only a verified charge or a verified
non-charge. Keep an unresolved hold when billing evidence cannot be
matched unambiguously. Persist the maintainer identity, timestamp,
sanitized reason, evidence reference, amount and unique resolution ID;
never persist invoice contents, prompts or credentials. Apply the same
atomic settlement and pause rules. Do not automatically release or write
off uncertainty. Expose no other user's holds or shared balance to M4.

### Migration and test gates

Rehearse an additive migration on newly authorised scratch PostgreSQL.
Do not reset the spending scope by restarting or changing policy. Open
live admission only after accounting for known opening-day spend and
outstanding exposure, or verifying an unused billing scope. Test guarded
rollback with admissions paused and accounting records retained. Refuse
a destructive downgrade with spend records or live holds. Older
unguarded inference binaries must stay off during rollback.

Test exact/over-ceiling admission, concurrent replicas and runs racing a
shared daily balance, duplicate task/settlement and failed or ambiguous
commit, no transport on preflight failure, cap and tariff mismatch,
cache/reasoning bounds and upward rounding. Test expiry versus dispatch,
midnight reservation and cross-midnight settlement, carry across multiple
days, restart in each phase, unknown charges and manual resolution replay,
and overage pause persistence. Test one mocked 429 and one network timeout
with no SDK retry for each approved binding. Verify original M4 data
isolation and M3 deterministic recovery when budget storage is unavailable.
No live calls are needed for these tests.

### M5.2A implementation and verified scope

- Revision `2ad6f90ce481` adds the three PostgreSQL budget tables with
  `NUMERIC(24,12)` amounts. It creates no policy row, opening balance or
  default ceilings. The service requires explicit configuration, a
  matching provisioned singleton scope and an explicit opening-day
  ledger entry with a scope evidence reference. The opening balance
  process for a real environment remains subject to separate approval.
- The reservation service locks scope, attributed day, run and attempt
  reservation in that order. PostgreSQL `READ COMMITTED`, bounded lock
  and statement waits, and synchronous commit are set for each
  transaction. A reservation and its M5.1 attempt are inserted together.
  One committed transition authorizes dispatch. Expiry can cancel only
  a reservation that never received that authorization. Loss after
  authorization retains its entire hold across restart and UTC rollover.
- The service can record a single complete M5.1 attempt with the matching
  price version, then settle it once. A recognized overage raises held
  exposure to the full amount and pauses admission immediately. Settled
  amounts are booked to the original day. For unresolved requests, an
  internal operation records one separately verified resolution with a
  unique ID and opaque maintainer, reason and evidence references. The
  operation relies on verified evidence supplied by an authorized caller.
  There is no public endpoint, automated write-off, pause-clear command
  or provider integration in this batch.
- The separately authorized scratch run verified an additive migration,
  empty budget state and unchanged legacy usage values. Two PostgreSQL
  tests passed, covering a real process race for the shared day, per-run
  and daily exhaustion, duplicate transitions, rollover, reopening with
  outstanding liability, a lock failure, overage pause and verified
  reconciliation. A downgrade with budget records was refused. Scratch
  disposal and the unchanged base revision were verified. The offline
  selection passed **78**, with **12 PostgreSQL-only skips**. Two skips
  were run separately on this scratch target. Ten M3 cases requiring
  their own approved PostgreSQL target stayed skipped.
- M5.2B still needs verified tariffs, enabled scope and opening-day
  exposure, explicit real ceilings and request bounds, and an authorized
  reconciliation procedure. Bind the approved reservation to the final
  outbound request and verify SDK retries and redirects are disabled.
  Wire durable response handling so a crash between M5.1 accounting and
  budget result recording cannot overlook a known overage. Until then
  this foundation does not change admission in the existing inference path.

### M5.2B implementation and verification

- The runtime uses one guarded synchronous `httpx.BaseTransport` for
  tool selection and structured synthesis. It requires `APP_ENV=test`,
  an injected `httpx.MockTransport`, `LLM_BUDGET_POLICY`, and
  `LLM_GUARDED_PROFILE`. Normal startup and deterministic approval resume
  do not initialize the SDK. Missing or invalid inference configuration
  denies model admission while keeping approval recovery available.
  No configured value enables a real transport in this implementation.
- The final Chat Completions JSON must match the approved endpoint,
  model/deployment, service tier and output cap. The guard allows one
  text completion and checks the final body size and allowed fields.
  The approved input token ceiling is used as the conservative input
  exposure bound. The body-size limit is an independent constraint.
  Worst-case Decimal exposure uses the greatest approved input rate,
  verified cache-write treatment, and the complete output cap. The
  guarded SDK uses zero retries, no redirects and a blocked async
  transport. No Responses API or live pricing profile is enabled here.
- The final transport guard reserves and commits before consuming dispatch
  once. The provider response hook supplies allowlisted M5.1 metadata.
  Ledger settlement, reservation settlement or unresolved status, and
  any admission pause all commit in one PostgreSQL transaction. A missed
  response or failed transaction leaves the durable hold. A known
  identity or token-bound breach pauses admission while preserving the
  charge when trustworthy. A committed task is never automatically sent
  again during checkpoint replay. Existing approval writes and M4 scope
  checks are unchanged.
- Final verification passed **122 offline, 21 PostgreSQL-only skips**, and
  **32 in the guarded scratch suite**. The scratch suite includes nine
  PostgreSQL cases for the two provider configurations and both model
  paths, normal settlement, concurrent exhaustion, duplicate denial,
  response loss, missing usage, restart after settlement failure, observed
  model mismatch, and M3 reconciliation despite invalid inference
  configuration and paused admission. Offline mock transport also
  exercised output caps, retry, redirect, duplicate-send and async denial.
  No external inference ran and this batch adds no migration.
- M5.3 may proceed for owner-approved, authorized reads and synthetic
  displays. Live inference remains closed until exact real thresholds,
  profile approval, provider input/cap verification, opening exposure,
  and deployment and reconciliation authorization are in place.

## M5.3 — Scoped usage visibility

- Add a compact usage panel to the authenticated run case file and a
  limited usage notice with optional per-run summaries on recent history.
  Reuse the dark industrial surfaces and prioritize evidence. Display
  recorded input/output totals, attempts and estimated USD only when
  supported. Clearly distinguish pending, partial, unknown and zero states.
  Avoid charts and account-wide totals inferred from the current page.
- Add a nullable `usage` projection to the existing run-detail GET for
  both full-run and recorded approval receipt shapes. If used on history,
  batch SQL summaries for the authorized page IDs after applying existing
  scope, retention and cursor rules. No new endpoint or browser token is
  required. Keep approval POST contracts unchanged. Consider an optional
  caller-only allowance in an existing response only if counters are
  authoritative and the owner wants it. Never expose another account's
  quota, shared reserve balances or provider request identifiers.
- Before run creation, a confirmed admission rejection can return a safe,
  typed 429 response. Keep 503 for unavailable budget state. An ambiguous
  interruption still uses M4 history recovery and never auto-resubmits.
  Preserve no-store, verified session/role, retention and ownership for
  every read, including status polling and account changes. Verify 429 and
  503 handling, safe labels/formatting, owner-only or Supervisor-scoped
  access, pending/completed approval receipts, and public replay with the
  backend down. No paid calls are needed. Manual Narrator remains pending.

## Remaining owner gates

1. Approve the first provider/model profile(s), with exact billable model,
   tier and Azure region/SKU where applicable, plus dated official rates.
   No live calls are needed to implement or verify the plan.
2. Approve the real per-run and UTC daily USD ceilings, model input/output
   caps, validated counter/framing method, request and run deadlines, and
   the unsent reservation lease interval. Approve the single shared
   spending scope and which environments/credentials are inside it.
3. Name the maintainer who can resolve holds or clear an overage pause,
   approve the allowed evidence and opening balance procedure, and confirm
   that separately authorised retries require fresh durable tasks.
4. Review M5.2B isolated verification and authorize M5.3 workspace
   projections separately. Live enablement, environment migrations and
   retention remain separate decisions.
