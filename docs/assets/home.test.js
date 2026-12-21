"use strict";
// node --test docs/assets/home.test.js
// The "since your last visit" mark is per wallet: after switching accounts in the same
// browser the delta must not be computed against the other wallet's profit, and the
// other wallet's mark must not be overwritten.
const test = require("node:test");
const assert = require("node:assert/strict");
const { sinceLastDelta } = require("./home.js");

const A = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const B = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
const NOW = 1_800_000_000_000;
const OLD = NOW - 31 * 60_000;

test("same wallet, mark older than 30 minutes: delta shown and mark moves", () => {
  const r = sinceLastDelta({ wallet: A, profit: 100, at: OLD }, A, 130, NOW);
  assert.equal(r.delta, 30);
  assert.deepEqual(r.mark, { wallet: A, profit: 130, at: NOW });
});

test("another wallet's mark: no delta against its profit, mark becomes this wallet's", () => {
  const r = sinceLastDelta({ wallet: A, profit: 100, at: OLD }, B, 130, NOW);
  assert.equal(r.delta, null);
  assert.deepEqual(r.mark, { wallet: B, profit: 130, at: NOW });
});

test("a legacy mark with no wallet recorded is not trusted", () => {
  const r = sinceLastDelta({ profit: 100, at: OLD }, A, 130, NOW);
  assert.equal(r.delta, null);
  assert.deepEqual(r.mark, { wallet: A, profit: 130, at: NOW });
});

test("same wallet inside 30 minutes: no delta and the mark stays put (reload keeps it)", () => {
  const r = sinceLastDelta({ wallet: A, profit: 100, at: NOW - 5 * 60_000 }, A, 130, NOW);
  assert.equal(r.delta, null);
  assert.equal(r.mark, null);
});

test("wallet case does not matter, and no mark yet just sets one", () => {
  assert.equal(sinceLastDelta({ wallet: A.toUpperCase().replace("0X", "0x"), profit: 100, at: OLD }, A, 90, NOW).delta, -10);
  const r = sinceLastDelta(null, A, 42, NOW);
  assert.equal(r.delta, null);
  assert.deepEqual(r.mark, { wallet: A, profit: 42, at: NOW });
});
