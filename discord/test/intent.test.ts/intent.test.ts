// Leaderboard span selection in intentOf: which board a tagged "… leaderboard" asks for.
// Run from discord/: npm test (node --test test/). No framework: node:test + node:assert,
// which the package's Node >= 22.18 already ships.

import assert from "node:assert/strict";
import { test } from "node:test";

import { intentOf } from "../src/intent.ts";

function spanOf(text: string): string | null {
  const intent = intentOf(text);
  assert.equal(intent?.command, "leaderboard", text);
  return intent?.args[0] ?? null;
}

test("bare day is the 24h board", () => {
  assert.equal(spanOf("day leaderboard"), "24h");
  assert.equal(spanOf("1 day leaderboard"), "24h");
  assert.equal(spanOf("24h leaderboard"), "24h");
  assert.equal(spanOf("today leaderboard"), "24h");
  assert.equal(spanOf("daily leaderboard"), "24h");
});

test("7d phrasings win over the 24h branch", () => {
  assert.equal(spanOf("7 day leaderboard"), "7d");
  assert.equal(spanOf("7 days leaderboard"), "7d");
  assert.equal(spanOf("7d leaderboard"), "7d");
  assert.equal(spanOf("weekly leaderboard"), "7d");
  assert.equal(spanOf("this week leaderboard"), "7d");
});

test("all-time and unsupported spans pass no span", () => {
  assert.equal(spanOf("all time leaderboard"), "all");
  assert.equal(spanOf("leaderboard"), null);
  assert.equal(spanOf("30 day leaderboard"), null);
});
