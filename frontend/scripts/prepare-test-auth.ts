import { createAuth } from "../lib/auth.ts";
import { verifyTestDatabase } from "./test-database.ts";

let configuration: ReturnType<typeof createAuth> | undefined;
try {
  configuration = createAuth();
  const { auth, database } = configuration;
  await verifyTestDatabase(database);
  await database.query("CREATE SCHEMA IF NOT EXISTS better_auth");
  await (await auth.$context).runMigrations();
  const schema = await database.query(
    "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = 'better_auth'",
  );
  const names = new Set(schema.rows.map(row => row.tablename));
  if (!["user", "session", "account", "verification", "twoFactor", "jwks"].every(name => names.has(name))) {
    throw new Error("Better Auth schema verification failed.");
  }
  console.log("Better Auth schema verified on the isolated V2 test database.");
} catch {
  console.error("Better Auth test migration failed. Connection and credential details withheld.");
  process.exitCode = 1;
} finally {
  if (configuration) await configuration.database.end();
}
