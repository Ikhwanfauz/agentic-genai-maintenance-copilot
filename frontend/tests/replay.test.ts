import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { replayAsset, replaySections, stories } from "../lib/replay.ts";

const source = JSON.parse(readFileSync(new URL("../../data/evaluation/v7_core.json", import.meta.url), "utf8"));
const fixtureRegistry = readFileSync(new URL("../../app/evaluation/fixture_registry.py", import.meta.url), "utf8");
const landing = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");
const demo = readFileSync(new URL("../app/demo/page.tsx", import.meta.url), "utf8");
const shell = readFileSync(new URL("../components/site-shell.tsx", import.meta.url), "utf8");
const replay = readFileSync(new URL("../components/replay.tsx", import.meta.url), "utf8");

test("the public replay is distinct from the invite-only workspace", () => {
  assert.match(landing, /className="button primary" href="\/demo">Open public demo/);
  assert.match(landing, /Recorded synthetic replay .* No sign-in required/);
  assert.match(landing, /href="\/login">Invite-only sign-in/);
  assert.match(shell, /href="#main-content">Skip to content/);
  assert.match(shell, /<nav aria-label="Main navigation">/);
  assert.match(shell, /href="\/demo" aria-current=\{page === "demo" \? "page" : undefined\}>Public demo/);
  assert.match(shell, /href="\/login" aria-current=\{page === "login" \? "page" : undefined\}>Invite-only sign-in/);
  for (const page of [landing, demo]) assert.match(page, /<main id="main-content"[^>]*tabIndex=\{-1\}/);
});

test("the walkthrough compares both recorded cases and identifies simulated decisions", () => {
  assert.match(demo, /Recorded synthetic replay/);
  assert.match(demo, /Opening this replay does not run live AI inference/);
  assert.match(demo, /simulated in your browser and do not create work orders or operate equipment/);
  assert.match(demo, /href="#demo-cases">Choose a case/);
  assert.match(demo, /id="demo-cases" aria-label="P-101 replay cases" tabIndex=\{-1\}/);
  assert.match(demo, /aria-labelledby="walkthrough-title"/);
  assert.match(demo, /<ol[\s\S]*Grounded proposal[\s\S]*Evidence[\s\S]*Assessment and limits[\s\S]*Proposed work and decision[\s\S]*Insufficient evidence[\s\S]*<\/ol>/);
  assert.match(demo, /<Replay \/>/);
  assert.match(replay, /stories\.map[\s\S]*aria-pressed=\{caseIndex === index\}/);
  assert.match(replay, />Simulate approval</);
  assert.match(replay, />Simulate rejection</);
  assert.match(replay, /No work order was created or changed/);
  assert.doesNotMatch(demo + replay, /\bfetch\s*\(|\bXMLHttpRequest\b|\/api\/(?:backend|auth|workspace)/);
});

test("both replays match the committed scenario version, outcome and approval rules", () => {
  assert.deepEqual(stories.map(story => story.id), ["grounded", "insufficient"]);
  for (const story of stories) {
    const scenario = source.scenarios.find((entry: { scenario_id: string }) => entry.scenario_id === story.sourceScenario);
    assert.ok(scenario);
    assert.equal(scenario.scenario_version, story.sourceVersion);
    assert.equal(scenario.expected.proposal_expected, story.outcome === "grounded");
    assert.equal(scenario.expected.approval_pause_expected, "proposal" in story);
    assert.ok(fixtureRegistry.includes(story.summary));
    assert.equal(scenario.request.asset_code, replayAsset.code);
  }
});

test("both cases share the four navigable case-file sections", () => {
  assert.deepEqual(replaySections.map(section => section.id), [
    "case-overview", "case-evidence", "case-assessment", "case-decision",
  ]);
  assert.deepEqual(replaySections.map(section => section.title), [
    "Overview / Investigation", "Evidence", "Assessment and limits", "Proposed work and decision",
  ]);
  assert.equal(stories[0].proposal.title, "Inspect P-101 coupling alignment");
  assert.equal(stories[1].uncertainty, "The engineering-document search returned no relevant results for this case.");
});

test("each evidence reference is unique, supported and labelled with provenance", () => {
  for (const story of stories) {
    const scenario = source.scenarios.find((entry: { scenario_id: string }) => entry.scenario_id === story.sourceScenario);
    const ids = story.evidence.map(item => item.citation);
    assert.equal(new Set(ids).size, ids.length);
    for (const id of scenario.expected.required_citations) assert.ok(ids.includes(id), id);
    for (const item of story.evidence) {
      if (story.outcome === "grounded") {
        assert.ok(scenario.expected.required_citations.includes(item.citation), item.citation);
      } else {
        assert.ok(scenario.expected.required_tools.some(
          (tool: { tool_name: string }) => tool.tool_name === item.citation,
        ), item.citation);
        assert.equal(item.provenance, "Fixture reference");
      }
      if (item.provenance === "Source excerpt") {
        const file = item.citation.split(" | ").at(-1);
        assert.ok(readFileSync(new URL("../../data/engineering_docs/" + file, import.meta.url), "utf8").includes(item.excerpt));
      }
    }
  }
});
