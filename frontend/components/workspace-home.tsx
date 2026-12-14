"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { readHistory, readRun, startFailure, startPayload, type HistoryPage, type Identity } from "../lib/workspace-contract";
import { historyLinkName, runLabels } from "../lib/workspace-presentation";
import { mergeHistory } from "../lib/workspace-scope";
import { useWorkspaceClient } from "./workspace-boundary";
import { RunTime } from "./workspace-fields";

const api = "/api/backend/agent";
const recruiterQuestion = "Investigate the P-101 vibration trend and propose a safe inspection.";

export function WorkspaceHome({ identity, initial }: { identity: Identity; initial: HistoryPage | null }) {
  const { request, scope } = useWorkspaceClient();
  const [scopedHistory, setHistory] = useState(initial ? { scope, page: initial } : null);
  const history = scopedHistory?.scope === scope ? scopedHistory.page : null;
  const [reading, setReading] = useState(false);
  const [readError, setReadError] = useState(!initial);
  const recruiter = identity.demo?.mode === "operator";
  const [question, setQuestion] = useState(recruiter ? recruiterQuestion : "");
  const [asset, setAsset] = useState(recruiter ? "P-101" : "");
  const [interactive, setInteractive] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const [formError, setFormError] = useState("");
  const readRequest = useRef<AbortController | null>(null);
  const startRequest = useRef<AbortController | null>(null);

  useEffect(() => {
    setInteractive(true);
    return () => { readRequest.current?.abort(); startRequest.current?.abort(); };
  }, []);

  async function fetchHistory(append = false) {
    if (readRequest.current) return;
    const cursor = append ? history?.nextCursor : null;
    if (append && !cursor) return;
    const controller = new AbortController();
    readRequest.current = controller;
    setReading(true);
    setReadError(false);
    try {
      const url = `${api}/runs${cursor ? `?${new URLSearchParams({ cursor })}` : ""}`;
      const response = await request(url, { signal: controller.signal });
      if (!response || !scope.permits(response.context)) return;
      if (response.status !== 200) throw new Error();
      const page = readHistory(response.body);
      if (cursor && cursor === page.nextCursor) throw new Error();
      setHistory(prior => mergeHistory(scope, prior, response.context, page, append));
    } catch {
      if (!controller.signal.aborted) setReadError(true);
    } finally {
      readRequest.current = null;
      setReading(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!identity.canStart || !interactive || startRequest.current || uncertain) return;
    const payload = startPayload(question, asset);
    if ("error" in payload && payload.error) { setFormError(payload.error); return; }
    const controller = new AbortController();
    startRequest.current = controller;
    setSubmitting(true);
    setFormError("");
    let openingRun = false;
    try {
      const response = await request(`${api}/investigations`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload.body),
        signal: controller.signal,
      }, 120_000);
      if (!response || !scope.permits(response.context)) return;
      if (response.status !== 201) {
        if (recruiter && response.status === 429) {
          setFormError("Investigation limit reached for this demo. Check recent investigations for your run.");
          return;
        }
        const failure = startFailure(response.status);
        if (failure === "validation") { setFormError("The investigation request was rejected. Check the question and asset code."); return; }
        throw new Error();
      }
      const run = readRun(response.body);
      if (run.kind !== "run") throw new Error();
      window.location.assign(`/dashboard/runs/${run.id}`);
      openingRun = true;
    } catch {
      if (!controller.signal.aborted) {
        if (!recruiter) { setQuestion(""); setAsset(""); }
        setUncertain(true);
      }
    } finally {
      if (!openingRun) {
        startRequest.current = null;
        setSubmitting(false);
      }
    }
  }

  return <>
    <section className="page-intro workspace-intro">
      <p className="eyebrow">Investigation workspace</p>
      <h1>Maintenance investigations</h1>
      <div className="workspace-actions"><span className="badge cyan">{identity.demo
        ? identity.demo.mode === "supervisor_preview" ? "Supervisor Demo · Read-only" : "Operator Demo"
        : identity.role === "operator" ? "Operator" : "Supervisor"}</span>
        <span className="muted">{identity.role === "operator" ? "Your investigations" : "Organisation investigations"} · {identity.canStart ? "Can start investigations" : "Read access"}</span></div>
      {identity.demo && <a className="button secondary mt-3" href="/demo-experience">Change demo experience</a>}
      <a className="button secondary workspace-history-jump" href="#history-title">View recent investigations</a>
    </section>
    <div className="workspace-grid">
      {(identity.canStart || identity.demo?.mode === "operator") && <section className="panel replay-panel" aria-labelledby="start-title">
        <h2 id="start-title">New investigation</h2>
        {!identity.canStart && <p className="muted">Starting new recruiter investigations is unavailable in this environment.</p>}
        {recruiter && identity.canStart && <p className="muted">Run a scripted inspection using synthetic P-101 evidence.</p>}
        <form method="post" action="/dashboard" className="workspace-form" onSubmit={submit} aria-busy={submitting}>
          <label htmlFor="work-question">Maintenance question</label>
          <textarea id="work-question" rows={recruiter ? 2 : 5} required maxLength={4000} value={question} readOnly={recruiter}
            disabled={!identity.canStart || !interactive || submitting || uncertain} onChange={event => setQuestion(event.target.value)} />
          <label htmlFor="work-asset">Asset code {!recruiter && <span className="muted">(optional)</span>}</label>
          <input id="work-asset" maxLength={20} placeholder="P-101" value={asset} readOnly={recruiter}
            disabled={!identity.canStart || !interactive || submitting || uncertain} onChange={event => setAsset(event.target.value)} />
          {formError && <p className="form-message" role="alert">{formError}</p>}
          <button className="button primary" type="submit" disabled={!identity.canStart || !interactive || submitting || uncertain}>Start investigation</button>
          {submitting && <p className="muted" role="status">Investigation in progress. Keep this page open for the result.</p>}
        </form>
        {uncertain && <div className="reading-box mt-4">
          <div role="alert"><h3>Submission outcome unknown</h3>
            <p className="muted">The request may have started an investigation. Refresh recent history before starting another. A missing entry does not establish that the request failed.</p></div>
          <div className="workspace-actions mt-3">
            <button className="button secondary" onClick={() => void fetchHistory()} disabled={reading}>Refresh recent history</button>
            <button className="button quiet" onClick={() => setUncertain(false)}>Prepare another investigation</button>
          </div>
        </div>}
      </section>}
      <section className="panel replay-panel" aria-labelledby="history-title">
        <div className="case-heading"><h2 id="history-title" tabIndex={-1}>Recent investigations</h2>
          <button className="button secondary" onClick={() => void fetchHistory()} disabled={!interactive || reading}>Refresh history</button></div>
        {reading && <p className="muted" role="status">Loading investigations…</p>}
        {readError && <p className="form-message" role="alert">History could not be refreshed.{history ? " Showing the last loaded page." : " Try refreshing history."}</p>}
        {history && !history.items.length && <p className="muted" role="status">No recent investigations are available.</p>}
        {!!history?.items.length && <ul className="workspace-history">
          {history.items.map(run => <li key={run.id}>
            <a href={`/dashboard/runs/${run.id}`} aria-label={historyLinkName(run)}>
              <span className="workspace-history-start"><RunTime value={run.started} /></span>
              <span className={`badge ${run.status === "waiting_for_approval" ? "amber" : "cyan"}`}>{runLabels[run.status]}</span>
              <span className="workspace-history-reference">Run reference <code>{run.id}</code></span>
            </a>
          </li>)}
        </ul>}
        {history?.nextCursor && <button className="button secondary mt-4" onClick={() => void fetchHistory(true)} disabled={!interactive || reading}>Load older investigations</button>}
      </section>
    </div>
  </>;
}
