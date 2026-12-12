import assert from "node:assert/strict";
import test from "node:test";
import { approvalOffer, approvalReply } from "../lib/workspace-approval-ui.ts";
import { readRunDetail } from "../lib/workspace-contract.ts";

const runId = "9a24b5e1-a735-4bf8-8465-9fe17728489b";
const at = "2026-12-07T08:00:00Z";
const full = { run_id: runId, status: "waiting_for_approval", started_at: at,
  approval_availability: { state: "available", request_version: 3, expires_at: null },
  work_order_proposal: { work_order_number: "WO-FIXTURE", title: "Inspect pump", description: "Synthetic inspection", priority: "low" } };
const receipt = { run_id: runId, approval_sync: "pending", approval_decision: { work_order_number: "WO-FIXTURE",
  decision: "approved", decision_reason: "Synthetic decision.", decided_at: at } };
const complete = {
  accounting_state: "complete", model: "fixture-model-v1", provider: "azure_openai",
  observed_model_calls: 1, observed_input_tokens: 0, observed_output_tokens: 0, observed_total_tokens: 0,
  cost_state: "estimated", estimated_cost_usd: "123456789012.123456789012",
  budget: { state: "settled", held_usd: "0.000000000000", unresolved_usd: "0.000000000000", overage: false },
};

test("owned full runs and GET receipts preserve zero and exact decimal strings", () => {
  for (const item of [full, receipt]) {
    const result = readRunDetail({ ...item, usage: complete }, runId);
    assert.equal(result.kind, item === full ? "run" : "receipt");
    assert.deepEqual(result.usage, {
      accountingState: "complete", provider: "azure_openai", model: "fixture-model-v1", calls: 1,
      inputTokens: 0, outputTokens: 0, totalTokens: 0, costState: "estimated",
      estimate: "123456789012.123456789012",
      budget: { state: "settled", held: "0.000000000000", unresolved: "0.000000000000", overage: false },
    });
  }
});

test("partial, unknown, unpriced, legacy and unresolved amounts retain their wire meaning", () => {
  const partial = readRunDetail({ ...full, usage: { ...complete, accounting_state: "partial",
    observed_output_tokens: 9, observed_total_tokens: null, cost_state: "unknown", estimated_cost_usd: null,
    budget: { state: "unresolved", held_usd: "0.030000000001", unresolved_usd: "0.010000000001", overage: true } } }, runId).usage;
  assert.equal(partial?.accountingState, "partial");
  assert.equal(partial?.outputTokens, 9);
  assert.equal(partial?.totalTokens, null);
  assert.equal(partial?.estimate, null);
  assert.deepEqual(partial?.budget, { state: "unresolved", held: "0.030000000001", unresolved: "0.010000000001", overage: true });
  for (const [accounting, cost] of [["complete", "unpriced"], ["legacy", "unknown"], ["unknown", "unknown"], ["no_calls", "not_applicable"]]) {
    const usage = readRunDetail({ ...full, usage: { accounting_state: accounting, cost_state: cost,
      estimated_cost_usd: null, budget: { state: "not_recorded" } } }, runId).usage;
    assert.equal(usage?.accountingState, accounting);
    assert.equal(usage?.costState, cost);
    assert.equal(usage?.estimate, null);
  }
});

test("Groq identity preserves the model and unknown cost", () => {
  const usage = readRunDetail({ ...full, usage: { ...complete, provider: "groq",
    model: "openai/gpt-oss-20b", cost_state: "unknown", estimated_cost_usd: null } }, runId).usage;
  assert.equal(usage?.provider, "groq");
  assert.equal(usage?.model, "openai/gpt-oss-20b");
  assert.equal(usage?.estimate, null);
});

test("omitted, unavailable or malformed usage cannot break an authorized decision view", () => {
  const review = readRunDetail(full, runId);
  assert.equal(Object.hasOwn(review, "usage"), false);
  assert.equal(approvalOffer(review, Date.parse(at))?.version, 3);
  assert.equal(readRunDetail({ ...receipt, usage: null }, runId).usage, null);
  for (const value of [1.2, "1e-12", "0.000000000000\n", "-1.000000000000"]) {
    const malformed = readRunDetail({ ...full, usage: { ...complete, estimated_cost_usd: value } }, runId);
    assert.equal(Object.hasOwn(malformed, "usage"), false);
    assert.equal(approvalOffer(malformed, Date.parse(at))?.version, 3);
  }
  assert.equal(Object.hasOwn(readRunDetail(receipt, runId), "usage"), false);
  assert.throws(() => readRunDetail({ ...full, usage: complete }, "00000000-0000-0000-0000-000000000000"));
});

test("approval POST replies cannot restore financial data", () => {
  const result = approvalReply({ status: 202, body: { ...receipt, usage: complete } }, runId);
  assert.equal(result.kind, "recorded");
  assert.equal(result.kind === "recorded" && Object.hasOwn(result.detail, "usage"), false);
});
