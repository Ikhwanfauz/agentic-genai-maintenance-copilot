import { readRun, validRunId, type RunDetail } from "./workspace-contract.ts";

export type ApprovalIntent = { version: number; decision: "approved" | "rejected"; reason: string };
type Intent = ApprovalIntent;
type Attempt = { runId: string; intent: Intent; retry: boolean; state: "sending" | "verify" | "retryable" | "recorded" };

export function workspaceRunPath(path: string, approval: boolean): string | null {
  const match = /^\/api\/backend\/agent\/runs\/([^/]+)(\/approval)?$/.exec(path);
  return match && validRunId(match[1]) && Boolean(match[2]) === approval ? match[1] : null;
}

function readIntent(body: RequestInit["body"]): Intent | null {
  if (typeof body !== "string") return null;
  try {
    const { request_version: version, decision, decision_reason: reason, totp } = JSON.parse(body);
    if (!Number.isSafeInteger(version) || version <= 0 || (decision !== "approved" && decision !== "rejected") ||
        typeof reason !== "string" || typeof totp !== "string" || !/^\d{6}$/.test(totp)) return null;
    const normalized = normalizeApprovalReason(reason);
    if (!validApprovalReason(normalized)) return null;
    return { version, decision, reason: normalized };
  } catch {
    return null;
  }
}

export function normalizeApprovalReason(reason: string) {
  return reason.trim().replace(/\s+/g, " ");
}

export function validApprovalReason(normalized: string) {
  const length = [...normalized].length;
  return length >= 5 && length <= 2000;
}

function approvalDetail(body: unknown, runId: string): RunDetail | null {
  try { return readRun(body, runId); } catch { return null; }
}

// One pending decision per workspace view. The attempted intent never contains an OTP.
export class WorkspaceApprovalAttempts {
  private attempt: Attempt | null = null;

  begin(runId: string, body: RequestInit["body"]): Attempt | null {
    const intent = readIntent(body);
    if (!intent) return null;
    const prior = this.attempt;
    if (prior && (prior.runId !== runId || prior.state !== "retryable" || prior.intent.version !== intent.version ||
        prior.intent.decision !== intent.decision || prior.intent.reason !== intent.reason)) return null;
    this.attempt = { runId, intent, retry: prior !== null, state: "sending" };
    return this.attempt;
  }

  finish(attempt: Attempt, status: number, body: unknown, mfaDenied: boolean) {
    if (attempt !== this.attempt) return;
    const detail = approvalDetail(body, attempt.runId);
    if (detail?.decision) { attempt.state = "recorded"; return; }
    if (!attempt.retry && (mfaDenied || status === 400 || status === 422)) { this.attempt = null; return; }
    attempt.state = "verify";
  }

  verification(runId: string | null): Attempt | null {
    const attempt = this.attempt;
    return attempt?.runId === runId && (attempt.state === "verify" || attempt.state === "retryable") ? attempt : null;
  }

  confirm(attempt: Attempt, body: unknown, now = Date.now()) {
    if (attempt !== this.attempt || attempt.state === "recorded") return;
    const detail = approvalDetail(body, attempt.runId);
    if (detail?.decision || (detail?.kind === "run" && detail.approvalAvailability?.state === "already_decided")) {
      attempt.state = "recorded";
      return;
    }
    const availability = detail?.kind === "run" && detail.status === "waiting_for_approval" && detail.approvalAvailability;
    attempt.state = availability && availability.state === "available" && availability.version === attempt.intent.version &&
      (availability.expiresAt === null || Date.parse(availability.expiresAt) > now) ? "retryable" : "verify";
  }
}
