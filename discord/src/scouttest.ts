// node discord/src/scouttest.ts: scout candidates from a malformed desk list
import assert from "node:assert/strict";
import { candidates } from "./scout.ts";

const now = Date.now();
const desk = { alpha: { found: [
  { at: 3, symbol: "FOO" },                          // no token: skipped, not a throw
  { at: 2, token: "0xABC" },                         // no symbol: skipped
  { at: 1, symbol: "BAR", token: "0xDEF" },
], fomo: { tokens: [{ token: "0x123" }, {}] } } } as any;

assert.deepEqual(candidates(desk, {}, now), [
  { key: "robinhood:0xdef", ca: "0xDEF" },
  { key: "robinhood:0x123", ca: "0x123" },
]);
assert.deepEqual(candidates(null, {}, now), []);

console.log("scout tests ok");
