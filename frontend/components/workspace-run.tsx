"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { pollBudget, pollDelays, readRun, shouldPoll, type FullRun, type RunDetail } from "../lib/workspace-contract";
import { runLabels } from "../lib/workspace-presentation";
import { useWorkspaceClient } from "./workspace-boundary";
import { RunTime } from "./workspace-fields";

type Snapshot = { current: RunDetail | null; lastFull: FullRun | null; error: number | null };
const sourceNames: Record<string, string> = {
  asset_details: "Asset details", maintenance_history: "Maintenance history",
  sensor_analysis: "Sensor analysis", engineering_document: "Engineering document",
};

export function WorkspaceRun({ id, initial, initialError }: { id: string; initial: RunDetail | null; initialError: number | null }) {
  const { request: fetchScoped, scope } = useWorkspaceClient();
  const [snapshot, setSnapshot] = useState<Snapshot>({
    current: initial, lastFull: initial?.kind === "run" ? initial : null, error: initialError,
  });
  const [reading, setReading] = useState(false);
  const [windowIndex, setWindowIndex] = useState(0);
  const [exhausted, setExhausted] = useState(false);
  const request = useRef<AbortController | null>(null);

  useEffect(() => () => request.current?.abort(), []);

  const refresh = useCallback(async (timeout = 8000) => {
    if (request.current || timeout <= 0) return;
    const controller = new AbortController();
    request.current = controller;
    setReading(true);
    try {
      const response = await fetchScoped(`/api/backend/agent/runs/${id}`, { signal: controller.signal }, timeout);
      if (!response || !scope.permits(response.context)) return;
      if (response.status === 404) {
        setSnapshot({ current: null, lastFull: null, error: 404 });
      } else if (response.status !== 200) {
        setSnapshot(prior => ({ ...prior, error: response.status }));
      } else {
        const current = readRun(response.body, id);
        setSnapshot(prior => scope.permits(response.context)
          ? { current, lastFull: current.kind === "run" ? current : prior.lastFull, error: null }
          : { current: null, lastFull: null, error: null });
      }
    } catch {
      if (!controller.signal.aborted) setSnapshot(prior => ({ ...prior, error: 503 }));
    } finally {
      request.current = null;
      setReading(false);
    }
  }, [fetchScoped, id, scope]);

  const { current, lastFull, error } = snapshot;
  const pollable = shouldPoll(current, error, lastFull?.status === "running");

  useEffect(() => {
    if (!pollable) return;
    const end = performance.now() + pollBudget;
    let attempt = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let cancelled = false;
    let fetching = false;

    function queue() {
      if (cancelled || fetching || document.hidden || timer !== undefined) return;
      const delay = pollDelays[attempt];
      if (delay === undefined || performance.now() + delay >= end) {
        setExhausted(true);
        return;
      }
      timer = setTimeout(async () => {
        timer = undefined;
        if (document.hidden || cancelled) return;
        const remaining = Math.floor(end - performance.now());
        if (remaining <= 0) { setExhausted(true); return; }
        fetching = true;
        attempt += 1;
        await refresh(Math.min(remaining, 8000));
        fetching = false;
        queue();
      }, delay);
    }

    function onVisibility() {
      if (!document.hidden) { queue(); return; }
      clearTimeout(timer);
      timer = undefined;
    }

    queue();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      cancelled = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [pollable, refresh, windowIndex]);

  const diagnosis = lastFull?.diagnosis;
  const proposal = lastFull?.proposal;
  const decision = current?.decision;
  const status = current?.kind === "run" ? runLabels[current.status]
    : current?.kind === "receipt" ? "Decision recorded" : "Status unavailable";
  const sync = current?.sync;

  return <>
    <a className="button quiet -ml-3" href="/dashboard">← Recent investigations</a>
    <section className="page-intro workspace-intro">
      <p className="eyebrow">Investigation case file</p>
      <h1>{error === 404 ? "Investigation unavailable" : "Investigation details"}</h1>
      {error !== 404 && <><code>{id}</code>
        <div className="workspace-actions mt-3">
          <span className="badge cyan" role="status">{status}</span>
          {lastFull && <span className="muted">Started <RunTime value={lastFull.started} /></span>}
          {lastFull?.completed && <span className="muted">Completed <RunTime value={lastFull.completed} /></span>}
          <button className="button secondary" disabled={reading} onClick={async () => {
            await refresh();
            setExhausted(false);
            setWindowIndex(index => index + 1);
          }}>Refresh status</button>
        </div></>}
    </section>
    {error !== null && <p className="form-message" role="alert">{error === 404
      ? "This investigation could not be found or is no longer available to you."
      : error === 409 ? "Investigation state is temporarily unavailable. Try refreshing the status."
        : "The investigation could not be refreshed. Try again."}{error !== 404 && lastFull ? " Showing the last loaded details." : ""}</p>}
    {pollable && exhausted && <p className="muted mb-4" role="status">Automatic updates paused. Refresh status to check again.</p>}
    {current?.kind === "receipt" && <p className="reading-box muted mb-4">
      {lastFull ? "Showing previously loaded investigation details. The decision below comes from the recorded receipt."
        : "The decision is available. Investigation evidence and proposal details are unavailable in this receipt."}</p>}
    <div className="case-file">
      {diagnosis && <>
        <section className="panel replay-panel" aria-labelledby="assessment-title">
          <p className="eyebrow">{diagnosis.asset ?? "Investigation assessment"}</p>
          <h2 id="assessment-title">{diagnosis.outcome === "diagnosis" ? "Diagnosis" : diagnosis.outcome === "out_of_scope" ? "Out of scope" : "Insufficient evidence"}</h2>
          <p>{diagnosis.summary}</p>
          {diagnosis.abstention && <p className="reading-box evidence-gap mt-3">{diagnosis.abstention}</p>}
          {!!diagnosis.causes.length && <><h3 className="mt-4">Likely causes</h3><ul className="list-disc pl-5 mt-2">{diagnosis.causes.map((cause, index) => <li key={index}>{cause}</li>)}</ul></>}
        </section>
        <section className="panel replay-panel" aria-labelledby="evidence-title">
          <h2 id="evidence-title">Evidence</h2>
          {!diagnosis.evidence.length && <p className="muted">No usable citations were returned.</p>}
          <div className="evidence-list">{diagnosis.evidence.map((item, index) => <details className="evidence-item" key={`${item.citation}-${index}`}>
            <summary><span className="evidence-heading"><strong>{sourceNames[item.type]}</strong><code>{item.citation}</code></span></summary>
            <p>{item.summary}</p><p className="evidence-provenance">Source reference <code>{item.reference}</code></p>
          </details>)}</div>
        </section>
        <section className="panel replay-panel" aria-labelledby="limits-title">
          <h2 id="limits-title">Assessment and limits</h2>
          <p><strong className="capitalize">{diagnosis.confidence}</strong> confidence. {diagnosis.rationale}</p>
          {!!diagnosis.limits.length && <ul className="list-disc pl-5 mt-2">{diagnosis.limits.map((note, index) => <li key={index}>{note}</li>)}</ul>}
        </section>
      </>}
      {lastFull && !diagnosis && <p className="reading-box muted">No diagnosis or evidence is available for the current run state.</p>}
      {(proposal || decision) && <section className="panel replay-panel" aria-labelledby="work-title">
        <h2 id="work-title">Proposed work and decision</h2>
        {proposal && <div className="reading-box">
          <p className="eyebrow">Original proposal</p><h3>{proposal.title}</h3><p>{proposal.description}</p>
          <p className="muted"><code>{proposal.number}</code> · Priority: {proposal.priority}</p>
        </div>}
        {decision && <div className="reading-box mt-3">
          <p className="eyebrow">Recorded decision</p><h3>{decision.outcome === "approved" ? "Approved" : "Rejected"}</h3>
          <p>{decision.reason}</p><p className="muted"><code>{decision.number}</code> · <RunTime value={decision.at} /></p>
          {sync && <p className="mt-2" role="status"><strong>Reconciliation</strong> {sync === "pending" ? "pending" : sync === "blocked" ? "blocked" : "complete"}.</p>}
          <p className="muted mt-2">This records a decision in the application. It does not confirm physical maintenance.</p>
        </div>}
        {proposal && !decision && lastFull?.status === "waiting_for_approval" && <p className="muted mt-3">Awaiting a Supervisor decision.</p>}
      </section>}
    </div>
  </>;
}
