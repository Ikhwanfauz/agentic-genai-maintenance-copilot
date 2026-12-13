import type { Metadata } from "next";
import { SiteShell } from "../../components/site-shell";
import { Replay } from "../../components/replay";

export const metadata: Metadata = { title: "Guided demo" };

export default function DemoPage() {
  return <SiteShell page="demo">
    <main id="main-content" className="container demo-main" tabIndex={-1}>
      <div className="page-intro">
        <p className="eyebrow">Recorded synthetic replay</p>
        <h1>P-101 investigation case file</h1>
        <p>Two cases explore rising vibration on the same centrifugal pump. Opening this replay does not run live AI inference. Approvals and rejections are simulated in your browser and do not create work orders or operate equipment.</p>
        <a className="button secondary mt-3" href="#demo-cases">Choose a case</a>
        <section className="reading-box mt-4" aria-labelledby="walkthrough-title">
          <h2 id="walkthrough-title" className="font-semibold">Two-minute walkthrough</h2>
          <ol className="mt-2 list-decimal space-y-1 pl-5">
            <li>Start with <strong>Grounded proposal</strong>.</li>
            <li>Open <strong>Evidence</strong> and compare the vibration trend with the engineering guidance.</li>
            <li>Read <strong>Assessment and limits</strong> to see why an inspection is warranted and what remains uncertain.</li>
            <li>In <strong>Proposed work and decision</strong>, simulate an approval or rejection.</li>
            <li>Switch to <strong>Insufficient evidence</strong> and compare why the copilot abstains and proposes no work order.</li>
          </ol>
        </section>
      </div>
      <section id="demo-cases" aria-label="P-101 replay cases" tabIndex={-1}>
        <Replay />
      </section>
    </main>
  </SiteShell>;
}
