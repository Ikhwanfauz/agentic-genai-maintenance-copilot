"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { workspaceRunPath, WorkspaceApprovalAttempts } from "../lib/workspace-approval";
import { openWorkspaceSessionChannel, validWorkspaceContext, workspaceApprovalMfaHeader, workspaceChangedHeader, workspaceContextHeader, WorkspaceScope } from "../lib/workspace-scope";

type ScopedResponse = { status: number; body: unknown; context: string };
type WorkspaceClient = {
  scope: WorkspaceScope;
  request: (path: string, options: RequestInit, timeout?: number) => Promise<ScopedResponse | null>;
};

const WorkspaceClientContext = createContext<WorkspaceClient | null>(null);

export function useWorkspaceClient() {
  const client = useContext(WorkspaceClientContext);
  if (!client) throw new Error("Workspace access boundary is missing.");
  return client;
}

export function WorkspaceNotice({ status }: { status: number }) {
  const heading = status === 401 ? "Sign in to open the workspace"
    : status === 403 ? "Workspace access denied" : "Workspace temporarily unavailable";
  return <section className="panel replay-panel" role="alert">
    <h1 className="text-xl font-bold mb-2">{heading}</h1>
    <p className="muted">{status === 401 ? "Your session may have expired. Sign in with your invited account."
      : status === 403 ? "Your account does not have access. Sign in with an authorized account or contact your maintainer."
        : "We could not verify workspace access. Reload this page to try again."}</p>
    <a href={status === 401 || status === 403 ? "/login" : "/dashboard"} className="button secondary mt-4">
      {status === 401 || status === 403 ? "Go to sign in" : "Reload workspace"}
    </a>
  </section>;
}

export function WorkspaceBoundary({ context, children }: { context: string; children: ReactNode }) {
  const [scope] = useState(() => new WorkspaceScope(context));
  const [approvalAttempts] = useState(() => new WorkspaceApprovalAttempts());
  const [failure, setFailure] = useState<number | null>(null);
  const [checking, setChecking] = useState(false);
  const content = useRef<HTMLDivElement>(null);

  const conceal = useCallback(() => {
    if (content.current) content.current.hidden = true;
  }, []);

  const discard = useCallback((status: number) => {
    if (scope.controller.signal.aborted) return;
    conceal();
    scope.invalidate();
    setFailure(status);
    if (status === 409) window.location.reload();
  }, [conceal, scope]);

  const verify = useCallback(async (signal: AbortSignal) => {
    const gate = AbortSignal.any([signal, scope.controller.signal]);
    if (gate.aborted) return null;
    try {
      const response = await fetch("/api/workspace/context", { cache: "no-store", redirect: "error",
        signal: AbortSignal.any([gate, AbortSignal.timeout(8000)]) });
      if (gate.aborted) return null;
      if (response.status === 401 || response.status === 403) { discard(response.status); return null; }
      if (!response.ok) throw new Error();
      const context: unknown = (await response.json())?.context;
      if (gate.aborted) return null;
      if (!validWorkspaceContext(context)) throw new Error();
      if (!scope.permits(context)) { discard(409); return null; }
      return context;
    } catch {
      if (!gate.aborted) discard(503);
      return null;
    }
  }, [discard, scope]);

  const request = useCallback<WorkspaceClient["request"]>(async (path, options, timeout = 8000) => {
    const gate = AbortSignal.any(options.signal ? [options.signal, scope.controller.signal] : [scope.controller.signal]);
    if (gate.aborted) return null;
    const runId = options.method === "POST" ? workspaceRunPath(path, true) : null;
    const attempt = runId ? approvalAttempts.begin(runId, options.body) : null;
    const verification = !options.method || options.method === "GET"
      ? approvalAttempts.verification(workspaceRunPath(path, false)) : null;
    if (runId && !attempt) return { status: 409, body: { detail: "Refresh the approval before retrying." }, context: scope.context };
    let status = 503;
    let body: unknown = null;
    let mfaDenied = false;
    try {
      const headers = new Headers(options.headers);
      headers.set(workspaceContextHeader, scope.context);
      const response = await fetch(path, { ...options, headers, cache: "no-store", redirect: "error",
        signal: AbortSignal.any([gate, AbortSignal.timeout(timeout)]) });
      if (gate.aborted) {
        if (attempt) approvalAttempts.finish(attempt, status, body, mfaDenied);
        return null;
      }
      mfaDenied = Boolean(attempt) && response.status === 403 && response.headers.get(workspaceApprovalMfaHeader) === "1";
      if (response.status === 401 || (response.status === 403 && !mfaDenied)) { discard(response.status); return null; }
      if (response.headers.get(workspaceChangedHeader) === "1") { discard(409); return null; }
      if (response.ok || (attempt && response.status === 409) || mfaDenied) body = await response.json();
      status = response.status;
    } catch {
      if (gate.aborted) {
        if (attempt) approvalAttempts.finish(attempt, status, body, mfaDenied);
        return null;
      }
    }
    // The proxy checked its request's cookie. Check the browser's current cookie too,
    // including after timeouts, before allowing a live or stale result to be displayed.
    const verified = await verify(gate);
    if (!verified || gate.aborted || !scope.permits(verified)) {
      if (attempt) approvalAttempts.finish(attempt, 503, null, false);
      return null;
    }
    if (attempt) approvalAttempts.finish(attempt, status, body, mfaDenied);
    if (verification) approvalAttempts.confirm(verification, status === 200 ? body : null);
    return { status, body, context: verified };
  }, [approvalAttempts, discard, scope, verify]);

  useEffect(() => {
    let probe: AbortController | undefined;
    function hide() {
      probe?.abort();
      conceal();
    }
    async function recheck() {
      if (scope.controller.signal.aborted) return;
      conceal();
      probe?.abort();
      const current = new AbortController();
      probe = current;
      setChecking(true);
      const verified = await verify(current.signal);
      if (verified && !current.signal.aborted && scope.permits(verified) && !document.hidden && document.hasFocus()) {
        if (content.current) content.current.hidden = false;
        setChecking(false);
      }
    }
    function visibility() { if (document.hidden) hide(); else void recheck(); }
    function restore(event: PageTransitionEvent) { if (event.persisted) void recheck(); }
    const channel = openWorkspaceSessionChannel();
    channel?.addEventListener("message", recheck);
    window.addEventListener("focus", recheck);
    window.addEventListener("blur", hide);
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", restore);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      probe?.abort();
      channel?.close();
      window.removeEventListener("focus", recheck);
      window.removeEventListener("blur", hide);
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", restore);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [conceal, scope, verify]);

  if (failure !== null) return <WorkspaceNotice status={failure} />;
  return <WorkspaceClientContext.Provider value={{ scope, request }}>
    {checking && <p className="muted" role="status">Checking workspace access…</p>}
    <div ref={content} hidden={checking}>{children}</div>
  </WorkspaceClientContext.Provider>;
}
