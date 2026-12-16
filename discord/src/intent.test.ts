import assert from "node:assert/strict";
import { test } from "node:test";
import { intentOf } from "./intent.ts";

test("a 24-hour leaderboard is the 24h board, however the hours are spelled", () => {
  for (const text of ["leaderboard last 24 hours", "24-hour leaderboard", "leaderboard 24 hrs", "leaderboard 24h"])
    assert.deepEqual(intentOf(text), { command: "leaderboard", args: ["24h"] }, text);
});
