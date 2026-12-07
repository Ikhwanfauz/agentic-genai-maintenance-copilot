"use client";

import { useRef, useState } from "react";
import { replayAsset, replaySections, stories } from "../lib/replay";

function SectionActions({ index }: { index: 0 | 1 | 2 }) {
  const previous = replaySections[index - 1];
  const next = replaySections[index + 1];
  return <div className="replay-actions">
    {previous && <a className="button secondary" href={`#${previous.id}`}>Back</a>}
    <a className="button primary" href={`#${next.id}`}>Next: {next.title}</a>
  </div>;
}

export function Replay() {
  const [caseIndex, setCaseIndex] = useState(0);
  const [decision, setDecision] = useState<"approved" | "rejected" | null>(null);
  const caseFile = useRef<HTMLDivElement>(null);
  const overview = useRef<HTMLHeadingElement>(null);
  const outcome = useRef<HTMLHeadingElement>(null);
  const story = stories[caseIndex];
  const [overviewSection, evidenceSection, assessmentSection, decisionSection] = replaySections;

  function selectCase(index: number) {
    setCaseIndex(index);
    setDecision(null);
    caseFile.current?.querySelectorAll<HTMLDetailsElement>("details[open]").forEach(detail => {
      detail.open = false;
    });
    const overviewFragment = `#${overviewSection.id}`;
    window.history.replaceState(window.history.state, "", overviewFragment);
    requestAnimationFrame(() => {
      if (window.location.hash === overviewFragment) overview.current?.focus();
    });
  }

  function simulate(result: "approved" | "rejected") {
    setDecision(result);
    requestAnimationFrame(() => outcome.current?.focus());
  }

  return <>
    <div className="case-grid" role="group" aria-label="Choose a P-101 scenario">
      {stories.map((item, index) => <button className="case-option" key={item.id}
        type="button" aria-pressed={caseIndex === index} onClick={() => selectCase(index)}>
        <span className={item.outcome === "grounded" ? "badge cyan" : "badge amber"}>{item.label}</span>
        <strong>{item.title}</strong>
      </button>)}
    </div>
    <div className="replay-grid">
      <nav className="panel stepper" aria-label="Case file sections">
        <ol>{replaySections.map(({ id, title }, index) => <li key={id}>
          <a href={`#${id}`}><span className="step-number" aria-hidden="true">0{index + 1}</span>{title}</a>
        </li>)}</ol>
      </nav>
      <div className="case-file" ref={caseFile}>
        <section className="panel replay-panel" aria-labelledby={overviewSection.id}>
          <div className="case-heading">
            <h2 id={overviewSection.id} tabIndex={-1} ref={overview}>{overviewSection.title}</h2>
            <span className={story.outcome === "grounded" ? "badge cyan" : "badge amber"}>{story.label}</span>
          </div>
          <div className="space-y-3">
            <p className="eyebrow">{replayAsset.code} · {replayAsset.type}</p>
            <h3>{story.title}</h3>
            <p>{story.question}</p>
            {story.outcome === "abstained" && <div className="reading-box evidence-gap">
              <h3>Engineering guidance unavailable</h3>
              <p>{story.uncertainty} No work order is proposed.</p>
            </div>}
          </div>
          <SectionActions index={0} />
        </section>

        <section className="panel replay-panel" aria-labelledby={evidenceSection.id}>
          <h2 id={evidenceSection.id} tabIndex={-1}>{evidenceSection.title}</h2>
          <p className="muted">Expand a source for the exact reference and its provenance.</p>
          <div className="evidence-list" key={story.id}>
            {story.evidence.map(item => <details className="evidence-item" key={item.citation}>
              <summary>
                <span className="evidence-heading">
                  <span className="evidence-category">{item.category}</span>
                  <strong>{item.title}</strong>
                </span>
                <span className="evidence-provenance">{item.provenance}</span>
              </summary>
              <p>{item.excerpt}</p>
              <code>{item.citation}</code>
            </details>)}
          </div>
          {story.outcome === "abstained" && <div className="reading-box evidence-gap mt-3">
            <h3>Missing source</h3>
            <p>No relevant engineering reference was found. The available source entries are fixture tool references.</p>
          </div>}
          <SectionActions index={1} />
        </section>

        <section className="panel replay-panel" aria-labelledby={assessmentSection.id}>
          <h2 id={assessmentSection.id} tabIndex={-1}>{assessmentSection.title}</h2>
          <div className="space-y-3">
            <h3>{story.summary}</h3>
            <div className="reading-box">
              <h3>Fixture confidence: {story.confidence}</h3>
              <p>{story.uncertainty}</p>
            </div>
          </div>
          <SectionActions index={2} />
        </section>

        <section className="panel replay-panel" aria-labelledby={decisionSection.id}>
          <h2 id={decisionSection.id} tabIndex={-1}>{decisionSection.title}</h2>
          <div className="space-y-3">
            {story.outcome === "grounded" ? <>
              <div className="reading-box">
                <p className="eyebrow">Original proposal · Synthetic fixture</p>
                <h3>{story.proposal.title}</h3>
                <p>{story.proposal.detail}</p>
                <p className="muted">Priority: {story.proposal.priority} · Human decision required</p>
              </div>
              <div className="reading-box">
                <p className="eyebrow">Decision simulation</p>
                {decision === null ? <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" className="button primary" onClick={() => simulate("approved")}>Simulate approval</button>
                  <button type="button" className="button secondary" onClick={() => simulate("rejected")}>Simulate rejection</button>
                </div> : <h3 ref={outcome} tabIndex={-1}>
                  {decision === "approved" ? "Simulated approval" : "Simulated rejection"}
                </h3>}
              </div>
            </> : <div className="reading-box evidence-gap">
              <h3>No work order proposed</h3>
              <p>{story.uncertainty}</p>
              <p>{story.nextStep}</p>
            </div>}
            <div className="reading-box">
              <p className="eyebrow">Actual application state</p>
              <p>No work order was created or changed. No maintenance action occurred.</p>
            </div>
          </div>
          <div className="replay-actions">
            <a className="button secondary" href={`#${assessmentSection.id}`}>Back</a>
            <a className="button secondary" href={`#${evidenceSection.id}`}>Review evidence</a>
            <button type="button" className="button quiet" onClick={() => selectCase(caseIndex)}>Restart replay</button>
          </div>
        </section>
      </div>
    </div>
  </>;
}
