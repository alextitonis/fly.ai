// !track must not invent deaths: a DexScreener batch that could not be read
// (fetch failure, non-OK response, timeout) is "unknown", not "dead".
import { test } from "node:test";
import assert from "node:assert/strict";
import { currents, tally, type Row } from "../src/track.ts";

const DAY = 86_400_000;
const NOW = Date.now();
const row = (over: Partial<Row> = {}): Row => ({
  at: NOW - 8 * DAY, symbol: "X", chain: "ethereum", ca: "0xabc",
  level: "clear", price: 1, liq: 5000, ...over,
});

test("a failed batch reports dead 0 and unknown 1, median stays unknown", () => {
  const [t] = tally([row()], new Map(), 7, NOW, new Set(["ethereum:0xabc"]));
  assert.equal(t.n, 1);
  assert.equal(t.dead, 0);
  assert.equal(t.unknown, 1);
  assert.equal(t.medianChange, null);
});

test("a read token under $1k still counts dead", () => {
  const current = new Map([["ethereum:0xabc", { price: 0.5, liq: 500 }]]);
  const [t] = tally([row()], current, 7, NOW, new Set());
  assert.equal(t.dead, 1);
  assert.equal(t.unknown, 0);
  assert.equal(t.medianChange, -0.5);
});

test("a token absent from a successful read counts dead, not unknown", () => {
  const [t] = tally([row()], new Map(), 7, NOW, new Set());
  assert.equal(t.dead, 1);
  assert.equal(t.unknown, 0);
});

test("currents marks a failed batch unread and a good batch read", async (t) => {
  const realFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = realFetch; });

  globalThis.fetch = async () => { throw new Error("boom"); };
  const failed = await currents([row()]);
  assert.equal(failed.current.size, 0);
  assert.deepEqual([...failed.unread], ["ethereum:0xabc"]);

  globalThis.fetch = async () => ({
    ok: true,
    json: async () => [{ baseToken: { address: "0xABC" }, liquidity: { usd: 500 }, priceUsd: "0.5" }],
  }) as Response;
  const read = await currents([row()]);
  assert.equal(read.unread.size, 0);
  assert.deepEqual(read.current.get("ethereum:0xabc"), { price: 0.5, liq: 500 });
});
