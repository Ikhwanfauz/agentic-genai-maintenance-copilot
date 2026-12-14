"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { loginResult, type LoginAction } from "../lib/login-flow";
import { openWorkspaceSessionChannel } from "../lib/workspace-scope";

export function LoginForm({ account, unavailable }: {
  account: { authenticatorEnabled: boolean; recruiterDemo?: boolean } | null;
  unavailable: boolean;
}) {
  const [interactive, setInteractive] = useState(false);
  const [challenge, setChallenge] = useState(false);
  const [enrolling, setEnrolling] = useState(false);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState<LoginAction | null>(null);
  const [message, setMessage] = useState(unavailable ? "Session verification is temporarily unavailable." : "");
  const code = useRef<HTMLInputElement>(null);

  useEffect(() => setInteractive(true), []);

  useEffect(() => {
    if (challenge || key) code.current?.focus();
  }, [challenge, key]);

  async function submit(event: FormEvent<HTMLFormElement>, action: LoginAction) {
    event.preventDefault();
    if (!interactive || busy) return;
    setBusy(action);
    setMessage("");
    const form = event.currentTarget;
    const payload = Object.fromEntries(new FormData(form));
    form.reset();

    try {
      const response = await fetch("/api/auth/" + action, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        cache: "no-store",
        signal: AbortSignal.timeout(12_000),
      });
      const result = loginResult(action, response.status, await response.json());
      if (result.kind === "error") setMessage(result.message);
      if (result.kind === "challenge") setChallenge(true);
      if (result.kind === "enroll") setKey(result.key);
      if (result.kind === "refresh") {
        setKey("");
        const channel = openWorkspaceSessionChannel();
        channel?.postMessage("session-updated");
        channel?.close();
        window.location.replace("/login");
      }
    } catch {
      setMessage("Sign-in service is unavailable. Please try again.");
    } finally {
      setBusy(null);
    }
  }

  const verify = challenge || Boolean(key);
  return <section className="panel login-card" aria-busy={Boolean(busy)} aria-labelledby="login-title">
    <p className="eyebrow">Invite-only access</p>
    <h1 id="login-title">{account ? "You’re signed in" : verify ? "Verify your sign-in" : "Sign in"}</h1>
    {account ? <p className="muted">Your session is active.</p>
      : <p className="muted">{verify ? "Enter the current code from your authenticator." : "Use the account provided by your maintainer."}</p>}
    {message && <p className="form-message" role="alert">{message}</p>}
    {busy && <p className="muted mt-3 text-sm" role="status">{busy === "sign-out" ? "Signing out…" : "Checking your request…"}</p>}
    {account && !enrolling && <a href={account.recruiterDemo ? "/demo-experience" : "/dashboard"} className="button primary mt-4">
      {account.recruiterDemo ? "Choose demo experience" : "Open workspace"}
    </a>}

    <noscript><p className="muted">Enable JavaScript to use sign-in and account security controls.</p></noscript>
    {!account && !challenge && <form method="post" action="/login" onSubmit={event => submit(event, "sign-in/email")}>
      <label htmlFor="email">Email</label>
      <input id="email" name="email" type="email" disabled={!interactive} required autoComplete="username" />
      <label htmlFor="password">Password</label>
      <input id="password" name="password" type="password" disabled={!interactive} required autoComplete="current-password" />
      <button className="button primary" disabled={!interactive || Boolean(busy)}>Sign in</button>
    </form>}

    {account && !account.recruiterDemo && !account.authenticatorEnabled && !enrolling &&
      <button className="button secondary mt-4" type="button" disabled={!interactive || Boolean(busy)}
        onClick={() => { setEnrolling(true); setMessage(""); }}>Set up authenticator</button>}
    {account && enrolling && !key && <form method="post" action="/login" onSubmit={event => submit(event, "two-factor/enable")}>
      <label htmlFor="setup-password">Confirm your current password</label>
      <input id="setup-password" name="password" type="password" disabled={!interactive} required autoComplete="current-password" />
      <button className="button secondary" disabled={!interactive || Boolean(busy)}>Get authenticator setup key</button>
    </form>}
    {key && <div className="reading-box mt-4">
      <p>Add this setup key to your authenticator and keep it private.</p>
      <code>{key}</code>
    </div>}
    {verify && <form method="post" action="/login" onSubmit={event => submit(event, "two-factor/verify-totp")}>
      <label htmlFor="code">Authenticator code</label>
      <input ref={code} id="code" name="code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6}
        disabled={!interactive} required autoComplete="one-time-code" />
      <button className="button primary" disabled={!interactive || Boolean(busy)}>Verify code</button>
    </form>}
    {challenge && <button className="button quiet mt-2" type="button" disabled={Boolean(busy)}
      onClick={() => { setChallenge(false); setMessage(""); }}>Back to sign in</button>}
    {account && <form method="post" action="/login" onSubmit={event => submit(event, "sign-out")}>
      <button className="button secondary" disabled={!interactive || Boolean(busy)}>Sign out</button>
    </form>}
    <a className="button quiet mt-2" href="/demo">Explore the public demo <span aria-hidden="true">↗</span></a>
  </section>;
}
