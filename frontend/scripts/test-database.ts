import type { Pool } from "pg";

export async function verifyTestDatabase(database: Pool): Promise<void> {
  const url = new URL(process.env.AUTH_DATABASE_URL ?? "");
  if (url.protocol !== "postgresql:" || url.hostname !== "127.0.0.1" || url.port !== "15432" ||
      url.pathname !== "/maintenance_copilot_v2_test" || url.username !== "maintenance_v2_test" ||
      !url.password || url.search || url.hash) throw new Error("Unexpected test database target.");
  const client = await database.connect();
  try {
    await client.query("BEGIN READ ONLY");
    const result = await client.query(
      "SELECT current_database() AS db, current_user AS role, current_setting('transaction_read_only') AS read_only",
    );
    const identity = result.rows[0];
    if (identity.db !== "maintenance_copilot_v2_test" || identity.role !== "maintenance_v2_test" ||
        identity.read_only !== "on") throw new Error("Unexpected test database identity.");
  } finally {
    try { await client.query("ROLLBACK"); } finally { client.release(); }
  }
}
