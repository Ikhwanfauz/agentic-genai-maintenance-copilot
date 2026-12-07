import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { replayAsset, replaySections, stories } from "../lib/replay.ts";

const source = JSON.parse(readFileSync(new URL("../../data/evaluation/v7_core.json", import.meta.url), "utf8"));
const fixtureRegistry = readFileSync(new URL("../../app/evaluation/fixture_registry.py", import.meta.url), "utf8");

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
