"use strict";
// node --test docs/assets/marketbar.test.js
// A refresh where only some sources answer must not erase the cells (or the kept
// copy) for the sources that didn't: their last known figures stay.
const test = require("node:test");
const assert = require("node:assert/strict");
const { mergeMarket, nextMarketState } = require("./marketbar.js");

const FULL = { cap: 3.1e12, capPct: 0.5, btc: 95000, btcPct: 0.5, eth: 3500, ethPct: 0.5, fng: 50, fngClass: "neutral", flyai: 0.0123, flyaiPct: 0.5 };

test("a partial refresh keeps the figures of the sources that didn't answer", () => {
  const m = mergeMarket(FULL, { fng: 61, fngClass: "greed" });
  assert.equal(m.fng, 61);
  assert.equal(m.btc, 95000);
  assert.equal(m.cap, 3.1e12);
  assert.equal(m.flyai, 0.0123);
});

test("a source answering with missing fields does not erase them either", () => {
  const m = mergeMarket(FULL, { cap: undefined, capPct: undefined, btc: 96000, btcPct: null, fng: NaN });
  assert.equal(m.cap, 3.1e12);
  assert.equal(m.capPct, 0.5);
  assert.equal(m.btc, 96000);
  // the fresh BTC price is not paired with the kept change: vintages don't mix
  assert.equal(m.btcPct, undefined);
  assert.equal(m.fng, 50);
  assert.equal(m.fngClass, "neutral");
});

test("a lone change or class never overwrites the kept pair", () => {
  const m = mergeMarket(FULL, { btcPct: -9, fngClass: "greed", capPct: 9 });
  assert.equal(m.btc, 95000);
  assert.equal(m.btcPct, 0.5);
  assert.equal(m.fng, 50);
  assert.equal(m.fngClass, "neutral");
  assert.equal(m.capPct, 0.5);
});

test("a fresh fear & greed value without its class drops the kept class", () => {
  const m = mergeMarket(FULL, { fng: 61 });
  assert.equal(m.fng, 61);
  assert.equal(m.fngClass, undefined);
});

test("non-finite figures do not overwrite kept ones", () => {
  const m = mergeMarket(FULL, { btc: Infinity, btcPct: Infinity, cap: -Infinity, fng: Infinity });
  assert.equal(m.btc, 95000);
  assert.equal(m.btcPct, 0.5);
  assert.equal(m.cap, 3.1e12);
  assert.equal(m.fng, 50);
});

test("a partial refresh does not re-stamp kept figures as fresh", () => {
  const last = { at: 1000, fetchedAt: 1000, m: { ...FULL } };
  const partial = nextMarketState(last, { fng: 61, fngClass: "greed" }, 5000);
  assert.equal(partial.at, 1000);
  assert.equal(partial.fetchedAt, 5000);
  assert.equal(partial.m.fng, 61);
  assert.equal(partial.m.btc, 95000);
  const complete = nextMarketState(last, { ...FULL, btc: 96000 }, 5000);
  assert.equal(complete.at, 5000);
  assert.equal(complete.m.btc, 96000);
  const first = nextMarketState(null, { fng: 61, fngClass: "greed" }, 5000);
  assert.equal(first.at, 5000);
  assert.equal(nextMarketState(null, { fng: NaN }, 5000), null);
  const empty = nextMarketState(last, {}, 5000);
  assert.equal(empty.at, 1000);
  assert.equal(empty.fetchedAt, 5000);
  assert.deepEqual(empty.m, FULL);
});

test("no previous figures: the partial answer is shown as-is", () => {
  assert.deepEqual(mergeMarket(null, { fng: 61 }), { fng: 61 });
  assert.deepEqual(mergeMarket(undefined, {}), {});
});

test("the previous figures are not mutated", () => {
  const prev = { ...FULL };
  mergeMarket(prev, { btc: 1 });
  assert.equal(prev.btc, 95000);
});
