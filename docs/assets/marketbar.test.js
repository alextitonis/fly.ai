"use strict";
// node --test docs/assets/marketbar.test.js
// A refresh where only some sources answer must not erase the cells (or the kept
// copy) for the sources that didn't: their last known figures stay.
const test = require("node:test");
const assert = require("node:assert/strict");
const { mergeMarket } = require("./marketbar.js");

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
  assert.equal(m.btc, 96000);
  assert.equal(m.btcPct, 0.5);
  assert.equal(m.fng, 50);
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
