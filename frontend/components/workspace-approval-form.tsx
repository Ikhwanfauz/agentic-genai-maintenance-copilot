"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { normalizeApprovalReason, validApprovalReason, type ApprovalIntent } from "../lib/workspace-approval";
import { RunTime } from "./workspace-fields";

export function WorkspaceApprovalForm({ version, expiresAt, retry, disabled, onSubmit }: {
  version: number;
  expiresAt: string | null;
  retry: ApprovalIntent | null;
  disabled: boolean;
  onSubmit: (intent: ApprovalIntent, code: string) => void;
}) {
  const [decision, setDecision] = useState<ApprovalIntent["decision"] | null>(null);
  const [reason, setReason] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const [error, setError] = useState("");
  const firstChoice = useRef<HTMLInputElement>(null);
  const reasonInput = useRef<HTMLTextAreaElement>(null);
  const otpInput = useRef<HTMLInputElement>(null);
  const normalized = normalizeApprovalReason(retry?.reason ?? reason);
  const selected = retry?.decision ?? decision;

  useEffect(() => { if (reviewing) otpInput.current?.focus(); }, [reviewing]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled) return;
    if (expiresAt !== null && Date.parse(expiresAt) <= Date.now()) {
      if (otpInput.current) otpInput.current.value = "";
      setError("This approval has expired. Refresh the investigation.");
      return;
    }
    if (!selected) { setError("Choose Approve or Reject."); firstChoice.current?.focus(); return; }
    if (!validApprovalReason(normalized)) {
      setError("Enter a decision reason between 5 and 2,000 characters.");
      reasonInput.current?.focus();
      return;
    }
    if (!reviewing) { setError(""); setReviewing(true); return; }

    const input = otpInput.current;
    const code = input?.value ?? "";
    if (input) input.value = "";
    if (!/^\d{6}$/.test(code)) { setError("Enter a fresh six-digit authenticator code."); input?.focus(); return; }
    setReviewing(false);
    setError("");
    onSubmit({ version, decision: selected, reason: normalized }, code);
  }

  return <div className="reading-box mt-3">
    <h3>Supervisor decision</h3>
    <p className="muted mt-1">Approval version {version}{expiresAt && <> · Expires <RunTime value={expiresAt} /></>}</p>
    <p className="muted mt-1">This records a work-order decision in the application. It does not operate equipment.</p>
    <form method="post" action="/dashboard" onSubmit={submit} className="workspace-form mt-3" noValidate>
      {(!reviewing && !retry) ? <>
        <fieldset disabled={disabled} className="min-w-0">
          <legend>Decision</legend>
          <div className="workspace-actions mt-1">
            <label className="flex min-h-11 items-center gap-2 mr-3"><input className="!w-auto" ref={firstChoice} type="radio"
              name="approval-choice" checked={decision === "approved"} onChange={() => setDecision("approved")} />Approve</label>
            <label className="flex min-h-11 items-center gap-2"><input className="!w-auto" type="radio"
              name="approval-choice" checked={decision === "rejected"} onChange={() => setDecision("rejected")} />Reject</label>
          </div>
        </fieldset>
        <label htmlFor="approval-reason">Decision reason</label>
        <textarea ref={reasonInput} id="approval-reason" required value={reason} rows={3} aria-describedby="approval-reason-limit"
          disabled={disabled} onChange={event => setReason(event.target.value)} />
        <p id="approval-reason-limit" className="muted text-sm">5–2,000 characters after whitespace normalization.</p>
      </> : <div className="reading-box">
        <p className="eyebrow">{retry ? "Same decision and reason" : "Confirm decision"}</p>
        <p><strong>{selected === "approved" ? "Approve" : "Reject"}</strong></p>
        <p>{normalized}</p>
      </div>}
      {reviewing && <>
        <label htmlFor="approval-totp">Fresh authenticator code</label>
        <input ref={otpInput} id="approval-totp" disabled={disabled} required inputMode="numeric" type="password"
          autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} aria-describedby="approval-code-help" />
        <p id="approval-code-help" className="muted text-sm">Use a newly displayed six-digit code from your authenticator.</p>
      </>}
      {error && <p className="form-message" role="alert">{error}</p>}
      <div className="workspace-actions">
        <button className="button primary" type="submit" disabled={disabled}>
          {reviewing ? selected === "approved" ? "Confirm approval" : "Confirm rejection" : retry ? "Review retry" : "Review decision"}
        </button>
        {reviewing && <button className="button secondary" type="button" disabled={disabled} onClick={() => {
          setReviewing(false);
          setError("");
        }}>{retry ? "Back" : "Edit decision"}</button>}
      </div>
    </form>
  </div>;
}
