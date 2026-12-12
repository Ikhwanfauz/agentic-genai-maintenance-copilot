import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SiteShell } from "../../components/site-shell";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Investigation workspace", robots: { index: false, follow: false } };

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return <SiteShell page="workspace">
    <main id="main-content" className="container workspace-main" tabIndex={-1}>
      {children}
    </main>
  </SiteShell>;
}
