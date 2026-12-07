import type { Metadata } from "next";
import { headers } from "next/headers";
import { SiteShell } from "../../components/site-shell";
import { LoginForm } from "../../components/login-form";
import { getAuth } from "../../lib/auth";

export const metadata: Metadata = { title: "Sign in", robots: { index: false, follow: false } };

export default async function LoginPage() {
  const requestHeaders = await headers();
  let account: { authenticatorEnabled: boolean } | null = null;
  let unavailable = false;
  const cookie = requestHeaders.get("cookie");
  if (cookie) {
    try {
      const session = await getAuth().auth.api.getSession({ headers: new Headers({ cookie }) });
      if (session && !session.user.banned) account = { authenticatorEnabled: session.user.twoFactorEnabled === true };
    } catch {
      unavailable = true;
    }
  }

  return <SiteShell page="login">
    <main id="main-content" className="container login-main" tabIndex={-1}>
      <LoginForm account={account} unavailable={unavailable} />
    </main>
  </SiteShell>;
}
