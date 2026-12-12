import type { HistoryPage } from "./workspace-contract";

export const workspaceContextHeader = "X-Workspace-Context";
export const workspaceChangedHeader = "X-Workspace-Context-Changed";
export const workspaceRoleHeader = "X-Workspace-Expected-Role";
export const workspaceApprovalMfaHeader = "X-Workspace-Approval-Mfa";
const workspaceSessionChannel = "maintenance-workspace-session";

export function openWorkspaceSessionChannel(): BroadcastChannel | null {
  try {
    return typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(workspaceSessionChannel);
  } catch {
    return null;
  }
}

export function validWorkspaceContext(value: unknown): value is string {
  return typeof value === "string" && /^[A-Za-z0-9_-]{43}$/.test(value);
}

export class WorkspaceScope {
  readonly context: string;
  readonly controller = new AbortController();

  constructor(context: string) {
    this.context = context;
  }

  permits(context: unknown) {
    return !this.controller.signal.aborted && context === this.context;
  }

  invalidate() {
    this.controller.abort();
  }
}

type ScopedHistory = { scope: WorkspaceScope; page: HistoryPage };

export function mergeHistory(
  scope: WorkspaceScope, prior: ScopedHistory | null, verifiedContext: string, page: HistoryPage, append: boolean,
): ScopedHistory | null {
  if (!scope.permits(verifiedContext)) return null;
  if (!append || prior?.scope !== scope) return { scope, page };
  const items = new Map(prior.page.items.map(run => [run.id, run]));
  for (const run of page.items) items.set(run.id, run);
  return { scope, page: { items: [...items.values()], nextCursor: page.nextCursor } };
}
