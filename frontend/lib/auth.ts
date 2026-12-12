import { betterAuth } from "better-auth";
import type { BetterAuthOptions } from "better-auth";
import { admin, jwt, twoFactor } from "better-auth/plugins";
import { Pool } from "pg";

function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`Missing ${name}.`);
  return value;
}

function origin(name: string): string {
  const url = new URL(required(name));
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
  if (
    (url.protocol !== "https:" && !(url.protocol === "http:" && loopback)) ||
    url.username || url.password || url.pathname !== "/" || url.search || url.hash
  ) throw new Error(`Invalid origin in ${name}.`);
  return url.origin;
}

export function createMaintenanceAuth(
  database: NonNullable<BetterAuthOptions["database"]>,
  webOrigin: string, secret: string, sessionHours: number, audience: string,
) {
  return betterAuth({
    appName: "Maintenance Copilot",
    baseURL: webOrigin,
    secret,
    database,
    trustedOrigins: [webOrigin],
    emailAndPassword: { enabled: true, disableSignUp: true, minPasswordLength: 12 },
    disabledPaths: ["/token", "/get-session"],
    session: { expiresIn: sessionHours * 3600, disableSessionRefresh: true },
    advanced: {
      useSecureCookies: webOrigin.startsWith("https:"),
      defaultCookieAttributes: { httpOnly: true, sameSite: "lax" },
      ipAddress: { ipAddressHeaders: [] },
    },
    telemetry: { enabled: false },
    logger: { disabled: true },
    rateLimit: { enabled: true, storage: "database", window: 60, max: 25 },
    plugins: [
      // User provisioning is server-only. The public route never forwards /admin paths.
      admin(),
      twoFactor({ issuer: "Maintenance Copilot", skipVerificationOnEnable: false }),
      jwt({
        disableSettingJwtHeader: true,
        jwks: { keyPairConfig: { alg: "EdDSA", crv: "Ed25519" } },
        jwt: {
          issuer: webOrigin,
          audience,
        },
      }),
    ],
  });
}

export function createAuth() {
  const webOrigin = origin("BETTER_AUTH_URL");
  const apiOrigin = origin("MAINTENANCE_API_ORIGIN");
  const secret = required("BETTER_AUTH_SECRET");
  if (secret.length < 32) throw new Error("BETTER_AUTH_SECRET must be at least 32 characters.");
  const hours = Number(process.env.AUTH_SESSION_HOURS ?? "8");
  const tokenSeconds = Number(process.env.AUTH_TOKEN_SECONDS ?? "600");
  if (!Number.isInteger(hours) || hours < 1 || hours > 24 ||
      !Number.isInteger(tokenSeconds) || tokenSeconds < 60 || tokenSeconds > 600) {
    throw new Error("Invalid authentication lifetime.");
  }
  const database = new Pool({
    connectionString: required("AUTH_DATABASE_URL"),
    connectionTimeoutMillis: 5000,
    options: "-c search_path=better_auth",
  });
  const auth = createMaintenanceAuth(
    database, webOrigin, secret, hours, process.env.AUTH_AUDIENCE ?? "maintenance-copilot-api",
  );
  return { auth, database, webOrigin, apiOrigin, tokenSeconds };
}

let configuration: ReturnType<typeof createAuth> | undefined;
export function getAuth() {
  return configuration ??= createAuth();
}
