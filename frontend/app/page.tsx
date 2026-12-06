"use client";

import { useState } from "react";
import type { FormEvent } from "react";

export default function SignIn() {
  const [message, setMessage] = useState("");
  const [setupKey, setSetupKey] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>, path: string) {
    event.preventDefault();
    setMessage("");
    if (path !== "/two-factor/enable") setSetupKey("");
    const form = event.currentTarget;
    try {
      const response = await fetch("/api/auth" + path, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      });
      const result = await response.json();
      if (!response.ok) {
        setMessage("The request could not be completed.");
      } else if (result.twoFactorRedirect) {
        setMessage("Enter the code from your authenticator.");
      } else if (typeof result.totpURI === "string") {
        setSetupKey(new URL(result.totpURI).searchParams.get("secret") ?? "");
        setMessage("Add the setup key to your authenticator, then verify a code.");
      } else {
        setMessage(path === "/sign-out" ? "Signed out." : "Verified.");
      }
    } catch {
      setMessage("The authentication service could not be reached.");
    } finally {
      form.reset();
    }
  }

  return <main>
    <h1>Maintenance Copilot sign-in</h1>
    <form onSubmit={(event) => submit(event, "/sign-in/email")}>
      <label>Email <input name="email" type="email" required autoComplete="username" /></label>
      <label>Password <input name="password" type="password" required autoComplete="current-password" /></label>
      <button>Sign in</button>
    </form>
    <form onSubmit={(event) => submit(event, "/two-factor/enable")}>
      <label>Current password <input name="password" type="password" required autoComplete="current-password" /></label>
      <button>Set up authenticator</button>
    </form>
    {setupKey && <p>Authenticator setup key <code>{setupKey}</code></p>}
    <form onSubmit={(event) => submit(event, "/two-factor/verify-totp")}>
      <label>Authenticator code <input name="code" inputMode="numeric" pattern="[0-9]{6}" required autoComplete="one-time-code" /></label>
      <button>Verify code</button>
    </form>
    <form onSubmit={(event) => submit(event, "/sign-out")}><button>Sign out</button></form>
    <p role="status">{message}</p>
  </main>;
}
