import { getAuth } from "../../../../lib/auth";
import { isRecruiterAccount } from "../../../../lib/workspace-identity";
import {
  allowedAuthRoute, authReply, reply, reserveTotpAttempt, sameOriginWrite, sessionHeaders,
} from "../../../../lib/auth-boundary";

type Context = { params: Promise<{ path: string[] }> };

async function handler(request: Request, context: Context): Promise<Response> {
  const path = "/" + (await context.params).path.join("/");
  if (!allowedAuthRoute(path, request.method)) return reply({ detail: "Not found." }, 404);
  try {
    const { auth, database, webOrigin } = getAuth();
    if (request.method === "POST" && !sameOriginWrite(request, webOrigin)) {
      return reply({ detail: "Origin denied." }, 403);
    }
    const session = path.startsWith("/two-factor/")
      ? await auth.api.getSession({ headers: sessionHeaders(request) })
      : null;
    if (session && await isRecruiterAccount(database, webOrigin, session.user.id)) {
      return reply({ detail: "Authenticator changes are unavailable for recruiter accounts." }, 403);
    }
    if (path === "/two-factor/verify-totp") {
      const body = await request.clone().json();
      if (!body || typeof body.code !== "string" || !/^\d{6}$/.test(body.code) ||
          (body.trustDevice !== undefined && body.trustDevice !== false)) {
        return reply({ detail: "Invalid TOTP request." }, 400);
      }
      if (session?.user.twoFactorEnabled &&
          !await reserveTotpAttempt(database, webOrigin, session.user.id, false)) {
        return reply({ detail: "Verification temporarily unavailable." }, 429);
      }
    }
    const response = await auth.handler(request);
    if (path === "/jwks") return response;
    const body = response.ok ? await response.json() : {};
    return authReply(path, response, body);
  } catch {
    return reply({ detail: "Authentication request could not be completed." }, 400);
  }
}

export { handler as GET, handler as POST };
