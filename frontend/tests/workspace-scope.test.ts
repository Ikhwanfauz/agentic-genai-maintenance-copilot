import assert from "node:assert/strict";
import test from "node:test";
import type { HistoryPage } from "../lib/workspace-contract.ts";
import { mergeHistory, WorkspaceScope } from "../lib/workspace-scope.ts";

const page = (id: string, nextCursor: string | null): HistoryPage => ({
  items: [{ id, status: "completed", started: "2026-12-07T03:00:00Z", completed: null }], nextCursor,
});

for (const [change, oldContext, newContext] of [
  ["Operator A to Operator B", "A-session:operator", "B-session:operator"],
  ["Supervisor downgrade", "A-session:supervisor", "A-session:operator"],
  ["renewed session for the same Operator", "A-session:operator", "A-renewed-session:operator"],
]) {
  test(`${change} starts with only the newly authorized history and cursor`, () => {
    const previous = new WorkspaceScope(oldContext);
    const first = mergeHistory(previous, null, oldContext, page("old row", "old cursor"), false);
    const current = new WorkspaceScope(newContext);
    assert.equal(mergeHistory(previous, first, newContext, page("new row", "new cursor"), true), null);
    previous.invalidate();
    assert.equal(previous.controller.signal.aborted, true);
    assert.deepEqual(mergeHistory(current, first, newContext, page("new row", "new cursor"), true)?.page,
      page("new row", "new cursor"));
  });
}

test("a delayed Load older response cannot populate a changed workspace", async () => {
  const oldScope = new WorkspaceScope("A-session:operator");
  const first = mergeHistory(oldScope, null, oldScope.context, page("old row", "old cursor"), false);
  let finish: () => void = () => {};
  const release = new Promise<void>(resolve => { finish = resolve; });
  const delayed = release.then(() => mergeHistory(oldScope, first, oldScope.context, page("late row", null), true));
  oldScope.invalidate();
  const newScope = new WorkspaceScope("B-session:operator");
  const fresh = mergeHistory(newScope, null, newScope.context, page("new row", null), false);
  finish();
  assert.equal(await delayed, null);
  assert.deepEqual(fresh?.page, page("new row", null));
});

test("revoked or signed-out workspaces reject retained investigation and history responses", () => {
  const scope = new WorkspaceScope("active-session:operator");
  assert.equal(scope.permits(scope.context), true);
  scope.invalidate();
  assert.equal(scope.permits(scope.context), false);
  assert.equal(mergeHistory(scope, null, scope.context, page("late row", null), false), null);
});

test("an unchanged verified workspace still merges pages, preserves order and deduplicates runs", () => {
  const scope = new WorkspaceScope("A-session:operator");
  const prior = mergeHistory(scope, null, scope.context, page("newer", "cursor"), false);
  const older = page("older", null);
  const result = mergeHistory(scope, prior, scope.context, {
    items: [...page("newer", null).items, ...older.items], nextCursor: null,
  }, true);
  assert.deepEqual(result?.page.items.map(run => run.id), ["newer", "older"]);
  assert.equal(result?.page.nextCursor, null);
});
