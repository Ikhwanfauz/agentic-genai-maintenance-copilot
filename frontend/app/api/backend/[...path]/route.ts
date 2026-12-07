import { getAuth } from "../../../../lib/auth";
import { apiTarget, historyQuery, reply, reserveTotpAttempt, sameOriginWrite, sessionHeaders } from "../../../../lib/auth-boundary";
import { verifiedWorkspaceIdentity, workspaceContext } from "../../../../lib/workspace-identity";
import { validWorkspaceContext, workspaceChangedHeader, workspaceContextHeader, workspaceRoleHeader } from "../../../../lib/workspace-scope";

type Context = { params: Promise<{ path: string[] }> };

async function forward(request: Request, context: Context): Promise<Response> {
  const target = apiTarget((await context.params).path, request.method);
  if (!target) return reply({ detail: "Not found." }, 404);
  try {
    const { auth, database, webOrigin, apiOrigin, tokenSeconds } = getAuth();
    const headers = sessionHeaders(request);
    if (request.method === "POST" && !sameOriginWrite(request, webOrigin)) {
      return reply({ detail: "Origin denied." }, 403);
    }
    const session = await auth.api.getSession({ headers });
    if (!session || session.user.banned) return reply({ detail: "Authentication required." }, 401);
    const upstreamUrl = new URL(target.path, apiOrigin);
    if (target.path === "/agent/runs") {
      const query = historyQuery(new URL(request.url).searchParams);
      if (!query) return reply({ detail: "Invalid request." }, 422);
      upstreamUrl.search = query.toString();
    }
    let body: Record<string, unknown> | undefined;
    if (request.method === "POST") {
      try {
        body = await request.json();
        if (!body || typeof body !== "object" || Array.isArray(body)) throw new Error();
      } catch {
        return reply({ detail: "Invalid request." }, 400);
      }
    }
    if (target.approval) {
      const code = body?.totp;
      if (!session.user.twoFactorEnabled || typeof code !== "string" || !/^\d{6}$/.test(code)) {
        return reply({ detail: "A valid TOTP code is required." }, 403);
      }
      if (!await reserveTotpAttempt(database, webOrigin, session.user.id, true)) {
        return reply({ detail: "Approval verification denied." }, 403);
      }
      try {
        const verified = await auth.api.verifyTOTP({ headers, body: { code, trustDevice: false } });
        if (verified.user.id !== session.user.id) return reply({ detail: "Verification denied." }, 403);
      } catch {
        return reply({ detail: "Verification denied." }, 403);
      }
      delete body?.totp;
    }
    const issued = Math.floor(Date.now() / 1000);
    const { token } = await auth.api.signJWT({
      body: { payload: {
        sub: session.user.id, iat: issued, purpose: target.approval ? "approval" : "api",
        exp: issued + (target.approval ? Math.min(120, tokenSeconds) : tokenSeconds),
        ...(target.approval ? { run_id: target.approval } : {}),
      } },
    });
    const upstreamHeaders = new Headers({ Authorization: `Bearer ${token}`, "Content-Type": "application/json" });
    const expectedContext = request.headers.get(workspaceContextHeader);
    if (expectedContext !== null && !target.approval && target.path.startsWith("/agent/")) {
      const identity = await verifiedWorkspaceIdentity(apiOrigin, token);
      if ("status" in identity) return reply({ detail: "Workspace access could not be verified." }, identity.status);
      if (!validWorkspaceContext(expectedContext) || expectedContext !== workspaceContext(session.session.id, session.user.id, identity)) {
        return reply({ detail: "Workspace access changed." }, 409, new Headers({ [workspaceChangedHeader]: "1" }));
      }
      upstreamHeaders.set(workspaceRoleHeader, identity.role);
    }
    const response = await fetch(upstreamUrl, {
      method: request.method,
      headers: upstreamHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(120_000),
    });
    const resultHeaders = new Headers();
    if (response.headers.get(workspaceChangedHeader) === "1") resultHeaders.set(workspaceChangedHeader, "1");
    return reply(await response.json(), response.status, resultHeaders);
  } catch {
    return reply({ detail: "The protected service is temporarily unavailable." }, 503);
  }
}

export { forward as GET, forward as POST };
