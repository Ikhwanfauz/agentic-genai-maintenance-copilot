import assert from "node:assert/strict";
import test from "node:test";
import { approvalOffer, approvalRecovery, approvalReply } from "../lib/workspace-approval-ui.ts";
import { normalizeApprovalReason, validApprovalReason } from "../lib/workspace-approval.ts";
import { readRun } from "../lib/workspace-contract.ts";
import { WorkspaceScope } from "../lib/workspace-scope.ts";

const id = "9a24b5e1-a735-4bf8-8465-9fe17728489b";
const at = "2026-12-07T08:00:00Z";
const expiry = "2026-12-07T08:15:00Z";
const now = Date.parse(at);
const decision = { work_order_number: "WO-SYNTHETIC", decision: "approved", decision_reason: "Synthetic evidence reviewed.", decided_at: at };
const receipt = (sync: string) => ({ run_id: id, approval_sync: sync, approval_decision: decision });
const detail = (availability: unknown = { state: "available", request_version: 3, expires_at: expiry }) => readRun({
  run_id: id, status: "waiting_for_approval", started_at: at, approval_availability: availability,
  work_order_proposal: { work_order_number: "WO-SYNTHETIC", title: "Inspect pump", description: "Synthetic inspection", priority: "low" },
}, id);

test("all approval response shapes preserve the distinction between a recorded receipt and an error", () => {
  for (const [status, sync] of [[202, "pending"], [200, "completed"], [409, "blocked"]] as const) {
    const result = approvalReply({ status, body: receipt(sync) }, id);
    assert.equal(result.kind, "recorded");
    assert.equal(result.kind === "recorded" && result.detail.sync, sync);
  }
  assert.equal(approvalReply({ status: 200, body: { ...receipt("completed"), status: "completed", started_at: at } }, id).kind, "recorded");
  assert.equal(approvalReply({ status: 409, body: { detail: "Version conflict" } }, id).kind, "conflict");
  assert.equal(approvalReply({ status: 202, body: receipt("blocked") }, id).kind, "unknown");
  assert.equal(approvalReply({ status: 200, body: { ...receipt("completed"), run_id: "another-run" } }, id).kind, "unknown");
  assert.equal(approvalReply({ status: 503, body: null }, id).kind, "unknown");
  assert.equal(approvalReply({ status: 403, body: null }, id).kind, "mfa");
  assert.equal(approvalReply({ status: 422, body: null }, id).kind, "validation");
});

test("an expired or unavailable approval never offers a decision even on a waiting checkpoint", () => {
  assert.equal(approvalOffer(detail(), now)?.version, 3);
  assert.equal(approvalOffer(detail(), Date.parse(expiry)), null);
  for (const state of ["expired", "unavailable", "already_decided"]) assert.equal(approvalOffer(detail({ state }), now), null);
  assert.equal(approvalOffer(readRun(receipt("pending"), id), now), null);
});

test("authoritative refresh permits only explicit retry of the same eligible version", () => {
  assert.equal(approvalRecovery(null, 3, now), "unverified");
  assert.equal(approvalRecovery(detail(), 3, now), "retryable");
  assert.equal(approvalRecovery(detail(), 2, now), "changed");
  assert.equal(approvalRecovery(detail(), 3, Date.parse(expiry)), "unavailable");
  assert.equal(approvalRecovery(detail({ state: "already_decided" }), 3, now), "recorded");
  for (const sync of ["pending", "blocked", "completed"]) assert.equal(approvalRecovery(readRun(receipt(sync), id), 3, now), "recorded");
});

test("an account switch or role downgrade invalidates pending approval results", () => {
  for (const replacement of ["another-supervisor-session", "operator-role"]) {
    const previous = new WorkspaceScope("supervisor-session");
    const delayed = approvalReply({ status: 202, body: receipt("pending") }, id);
    assert.equal(delayed.kind, "recorded");
    previous.invalidate();
    assert.equal(previous.permits(previous.context), false);
    assert.equal(new WorkspaceScope(replacement).permits(previous.context), false);
  }
});

test("reason bounds are applied after normalization and count Unicode code points", () => {
  assert.equal(normalizeApprovalReason("  Check   the\n pump  "), "Check the pump");
  assert.equal(validApprovalReason(normalizeApprovalReason(" x \n ")), false);
  assert.equal(validApprovalReason("a".repeat(2000)), true);
  assert.equal(validApprovalReason("a".repeat(2001)), false);
  assert.equal(validApprovalReason("🔧".repeat(2000)), true);
});
