"use strict";
// node --test docs/assets/buyweek.test.js
// load() had no ordering guard: the card loads on start, again on
// "i18n:ready", and fresh right after a buy ("flyai:bought"). A slow
// earlier load landing after the fresh post-buy load overwrote the card
// with the pre-buy snapshot - the old counted amount and tier.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "buyweek.js"), "utf8");
const tick = async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setTimeout(r, 0)); };
const snap = (counted) => ({ on: true, window: { end: "2026-12-27T00:00:00Z" }, tier_pct: 5,
  counted_flyai: counted, usd: 10, est_bonus_flyai: 100, bonus_pct: 5, cap_flyai: 1000000 });
const reply = (j) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(j) });

function load(holdFirst) {
  const box = { hidden: true, innerHTML: "" };
  const listeners = {};
  let calls = 0, releaseFirst;
  const fetchStub = () => {
    calls++;
    if (holdFirst && calls === 1) return new Promise((r) => { releaseFirst = () => r(reply(snap(111111))); });
    return reply(snap(calls === 1 ? 111111 : 222222));
  };
  const sandbox = {
    console, clearTimeout, Intl, Date,
    setTimeout: (fn, ms) => (ms > 1000 ? 0 : setTimeout(fn, ms)),   // the 25s re-check timer never fires here
    window: {
      flyNav: { MINE_API: "https://mine.example", session: () => ({ wallet: "0xABC" }) },
      flyI18n: { t: (k, v) => k + (v ? JSON.stringify(v) : ""), lang: "en" },
      addEventListener: (ev, fn) => { listeners[ev] = fn; },
    },
    document: { getElementById: () => box, readyState: "complete", addEventListener: () => {} },
    fetch: fetchStub,
  };
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  return { box, listeners, releaseFirst: () => releaseFirst() };
}

test("a slow pre-buy load does not overwrite the fresh post-buy card", async () => {
  const { box, listeners, releaseFirst } = load(true);
  await tick();                                   // start load in flight, held
  listeners["flyai:bought"]({ detail: { wallet: "0xabc" } });
  await tick();                                   // fresh load lands first
  assert.match(box.innerHTML, /222,222/);
  releaseFirst();                                 // stale pre-buy snapshot lands
  await tick();
  assert.match(box.innerHTML, /222,222/);
  assert.doesNotMatch(box.innerHTML, /111,111/);
});

test("a single load still renders, and a later reload replaces it", async () => {
  const { box, listeners } = load(false);
  await tick();
  assert.match(box.innerHTML, /111,111/);
  listeners["i18n:ready"]();
  await tick();
  assert.match(box.innerHTML, /222,222/);
});
