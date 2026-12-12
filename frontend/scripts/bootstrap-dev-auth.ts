import { randomUUID } from "node:crypto";
import { createAuth } from "../lib/auth.ts";
import { assertDevAuthTarget, verifyDevAuthDatabase } from "./dev-auth-target.ts";

let configuration: ReturnType<typeof createAuth> | undefined;
try {
  const action = process.argv[2];
  if (action !== "schema" && action !== "invite") throw new Error("Expected schema or invite.");
  const systemId = process.env.V2_DEV_AUTH_EXPECTED_SYSTEM_ID ?? "";
  assertDevAuthTarget(process.env.AUTH_DATABASE_URL ?? "", systemId);
  configuration = createAuth();
  const { auth, database, webOrigin } = configuration;
  await verifyDevAuthDatabase(database, systemId);

  if (action === "schema") {
    // Existing schemas are an operator review case. Never overwrite or reset one.
    await database.query("CREATE SCHEMA better_auth");
    await (await auth.$context).runMigrations();
    const result = await database.query(`
      SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = 'better_auth'
    `);
    const tables = new Set(result.rows.map(row => row.tablename));
    if (!["user", "session", "account", "verification", "twoFactor", "jwks", "rateLimit"]
      .every(name => tables.has(name))) throw new Error("Better Auth schema incomplete.");
    console.log("V2-dev Better Auth schema verified.");
  } else {
    const { DEV_INVITE_EMAIL: email, DEV_INVITE_PASSWORD: password, DEV_INVITE_ROLE: role } = process.env;
    if (!email || !/^m3-v2-dev-[a-z0-9-]+@example\.invalid$/.test(email) ||
        !password || password.length < 24 || password.length > 128 ||
        (role !== "operator" && role !== "supervisor")) throw new Error("Invalid synthetic invite.");
    if ((await database.query('SELECT 1 FROM better_auth."user" WHERE email = $1', [email])).rowCount) {
      throw new Error("Synthetic identity already exists.");
    }
    const { user } = await auth.api.createUser({
      body: { email, password, name: "Synthetic V2-dev user", role: "user" },
    });
    const inserted = await database.query(
      "INSERT INTO public.auth_principals (id, issuer, subject, role, active) VALUES ($1, $2, $3, $4, true)",
      [randomUUID(), webOrigin, user.id, role],
    );
    if (inserted.rowCount !== 1) throw new Error("Local principal link not created.");
    console.log("Synthetic V2-dev account provisioned.");
  }
} catch {
  console.error("V2-dev auth action failed. Credential details withheld. Inspect identity and schema before any retry.");
  process.exitCode = 1;
} finally {
  if (configuration) await configuration.database.end();
}
