import { randomUUID } from "node:crypto";
import { createAuth } from "../lib/auth.ts";
import { verifyTestDatabase } from "./test-database.ts";

let configuration: ReturnType<typeof createAuth> | undefined;
try {
  configuration = createAuth();
  const { auth, database, webOrigin } = configuration;
  const { TEST_INVITE_EMAIL: email, TEST_INVITE_PASSWORD: password, TEST_INVITE_ROLE: role } = process.env;
  if (!email?.endsWith(".invalid") || !password || password.length < 12 || password.length > 128 ||
      (role !== "operator" && role !== "supervisor")) throw new Error("Invalid synthetic invite.");
  await verifyTestDatabase(database);
  const { user } = await auth.api.createUser({
    body: { email, password, name: "Synthetic demo user", role: "user" },
  });
  await database.query(
    "INSERT INTO public.auth_principals (id, issuer, subject, role, active) VALUES ($1, $2, $3, $4, true)",
    [randomUUID(), webOrigin, user.id, role],
  );
  console.log("Synthetic account provisioned.");
} catch {
  console.error("Synthetic account provisioning failed. Credential details withheld.");
  process.exitCode = 1;
} finally {
  if (configuration) await configuration.database.end();
}
