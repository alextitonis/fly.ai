// DexScreener lists a token's pairs whichever side of the pool it sits on
// (screen.ts's judge already reads the quote side, #273). A creator's past
// launch that is the quote token must still count as that launch's pool,
// or a live launch reads as $0 and is counted dead.
import { test } from "node:test";
import assert from "node:assert/strict";
import { pastLaunches } from "../src/sources.ts";

const NOW = 1_800_000_000_000, DAY = 86_400_000;
const pair = (base: string, quote: string, liq: number, vol24: number, ageDays: number) => ({
  baseToken: { address: base, symbol: base.slice(2).toUpperCase() },
  quoteToken: { address: quote, symbol: quote.slice(2).toUpperCase() },
  liquidity: { usd: liq }, volume: { h24: vol24 }, pairCreatedAt: NOW - ageDays * DAY,
});

test("a past launch on the quote side is read, not counted dead", () => {
  const read = pastLaunches([pair("0xWETH", "0xAAA", 50_000, 9_000, 3)], ["0xaaa"], NOW);
  assert.deepEqual(read.get("0xaaa"), { symbol: "AAA", ca: "0xaaa", liq: 50_000, vol24: 9_000, ageDays: 3 });
});

test("base-side pairs sum as before, age from the oldest pool", () => {
  const read = pastLaunches(
    [pair("0xAAA", "0xWETH", 10_000, 100, 2), pair("0xWETH", "0xAAA", 5_000, 50, 9), pair("0xBBB", "0xWETH", 7_000, 70, 1)],
    ["0xaaa"], NOW);
  assert.deepEqual(read.get("0xaaa"), { symbol: "AAA", ca: "0xaaa", liq: 15_000, vol24: 150, ageDays: 9 });
  assert.equal(read.has("0xbbb"), false);   // not one of the creator's launches
});
