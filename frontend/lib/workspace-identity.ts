import "server-only";

import { createHmac } from "node:crypto";
import type { Pool } from "pg";
import type { getAuth } from "./auth";
import { readIdentity, type Identity } from "./workspace-contract";

export async function verifiedWorkspaceIdentity(apiOrigin: string, token: string): Promise<Identity | { status: number }> {
  try {
    const response = await fetch(new URL("/auth/me", apiOrigin), {
      headers: { Authorization: `Bearer ${token}` }, cache: "no-store",
      redirect: "error", signal: AbortSignal.timeout(8000),
    });
    return response.ok ? readIdentity(await response.json()) : { status: response.status };
  } catch {
    return { status: 503 };
  }
}

export function workspaceContext(sessionId: string, subject: string, identity: Identity): string {
  const secret = process.env.BETTER_AUTH_SECRET;
  if (!secret || !sessionId || !subject) throw new Error("No verified workspace context.");
  // This is a comparison marker. It cannot authenticate an API request.
  const attributes = ["maintenance-workspace-v1", sessionId, subject, identity.role, identity.canStart];
  if (identity.demo) attributes.push(identity.demo.mode, identity.demo.revision.toString());
  return createHmac("sha256", secret)
    .update(JSON.stringify(attributes))
    .digest("base64url");
}

export async function workspaceToken(auth: ReturnType<typeof getAuth>["auth"], sessionId: string,
  subject: string, seconds: number, revision?: number) {
  const issued = Math.floor(Date.now() / 1000);
  const { token } = await auth.api.signJWT({ body: { payload: {
    sub: subject, sid: sessionId, iat: issued, exp: issued + seconds, purpose: "api",
    ...(revision ? { demo_revision: revision } : {}),
  } } });
  return token;
}

export async function isRecruiterAccount(database: Pool, issuer: string, subject: string) {
  const { rows } = await database.query<{ recruiter_demo: boolean }>(
    "SELECT recruiter_demo FROM public.auth_principals WHERE issuer = $1 AND subject = $2",
    [issuer, subject],
  );
  return rows[0]?.recruiter_demo === true;
}
