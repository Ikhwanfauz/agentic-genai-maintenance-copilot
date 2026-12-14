import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { readFileSync } from "node:fs";
import { request } from "node:http";
import { createServer } from "node:https";
import { pipeline } from "node:stream";

const origin = new URL(process.env.F32_HTTPS_ORIGIN);
const listenPort = Number(process.env.F32_INGRESS_PORT);
if (origin.href !== `https://127.0.0.1:${origin.port}/` || !origin.port ||
    !Number.isInteger(listenPort) || listenPort < 1024 || listenPort > 65535) {
  throw new Error("Invalid rehearsal ingress address");
}

const cookieName = "__Host-mcv2-reviewer";
const gate = "/_rehearsal/access";
const socketPath = "/run/f32-ingress/next.sock";
const hash = value => createHash("sha256").update(value).digest();
const sign = (key, token) => createHmac("sha256", key).update(token).digest("base64url");
const same = (actual, expected) => timingSafeEqual(hash(actual), hash(expected));
const epoch = () => Math.floor(Date.now() / 1000);
const flags = "Path=/; Secure; HttpOnly; SameSite=Strict";
const removed = `${cookieName}=; ${flags}; Max-Age=0`;
const hop = new Set(["connection", "keep-alive", "transfer-encoding", "upgrade", "te",
  "trailer", "proxy-authenticate", "proxy-authorization", "proxy-connection"]);

function grant() {
  try {
    const { key, code, expires } = JSON.parse(readFileSync("/run/f32-config/reviewer.json", "utf8"));
    const remaining = expires - epoch();
    if (/^[a-f0-9]{64}$/.test(key) && /^[a-f0-9]{48}$/.test(code) &&
        Number.isSafeInteger(expires) && remaining > 0 && remaining <= 28800) {
      return { key, code, expires };
    }
  } catch {
    // Missing, rotated or unreadable grants deny access.
  }
  return null;
}

function authorized(configuration, cookies) {
  const tokens = cookies.filter(cookie => cookie.startsWith(`${cookieName}=`));
  if (!configuration || tokens.length !== 1) return false;
  const value = tokens[0].slice(cookieName.length + 1);
  const pieces = value.match(/^(\d{10})\.([a-f0-9]{32})\.([\w-]{43})$/);
  return Boolean(pieces && Number(pieces[1]) > epoch() && Number(pieces[1]) <= configuration.expires &&
    same(pieces[3], sign(configuration.key, `${pieces[1]}.${pieces[2]}`)));
}

function respond(response, status, body, headers = {}) {
  response.writeHead(status, { "cache-control": "no-store", "content-type": "text/plain; charset=utf-8",
    "x-content-type-options": "nosniff", "referrer-policy": "no-referrer", ...headers });
  response.end(body);
}

async function access(incoming, outgoing, configuration) {
  if (incoming.method === "GET") {
    respond(outgoing, 200, `<!doctype html><html lang="en"><meta charset="utf-8"><title>Private rehearsal</title><main><h1>Private rehearsal</h1><form method="post" action="${gate}"><label>Reviewer code <input name="code" type="password" required autocomplete="off"></label><button>Continue</button></form></main></html>`, {
      "content-type": "text/html; charset=utf-8",
      "content-security-policy": "default-src 'none'; form-action 'self'; frame-ancestors 'none'",
      "referrer-policy": "same-origin",
    });
    return;
  }
  if (incoming.method !== "POST" || incoming.headers.origin !== origin.origin ||
      incoming.headers["content-type"] !== "application/x-www-form-urlencoded") {
    respond(outgoing, 403, "Access denied");
    return;
  }
  let body = "";
  for await (const chunk of incoming) {
    body += chunk;
    if (body.length > 256) {
      respond(outgoing, 413, "Request too large");
      return;
    }
  }
  const codes = new URLSearchParams(body).getAll("code");
  if (!configuration || configuration.expires <= epoch() || codes.length !== 1 ||
      !same(codes[0], configuration.code)) {
    respond(outgoing, 403, "Access denied");
    return;
  }
  const expires = Math.min(epoch() + 3600, configuration.expires);
  const token = `${expires}.${randomBytes(16).toString("hex")}`;
  respond(outgoing, 303, "", { location: "/login",
    "set-cookie": `${cookieName}=${token}.${sign(configuration.key, token)}; ${flags}; Max-Age=${expires - epoch()}` });
}

function forward(incoming, outgoing, cookies) {
  const headers = Object.fromEntries(Object.entries(incoming.headers).filter(([name]) =>
    !hop.has(name) && !incoming.headers.connection?.toLowerCase().split(/\s*,\s*/).includes(name) &&
    !["cookie", "authorization", "forwarded"].includes(name) && !name.startsWith("x-forwarded-")));
  headers["x-forwarded-proto"] = "https";
  headers["x-forwarded-host"] = origin.host;
  headers.cookie = cookies.filter(cookie => !cookie.startsWith(`${cookieName}=`)).join("; ");
  const upstream = request({ socketPath, path: incoming.url, method: incoming.method, headers }, reply => {
    const safe = Object.fromEntries(Object.entries(reply.headers).filter(([name]) => !hop.has(name)));
    safe["cache-control"] = "no-store";
    if (incoming.method === "POST" && incoming.url === "/api/auth/sign-out" && reply.statusCode < 300) {
      safe["set-cookie"] = [...(reply.headers["set-cookie"] ?? []), removed];
    }
    outgoing.writeHead(reply.statusCode, safe);
    pipeline(reply, outgoing, () => {});
  });
  upstream.setTimeout(125000, () => upstream.destroy());
  upstream.on("error", () => {
    if (!outgoing.headersSent) respond(outgoing, 502, "Rehearsal temporarily unavailable");
    else outgoing.destroy();
  });
  outgoing.on("close", () => upstream.destroy());
  pipeline(incoming, upstream, () => {});
}

const server = createServer({ cert: readFileSync("/run/f32-config/tls.crt"),
  key: readFileSync("/run/f32-config/tls.key"), minVersion: "TLSv1.2", requestTimeout: 12000,
  headersTimeout: 8000, maxHeaderSize: 16384 }, (incoming, outgoing) => {
  if (incoming.headers.host !== origin.host || !incoming.url.startsWith("/") || incoming.url.startsWith("//")) {
    respond(outgoing, 421, "Invalid rehearsal origin");
    return;
  }
  const configuration = grant();
  if (incoming.url === gate) {
    access(incoming, outgoing, configuration).catch(() => {
      if (!outgoing.headersSent) respond(outgoing, 400, "Invalid reviewer request");
    });
    return;
  }
  const cookies = (incoming.headers.cookie ?? "").split(/;\s*/);
  if (!authorized(configuration, cookies)) {
    const page = incoming.method === "GET" && incoming.headers.accept?.includes("text/html");
    respond(outgoing, page ? 303 : 403, "Reviewer access required", {
      "set-cookie": removed, ...(page ? { location: gate } : {}),
    });
    return;
  }
  forward(incoming, outgoing, cookies);
});
server.on("upgrade", (_request, socket) => socket.destroy());
server.on("connect", (_request, socket) => socket.destroy());
server.listen(listenPort, "0.0.0.0");
