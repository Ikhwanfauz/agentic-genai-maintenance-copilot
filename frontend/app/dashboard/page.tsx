import { redirect } from "next/navigation";
import { WorkspaceBoundary, WorkspaceNotice } from "../../components/workspace-boundary";
import { WorkspaceHome } from "../../components/workspace-home";
import { readHistory } from "../../lib/workspace-contract";
import { workspaceAccess } from "../../lib/workspace-server";

export default async function DashboardPage() {
  const access = await workspaceAccess();
  if ("status" in access) return <WorkspaceNotice status={access.status} />;
  if (access.identity.demo?.mode === "unselected") redirect("/demo-experience");
  const history = await access.read("/agent/runs", readHistory);
  if (history.scopeChanged) return <WorkspaceNotice status={503} />;
  if (history.status === 401 || history.status === 403) return <WorkspaceNotice status={history.status} />;
  return <WorkspaceBoundary key={access.context} context={access.context}>
    <WorkspaceHome identity={access.identity} initial={history.value} />
  </WorkspaceBoundary>;
}
