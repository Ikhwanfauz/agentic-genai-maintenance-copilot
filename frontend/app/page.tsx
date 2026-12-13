import { SiteShell } from "../components/site-shell";
import { replayAsset, stories } from "../lib/replay";

const preview = stories[0];
const previewSources = ["Maintenance history", "Sensor analysis", "Engineering guidance"] as const;
const workflow = [
  ["Investigate with evidence", "The AI investigation brings together asset context, service history, sensor trends, and engineering guidance. Citations show what supports its assessment."],
  ["Account for uncertainty", "See what the evidence supports and what remains uncertain. When required evidence is missing, the copilot abstains and proposes no work order."],
  ["Require human review", "A Supervisor reviews proposed work before it can be approved. The workspace records the decision. Maintenance crews carry out any physical work separately."],
] as const;

const architecture = [
  ["Next.js + Better Auth", "Session and sign-in boundary"],
  ["FastAPI + LangGraph", "Authorized investigations and approvals"],
  ["PostgreSQL + pgvector", "Durable checkpoints and evidence retrieval"],
] as const;

export default function Landing() {
  return <SiteShell page="home">
    <main id="main-content" tabIndex={-1}>
      <section className="hero">
        <div className="container hero-grid">
          <div className="hero-copy">
            <p className="eyebrow">Industrial maintenance investigation</p>
            <h1>Evidence-Grounded Intelligence. <span>Human-Approved Decisions.</span></h1>
            <p className="hero-description">Investigate equipment issues such as rising pump vibration. Maintenance Copilot connects sensor trends, service history, and engineering guidance so teams can decide whether an inspection is warranted.</p>
            <div className="flex flex-wrap gap-3">
              <a className="button primary" href="/demo">Open public demo <span aria-hidden="true">↗</span></a>
              {process.env.NEXT_PUBLIC_MAINTENANCE_REPLAY_EXPORT !== "1" &&
                <a className="button secondary" href="/login">Invite-only sign-in</a>}
            </div>
            <p className="hero-note"><span className="signal-dot" /> Recorded synthetic replay · About two minutes · No sign-in required</p>
          </div>
          <section className="preview panel" aria-labelledby="preview-title">
            <header className="preview-top">
              <div>
                <p className="eyebrow">{replayAsset.code} · {replayAsset.type}</p>
                <h2 id="preview-title">{preview.title}</h2>
              </div>
              <span className="badge cyan">Synthetic replay</span>
            </header>
            <div className="preview-body">
              <dl className="preview-record">
                {previewSources.map(category => <div key={category}>
                  <dt>{category}</dt>
                  <dd>{preview.evidence.filter(source => source.category === category).map(source => source.title).join(" · ")}</dd>
                </div>)}
              </dl>
              <p className="preview-limit">{preview.uncertainty}</p>
              <div className="preview-proposal">
                <p className="eyebrow">Proposed inspection</p>
                <h3>{preview.proposal.title}</h3>
                <span className="badge amber">Awaiting simulated decision</span>
              </div>
            </div>
          </section>
        </div>
      </section>
      <section id="workflow" className="container content-section" aria-labelledby="workflow-title">
        <p className="eyebrow">Workflow</p>
        <h2 id="workflow-title">From a maintenance question to a reviewed decision</h2>
        <ol className="feature-grid">
          {workflow.map(([title, description], index) => <li className="panel feature-card" key={title}>
            <span className="step-number" aria-hidden="true">0{index + 1}</span>
            <h3>{title}</h3><p>{description}</p>
          </li>)}
        </ol>
      </section>
      <section className="container content-section architecture" aria-labelledby="architecture-title">
        <div><p className="eyebrow">Architecture</p><h2 id="architecture-title">Evidence, identity and decisions stay traceable</h2>
          <p>The public replay needs no sign-in. The invite-only workspace gives Operators access to their investigations and eligible Supervisors access to approval controls.</p>
        </div>
        <ul>
          {architecture.map(([title, role]) => <li key={title}><strong>{title}</strong><span>{role}</span></li>)}
        </ul>
      </section>
    </main>
  </SiteShell>;
}
