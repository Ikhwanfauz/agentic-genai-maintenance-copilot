import { readRun, type ApprovalAvailability, type RunDetail } from "./workspace-contract.ts";

export function approvalOffer(detail: RunDetail | null, now: number): Extract<ApprovalAvailability, { state: "available" }> | null {
  if (detail?.kind !== "run" || detail.status !== "waiting_for_approval" || !detail.proposal || detail.decision) return null;
  const offer = detail.approvalAvailability;
  if (offer?.state !== "available" || (offer.expiresAt !== null && Date.parse(offer.expiresAt) <= now)) return null;
  return offer;
}

export function approvalReply(response: { status: number; body: unknown }, id: string) {
  const { status, body } = response;
  if (status === 200 || status === 202 || status === 409) {
    try {
      const detail = readRun(body, id);
      if (detail.decision && (
        (status === 200 && (detail.kind === "run" || detail.sync === "completed")) ||
        (detail.kind === "receipt" && ((status === 202 && detail.sync === "pending") || (status === 409 && detail.sync === "blocked")))
      )) return { kind: "recorded", detail } as const;
    } catch { /* A generic conflict or incomplete response has no authoritative receipt. */ }
  }
  if (status === 409) return { kind: "conflict" } as const;
  if (status === 403) return { kind: "mfa" } as const;
  if (status === 400 || status === 422) return { kind: "validation" } as const;
  return { kind: "unknown" } as const;
}

export function approvalRecovery(detail: RunDetail | null, version: number, now: number) {
  if (!detail) return "unverified";
  if (detail.decision || (detail.kind === "run" && detail.approvalAvailability?.state === "already_decided")) return "recorded";
  const offer = approvalOffer(detail, now);
  if (!offer) return "unavailable";
  return offer.version === version ? "retryable" : "changed";
}
