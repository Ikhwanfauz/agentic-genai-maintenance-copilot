import { getAuth } from "../../../../lib/auth";
import { beginApprovalTotpVerification, claimApprovalTotp, readApprovalReplayKey } from "../../../../lib/approval-totp-replay";
import { apiTarget, historyQuery, reply, reserveTotpAttempt, sameOriginWrite, sessionHeaders } from "../../../../lib/auth-boundary";
import { verifiedWorkspaceIdentity, workspaceContext, workspaceToken } from "../../../../lib/workspace-identity";
import { validWorkspaceContext, workspaceApprovalMfaHeader, workspaceChangedHeader, workspaceContextHeader, workspaceRoleHeader } from "../../../../lib/workspace-scope";

type Context = { params: Promise<{ path: string[] }> };

function workspaceChanged() {
  return reply({ detail: "Workspace access changed." }, 409, new Headers({ [workspaceChangedHeader]: "1" }));
}

function approvalMfaDenied() {
  return reply({ detail: "Approval verification denied." }, 403, new Headers({ [workspaceApprovalMfaHeader]: "1" }));
}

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
    const subject = session.user.id;
    const expectedContext = request.headers.get(workspaceContextHeader);
    if (target.approval && !validWorkspaceContext(expectedContext)) return workspaceChanged();

    async function sign(runId: string) {
      const issued = Math.floor(Date.now() / 1000);
      const { token } = await auth.api.signJWT({ body: { payload: {
        sub: subject, iat: issued, purpose: "approval",
        exp: issued + Math.min(120, tokenSeconds), run_id: runId,
      } } });
      return token;
    }

    const upstreamHeaders = new Headers({ "Content-Type": "application/json" });
    let apiToken = await workspaceToken(auth, session.session.id, subject, tokenSeconds);
    if (target.path.startsWith("/agent/")) {
      const identity = await verifiedWorkspaceIdentity(apiOrigin, apiToken);
      if ("status" in identity) return reply({ detail: "Workspace access could not be verified." }, identity.status);
      if ((identity.demo || expectedContext !== null) &&
          (!validWorkspaceContext(expectedContext) ||
            expectedContext !== workspaceContext(session.session.id, subject, identity))) {
        return workspaceChanged();
      }
      if (target.approval && identity.role !== "supervisor") return reply({ detail: "Supervisor access required." }, 403);
      if (identity.demo?.revision) {
        apiToken = await workspaceToken(auth, session.session.id, subject, tokenSeconds, identity.demo.revision);
      }
      upstreamHeaders.set(workspaceRoleHeader, identity.role);
    }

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
        return approvalMfaDenied();
      }
      const replayKey = readApprovalReplayKey();
      if (!await reserveTotpAttempt(database, webOrigin, session.user.id, true)) {
        return approvalMfaDenied();
      }
      const replayClock = await beginApprovalTotpVerification(database);
      try {
        const verified = await auth.api.verifyTOTP({ headers, body: { code, trustDevice: false } });
        if (verified.user.id !== session.user.id) return workspaceChanged();
      } catch {
        return approvalMfaDenied();
      }
      const current = await auth.api.getSession({ headers, query: { disableCookieCache: true } });
      if (!current || current.user.banned) return reply({ detail: "Authentication required." }, 401);
      if (current.session.id !== session.session.id || current.user.id !== session.user.id) return workspaceChanged();
      if (!current.user.twoFactorEnabled) return approvalMfaDenied();
      if (!await claimApprovalTotp(database, webOrigin, subject, code, replayKey, replayClock)) return approvalMfaDenied();
      delete body?.totp;
    }
    const token = target.approval ? await sign(target.approval) : apiToken;
    upstreamHeaders.set("Authorization", `Bearer ${token}`);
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
