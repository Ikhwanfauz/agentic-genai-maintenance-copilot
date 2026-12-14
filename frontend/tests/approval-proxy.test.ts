import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";
import ts from "typescript";
import * as boundary from "../lib/auth-boundary.ts";
import * as scope from "../lib/workspace-scope.ts";

const origin = "http://127.0.0.1:13144";
const upstream = "http://127.0.0.1:18044";
const run = "9a24b5e1-a735-4bf8-8465-9fe17728489b";
const anotherRun = "cbf53286-6dae-448e-8a07-e95cab0e87e6";
const source = readFileSync(new URL("../app/api/backend/[...path]/route.ts", import.meta.url), "utf8");
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;

function fixture(options: { role?: "operator" | "supervisor"; revokedAfterMfa?: boolean; rotatedAfterMfa?: boolean;
  invalidCode?: boolean; upstreamStatus?: number; budget?: boolean; persistenceError?: boolean;
  signingError?: boolean; lostResponse?: boolean; missingKey?: boolean } = {}) {
  const role = options.role ?? "supervisor";
  const events: string[] = [];
  const minted: Record<string, unknown>[] = [];
  const spent = new Set<string>();
  let forwarded: Record<string, unknown> | null = null;
  const marker = (id: string) => (id === "session-a" ? "A" : "B").repeat(43);
  const exports: Record<string, unknown> = {};
  const mockAuth = { api: {
    getSession: async (request: { headers: Headers; query?: { disableCookieCache: boolean } }) => {
      events.push(request.query?.disableCookieCache ? "session-fresh" : "session");
      if (request.headers.get("cookie") === "revoked" || (request.query?.disableCookieCache && options.revokedAfterMfa)) return null;
      const id = request.query?.disableCookieCache && options.rotatedAfterMfa ? "session-b" : request.headers.get("cookie")!;
      return { session: { id }, user: { id: id === "session-b" ? "subject-b" : "subject-a", twoFactorEnabled: true } };
    },
    signJWT: async ({ body }: { body: { payload: Record<string, unknown> } }) => {
      if (body.payload.purpose === "approval") {
        events.push("approval-sign");
        if (options.signingError) throw new Error("Fixture signer unavailable");
      }
      minted.push(body.payload);
      return { token: body.payload.purpose === "api" ? "synthetic-api-proof" : "synthetic-approval-proof" };
    },
    verifyTOTP: async ({ body }: { body: { code: string; trustDevice: boolean } }) => {
      events.push("totp");
      assert.equal(body.trustDevice, false);
      if (options.invalidCode) throw new Error("Fixture invalid MFA");
      return { user: { id: "subject-a" } };
    },
  } };
  function loadModule(id: string) {
    if (id.endsWith("/auth")) return { getAuth: () => ({ auth: mockAuth, database: {}, webOrigin: origin, apiOrigin: upstream, tokenSeconds: 600 }) };
    if (id.endsWith("/auth-boundary")) return { ...boundary, reserveTotpAttempt: async () => { events.push("attempt"); return options.budget ?? true; } };
    if (id.endsWith("/approval-totp-replay")) return {
      readApprovalReplayKey: () => {
        if (options.missingKey) throw new Error("Fixture key unavailable");
      },
      beginApprovalTotpVerification: async () => { events.push("clock"); },
      claimApprovalTotp: async (_db: unknown, issuer: string, subject: string, code: string) => {
        events.push("claim");
        if (options.persistenceError) throw new Error("Fixture database unavailable");
        const fingerprint = `${issuer}:${subject}:${code}`;
        if (spent.has(fingerprint)) return false;
        spent.add(fingerprint);
        return true;
      },
    };
    if (id.endsWith("/workspace-scope")) return scope;
    if (id.endsWith("/workspace-identity")) return {
      workspaceContext: (id: string) => marker(id),
      workspaceToken: async (_auth: unknown, sessionId: string, subject: string) =>
        (await mockAuth.api.signJWT({ body: { payload: { purpose: "api", sub: subject, sid: sessionId } } })).token,
      verifiedWorkspaceIdentity: async (apiOrigin: string, token: string) => {
        assert.equal(apiOrigin, upstream);
        assert.equal(token, "synthetic-api-proof");
        events.push("role");
        return { role, canStart: true };
      },
    };
    throw new Error(`Unexpected test module ${id}`);
  }
  runInNewContext(compiled, { exports, require: loadModule, URL, Headers, AbortSignal,
    fetch: async (url: URL, init: RequestInit) => {
      events.push("post");
      assert.match(url.pathname, /^\/agent\/runs\/[0-9a-f-]+\/approval$/);
      assert.equal(new Headers(init.headers).get("authorization"), "Bearer synthetic-approval-proof");
      forwarded = JSON.parse(String(init.body));
      if (options.lostResponse) throw new Error("Fixture response lost");
      return Response.json({ fixture: true }, { status: options.upstreamStatus ?? 202 });
    },
  });
  const post = exports.POST as (r: Request, context: { params: Promise<{ path: string[] }> }) => Promise<Response>;
  return { events, minted, forwarded: () => forwarded,
    submit: (expected: string | null = marker("session-a"), cookie = "session-a", requestOrigin = origin,
      runId = run, code = "123456") => {
      const headers = new Headers({ origin: requestOrigin, cookie, "content-type": "application/json" });
      if (expected !== null) headers.set(scope.workspaceContextHeader, expected);
      return post(new Request(`${origin}/api/backend/agent/runs/${runId}/approval`, {
        method: "POST", headers, body: JSON.stringify({ request_version: 2, decision: "approved", decision_reason: "Synthetic test", totp: code }),
      }), { params: Promise.resolve({ path: ["agent", "runs", runId, "approval"] }) });
    },
  };
}

test("approval rejects missing or changed context before spending an MFA attempt", async () => {
  for (const [header, cookie] of [[null, "session-a"], ["A".repeat(43), "session-b"]] as const) {
    const mock = fixture();
    const response = await mock.submit(header, cookie);
    assert.equal(response.status, 409);
    assert.equal(response.headers.get(scope.workspaceChangedHeader), "1");
    assert.ok(!mock.events.includes("attempt") && !mock.events.includes("totp") && !mock.events.includes("post"));
  }
});

test("approval denies non-Supervisors, revoked sessions and foreign Origin without spending MFA", async () => {
  const operator = fixture({ role: "operator" });
  assert.equal((await operator.submit()).status, 403);
  const revoked = fixture();
  assert.equal((await revoked.submit(null, "revoked")).status, 401);
  const foreign = fixture();
  assert.equal((await foreign.submit(null, "session-a", "http://other.invalid")).status, 403);
  for (const mock of [operator, revoked, foreign]) assert.ok(!mock.events.includes("attempt") && !mock.events.includes("post"));
});

test("the same current session is required after MFA and before signing the run-bound proof", async () => {
  for (const [options, status] of [[{ revokedAfterMfa: true }, 401], [{ rotatedAfterMfa: true }, 409]] as const) {
    const mock = fixture(options);
    assert.equal((await mock.submit()).status, status);
    assert.ok(mock.events.includes("totp") && mock.events.includes("session-fresh") && !mock.events.includes("claim"));
    assert.equal(mock.minted.length, 1);
  }
});

test("invalid proof and exhausted attempts have the scoped MFA denial marker", async () => {
  for (const options of [{ invalidCode: true }, { budget: false }]) {
    const mock = fixture(options);
    const response = await mock.submit();
    assert.equal(response.status, 403);
    assert.equal(response.headers.get(scope.workspaceApprovalMfaHeader), "1");
    assert.ok(!mock.events.includes("post") && !mock.events.includes("claim"));
    if (options.budget === false) assert.ok(!mock.events.includes("totp"));
  }
});

test("verified approval uses distinct run-bound proof and keeps upstream response opaque to secrets", async () => {
  for (const upstreamStatus of [200, 202, 409]) {
    const mock = fixture({ upstreamStatus });
    const response = await mock.submit();
    assert.equal(response.status, upstreamStatus);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.deepEqual(mock.events, ["session", "role", "attempt", "clock", "totp", "session-fresh", "claim", "approval-sign", "post"]);
    assert.deepEqual(mock.forwarded(), { request_version: 2, decision: "approved", decision_reason: "Synthetic test" });
    assert.equal(mock.minted[0].purpose, "api");
    assert.equal(mock.minted[1].purpose, "approval");
    assert.equal(mock.minted[1].run_id, run);
    assert.equal(Number(mock.minted[1].exp) - Number(mock.minted[1].iat), 120);
    assert.deepEqual(await response.json(), { fixture: true });
  }
});

test("a claimed code cannot authorize another run or session for the same principal", async () => {
  const mock = fixture();
  assert.equal((await mock.submit()).status, 202);
  const replay = await mock.submit("B".repeat(43), "other-session", origin, anotherRun);
  assert.equal(replay.status, 403);
  assert.equal(replay.headers.get(scope.workspaceApprovalMfaHeader), "1");
  assert.equal(mock.events.filter(event => event === "approval-sign").length, 1);
});

test("failure of replay storage or missing configuration fails closed before approval signing", async () => {
  for (const options of [{ persistenceError: true }, { missingKey: true }]) {
    const mock = fixture(options);
    assert.equal((await mock.submit()).status, 503);
    assert.ok(!mock.events.includes("approval-sign") && !mock.events.includes("post"));
  }
});

test("signing failure or a lost response leaves the claim spent, and a fresh code can proceed", async () => {
  for (const options of [{ signingError: true }, { lostResponse: true }]) {
    const mock = fixture(options);
    assert.equal((await mock.submit()).status, 503);
    assert.equal((await mock.submit()).status, 403);
    options.signingError = false;
    options.lostResponse = false;
    assert.equal((await mock.submit(undefined, undefined, undefined, run, "654321")).status, 202);
    assert.equal(mock.events.filter(event => event === "approval-sign").length, 2);
  }
});
