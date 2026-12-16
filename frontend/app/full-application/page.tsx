import type { Metadata } from "next";
import { SiteShell } from "../../components/site-shell";

export const metadata: Metadata = {
  title: "Full Application Showcase",
  description: "Complete maintenance decision workflow with evidence review, uncertainty, and human-approved work orders"
};

export default function FullApplicationPage() {
  return <SiteShell page="full-application">
    <main id="main-content" className="container" tabIndex={-1}>
      <section className="page-intro">
        <p className="eyebrow">Complete Maintenance Decision Workflow</p>
        <h1>Beyond AI Predictions. A Complete Maintenance Decision Workflow.</h1>
        <p>The JEXTRA TECH Maintenance Copilot takes a maintenance question through evidence review, uncertainty assessment, proposed work, and human decision. This showcase demonstrates a full-stack application with authentication, role-based access, investigation workflows, and durable audit trails. The walkthrough uses synthetic evidence and was exercised locally over HTTPS with real application authentication.</p>
      </section>

      <section className="content-section" aria-labelledby="video-section">
        <p className="eyebrow">Walkthrough</p>
        <h2 id="video-section">Full workflow demonstration</h2>
        <div className="panel video-container">
          <video
            controls
            preload="metadata"
            aria-label="Complete maintenance decision workflow walkthrough showing Operator investigation, evidence review, and Supervisor approval process"
            style={{
              width: "100%",
              maxWidth: "100%",
              height: "auto",
              aspectRatio: "16 / 9",
              background: "var(--color-night)",
              borderRadius: "0.5rem"
            }}
          >
            <source src="/full-application/maintenance-copilot-v2-full-application-walkthrough.mp4" type="video/mp4" />
            <p>Your browser does not support the video element. The walkthrough shows the complete maintenance decision workflow with Operator investigation, evidence review, and Supervisor approval process.</p>
          </video>
          <div className="video-caption">
            <p className="muted">
              2-minute-35-second walkthrough: Operator sign-in → Demo selection → P-101 investigation with evidence →
              Assessment and proposed work → Read-only Supervisor Demo → Authorized Supervisor TOTP →
              Separate synthetic approval examples
            </p>
            <p className="muted" style={{ marginTop: "0.5rem", fontSize: "0.85rem" }}>
              Genuine application walkthrough using synthetic P-101 demonstration data. Supervisor investigation examples are separate from the Operator proposal.
            </p>
          </div>
        </div>
      </section>

      <section className="content-section" aria-labelledby="roles-section">
        <p className="eyebrow">Access Control</p>
        <h2 id="roles-section">Roles and access levels</h2>
        <div className="feature-grid">
          <div className="panel feature-card">
            <span className="badge cyan">Operator</span>
            <h3 style={{ marginTop: "0.75rem" }}>Investigation and evidence review</h3>
            <p>Operators create investigations, review evidence from maintenance history, sensor analysis, and engineering guidance. They can see diagnosis, uncertainty assessment, and proposed work but cannot approve work orders.</p>
          </div>
          <div className="panel feature-card">
            <span className="badge cyan">Supervisor Demo (Read-only)</span>
            <h3 style={{ marginTop: "0.75rem" }}>Recruiter and reviewer access</h3>
            <p>The Supervisor Demo role provides read-only access to view investigations, proposals, and system capabilities. This account cannot approve or reject work orders and displays Contact Maintainer guidance instead of decision controls.</p>
          </div>
          <div className="panel feature-card">
            <span className="badge amber">Authorized Supervisor</span>
            <h3 style={{ marginTop: "0.75rem" }}>TOTP-protected decisions</h3>
            <p>Authorized Supervisors use time-based one-time password (TOTP) verification to approve or reject proposed work orders. Each decision is recorded with timestamp, reason, and completed reconciliation status.</p>
          </div>
        </div>
        <div className="reading-box" style={{ marginTop: "1.5rem" }}>
          <p><strong>Note on role distinctions:</strong> These access levels are enforced by the backend. The walkthrough demonstrates separate accounts for read-only Supervisor Demo access and authorized Supervisor decisions. The authorized approval shown represents a separate investigation record, not the recruiter's proposal.</p>
        </div>
      </section>

      <section className="content-section" aria-labelledby="screenshots-section">
        <p className="eyebrow">Application Captures</p>
        <h2 id="screenshots-section">Workflow progression</h2>
        <p className="muted" style={{ marginBottom: "1.5rem" }}>
          Genuine application screenshots demonstrating the complete maintenance decision workflow with synthetic P-101 investigation data.
        </p>
        <div className="screenshot-gallery">
          <div className="screenshot-card panel">
            <a href="/full-application/02-choose-demo-experience.png" target="_blank" rel="noopener noreferrer" aria-label="View Choose Your Experience screenshot at full size">
              <img
                src="/full-application/02-choose-demo-experience.png"
                alt="Choose Your Experience screen showing Operator Demo and Supervisor Demo options"
                loading="lazy"
                width={1920}
                height={1080}
              />
            </a>
            <div className="screenshot-caption">
              <strong>Choose Your Experience</strong>
              <p>Explore the Operator and read-only Supervisor demo experiences.</p>
            </div>
          </div>
          <div className="screenshot-card panel">
            <a href="/full-application/04-p101-diagnosis-evidence.png" target="_blank" rel="noopener noreferrer" aria-label="View Evidence-Grounded Investigation screenshot at full size">
              <img
                src="/full-application/04-p101-diagnosis-evidence.png"
                alt="P-101 investigation showing diagnosis and six evidence references with citations"
                loading="lazy"
                width={1920}
                height={1080}
              />
            </a>
            <div className="screenshot-caption">
              <strong>Evidence-Grounded Investigation</strong>
              <p>P-101 vibration diagnosis supported by six traceable evidence references.</p>
            </div>
          </div>
          <div className="screenshot-card panel">
            <a href="/full-application/05-p101-assessment-proposal.png" target="_blank" rel="noopener noreferrer" aria-label="View Assessment & Proposed Work screenshot at full size">
              <img
                src="/full-application/05-p101-assessment-proposal.png"
                alt="Assessment showing uncertainty limits and proposed inspection work order"
                loading="lazy"
                width={1920}
                height={1080}
              />
            </a>
            <div className="screenshot-caption">
              <strong>Assessment & Proposed Work</strong>
              <p>Controlled inspection proposal with explicit safety limitations and required human authorization.</p>
            </div>
          </div>
          <div className="screenshot-card panel">
            <a href="/full-application/07-supervisor-demo-contact-maintainer.png" target="_blank" rel="noopener noreferrer" aria-label="View Read-Only Supervisor Experience screenshot at full size">
              <img
                src="/full-application/07-supervisor-demo-contact-maintainer.png"
                alt="Supervisor Demo view showing proposal details with Contact Maintainer guidance instead of approval controls"
                loading="lazy"
                width={1920}
                height={1080}
              />
            </a>
            <div className="screenshot-caption">
              <strong>Read-Only Supervisor Experience</strong>
              <p>Recruiter demo access allows inspection of proposals without approval privileges.</p>
            </div>
          </div>
          <div className="screenshot-card panel">
            <a href="/full-application/11-authorized-supervisor-decision-form.png" target="_blank" rel="noopener noreferrer" aria-label="View Authorized Supervisor Decision screenshot at full size">
              <img
                src="/full-application/11-authorized-supervisor-decision-form.png"
                alt="Authorized Supervisor decision form with Approve and Reject options and decision reason field"
                loading="lazy"
                width={1920}
                height={1080}
              />
            </a>
            <div className="screenshot-caption">
              <strong>Authorized Supervisor Decision</strong>
              <p>Privileged review with Approve/Reject options and a documented decision reason.</p>
            </div>
          </div>
          <div className="screenshot-card panel">
            <a href="/full-application/10-approved-reconciliation-complete.png" target="_blank" rel="noopener noreferrer" aria-label="View Approved & Reconciled screenshot at full size">
              <img
                src="/full-application/10-approved-reconciliation-complete.png"
                alt="Completed work order showing approved status and reconciliation timestamp"
                loading="lazy"
                width={1920}
                height={1080}
              />
            </a>
            <div className="screenshot-caption">
              <strong>Approved & Reconciled</strong>
              <p>Recorded work-order approval and completed reconciliation in the application.</p>
            </div>
          </div>
        </div>
      </section>

      <section className="content-section architecture" aria-labelledby="engineering-section">
        <div>
          <p className="eyebrow">Engineering</p>
          <h2 id="engineering-section">Security and architecture</h2>
          <p>The application enforces security at every layer. Next.js and Better Auth manage session boundaries and sign-in flows. FastAPI backend routes verify caller identity and role before authorizing investigation creation or approval actions. Supervisor TOTP adds a second factor to work-order decisions. LangGraph orchestrates evidence retrieval and maintains investigation state. PostgreSQL stores case evidence, decisions, and audit trails with durable checkpoints.</p>
        </div>
        <ul>
          <li><strong>Next.js + Better Auth</strong><span>Session management and authentication boundary</span></li>
          <li><strong>FastAPI + LangGraph</strong><span>Role-enforced investigations and approvals</span></li>
          <li><strong>Backend authorization</strong><span>Server-side identity, role, and scope checks</span></li>
          <li><strong>Supervisor TOTP</strong><span>Time-based one-time password for work-order decisions</span></li>
          <li><strong>PostgreSQL + pgvector</strong><span>Durable evidence, checkpoints, and reconciliation</span></li>
          <li><strong>Evidence traceability</strong><span>Citations reference maintenance history, sensor trends, and engineering guidance</span></li>
        </ul>
      </section>

      <section className="content-section" aria-labelledby="demo-request-section" style={{ borderTop: "1px solid var(--color-line)", paddingTop: "2.5rem" }}>
        <div style={{ maxWidth: "42rem", marginInline: "auto", textAlign: "center" }}>
          <p className="eyebrow">Get Started</p>
          <h2 id="demo-request-section">Request an interactive demonstration</h2>
          <p className="muted" style={{ marginBottom: "1.5rem" }}>
            A guided interactive demonstration of the full application can be arranged through the project maintainer.
            This includes live walkthrough of Operator investigations, evidence review, Supervisor approval workflows, and TOTP-protected decisions.
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", justifyContent: "center" }}>
            <a className="button primary" href="/demo">Explore public demo <span aria-hidden="true">↗</span></a>
            <p className="muted" style={{ fontSize: "0.85rem", width: "100%", marginTop: "0.5rem" }}>
              Contact channel and interactive demonstration scheduling available through project maintainer
            </p>
          </div>
        </div>
      </section>
    </main>
  </SiteShell>;
}
