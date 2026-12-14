"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { ApprovalIntent } from "../lib/workspace-approval";
import { approvalOffer, approvalRecovery, approvalReply } from "../lib/workspace-approval-ui";
import { pollBudget, pollDelays, readRunDetail, shouldPoll, type FullRun, type RunDetail } from "../lib/workspace-contract";
import { runLabels } from "../lib/workspace-presentation";
import { useWorkspaceClient } from "./workspace-boundary";
import { WorkspaceApprovalForm } from "./workspace-approval-form";
import { RunTime } from "./workspace-fields";
import { WorkspaceUsage } from "./workspace-usage";

type CaseFile = Pick<FullRun, "diagnosis" | "proposal" | "started" | "completed" | "status">;
type Snapshot = { current: RunDetail | null; lastFull: CaseFile | null; error: number | null };

function caseFile({ diagnosis, proposal, started, completed, status }: FullRun): CaseFile {
  return { diagnosis, proposal, started, completed, status };
}
type ApprovalFeedback = { kind: "notice" | "changed"; message: string }
  | { kind: "checking" | "needs-check" | "retryable"; intent: ApprovalIntent; message: string };
const sourceNames: Record<string, string> = {
  asset_details: "Asset details", maintenance_history: "Maintenance history",
  sensor_analysis: "Sensor analysis", engineering_document: "Engineering document",
};

export function WorkspaceRun({ id, initial, initialError, supervisor, approvalMfaReady, supervisorPreview }: {
  id: string; initial: RunDetail | null; initialError: number | null; supervisor: boolean; approvalMfaReady: boolean;
  supervisorPreview?: boolean;
}) {
  const { request: fetchScoped, scope } = useWorkspaceClient();
  const [snapshot, setSnapshot] = useState<Snapshot>({
    current: initial, lastFull: initial?.kind === "run" ? caseFile(initial) : null, error: initialError,
  });
  const [reading, setReading] = useState(false);
  const [windowIndex, setWindowIndex] = useState(0);
  const [exhausted, setExhausted] = useState(false);
  const [feedback, setFeedback] = useState<ApprovalFeedback | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [focusDecision, setFocusDecision] = useState(false);
  const [now, setNow] = useState<number | null>(null);
  const request = useRef<AbortController | null>(null);
  const approvalRequest = useRef<AbortController | null>(null);
  const decisionHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => () => { request.current?.abort(); approvalRequest.current?.abort(); }, []);
  useEffect(() => { if (focusDecision) decisionHeading.current?.focus(); }, [focusDecision]);

  const refresh = useCallback(async (timeout = 8000) => {
    if (request.current || approvalRequest.current || timeout <= 0) return null;
    const controller = new AbortController();
    request.current = controller;
    setReading(true);
    try {
      const response = await fetchScoped(`/api/backend/agent/runs/${id}`, { signal: controller.signal }, timeout);
      if (!response || controller.signal.aborted || !scope.permits(response.context)) return null;
      if (response.status === 404) {
        setSnapshot({ current: null, lastFull: null, error: 404 });
      } else if (response.status !== 200) {
        setSnapshot(prior => ({ ...prior, error: response.status }));
      } else {
        const current = readRunDetail(response.body, id);
        setSnapshot(prior => !controller.signal.aborted && scope.permits(response.context)
          ? { current, lastFull: current.kind === "run" ? caseFile(current) : prior.lastFull, error: null }
          : { current: null, lastFull: null, error: null });
        return current;
      }
    } catch {
      if (!controller.signal.aborted) setSnapshot(prior => ({ ...prior, error: 503 }));
    } finally {
      request.current = null;
      setReading(false);
    }
    return null;
  }, [fetchScoped, id, scope]);

  const { current, lastFull, error } = snapshot;
  const availability = current?.kind === "run" ? current.approvalAvailability : null;
  const expiresAt = availability?.state === "available" ? availability.expiresAt : null;
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    function tick() {
      const time = Date.now();
      setNow(time);
      const remaining = expiresAt === null ? 0 : Date.parse(expiresAt) - time;
      if (remaining > 0) timer = setTimeout(tick, Math.min(remaining, 2_147_483_647));
    }
    tick();
    return () => clearTimeout(timer);
  }, [expiresAt]);

  async function checkApproval(intent: ApprovalIntent, message: string) {
    if (request.current || approvalRequest.current) return;
    setFeedback({ kind: "checking", message, intent });
    const latest = await refresh();
    if (!scope.permits(scope.context)) return;
    const recovery = approvalRecovery(latest, intent.version, Date.now());
    if (recovery === "recorded") {
      setFeedback(null);
      setFocusDecision(true);
    } else if (recovery === "retryable") {
      setFeedback({ kind: "retryable", intent, message });
    } else if (recovery === "changed") {
      setFeedback({ kind: "changed", message: "The proposal version changed. Reload the investigation to review the current proposal." });
    } else {
      setFeedback({ kind: "needs-check", intent, message });
    }
  }

  async function submitApproval(intent: ApprovalIntent, code: string) {
    const offer = approvalOffer(current, Date.now());
    if (!supervisor || !approvalMfaReady || error !== null || request.current || approvalRequest.current ||
        !scope.permits(scope.context) || offer?.version !== intent.version) return;
    if (feedback && feedback.kind !== "notice" && feedback.kind !== "retryable") return;
    const wasRetry = feedback?.kind === "retryable";
    const controller = new AbortController();
    approvalRequest.current = controller;
    setSubmitting(true);
    let uncertain: string | null = null;
    try {
      const response = await fetchScoped(`/api/backend/agent/runs/${id}/approval`, {
        method: "POST", headers: { "Content-Type": "application/json" }, signal: controller.signal,
        body: JSON.stringify({ request_version: intent.version, decision: intent.decision, decision_reason: intent.reason, totp: code }),
      }, 120_000);
      if (!response || !scope.permits(response.context)) return;
      const reply = approvalReply(response, id);
      if (reply.kind === "recorded") {
        const detail = reply.detail;
        setSnapshot(prior => scope.permits(response.context)
          ? { current: detail, lastFull: detail.kind === "run" ? caseFile(detail) : prior.lastFull, error: null }
          : { current: null, lastFull: null, error: null });
        setFeedback(null);
        setFocusDecision(true);
        setExhausted(false);
        setWindowIndex(index => index + 1);
        return;
      }
      if (reply.kind === "mfa" || reply.kind === "validation") {
        const message = reply.kind === "mfa"
          ? "Approval verification was denied. Use a newly displayed code and try again when verification is available."
          : "The approval request was rejected. Check the decision reason and enter a new code.";
        if (wasRetry) uncertain = message;
        else setFeedback({ kind: "notice", message });
      } else {
        uncertain = reply.kind === "conflict" ? "The decision conflicted with the current approval state."
          : "Submission outcome unknown. The decision may already have been recorded.";
      }
    } catch {
      if (!controller.signal.aborted) uncertain = "Submission outcome unknown. The decision may already have been recorded.";
    } finally {
      approvalRequest.current = null;
      setSubmitting(false);
    }
    if (uncertain && scope.permits(scope.context)) await checkApproval(intent, uncertain);
  }

  const offer = supervisor && approvalMfaReady && error === null && now !== null ? approvalOffer(current, now) : null;
  const retry = feedback?.kind === "retryable" ? feedback.intent : null;
  const showForm = offer && (!feedback || feedback.kind === "notice" || (retry && retry.version === offer.version));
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
          <button className="button secondary" disabled={reading || submitting} onClick={async () => {
            if (feedback?.kind === "needs-check" || feedback?.kind === "retryable") await checkApproval(feedback.intent, feedback.message);
            else await refresh();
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
    {current?.kind === "run" && current.interruption && <p className="reading-box mb-4" role="status">
      {current.interruption === "before_checkpoint"
        ? "The investigation was interrupted before a checkpoint was saved. You can start it again from the dashboard."
        : "The investigation was interrupted. Any saved evidence is shown below. The investigation was not retried."}
    </p>}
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
        {supervisorPreview && proposal && <div className="reading-box mt-3">
          <h3>Contact Maintainer</h3>
          <p>Supervisor approval is protected by role-based authorization and time-based one-time password (TOTP) verification. To experience the complete approval workflow, please contact the project maintainer.</p>
        </div>}
        {supervisor && feedback && <div className="form-message" role={feedback.kind === "checking" ? "status" : "alert"}>
          <p>{feedback.message}</p>
          {feedback.kind === "checking" && <p>Checking the authoritative decision status…</p>}
          {feedback.kind === "needs-check" && <button className="button secondary mt-2" type="button" disabled={reading}
            onClick={() => void checkApproval(feedback.intent, feedback.message)}>Check decision status</button>}
          {feedback.kind === "retryable" && <p>The same version is still eligible. You can explicitly retry the same decision with a new code.</p>}
          {feedback.kind === "changed" && <a className="button secondary mt-2" href={`/dashboard/runs/${id}`}>Reload investigation</a>}
        </div>}
        {supervisor && submitting && <p className="muted mt-3" role="status">Submitting the decision…</p>}
        {offer && showForm && <WorkspaceApprovalForm key={`${offer.version}-${retry ? "retry" : "new"}`}
          version={offer.version} expiresAt={offer.expiresAt} retry={retry} disabled={reading || submitting}
          onSubmit={(intent, code) => void submitApproval(intent, code)} />}
        {decision && <div className="reading-box mt-3">
          <p className="eyebrow">Recorded decision</p><h3 tabIndex={-1} ref={decisionHeading}>{decision.outcome === "approved" ? "Approved" : "Rejected"}</h3>
          <p>{decision.reason}</p><p className="muted"><code>{decision.number}</code> · <RunTime value={decision.at} /></p>
          {sync && <p className="mt-2" role="status"><strong>Reconciliation</strong> {sync === "pending" ? "pending" : sync === "blocked" ? "blocked" : "complete"}.</p>}
          <p className="muted mt-2">This records a decision in the application. It does not confirm physical maintenance.</p>
        </div>}
        {!decision && availability?.state === "already_decided" && <p className="muted mt-3">A decision has already been recorded.</p>}
        {!decision && proposal && current?.kind === "run" && current.status === "waiting_for_approval" && availability?.state !== "already_decided" && (
          availability?.state === "expired" || (expiresAt !== null && now !== null && Date.parse(expiresAt) <= now)
            ? <p className="muted mt-3">This approval has expired.</p>
            : supervisor && availability?.state === "unavailable" ? <p className="muted mt-3">Approval is not currently available.</p>
              : supervisor && availability?.state === "available" && !approvalMfaReady
                ? <p className="muted mt-3">Set up your authenticator in <a className="underline" href="/login">Account</a> to submit a decision.</p>
                : !showForm && !feedback && <p className="muted mt-3">Awaiting a Supervisor decision.</p>
        )}
      </section>}
      {error === null && <WorkspaceUsage usage={current?.usage} />}
    </div>
  </>;
}
