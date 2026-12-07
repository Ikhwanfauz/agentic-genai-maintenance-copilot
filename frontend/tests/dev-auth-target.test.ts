import assert from "node:assert/strict";
import test from "node:test";
import type { Pool } from "pg";
import { assertDevAuthTarget, verifyDevAuthDatabase } from "../scripts/dev-auth-target.ts";

const cluster = "7000000000000000000";
const fixtureUrl = new URL("postgresql://maintenance_v2_dev@postgres:5432/maintenance_copilot_v2_dev");
fixtureUrl.password = "fixture";
const dev = fixtureUrl.href;

test("V2-dev auth accepts only the exact private Docker database target", () => {
  assert.doesNotThrow(() => assertDevAuthTarget(dev, cluster));
  for (const candidate of [dev.replace("postgres:5432", "127.0.0.1:15432"),
    dev.replaceAll("_dev", "_test"), dev.replace("_dev", "_admin"), `${dev}?options=ignored`,
  ]) assert.throws(() => assertDevAuthTarget(candidate, cluster));
  assert.throws(() => assertDevAuthTarget(dev, ""));
});

test("V2-dev auth requires the matched cluster and M2 schema before any writes", async () => {
  for (const [actual, checkpoint] of [[cluster, false], ["8000000000000000000", false], [cluster, true]] as const) {
    const queries: string[] = [];
    let released = false;
    const client = {
      async query(sql: string) {
        queries.push(sql.trim());
        if (sql.includes("pg_control_system")) return { rows: [{
          db: "maintenance_copilot_v2_dev", role: "maintenance_v2_dev", read_only: "on", cluster: actual,
        }] };
        return { rows: [{ m2: true, principals: true, mfa: true, no_checkpoint_cutover: !checkpoint }] };
      },
      release() { released = true; },
    };
    const checked = verifyDevAuthDatabase({ connect: async () => client } as unknown as Pool, cluster);
    if (actual === cluster && !checkpoint) await checked;
    else await assert.rejects(checked);
    assert.equal(queries[0], "BEGIN READ ONLY");
    assert.equal(queries.at(-1), "ROLLBACK");
    assert.ok(queries.slice(1, -1).every(sql => sql.startsWith("SELECT")));
    assert.ok(released);
  }
});
