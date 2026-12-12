import assert from "node:assert/strict";
import test from "node:test";
import { readRun } from "../lib/workspace-contract.ts";
import { workspaceRunPath, WorkspaceApprovalAttempts } from "../lib/workspace-approval.ts";

const id = "9a24b5e1-a735-4bf8-8465-9fe17728489b";
const started = "2026-12-07T15:00:00Z";
const body = (version = 2, decision = "approved", reason = "Confirm the synthetic inspection.", totp = "123456") =>
  JSON.stringify({ request_version: version, decision, decision_reason: reason, totp });
const available = { state: "available", request_version: 2, expires_at: "2026-12-07T15:10:00Z" };
const detail = (state: unknown = available) => ({ run_id: id, started_at: started, status: "waiting_for_approval", approval_availability: state });
const receipt = (sync: string) => ({ run_id: id, approval_sync: sync, approval_decision: {
  work_order_number: "WO-FIXTURE", decision: "approved", decision_reason: "Confirm the synthetic inspection.", decided_at: started,
} });
const now = Date.parse(started);

test("availability decoder requires a valid available version and keeps receipt shapes intact", () => {
  const result = readRun(detail(), id);
  assert.ok(result.kind === "run");
  assert.deepEqual(result.approvalAvailability, { state: "available", version: 2, expiresAt: available.expires_at });
  assert.throws(() => readRun(detail({ ...available, request_version: 0 }), id));
  assert.throws(() => readRun(detail({ state: "available", request_version: 2 }), id));
  assert.equal(readRun(receipt("blocked"), id).kind, "receipt");
  assert.equal(workspaceRunPath(`/api/backend/agent/runs/${id}/approval`, true), id);
  assert.equal(workspaceRunPath(`/api/backend/agent/runs/${id}/approval?other=1`, true), null);
});

test("ambiguity requires a later GET and the same normalized intent with a supplied proof", () => {
  const attempts = new WorkspaceApprovalAttempts();
  const initial = attempts.begin(id, body());
  assert.ok(initial);
  assert.ok(!JSON.stringify(initial).includes("123456"));
  assert.equal(attempts.verification(id), null);
  assert.equal(attempts.begin(id, body()), null);
  attempts.finish(initial, 503, null, false);
  assert.equal(attempts.begin(id, body()), null);
  const verification = attempts.verification(id);
  assert.ok(verification);
  attempts.confirm(verification, detail(), now);
  for (const changed of [body(3), body(2, "rejected"), body(2, "A different reason."), body(2, "approved", "Confirm the synthetic inspection.", "")]) {
    assert.equal(attempts.begin(id, changed), null);
  }
  assert.ok(attempts.begin(id, body(2, "approved", "  Confirm the synthetic\ninspection. ", "654321")));
});

test("expired or mismatched eligibility and authoritative recorded decisions prevent retries", () => {
  for (const result of [detail({ ...available, request_version: 3 }), detail({ ...available, expires_at: started }),
    detail({ state: "expired" }), detail({ state: "unavailable" }), detail({ state: "already_decided" }),
    receipt("pending"), receipt("completed"), receipt("blocked"), null]) {
    const attempts = new WorkspaceApprovalAttempts();
    const initial = attempts.begin(id, body());
    assert.ok(initial);
    attempts.finish(initial, 503, null, false);
    const verification = attempts.verification(id);
    assert.ok(verification);
    attempts.confirm(verification, result, now);
    assert.equal(attempts.begin(id, body()), null);
  }
});

test("a later recorded receipt outranks previous eligibility and a stale GET cannot unlock a newer attempt", () => {
  const attempts = new WorkspaceApprovalAttempts();
  const initial = attempts.begin(id, body());
  assert.ok(initial);
  attempts.finish(initial, 503, null, false);
  const verification = attempts.verification(id);
  assert.ok(verification);
  attempts.confirm(verification, detail(), now);
  const retry = attempts.begin(id, body());
  assert.ok(retry);
  attempts.finish(retry, 409, receipt("blocked"), false);
  attempts.confirm(verification, detail(), now);
  assert.equal(attempts.begin(id, body()), null);
});
