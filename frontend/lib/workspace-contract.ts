const runIdPattern = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const statuses = ["running", "waiting_for_approval", "completed", "failed", "abstained"] as const;
type RunStatus = typeof statuses[number];
export type DemoMode = "unselected" | "operator" | "supervisor_preview";
export type Identity = { role: "operator" | "supervisor"; canStart: boolean;
  demo?: { mode: DemoMode; revision: number } };
export type HistoryRun = { id: string; status: RunStatus | "unknown"; started: string; completed: string | null };
export type HistoryPage = { items: HistoryRun[]; nextCursor: string | null };
type Evidence = { type: string; reference: string; summary: string; citation: string };
type Diagnosis = { asset: string | null; outcome: "diagnosis" | "insufficient_evidence" | "out_of_scope";
  summary: string; confidence: "low" | "medium" | "high"; rationale: string; causes: string[];
  evidence: Evidence[]; limits: string[]; abstention: string | null };
type Proposal = { number: string; title: string; description: string; priority: string };
type Decision = { number: string; outcome: "approved" | "rejected"; reason: string; at: string };
export type ApprovalAvailability = { state: "available"; version: number; expiresAt: string | null }
  | { state: "expired" | "already_decided" | "unavailable" };
export type FullRun = Omit<HistoryRun, "status"> & { kind: "run"; status: RunStatus; diagnosis: Diagnosis | null;
  proposal: Proposal | null; decision: Decision | null; sync: "completed" | null; approvalAvailability: ApprovalAvailability | null;
  interruption?: "before_checkpoint" | "after_checkpoint" };
export type Receipt = { kind: "receipt"; id: string; decision: Decision; sync: "pending" | "completed" | "blocked" };
export type RunDetail = (FullRun | Receipt) & { usage?: RunUsage | null };
export type RunUsage = ReturnType<typeof readRunUsage>;

export function validRunId(value: string): boolean {
  return runIdPattern.test(value);
}

function invalid(): never {
  throw new Error("Invalid workspace response.");
}

function record(value: unknown): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return invalid();
  return value as Record<string, unknown>;
}

function text(value: unknown, max: number): string {
  return typeof value === "string" && value.trim() && value.length <= max ? value : invalid();
}

function choice<T extends string>(value: unknown, values: readonly T[]): T {
  return values.find(item => item === value) ?? invalid();
}

function optional<T>(value: unknown, read: (input: unknown) => T): T | null {
  return value == null ? null : read(value);
}

function list<T>(value: unknown, max: number, read: (input: unknown) => T): T[] {
  return Array.isArray(value) && value.length <= max ? value.map(read) : invalid();
}

function timestamp(value: unknown): string {
  const date = text(value, 40);
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$/.test(date) &&
    Number.isFinite(Date.parse(date)) ? date : invalid();
}

function identifier(value: unknown): string {
  return typeof value === "string" && validRunId(value) ? value : invalid();
}

export function readIdentity(value: unknown): Identity {
  const data = record(value);
  if (typeof data.can_start_investigation !== "boolean") return invalid();
  const identity: Identity = { role: choice(data.role, ["operator", "supervisor"]), canStart: data.can_start_investigation };
  if (data.recruiter_demo !== undefined) {
    const demo = record(data.recruiter_demo);
    const mode = choice(demo.mode, ["unselected", "operator", "supervisor_preview"]);
    if (identity.role !== "operator" || (identity.canStart && mode !== "operator") || typeof demo.revision !== "number" ||
        !Number.isInteger(demo.revision) || demo.revision < 0 || demo.revision > 2147483647 ||
        (mode === "unselected") !== (demo.revision === 0)) return invalid();
    identity.demo = { mode, revision: demo.revision };
  }
  return identity;
}

function dates(data: Record<string, unknown>) {
  return { started: timestamp(data.started_at), completed: optional(data.completed_at, timestamp) };
}

export function readHistory(value: unknown): HistoryPage {
  const data = record(value);
  const nextCursor = data.next_cursor === null ? null : text(data.next_cursor, 256);
  if (nextCursor !== null && !/^[A-Za-z0-9_-]+$/.test(nextCursor)) return invalid();
  return { nextCursor, items: list(data.items, 50, (item): HistoryRun => {
    const row = record(item);
    return { id: identifier(row.run_id), status: choice(row.status, [...statuses, "unknown"]), ...dates(row) };
  }) };
}

function readDiagnosis(value: unknown): Diagnosis {
  const data = record(value);
  return {
    asset: optional(data.asset_code, raw => text(raw, 20)),
    outcome: choice(data.outcome, ["diagnosis", "insufficient_evidence", "out_of_scope"]),
    summary: text(data.summary, 2000), confidence: choice(data.confidence, ["low", "medium", "high"]),
    rationale: text(data.confidence_rationale, 1000), causes: list(data.likely_causes, 5, raw => text(raw, 500)),
    limits: list(data.safety_notes, 10, raw => text(raw, 500)),
    abstention: optional(data.abstention_reason, raw => text(raw, 1000)),
    evidence: list(data.evidence, 20, raw => {
      const item = record(raw);
      return { type: choice(item.source_type, ["asset_details", "maintenance_history", "sensor_analysis", "engineering_document"]),
        reference: text(item.source_id, 200), summary: text(item.summary, 1000), citation: text(item.citation, 500) };
    }),
  };
}

function readProposal(value: unknown): Proposal {
  const data = record(value);
  return { number: text(data.work_order_number, 30), title: text(data.title, 200),
    description: text(data.description, 4000), priority: text(data.priority, 30) };
}

function readDecision(value: unknown): Decision {
  const data = record(value);
  return { number: text(data.work_order_number, 30), outcome: choice(data.decision, ["approved", "rejected"]),
    reason: text(data.decision_reason, 2000), at: timestamp(data.decided_at) };
}

function readApprovalAvailability(value: unknown): ApprovalAvailability {
  const data = record(value);
  const state = choice(data.state, ["available", "expired", "already_decided", "unavailable"]);
  if (state !== "available") return { state };
  if (typeof data.request_version !== "number" || !Number.isSafeInteger(data.request_version) || data.request_version <= 0) return invalid();
  return { state, version: data.request_version, expiresAt: data.expires_at === null ? null : timestamp(data.expires_at) };
}

export function readRun(value: unknown, expected?: string): RunDetail {
  const data = record(value);
  const id = identifier(data.run_id);
  if (expected !== undefined && id !== expected) return invalid();
  if (!Object.hasOwn(data, "status")) {
    return { kind: "receipt", id, sync: choice(data.approval_sync, ["pending", "completed", "blocked"]),
      decision: readDecision(data.approval_decision) };
  }
  const status = choice(data.status, statuses);
  const interruption = status !== "failed" ? undefined
    : data.error_message === "The investigation was interrupted before it started. You can try again." ? "before_checkpoint"
    : data.error_message === "The investigation was interrupted and was not retried." ? "after_checkpoint" : undefined;
  return { kind: "run", id, status, ...dates(data), ...(interruption && { interruption }),
    diagnosis: optional(data.diagnosis, readDiagnosis), proposal: optional(data.work_order_proposal, readProposal),
    decision: optional(data.approval_decision, readDecision),
    sync: optional(data.approval_sync, raw => choice(raw, ["completed"])),
    approvalAvailability: optional(data.approval_availability, readApprovalAvailability),
  };
}

function readCount(value: unknown) {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : invalid();
}

function readAmount(value: unknown) {
  const amount = text(value, 64);
  return /^(?:0|[1-9][0-9]*)\.[0-9]{12}$/.test(amount) && amount === amount.trim() ? amount : invalid();
}

function readRunUsage(value: unknown) {
  const data = record(value);
  const budget = record(data.budget);
  const model = optional(data.model, value => {
    const name = text(value, 200);
    const valid = data.provider === "groq" ? name === "openai/gpt-oss-20b" : /^[A-Za-z0-9_.:-]+$/.test(name);
    return valid && name === name.trim() ? name : invalid();
  });
  return {
    accountingState: choice(data.accounting_state, ["legacy", "no_calls", "complete", "partial", "unknown"]),
    provider: optional(data.provider, value => choice(value, ["openai", "azure_openai", "groq"])),
    model,
    calls: optional(data.observed_model_calls, readCount),
    inputTokens: optional(data.observed_input_tokens, readCount),
    outputTokens: optional(data.observed_output_tokens, readCount),
    totalTokens: optional(data.observed_total_tokens, readCount),
    costState: choice(data.cost_state, ["estimated", "unpriced", "unknown", "not_applicable"]),
    estimate: optional(data.estimated_cost_usd, readAmount),
    budget: {
      state: choice(budget.state, ["not_recorded", "reserved", "in_progress", "unresolved", "settled", "not_sent"]),
      held: optional(budget.held_usd, readAmount),
      unresolved: optional(budget.unresolved_usd, readAmount),
      overage: optional(budget.overage, value => typeof value === "boolean" ? value : invalid()),
    },
  };
}

export function readRunDetail(value: unknown, expected: string): RunDetail {
  const detail = readRun(value, expected);
  const data = record(value);
  if (!Object.hasOwn(data, "usage")) return detail;
  try {
    return { ...detail, usage: data.usage === null ? null : readRunUsage(data.usage) };
  } catch {
    // Ignore an incompatible optional projection while preserving the authorized case file.
    return detail;
  }
}

export function startPayload(question: string, assetCode: string) {
  const user_query = question.trim().replace(/\s+/g, " ");
  const asset_code = assetCode.trim().toUpperCase();
  if (!user_query || [...user_query].length > 4000) return { error: "Enter a maintenance question (up to 4,000 characters)." } as const;
  if (asset_code && (asset_code.length > 20 || !/^[A-Z][A-Z0-9]*-\d{3}$/.test(asset_code))) {
    return { error: "Use an asset code such as P-101, or leave the field blank." } as const;
  }
  return { body: { user_query, ...(asset_code ? { asset_code } : {}) } } as const;
}

export function startFailure(status: number) {
  if (status === 401 || status === 403) return "access";
  if (status === 400 || status === 422) return "validation";
  return "unknown";
}

export const pollDelays = [2000, 4000, 8000, 12000, 16000, 18000] as const;
export const pollBudget = 60_000;

export function shouldPoll(detail: RunDetail | null, error: number | null, lastKnownRunning: boolean) {
  if (error === 401 || error === 403 || error === 404) return false;
  if (detail?.kind === "receipt") return detail.sync === "pending";
  return detail?.status === "running" || (error === 409 && lastKnownRunning);
}
