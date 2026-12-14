import assert from "node:assert/strict";
import test from "node:test";
import { pollBudget, pollDelays, readHistory, readIdentity, readRun, shouldPoll, startFailure, startPayload } from "../lib/workspace-contract.ts";
import { formatRunTime, historyLinkName, runLabels } from "../lib/workspace-presentation.ts";

const id = "9a24b5e1-a735-4bf8-8465-9fe17728489b";
const peer = "9a24b5e1-a735-4bf8-8465-9fe177284890";
const time = "2026-12-07T02:25:00.234991Z";
const decision = { work_order_number: "WO-FIXTURE-1", decision: "approved", decided_at: time,
  decision_reason: "Synthetic review approved an inspection proposal.", decided_by: "private-actor" };
const full = { run_id: id, thread_id: "private-thread", status: "completed", started_at: time,
  completed_at: time, approval_sync: "completed", approval_decision: decision,
  diagnosis: { asset_code: "P-101", outcome: "diagnosis", summary: "Synthetic vibration observation.",
    confidence: "low", confidence_rationale: "One indicative fixture.", likely_causes: ["Synthetic alignment concern"],
    evidence: [{ source_type: "sensor_analysis", source_id: "P-101-fixture", summary: "Synthetic evidence.", citation: "sensor:P-101-fixture" }],
    safety_notes: ["Review the asset operating context before action."], abstention_reason: null },
  work_order_proposal: { work_order_number: "WO-FIXTURE-1", title: "Inspect alignment", description: "Synthetic inspection.", priority: "low" },
};

test("workspace accepts only verified identity vocabulary and projects history for the returned scope", () => {
  assert.deepEqual(readIdentity({ role: "operator", can_start_investigation: true, email: "private" }),
    { role: "operator", canStart: true });
  assert.throws(() => readIdentity({ role: "admin", can_start_investigation: true }));
  assert.deepEqual(readHistory({ items: [], next_cursor: null }), { items: [], nextCursor: null });
  const history = readHistory({ items: [{ run_id: id, status: "unknown", started_at: time,
    completed_at: null, owner_id: "private" }], next_cursor: "next_A" });
  assert.deepEqual(history, { items: [{ id, status: "unknown", started: time, completed: null }], nextCursor: "next_A" });
  assert.throws(() => readHistory({ items: [], next_cursor: "https://example.invalid" }));
  assert.throws(() => readHistory({ items: Array(51).fill({}), next_cursor: null }));
});

test("recruiter preview remains an Operator identity with a validated mode revision", () => {
  const demo = { mode: "supervisor_preview", revision: 2 };
  const identity = { role: "operator", can_start_investigation: false, recruiter_demo: demo };
  assert.deepEqual(readIdentity(identity), { role: "operator", canStart: false, demo });
  assert.equal(readIdentity({ ...identity, can_start_investigation: true,
    recruiter_demo: { mode: "operator", revision: 1 } }).canStart, true);
  for (const invalid of [
    { ...identity, role: "supervisor" },
    { ...identity, can_start_investigation: true },
    { ...identity, recruiter_demo: { ...demo, revision: 0 } },
    { ...identity, recruiter_demo: { ...demo, mode: "supervisor" } },
  ]) assert.throws(() => readIdentity(invalid));
});

test("run details project only the two controlled interruption messages", () => {
  const failed = { run_id: id, status: "failed", started_at: time, completed_at: time,
    error_message: "The investigation was interrupted before it started. You can try again." };
  const before = readRun(failed);
  assert.equal(before.kind === "run" && before.interruption, "before_checkpoint");
  const after = readRun({ ...failed, error_message: "The investigation was interrupted and was not retried." });
  assert.equal(after.kind === "run" && after.interruption, "after_checkpoint");
  const unknown = readRun({ ...failed, error_message: "Unexpected backend details." });
  assert.equal(unknown.kind === "run" && unknown.interruption, undefined);
});

test("history link names identify each run using its visible UTC start and persisted status", () => {
  const date = formatRunTime("2026-12-07T10:25:00+08:00");
  assert.equal(date, formatRunTime(time));
  assert.match(date, /7 Dec 2026.*02:25 UTC/);
  for (const [status, label] of Object.entries(runLabels)) {
    const page = readHistory({ items: [{ run_id: id, status, started_at: time, completed_at: null }], next_cursor: null });
    const run = page.items[0];
    assert.equal(historyLinkName(run), `Investigation started ${date}, ${label}, run reference ${id}`);
    assert.notEqual(historyLinkName(run), historyLinkName({ ...run, id: peer }));
  }
});

test("run decoding separates the full case file from pending and blocked receipts", () => {
  const run = readRun(full, id);
  assert.equal(run.kind, "run");
  assert.equal(run.kind === "run" && run.diagnosis?.evidence[0].citation, "sensor:P-101-fixture");
  assert.equal(run.kind === "run" && run.proposal?.title, "Inspect alignment");
  assert.ok(!JSON.stringify(run).includes("private-"));
  for (const sync of ["pending", "blocked"]) {
    const receipt = readRun({ run_id: id, approval_sync: sync, approval_decision: decision }, id);
    assert.equal(receipt.kind, "receipt");
    assert.equal(receipt.sync, sync);
    assert.ok(!("diagnosis" in receipt));
  }
  assert.throws(() => readRun(full, peer));
  assert.equal(readRun({ run_id: id, approval_sync: "completed", approval_decision: decision }).sync, "completed");
  assert.throws(() => readRun({ run_id: id, approval_sync: "pending" }));
});

test("abstention stays distinct from a diagnosis and preserves the evidence gap", () => {
  const run = readRun({ ...full, status: "abstained", approval_sync: null, approval_decision: null,
    work_order_proposal: null, diagnosis: { ...full.diagnosis, outcome: "insufficient_evidence",
      evidence: [], likely_causes: [], abstention_reason: "No usable engineering guidance." } });
  assert.equal(run.kind === "run" && run.diagnosis?.abstention, "No usable engineering guidance.");
  assert.equal(run.kind === "run" && run.proposal, null);
});

test("start normalization sends only permitted input and treats ambiguous results as unknown", () => {
  assert.deepEqual(startPayload("  Check \n this pump  ", " p-101 "), { body: { user_query: "Check this pump", asset_code: "P-101" } });
  assert.deepEqual(startPayload("Question", ""), { body: { user_query: "Question" } });
  for (const [question, asset] of [[" ", ""], ["x".repeat(4001), ""], ["Check", "P-1"], ["Check", "../P-101"]]) {
    assert.ok("error" in startPayload(question, asset));
  }
  for (const status of [408, 409, 500, 503, 504]) assert.equal(startFailure(status), "unknown");
  assert.equal(startFailure(422), "validation");
  assert.equal(startFailure(403), "access");
});

test("polling is bounded and continues only for a running case or pending reconciliation", () => {
  const waiting = readRun({ ...full, status: "waiting_for_approval", approval_sync: null, completed_at: null });
  const running = readRun({ ...full, status: "running", approval_sync: null, completed_at: null });
  const pending = readRun({ run_id: id, approval_sync: "pending", approval_decision: decision });
  const blocked = readRun({ run_id: id, approval_sync: "blocked", approval_decision: decision });
  assert.equal(pollDelays.length, 6);
  assert.ok(pollDelays.reduce<number>((total, delay) => total + delay, 0) <= pollBudget);
  assert.equal(shouldPoll(waiting, null, false), false);
  assert.equal(shouldPoll(running, 503, false), true);
  assert.equal(shouldPoll(pending, null, false), true);
  assert.equal(shouldPoll(blocked, null, false), false);
  assert.equal(shouldPoll(null, 409, true), true);
  assert.equal(shouldPoll(null, 409, false), false);
  assert.equal(shouldPoll(running, 404, true), false);
  assert.equal(shouldPoll(pending, 403, false), false);
});
