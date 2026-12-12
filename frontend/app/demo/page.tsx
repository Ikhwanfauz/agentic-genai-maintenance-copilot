import type { Metadata } from "next";
import { SiteShell } from "../../components/site-shell";
import { Replay } from "../../components/replay";

export const metadata: Metadata = { title: "Guided demo" };

export default function DemoPage() {
  return <SiteShell page="demo">
    <main id="main-content" className="container demo-main" tabIndex={-1}>
      <div className="page-intro">
        <p className="eyebrow">Synthetic replay</p>
        <h1>P-101 investigation case file</h1>
        <p>Compare the evidence behind a proposed inspection with a case where engineering guidance is missing.</p>
      </div>
      <Replay />
    </main>
  </SiteShell>;
}
