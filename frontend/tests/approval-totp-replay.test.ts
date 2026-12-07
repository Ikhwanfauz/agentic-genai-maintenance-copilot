import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";
import test from "node:test";
import { createOTP } from "@better-auth/utils/otp";
import type { Pool } from "pg";
import { approvalReplayRetentionSeconds, beginApprovalTotpVerification, readApprovalReplayKey } from "../lib/approval-totp-replay.ts";

test("installed verifier accepts exactly the adjacent steps and the hold covers the worst case", async t => {
  const period = 30_000;
  const step = 1_800_000_000_000;
  const now = t.mock.method(Date, "now", () => step);
  const otp = createOTP("offline-fixture-only-key-for-window-test");
  const code = await otp.totp();
  for (const [offset, accepted] of [
    [-period - 1, false], [-period, true], [0, true], [2 * period - 1, true], [2 * period, false],
  ] as const) {
    now.mock.mockImplementation(() => step + offset);
    assert.equal(await otp.verify(code), accepted);
    assert.equal(await otp.verify(code), accepted);
  }
  // Fast and slow replicas can differ by 4s. The clock-checked transaction allows at most 5s.
  assert.ok(approvalReplayRetentionSeconds * 1000 > 3 * period + 4_000 + 5_000);
});

test("replay key requires exactly 32 canonical base64url bytes", () => {
  const key = randomBytes(32);
  const id = createHash("sha256").update(key).digest("hex").slice(0, 32);
  assert.deepEqual(readApprovalReplayKey(key.toString("base64url"), id), key);
  assert.throws(() => readApprovalReplayKey(key.toString("base64url"), "unknown-id"), /not configured/);
  for (const rejected of ["", key.toString("base64"), randomBytes(31).toString("base64url"), "x".repeat(43)]) {
    assert.throws(() => readApprovalReplayKey(rejected, id), /not configured/);
  }
});

test("verification clock rejects excessive skew and missing or failing timestamps", async t => {
  t.mock.method(Date, "now", () => 10_000);
  function database(now_ms?: number): Pool {
    return { query: async () => ({ rows: [{ now_ms }] }) } as unknown as Pool;
  }
  await beginApprovalTotpVerification(database(8_000));
  for (const db of [database(7_999), database(12_001), database()]) {
    await assert.rejects(beginApprovalTotpVerification(db), /clock check failed/);
  }
  const failed = { query: async () => { throw new Error("Fixture persistence outage"); } } as unknown as Pool;
  await assert.rejects(beginApprovalTotpVerification(failed), /persistence outage/);
});
