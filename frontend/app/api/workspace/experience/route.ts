import { getAuth } from "../../../../lib/auth";
import { reply, sameOriginWrite, sessionHeaders } from "../../../../lib/auth-boundary";
import { workspaceToken } from "../../../../lib/workspace-identity";

export async function POST(request: Request) {
  try {
    const { auth, webOrigin, apiOrigin, tokenSeconds } = getAuth();
    if (!sameOriginWrite(request, webOrigin)) return reply({ detail: "Origin denied." }, 403);
    const session = await auth.api.getSession({ headers: sessionHeaders(request) });
    if (!session || session.user.banned) return reply({ detail: "Authentication required." }, 401);
    const form = await request.formData();
    const mode = form.get("mode");
    const revision = form.get("revision");
    if ([...form].length !== 2 || (mode !== "operator" && mode !== "supervisor_preview") ||
        typeof revision !== "string" || !/^(?:0|[1-9][0-9]{0,9})$/.test(revision)) {
      return reply({ detail: "Invalid demo selection." }, 422);
    }
    const token = await workspaceToken(auth, session.session.id, session.user.id, tokenSeconds);
    const response = await fetch(new URL("/auth/demo-experience", apiOrigin), {
      method: "POST", cache: "no-store", redirect: "error", signal: AbortSignal.timeout(8000),
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ mode, revision: Number(revision) }),
    });
    if (!response.ok && response.status !== 409) {
      return reply({ detail: "Demo selection is unavailable." }, response.status);
    }
    return new Response(null, { status: 303, headers: {
      Location: response.ok ? "/dashboard" : "/demo-experience", "Cache-Control": "no-store",
    } });
  } catch {
    return reply({ detail: "Demo selection is temporarily unavailable." }, 503);
  }
}
