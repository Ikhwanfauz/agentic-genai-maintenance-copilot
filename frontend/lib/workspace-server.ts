import "server-only";

import { headers } from "next/headers";
import { getAuth } from "./auth";
import type { Identity } from "./workspace-contract";
import { verifiedWorkspaceIdentity, workspaceContext } from "./workspace-identity";
import { workspaceChangedHeader, workspaceRoleHeader } from "./workspace-scope";

type Result<T> = { status: number; value: T | null; scopeChanged?: boolean };
type ReadPath = "/agent/runs" | `/agent/runs/${string}`;
type WorkspaceAccess = { identity: Identity; context: string; approvalMfaReady: boolean;
  read: <T>(path: ReadPath, decode: (raw: unknown) => T) => Promise<Result<T>> };

export async function workspaceAccess(): Promise<WorkspaceAccess | { status: number }> {
  const cookie = (await headers()).get("cookie");
  if (!cookie) return { status: 401 };
  try {
    const { auth, apiOrigin, tokenSeconds } = getAuth();
    const session = await auth.api.getSession({ headers: new Headers({ cookie }) });
    if (!session || session.user.banned) return { status: 401 };
    const issued = Math.floor(Date.now() / 1000);
    const { token } = await auth.api.signJWT({ body: { payload: {
      sub: session.user.id, iat: issued, exp: issued + tokenSeconds, purpose: "api",
    } } });
    const identity = await verifiedWorkspaceIdentity(apiOrigin, token);
    if ("status" in identity) return identity;
    const context = workspaceContext(session.session.id, session.user.id, identity);
    const role = identity.role;

    async function read<T>(path: ReadPath, decode: (raw: unknown) => T): Promise<Result<T>> {
      try {
        const response = await fetch(new URL(path, apiOrigin), {
          headers: { Authorization: `Bearer ${token}`, [workspaceRoleHeader]: role }, cache: "no-store",
          redirect: "error", signal: AbortSignal.timeout(8000),
        });
        return { status: response.status, value: response.ok ? decode(await response.json()) : null,
          scopeChanged: response.headers.get(workspaceChangedHeader) === "1" };
      } catch {
        return { status: 503, value: null };
      }
    }

    return { identity, context, approvalMfaReady: session.user.twoFactorEnabled === true, read };
  } catch {
    return { status: 503 };
  }
}
