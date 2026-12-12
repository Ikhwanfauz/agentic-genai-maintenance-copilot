import type { Pool } from "pg";

export function assertDevAuthTarget(connectionString: string, systemId: string): void {
  const url = new URL(connectionString);
  if (url.protocol !== "postgresql:" || url.hostname !== "postgres" || url.port !== "5432" ||
      url.pathname !== "/maintenance_copilot_v2_dev" || url.username !== "maintenance_v2_dev" ||
      !url.password || url.search || url.hash || !/^\d{19,20}$/.test(systemId)) {
    throw new Error("Unexpected V2-dev authentication target.");
  }
}

export async function verifyDevAuthDatabase(database: Pool, systemId: string): Promise<void> {
  const client = await database.connect();
  try {
    await client.query("BEGIN READ ONLY");
    const { rows: [identity] } = await client.query(`
      SELECT current_database() AS db, current_user AS role,
             current_setting('transaction_read_only') AS read_only, system_identifier::text AS cluster
      FROM pg_control_system()
    `);
    if (identity.db !== "maintenance_copilot_v2_dev" || identity.role !== "maintenance_v2_dev" ||
        identity.read_only !== "on" || identity.cluster !== systemId) {
      throw new Error("Unexpected V2-dev database identity.");
    }
    const { rows: [schema] } = await client.query(`
      SELECT count(*) = 1 AND bool_and(version_num = '4b8f2c1d7e90') AS m2,
             to_regclass('public.auth_principals') IS NOT NULL AS principals,
             to_regclass('public.auth_mfa_attempts') IS NOT NULL AS mfa,
             to_regnamespace('langgraph_checkpoints') IS NULL AS no_checkpoint_cutover
      FROM public.alembic_version
    `);
    if (!schema.m2 || !schema.principals || !schema.mfa || !schema.no_checkpoint_cutover) {
      throw new Error("Expected the V2-dev M2 schema before checkpoint cutover.");
    }
  } finally {
    try { await client.query("ROLLBACK"); } finally { client.release(); }
  }
}
