import { createHash, createHmac } from "node:crypto";
import { performance } from "node:perf_hooks";
import type { Pool, PoolClient } from "pg";

// Better Auth accepts 30-second steps with window ±1. Budget 90s + 4s replica skew + 5s processing.
export const approvalReplayRetentionSeconds = 120;
const maxSkewMs = 2_000;
const maxProcessingMs = 5_000;
const maxCleanupBatch = 500;

type ClockProof = { databaseMs: number; wallMs: number; monotonicMs: number };

export function readApprovalReplayKey(
  value = process.env.APPROVAL_TOTP_REPLAY_KEY, expectedId = process.env.APPROVAL_TOTP_REPLAY_KEY_ID,
): Buffer {
  if (value && /^[A-Za-z0-9_-]{43}$/.test(value)) {
    const key = Buffer.from(value, "base64url");
    const id = createHash("sha256").update(key).digest("hex").slice(0, 32);
    if (key.length === 32 && key.toString("base64url") === value && id === expectedId) return key;
  }
  throw new Error("Approval replay protection is not configured.");
}

async function readDatabaseClock(connection: Pool | PoolClient): Promise<number> {
  const result = await connection.query<{ now_ms: number }>(
    "SELECT (extract(epoch FROM clock_timestamp()) * 1000)::double precision AS now_ms",
  );
  return result.rows[0]?.now_ms ?? NaN;
}

function checkClock(proof: ClockProof, databaseMs: number) {
  const elapsed = performance.now() - proof.monotonicMs;
  const wallElapsed = Date.now() - proof.wallMs;
  const databaseElapsed = databaseMs - proof.databaseMs;
  if (!(elapsed >= 0 && elapsed <= maxProcessingMs && databaseElapsed >= 0 && databaseElapsed <= maxProcessingMs &&
    Math.abs(wallElapsed - elapsed) <= maxSkewMs && Math.abs(Date.now() - databaseMs) <= maxSkewMs)) {
    throw new Error("Approval replay clock check failed.");
  }
}

export async function beginApprovalTotpVerification(database: Pool): Promise<ClockProof> {
  const wallMs = Date.now();
  const monotonicMs = performance.now();
  const databaseMs = await readDatabaseClock(database);
  if (!(Math.abs(wallMs - databaseMs) <= maxSkewMs)) throw new Error("Approval replay clock check failed.");
  const proof = { databaseMs, wallMs, monotonicMs };
  checkClock(proof, databaseMs);
  return proof;
}

async function inClockBoundedTransaction<T>(
  database: Pool, proof: ClockProof, operation: (client: PoolClient) => Promise<T>,
): Promise<T> {
  const client = await database.connect();
  let committed = false;
  try {
    await client.query("BEGIN");
    await client.query("SET LOCAL statement_timeout = '4s'");
    await client.query("SET LOCAL lock_timeout = '3s'");
    await client.query("SET LOCAL synchronous_commit = on");
    checkClock(proof, await readDatabaseClock(client));
    const result = await operation(client);
    const databaseMs = await readDatabaseClock(client);
    checkClock(proof, databaseMs);
    await client.query("COMMIT");
    committed = true;
    // A slow commit may have spent the code. Never issue a proof outside the checked interval.
    checkClock(proof, databaseMs);
    return result;
  } catch (error) {
    if (!committed) await client.query("ROLLBACK").catch(() => undefined);
    throw error;
  } finally {
    client.release(!committed);
  }
}

export async function claimApprovalTotp(
  database: Pool, issuer: string, subject: string, code: string, key: Buffer, clock: ClockProof,
): Promise<boolean> {
  return inClockBoundedTransaction(database, clock, async (client) => {
    const principal = await client.query<{ id: string }>(
      `SELECT id FROM public.auth_principals
       WHERE issuer = $1 AND subject = $2 AND active AND role = 'supervisor' FOR SHARE`,
      [issuer, subject],
    );
    const id = principal.rows[0]?.id;
    if (!id) return false;
    const fingerprint = createHmac("sha256", key)
      .update(JSON.stringify(["maintenance-approval-totp-v1", id, code])).digest();
    const result = await client.query(
      `INSERT INTO public.approval_totp_replay_claims AS claims (principal_id, fingerprint, expires_at)
       VALUES ($1, $2, clock_timestamp() + make_interval(secs => $3))
       ON CONFLICT (principal_id, fingerprint) DO UPDATE SET expires_at = EXCLUDED.expires_at
       WHERE claims.expires_at <= clock_timestamp()
       RETURNING principal_id`,
      [id, fingerprint, approvalReplayRetentionSeconds],
    );
    return result.rowCount === 1;
  });
}

/** Explicit maintenance operation. Approval requests never invoke it. */
export async function pruneExpiredApprovalTotpClaims(database: Pool, limit = maxCleanupBatch): Promise<number> {
  if (!Number.isInteger(limit) || limit < 1 || limit > maxCleanupBatch) throw new Error("Invalid cleanup batch size.");
  const clock = await beginApprovalTotpVerification(database);
  return inClockBoundedTransaction(database, clock, async (client) => {
    const result = await client.query(
      `WITH expired AS (
         SELECT principal_id, fingerprint FROM public.approval_totp_replay_claims
         WHERE expires_at <= statement_timestamp()
         ORDER BY expires_at LIMIT $1 FOR UPDATE SKIP LOCKED
       )
       DELETE FROM public.approval_totp_replay_claims AS claims USING expired
       WHERE claims.principal_id = expired.principal_id AND claims.fingerprint = expired.fingerprint
         AND claims.expires_at <= statement_timestamp()`,
      [limit],
    );
    return result.rowCount ?? 0;
  });
}
