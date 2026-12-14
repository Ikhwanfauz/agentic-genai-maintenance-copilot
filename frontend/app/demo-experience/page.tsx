import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { SiteShell } from "../../components/site-shell";
import { WorkspaceNotice } from "../../components/workspace-boundary";
import { workspaceAccess } from "../../lib/workspace-server";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Choose demo experience", robots: { index: false, follow: false } };

export default async function DemoExperiencePage() {
  const access = await workspaceAccess();
  if ("status" in access && access.status === 401) redirect("/login?account=1");
  if (!("status" in access) && !access.identity.demo) redirect("/dashboard");
  return <SiteShell page="workspace">
    <main id="main-content" className="container workspace-main" tabIndex={-1}>
      {"status" in access ? <WorkspaceNotice status={access.status} /> : <>
        <section className="page-intro workspace-intro">
          <h1>Choose Demo Experience</h1>
          <p className="muted">Explore the maintenance workspace with synthetic records. Your investigations are scoped to this sign-in session.</p>
        </section>
        <div className="grid gap-4 md:grid-cols-2">
          <section className="panel replay-panel" aria-labelledby="demo-operator">
            <h2 id="demo-operator">Operator Demo</h2>
            <p>Open the investigation workspace and review the evidence behind a proposed inspection.</p>
            <form method="post" action="/api/workspace/experience" className="mt-4">
              <input type="hidden" name="revision" value={access.identity.demo?.revision} />
              <button type="submit" className="button primary" name="mode" value="operator">Open Operator Demo</button>
            </form>
          </section>
          <section className="panel replay-panel" aria-labelledby="demo-supervisor">
            <h2 id="demo-supervisor">Supervisor Demo</h2>
            <p>Review the same investigations and work-order proposals in a read-only preview.</p>
            <form method="post" action="/api/workspace/experience" className="mt-4">
              <input type="hidden" name="revision" value={access.identity.demo?.revision} />
              <button type="submit" className="button secondary" name="mode" value="supervisor_preview">Open Supervisor Demo</button>
            </form>
          </section>
        </div>
        <a className="button quiet mt-4" href="/login?account=1">Account and sign out</a>
      </>}
    </main>
  </SiteShell>;
}
