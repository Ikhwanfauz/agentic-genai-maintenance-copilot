export type LoginAction = "sign-in/email" | "two-factor/verify-totp" | "two-factor/enable" | "sign-out";

export type LoginResult =
  | { kind: "challenge" | "refresh" }
  | { kind: "enroll"; key: string }
  | { kind: "error"; message: string };

export function loginResult(action: LoginAction, status: number, value: unknown): LoginResult {
  const data = typeof value === "object" && value !== null ? value as Record<string, unknown> : {};
  const unavailable = { kind: "error", message: "Sign-in service is unavailable. Please try again." } as const;
  if (status === 429) return { kind: "error", message: "Too many attempts. Wait a moment before trying again." };
  if (status >= 500 || data.detail === "Authentication request could not be completed.") return unavailable;
  if (status >= 400) {
    const message = action === "sign-in/email"
      ? "The email or password could not be verified."
      : action === "two-factor/verify-totp"
        ? "The authenticator code could not be verified. Check the current code and try again."
        : "This request could not be completed. Please try again.";
    return { kind: "error", message };
  }
  if (status !== 200) return unavailable;
  if (action === "two-factor/enable") {
    if (typeof data.totpURI !== "string") return unavailable;
    try {
      const uri = new URL(data.totpURI);
      const key = uri.searchParams.get("secret");
      return uri.protocol === "otpauth:" && uri.hostname === "totp" && key && /^[A-Z2-7]+=*$/i.test(key)
        ? { kind: "enroll", key }
        : unavailable;
    } catch {
      return unavailable;
    }
  }
  if (data.ok !== true) return unavailable;
  return { kind: action === "sign-in/email" && data.twoFactorRedirect === true ? "challenge" : "refresh" };
}
