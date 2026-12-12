import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";
import { base32 } from "@better-auth/utils/base32";
import { createOTP } from "@better-auth/utils/otp";
import { createMaintenanceAuth } from "../lib/auth.ts";
import { allowedAuthRoute, apiTarget, authReply, historyQuery, sameOriginWrite } from "../lib/auth-boundary.ts";

const origin = "https://m2.example.invalid";
const audience = "maintenance-copilot-api";

test("browser entry points exclude user creation, management and token endpoints", () => {
  for (const path of [
    "/token", "/get-session", "/sign-up/email", "/admin/create-user", "/sign-jwt",
    "/request-password-reset", "/reset-password", "/two-factor/disable",
    "/two-factor/get-totp-uri", "/two-factor/generate-backup-codes", "/two-factor/verify-backup-code",
  ]) {
    assert.equal(allowedAuthRoute(path, "GET"), false);
    assert.equal(allowedAuthRoute(path, "POST"), false);
  }
  assert.equal(allowedAuthRoute("/jwks", "GET"), true);
  assert.equal(allowedAuthRoute("/two-factor/verify-totp", "POST"), true);
  const original = new Response(null, {
    headers: { "set-cookie": "session=fixture; HttpOnly; Secure", "set-auth-jwt": "fixture" },
  });
  const safe = authReply("/sign-in/email", original, { token: "fixture", twoFactorRedirect: true });
  assert.equal(safe.headers.get("set-auth-jwt"), null);
  assert.equal(safe.headers.getSetCookie().length, 1);
  assert.equal(safe.headers.get("cache-control"), "no-store");
  return safe.json().then(body => assert.deepEqual(body, { ok: true, twoFactorRedirect: true }));
});

test("private proxy fixes routes and requires the exact origin for browser writes", () => {
  const run = "9a24b5e1-a735-4bf8-8465-9fe17728489b";
  assert.deepEqual(apiTarget(["agent", "runs", run, "approval"], "POST"), {
    path: `/agent/runs/${run}/approval`, approval: run,
  });
  assert.equal(apiTarget(["https:", "attacker.invalid"], "GET"), undefined);
  assert.equal(apiTarget(["agent", "runs", "../assets"], "GET"), undefined);
  assert.equal(apiTarget(["agent", "runs", run, "approval"], "GET"), undefined);
  assert.equal(sameOriginWrite(new Request(origin), origin), false);
  assert.equal(sameOriginWrite(new Request(origin, { headers: { Origin: "https://other.invalid" } }), origin), false);
  assert.equal(sameOriginWrite(new Request(origin, { headers: { Origin: origin } }), origin), true);
});

test("only the exact history GET can forward the two bounded paging parameters", () => {
  assert.deepEqual(apiTarget(["agent", "runs"], "GET"), { path: "/agent/runs" });
  assert.equal(apiTarget(["agent", "runs"], "POST"), undefined);
  assert.equal(apiTarget(["agent", "runs", "extra"], "GET"), undefined);
  assert.equal(apiTarget(["auth", "me"], "GET"), undefined);
  assert.equal(historyQuery(new URLSearchParams())?.toString(), "");
  assert.equal(historyQuery(new URLSearchParams("limit=50&cursor=YWI-"))?.toString(), "limit=50&cursor=YWI-");
  for (const query of ["owner=peer", "limit=0", "limit=51", "limit=1&limit=2", "cursor=", "cursor=a%2Bb", "cursor=a&cursor=b", `cursor=${"a".repeat(257)}`]) {
    assert.equal(historyQuery(new URLSearchParams(query)), undefined);
  }
});

test("Better Auth performs real invite provisioning, secure session and TOTP checks offline", async () => {
  const db = new DatabaseSync(":memory:");
  const auth = createMaintenanceAuth(db, origin, randomBytes(32).toString("hex"), 8, audience);
  const email = "supervisor@example.invalid";
  const password = randomBytes(16).toString("hex");
  const cookies = new Map<string, string>();
  const headers = () => new Headers({
    Origin: origin, Cookie: [...cookies].map(entry => entry.join("=")).join("; "),
  });
  const request = async (path: string, body?: Record<string, unknown>) => {
    const inputHeaders = headers();
    inputHeaders.set("Content-Type", "application/json");
    const result = await auth.handler(new Request(`${origin}/api/auth${path}`, {
      method: body ? "POST" : "GET", headers: inputHeaders,
      body: body ? JSON.stringify(body) : undefined,
    }));
    for (const cookie of result.headers.getSetCookie()) {
      const [pair] = cookie.split(";");
      const at = pair.indexOf("=");
      if (at > 0) cookies.set(pair.slice(0, at), pair.slice(at + 1));
    }
    return result;
  };
  try {
    await (await auth.$context).runMigrations();
    assert.equal((await request("/sign-up/email", { email, password, name: "Fixture" })).ok, false);
    const { user } = await auth.api.createUser({ body: { email, password, name: "Fixture" } });
    const signIn = await request("/sign-in/email", { email, password });
    assert.equal(signIn.ok, true);
    assert.equal(signIn.headers.getSetCookie().some(
      cookie => /session_token/i.test(cookie) && /HttpOnly/i.test(cookie) && /Secure/i.test(cookie),
    ), true);
    const session = await auth.api.getSession({ headers: headers() });
    assert.equal(session?.user.id === user.id, true);
    const expires = new Date(session!.session.expiresAt).getTime();
    const created = new Date(session!.session.createdAt).getTime();
    assert.ok(Math.abs(expires - created - 8 * 3600_000) < 1000);
    for (const path of ["/token", "/get-session"]) {
      const result = await request(path);
      assert.equal(result.ok, false);
      assert.equal(result.headers.get("set-auth-jwt"), null);
    }
    const enrolled = await request("/two-factor/enable", { password });
    assert.equal(enrolled.ok, true);
    const setup = new URL((await enrolled.json()).totpURI);
    const totp = createOTP(base32.decode(setup.searchParams.get("secret")!));
    const code = await totp.totp();
    await assert.rejects(auth.api.verifyTOTP({
      headers: headers(), body: { code: code === "000000" ? "000001" : "000000" },
    }));
    assert.equal((await request("/two-factor/verify-totp", { code, trustDevice: false })).ok, true);
    assert.equal((await auth.api.getSession({ headers: headers() }))?.user.twoFactorEnabled, true);
    assert.equal((await request("/two-factor/enable", { password })).ok, false);
    const { token } = await auth.api.signJWT({
      body: { payload: { sub: user.id, iat: Math.floor(Date.now() / 1000), purpose: "api" } },
    });
    const { payload } = await auth.api.verifyJWT({ body: { token } });
    assert.equal(payload?.sub === user.id, true);
    assert.equal(payload?.aud, audience);
    assert.equal((await request("/jwks")).ok, true);
    assert.equal((await request("/sign-out", {})).ok, true);
    assert.equal(await auth.api.getSession({ headers: headers() }), null);
  } finally {
    db.close();
  }
});
