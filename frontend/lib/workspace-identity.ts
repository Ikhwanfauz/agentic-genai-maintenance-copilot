import "server-only";

import { createHmac } from "node:crypto";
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
  return createHmac("sha256", secret)
    .update(JSON.stringify(["maintenance-workspace-v1", sessionId, subject, identity.role, identity.canStart]))
    .digest("base64url");
}
