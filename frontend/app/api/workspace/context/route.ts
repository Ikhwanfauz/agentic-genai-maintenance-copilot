import { reply } from "../../../../lib/auth-boundary";
import { workspaceAccess } from "../../../../lib/workspace-server";

export const dynamic = "force-dynamic";

export async function GET() {
  const access = await workspaceAccess();
  return "status" in access ? reply({ detail: "Workspace access could not be verified." }, access.status)
    : reply({ context: access.context });
}
