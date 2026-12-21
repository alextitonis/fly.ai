"use strict";
// node --test docs/assets/home.test.js
// The "since your last visit" marks are per wallet: after switching accounts in the same
// browser the delta must not be computed against the other wallet's profit, the other
// wallet's mark must not be overwritten, and switching back still finds it.
const test = require("node:test");
const assert = require("node:assert/strict");
const { sinceLastDelta } = require("./home.js");

const A = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const B = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
const NOW = 1_800_000_000_000;
const OLD = NOW - 31 * 60_000;

test("same wallet, mark older than 30 minutes: delta shown and mark moves", () => {
  const r = sinceLastDelta({ [A]: { profit: 100, at: OLD } }, A, 130, NOW);
  assert.equal(r.delta, 30);
  assert.deepEqual(r.mark, { [A]: { profit: 130, at: NOW } });
});

test("another wallet's mark: no delta against it, and it is kept for switch-back", () => {
  const r = sinceLastDelta({ [A]: { profit: 100, at: OLD } }, B, 130, NOW);
  assert.equal(r.delta, null);
  assert.deepEqual(r.mark, { [A]: { profit: 100, at: OLD }, [B]: { profit: 130, at: NOW } });
  const back = sinceLastDelta(r.mark, A, 140, NOW);
  assert.equal(back.delta, 40);
  assert.deepEqual(back.mark[A], { profit: 140, at: NOW });
  assert.deepEqual(back.mark[B], { profit: 130, at: NOW });
});

test("a legacy single mark is migrated only when it names its wallet", () => {
  const named = sinceLastDelta({ wallet: A, profit: 100, at: OLD }, A, 130, NOW);
  assert.equal(named.delta, 30);
  const anon = sinceLastDelta({ profit: 100, at: OLD }, A, 130, NOW);
  assert.equal(anon.delta, null);
  assert.deepEqual(anon.mark, { [A]: { profit: 130, at: NOW } });
});

test("same wallet inside 30 minutes: no delta and the mark stays put (reload keeps it)", () => {
  const r = sinceLastDelta({ [A]: { profit: 100, at: NOW - 5 * 60_000 } }, A, 130, NOW);
  assert.equal(r.delta, null);
  assert.equal(r.mark, null);
});

test("wallet case does not matter, and no mark yet just sets one", () => {
  assert.equal(sinceLastDelta({ [A]: { profit: 100, at: OLD } }, A.toUpperCase().replace("0X", "0x"), 90, NOW).delta, -10);
  const r = sinceLastDelta(null, A, 42, NOW);
  assert.equal(r.delta, null);
  assert.deepEqual(r.mark, { [A]: { profit: 42, at: NOW } });
});

test("a future mark is refreshed instead of wedging the delta", () => {
  const r = sinceLastDelta({ [A]: { profit: 100, at: NOW + 60 * 60_000 } }, A, 130, NOW);
  assert.equal(r.delta, null);
  assert.deepEqual(r.mark, { [A]: { profit: 130, at: NOW } });
});

test("non-finite profit is neither rendered as a delta nor stored", () => {
  const corrupt = sinceLastDelta({ [A]: { profit: "x", at: OLD } }, A, 130, NOW);
  assert.equal(corrupt.delta, null);
  assert.deepEqual(corrupt.mark, { [A]: { profit: 130, at: NOW } });
  assert.deepEqual(sinceLastDelta({ [A]: { profit: 100, at: OLD } }, A, NaN, NOW), { delta: null, mark: null });
  assert.deepEqual(sinceLastDelta(null, A, Infinity, NOW), { delta: null, mark: null });
});

test("an empty or missing wallet writes no mark", () => {
  for (const w of [undefined, null, ""]) {
    assert.deepEqual(sinceLastDelta(null, w, 42, NOW), { delta: null, mark: null });
  }
});
