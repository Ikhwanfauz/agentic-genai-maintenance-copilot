import type { ReactNode } from "react";

export function SiteShell({ children, page }: {
  children: ReactNode;
  page: "home" | "demo" | "full-application" | "login" | "workspace";
}) {
  return <>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <header className="site-header">
      <div className="container header-inner">
        <a className="brand" href="/">
          <span className="brand-icon" aria-hidden="true"><span /></span>
          <span>Maintenance<span className="brand-accent"> Copilot</span></span>
        </a>
        <nav aria-label="Main navigation">
          {process.env.NEXT_PUBLIC_MAINTENANCE_REPLAY_EXPORT !== "1" && page === "workspace" ? <>
            <a href="/dashboard">Investigations</a>
            <a className="nav-signin" href="/login">Account &amp; sign out</a>
          </> : <>
            <a className="nav-overview" href="/#workflow">Workflow</a>
            <a href="/full-application" aria-current={page === "full-application" ? "page" : undefined}>Full Application</a>
            <a href="/demo" aria-current={page === "demo" ? "page" : undefined}>Public demo</a>
            {process.env.NEXT_PUBLIC_MAINTENANCE_REPLAY_EXPORT !== "1" &&
              <a className="nav-signin" href="/login" aria-current={page === "login" ? "page" : undefined}>Invite-only sign-in</a>}
          </>}
        </nav>
      </div>
    </header>
    {children}
    <footer className="site-footer">
      <div className="container flex flex-wrap items-center justify-between gap-3">
        <span>Maintenance Copilot V2</span>
        <span>{page === "home" || page === "demo" ? "Recorded synthetic replay · Simulated decisions" : page === "full-application" ? "Synthetic evidence · Local walkthrough" : "Application-level decisions"}</span>
      </div>
    </footer>
  </>;
}
