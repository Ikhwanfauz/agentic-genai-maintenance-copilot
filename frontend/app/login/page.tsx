import type { Metadata } from "next";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { SiteShell } from "../../components/site-shell";
import { LoginForm } from "../../components/login-form";
import { getAuth } from "../../lib/auth";
import { isRecruiterAccount } from "../../lib/workspace-identity";

export const metadata: Metadata = { title: "Sign in", robots: { index: false, follow: false } };

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ account?: string }> }) {
  const requestHeaders = await headers();
  let account: { authenticatorEnabled: boolean; recruiterDemo: boolean } | null = null;
  let unavailable = false;
  const cookie = requestHeaders.get("cookie");
  if (cookie) {
    try {
      const { auth, database, webOrigin } = getAuth();
      const session = await auth.api.getSession({ headers: new Headers({ cookie }) });
      if (session && !session.user.banned) {
        account = { authenticatorEnabled: session.user.twoFactorEnabled === true,
          recruiterDemo: await isRecruiterAccount(database, webOrigin, session.user.id) };
      }
    } catch {
      unavailable = true;
    }
  }
  if (account?.recruiterDemo && (await searchParams).account !== "1") redirect("/demo-experience");

  return <SiteShell page="login">
    <main id="main-content" className="container login-main" tabIndex={-1}>
      <LoginForm account={account} unavailable={unavailable} />
    </main>
  </SiteShell>;
}
