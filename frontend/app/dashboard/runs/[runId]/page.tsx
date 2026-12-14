import { redirect } from "next/navigation";
import { WorkspaceBoundary, WorkspaceNotice } from "../../../../components/workspace-boundary";
import { WorkspaceRun } from "../../../../components/workspace-run";
import { readRunDetail, validRunId } from "../../../../lib/workspace-contract";
import { workspaceAccess } from "../../../../lib/workspace-server";

export default async function WorkspaceRunPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params;
  const access = await workspaceAccess();
  if ("status" in access) return <WorkspaceNotice status={access.status} />;
  if (access.identity.demo?.mode === "unselected") redirect("/demo-experience");
  if (!validRunId(runId)) return <p className="form-message" role="alert">Investigation unavailable. <a className="underline" href="/dashboard">Return to investigations</a></p>;
  const result = await access.read(`/agent/runs/${runId}`, value => readRunDetail(value, runId));
  if (result.scopeChanged) return <WorkspaceNotice status={503} />;
  if (result.status === 401 || result.status === 403) return <WorkspaceNotice status={result.status} />;
  return <WorkspaceBoundary key={`${access.context}:${runId}`} context={access.context}>
    <WorkspaceRun id={runId} initial={result.value} initialError={result.value ? null : result.status}
      supervisor={access.identity.role === "supervisor"} approvalMfaReady={access.approvalMfaReady}
      supervisorPreview={access.identity.demo?.mode === "supervisor_preview"} />
  </WorkspaceBoundary>;
}
