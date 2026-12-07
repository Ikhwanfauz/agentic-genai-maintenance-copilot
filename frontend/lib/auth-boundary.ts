import type { Pool } from "pg";

const browserRoutes: Record<string, string> = {
  "/jwks": "GET",
  "/sign-in/email": "POST",
  "/sign-out": "POST",
  "/two-factor/enable": "POST",
  "/two-factor/verify-totp": "POST",
};

export function allowedAuthRoute(path: string, method: string): boolean {
  return Object.hasOwn(browserRoutes, path) && browserRoutes[path] === method;
}

export function sameOriginWrite(request: Request, origin: string): boolean {
  return request.headers.get("origin") === origin;
}

export function sessionHeaders(request: Request): Headers {
  const headers = new Headers();
  for (const name of ["cookie", "origin"] as const) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  return headers;
}

export function reply(value: unknown, status = 200, headers = new Headers()): Response {
  headers.set("Cache-Control", "no-store");
  return Response.json(value, { status, headers });
}

export function authReply(path: string, original: Response, body: Record<string, unknown>): Response {
  const safeHeaders = new Headers();
  for (const cookie of original.headers.getSetCookie()) safeHeaders.append("Set-Cookie", cookie);
  if (!original.ok) return reply({ detail: "Authentication request failed." }, original.status, safeHeaders);
  if (path === "/two-factor/enable") {
    return reply({ totpURI: body.totpURI }, 200, safeHeaders);
  }
  return reply({ ok: true, twoFactorRedirect: body.twoFactorRedirect === true }, 200, safeHeaders);
}

export async function reserveTotpAttempt(
  database: Pool, issuer: string, subject: string, supervisorOnly: boolean,
): Promise<boolean> {
  const result = await database.query(
    `INSERT INTO public.auth_mfa_attempts AS budget (principal_id, window_started_at, attempts)
     SELECT id, CURRENT_TIMESTAMP, 1 FROM public.auth_principals
     WHERE issuer = $1 AND subject = $2 AND active AND (NOT $3::boolean OR role = 'supervisor')
     ON CONFLICT (principal_id) DO UPDATE SET
       attempts = CASE WHEN budget.window_started_at <= CURRENT_TIMESTAMP - INTERVAL '5 minutes'
                       THEN 1 ELSE budget.attempts + 1 END,
       window_started_at = CASE WHEN budget.window_started_at <= CURRENT_TIMESTAMP - INTERVAL '5 minutes'
                                THEN CURRENT_TIMESTAMP ELSE budget.window_started_at END
     WHERE budget.attempts < 5 OR budget.window_started_at <= CURRENT_TIMESTAMP - INTERVAL '5 minutes'
     RETURNING principal_id`,
    [issuer, subject, supervisorOnly],
  );
  return result.rowCount === 1;
}

export function apiTarget(parts: string[], method: string): { path: string; approval?: string } | undefined {
  const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  const [group, action, id, tail] = parts;
  if (method === "POST" && group === "agent" && action === "investigations" && parts.length === 2) {
    return { path: "/agent/investigations" };
  }
  if (method === "GET" && group === "agent" && action === "runs" && parts.length === 2) {
    return { path: "/agent/runs" };
  }
  if (group === "agent" && action === "runs" && id && uuid.test(id)) {
    if (method === "GET" && parts.length === 3) return { path: `/agent/runs/${id}` };
    if (method === "POST" && parts.length === 4 && tail === "approval") {
      return { path: `/agent/runs/${id}/approval`, approval: id };
    }
  }
  if (method === "GET" && group === "assets" && parts.length === 3 &&
      /^[A-Z][A-Z0-9]*-\d{3}$/.test(action ?? "") &&
      ["last-service", "latest-temperature"].includes(id ?? "")) {
    return { path: `/assets/${action}/${id}` };
  }
}

export function historyQuery(params: URLSearchParams): URLSearchParams | undefined {
  const forwarded = new URLSearchParams();
  for (const [name, value] of params) {
    if (forwarded.has(name)) return;
    if (name === "limit") {
      if (!/^(?:[1-9]|[1-4][0-9]|50)$/.test(value)) return;
    } else if (name === "cursor") {
      if (!/^[A-Za-z0-9_-]{1,256}$/.test(value)) return;
    } else {
      return;
    }
    forwarded.set(name, value);
  }
  return forwarded;
}
