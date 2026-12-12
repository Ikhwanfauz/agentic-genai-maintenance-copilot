import assert from 'node:assert/strict';
import { fork } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { createOTP } from '@better-auth/utils/otp';
import pg from 'pg';
import { beginApprovalTotpVerification, claimApprovalTotp, pruneExpiredApprovalTotpClaims,
  readApprovalReplayKey } from '../lib/approval-totp-replay.ts';
import { reserveTotpAttempt } from '../lib/auth-boundary.ts';

// Deliberately outside npm test. Run only through an identity-checked scratch harness.
const database = process.env.PGDATABASE ?? '';
const role = 'maintenance_v2_test';
assert.match(database, /^maintenance_copilot_v2_m4d2b_[0-9a-f]{8}$/);
assert.match(process.env.M4D_MARKER ?? '', /^m4d2b-replay:[0-9a-f]{32}$/);
assert.match(process.env.M4D_CLUSTER ?? '', /^\d+$/);
assert.match(process.env.M4D_OID ?? '', /^\d+$/);
const pool = new pg.Pool({ host: '127.0.0.1', port: 15432, database, user: role,
  password: process.env.PGPASSWORD, ssl: false, connectionTimeoutMillis: 3000, statement_timeout: 7000, max: 3 });
const issuer = 'http://127.0.0.1:13144';
const subject = 'synthetic-supervisor-a';
const other = 'synthetic-supervisor-b';
const primary = '00000000-0000-4000-8000-000000000011';
const secondary = '00000000-0000-4000-8000-000000000012';

async function verify() {
  assert.equal(process.env.PGHOST, '127.0.0.1');
  assert.equal(process.env.PGPORT, '15432');
  const { rows } = await pool.query(`SELECT current_database() AS database, current_user AS role,
    system_identifier::text AS cluster, pg_database.oid::text AS oid,
    shobj_description(pg_database.oid, 'pg_database') AS marker FROM pg_control_system()
    CROSS JOIN pg_database WHERE datname=current_database()`);
  assert.deepEqual(rows, [{ database, role,
    cluster: process.env.M4D_CLUSTER, oid: process.env.M4D_OID, marker: process.env.M4D_MARKER }]);
}

async function claim(secret, key, code, actor = subject) {
  const clock = await beginApprovalTotpVerification(pool);
  if (!await createOTP(secret).verify(code)) return 'invalid';
  return claimApprovalTotp(pool, issuer, actor, code, key, clock);
}

function worker() {
  const child = fork(fileURLToPath(import.meta.url), ['worker'], { stdio: ['ignore', 'ignore', 'ignore', 'ipc'] });
  let timer;
  const ready = new Promise((resolve, reject) => {
    timer = setTimeout(() => reject(new Error('worker not ready')), 4500);
    child.once('message', value => { clearTimeout(timer); value === 'ready' ? resolve() : reject(new Error('worker check failed')); });
    child.once('error', reject);
  });
  return { child, ready, work: parameters => new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('worker result timed out')), 4500);
    child.once('message', value => { clearTimeout(timer); resolve(value); });
    child.send(parameters);
  }) };
}

async function run() {
  await verify();
  await pool.query(`INSERT INTO public.auth_principals (id, issuer, subject, role, active)
    VALUES ($1, $3, $4, 'supervisor', true), ($2, $3, $5, 'supervisor', true)`,
  [primary, secondary, issuer, subject, other]);
  const raw = randomBytes(32);
  const id = createHash('sha256').update(raw).digest('hex').slice(0, 32);
  const key = readApprovalReplayKey(raw.toString('base64url'), id);
  const secret = randomBytes(32).toString('base64url');
  const otp = createOTP(secret);
  const step = Math.floor(Date.now() / 30_000);
  const first = await otp.hotp(step);
  const fresh = await otp.hotp(step + 1);
  assert.notEqual(first, fresh);
  const params = { secret, key: raw.toString('base64url'), id, code: first };
  const workers = [worker(), worker()];
  try {
    await Promise.all(workers.map(w => w.ready));
    assert.deepEqual((await Promise.all(workers.map(w => w.work(params)))).sort(), [false, true]);
    console.log('PASS Two independent Node processes race with exactly one committed claim');
  } finally {
    workers.forEach(w => w.child.kill());
  }
  const restarted = worker();
  try {
    await restarted.ready;
    assert.equal(await restarted.work(params), false);
  } finally {
    restarted.child.kill();
  }
  assert.equal(await claim(secret, key, first, other), true);
  assert.equal(await claim(secret, key, fresh), true);
  assert.equal(await claim(secret, key, first), false);
  const inventory = await pool.query(`SELECT count(*)::int AS total, bool_and(length(fingerprint)=32 AND
    expires_at > clock_timestamp() + interval '99 seconds') AS guarded FROM public.approval_totp_replay_claims`);
  assert.deepEqual(inventory.rows[0], { total: 3, guarded: true });
  console.log('PASS First use, restart replay, principal isolation, A/B/A and fresh-code retry');

  const expiredCode = await otp.hotp(step - 4);
  assert.equal(await claim(secret, key, expiredCode), 'invalid');
  const rejectedClock = await beginApprovalTotpVerification(pool);
  rejectedClock.monotonicMs -= 6000;
  await assert.rejects(claimApprovalTotp(pool, issuer, subject, expiredCode, key, rejectedClock), /clock check failed/);
  for (let i = 0; i < 5; i++) assert.equal(await reserveTotpAttempt(pool, issuer, subject, true), true);
  assert.equal(await reserveTotpAttempt(pool, issuer, subject, true), false);
  assert.equal((await pool.query('SELECT count(*)::int AS n FROM public.approval_totp_replay_claims')).rows[0].n, 3);
  console.log('PASS Expired verifier code, delayed verification and unchanged five-attempt SQL limit');

  // Artificial expiry is confined to this disposable database to exercise retention without waiting.
  await pool.query(`UPDATE public.approval_totp_replay_claims
    SET expires_at = clock_timestamp() - interval '1 second' WHERE principal_id = $1`, [primary]);
  await assert.rejects(pruneExpiredApprovalTotpClaims(pool, 501), /Invalid cleanup/);
  assert.equal(await pruneExpiredApprovalTotpClaims(pool, 1), 1);
  assert.equal(await pruneExpiredApprovalTotpClaims(pool, 500), 1);
  assert.equal(await pruneExpiredApprovalTotpClaims(pool), 0);
  assert.equal(await claim(secret, key, first, other), false);
  assert.equal(await claim(secret, key, first), true);
  console.log('PASS Bounded cleanup preserves active claims and expired keys can be claimed');

  await pool.query("UPDATE public.auth_principals SET active = false WHERE id = $1", [primary]);
  assert.equal(await claim(secret, key, fresh), false);
  console.log('PASS SQL claim independently rejects inactive Supervisor');

  await pool.end();
  await assert.rejects(beginApprovalTotpVerification(pool));
  console.log('PASS Closed PostgreSQL pool blocks verification before claim');
}

try {
  if (process.argv[2] === 'worker') {
    const parameters = new Promise(resolve => process.once('message', resolve));
    await verify();
    process.send('ready');
    const { secret, key, id, code } = await parameters;
    const result = await claim(secret, readApprovalReplayKey(key, id), code);
    await pool.end();
    process.send(result, () => process.disconnect());
  } else {
    await run();
  }
} catch {
  process.exitCode = 1;
  await pool.end().catch(() => undefined);
  if (process.connected) process.send('failed', () => process.disconnect());
}
