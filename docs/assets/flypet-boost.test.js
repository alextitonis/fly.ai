"use strict";
// node --test docs/assets/flypet-boost.test.js
// draw() had no ordering guard: it runs on load, on "flyai-session", on the
// 30s refresh, and after a burn. A slow earlier draw can land after a newer
// one and overwrite `view` (the speedup price / used count the burn button
// reads) plus the price/limit/button state - e.g. re-showing and re-enabling
// the burn at the pre-burn price after the fresh draw said the limit is used.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = "(async () => {\n" + fs.readFileSync(path.join(__dirname, "flypet-boost.js"), "utf8")
  .replace(/^import .*$/m, "") + "\n})();";   // t() is stubbed below; wrap for top-level await
const tick = async () => { for (let i = 0; i < 30; i++) await new Promise((r) => setTimeout(r, 0)); };
const view = (flyai, used) => ({ places: [{ id: "moon", names: ["Moon"] }],
  me: { trip: { place: "moon", ends_at: Date.now() + 3_600_000 },
        speedup: { flyai, usd: 1.5, used, max: 1, token: "0xtoken" } } });

function load() {
  const els = {}, listeners = {}, intervals = [];
  const el = (id) => (els[id] ||= { id, textContent: "", hidden: false, disabled: false,
    className: "", addEventListener: (ev, fn) => { listeners[id + ":" + ev] = fn; } });
  let next = view(111, 0), hold = false, release, rejectHeld, sess = { token: "tok", wallet: "0xabc" }, fail = false;
  const fetchStub = () => {
    const body = next;
    const reply = () => Promise.resolve({ ok: true, json: () => Promise.resolve(body) });
    if (hold) { hold = false; return new Promise((r, rej) => { release = () => r(reply()); rejectHeld = () => rej(new Error("held draw failed")); }); }
    if (fail) { fail = false; return Promise.reject(new Error("draw failed")); }
    return reply();
  };
  const sandbox = {
    console, Date, setTimeout, clearTimeout,
    setInterval: (fn, ms) => { intervals.push({ fn, ms }); return intervals.length; },
    t: (k, v) => k + (v ? JSON.stringify(v) : ""),
    window: { flyI18n: {}, flyNav: { session: () => sess } },
    document: { getElementById: el, documentElement: { lang: "en" } },
    addEventListener: (ev, fn) => { listeners[ev] = fn; },
    fetch: fetchStub,
  };
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  return { els, listeners, intervals,
    setNext: (v) => { next = v; },
    holdNext: () => { hold = true; },
    failNext: () => { fail = true; },
    setSession: (v) => { sess = v; },
    release: () => release(),
    rejectHeld: () => rejectHeld() };
}

test("a slow earlier draw does not overwrite the newer price/limit or re-arm the burn", async () => {
  const h = load();
  await tick();                                        // first draw: price 111, burn armed
  assert.match(h.els["fb-price"].textContent, /111/);
  assert.equal(h.els["fb-go"].hidden, false);
  h.holdNext();
  h.intervals.find((i) => i.ms === 30000).fn();        // 30s refresh, held (still price 111/used 0)
  await tick();
  h.setNext(view(222, 1));                             // burn landed meanwhile: price 222, limit used
  h.listeners["flyai-session"]();                      // newer draw renders first
  await tick();
  assert.match(h.els["fb-price"].textContent, /222/);
  assert.equal(h.els["fb-go"].hidden, true);
  h.release();                                         // stale draw lands last
  await tick();
  assert.match(h.els["fb-price"].textContent, /222/);
  assert.doesNotMatch(h.els["fb-price"].textContent, /111/);
  assert.equal(h.els["fb-go"].hidden, true);
});

test("a single draw still renders and a later refresh replaces it", async () => {
  const h = load();
  await tick();
  assert.match(h.els["fb-price"].textContent, /111/);
  h.setNext(view(333, 0));
  h.intervals.find((i) => i.ms === 30000).fn();
  await tick();
  assert.match(h.els["fb-price"].textContent, /333/);
  assert.equal(h.els["fb-go"].hidden, false);
  assert.equal(h.els["fb-go"].disabled, false);
});

test("a failed newest draw disarms the burn instead of leaving the stale price armed", async () => {
  const h = load();
  await tick();                                        // price 111, burn armed
  assert.equal(h.els["fb-go"].hidden, false);
  h.holdNext();
  h.intervals.find((i) => i.ms === 30000).fn();        // older refresh held
  await tick();
  h.failNext();
  h.listeners["flyai-session"]();                      // newest draw fails
  await tick();
  assert.match(h.els["fb-msg"].textContent, /draw failed/);
  assert.equal(h.els["fb-go"].hidden, true);           // not burnable at the stale 111
  assert.equal(h.els["fb-go"].disabled, true);
  assert.doesNotMatch(h.els["fb-price"].textContent, /111/);
  h.release();                                         // stale draw lands, still suppressed
  await tick();
  assert.equal(h.els["fb-go"].hidden, true);
  assert.doesNotMatch(h.els["fb-price"].textContent, /111/);
});

test("sign-out mid-draw clears the armed burn and the held draw cannot resurrect it", async () => {
  const h = load();
  await tick();
  assert.equal(h.els["fb-go"].hidden, false);
  h.holdNext();
  h.intervals.find((i) => i.ms === 30000).fn();        // draw held in flight
  await tick();
  h.setSession(null);
  h.listeners["flyai-session"]();                      // sign-out
  await tick();
  assert.equal(h.els["fb-trip"].hidden, true);
  assert.equal(h.els["fb-go"].hidden, true);
  assert.equal(h.els["fb-go"].disabled, true);
  assert.doesNotMatch(h.els["fb-price"].textContent, /111/);
  h.release();                                         // pre-sign-out draw lands last
  await tick();
  assert.equal(h.els["fb-go"].hidden, true);
  assert.doesNotMatch(h.els["fb-price"].textContent, /111/);
});

test("a stale draw rejecting after a newer success does not overwrite it with an error", async () => {
  const h = load();
  await tick();
  h.holdNext();
  h.intervals.find((i) => i.ms === 30000).fn();        // older refresh held
  await tick();
  h.setNext(view(222, 0));
  h.listeners["flyai-session"]();                      // newer draw renders 222
  await tick();
  assert.match(h.els["fb-price"].textContent, /222/);
  h.rejectHeld();                                      // stale draw rejects last
  await tick();
  assert.match(h.els["fb-price"].textContent, /222/);
  assert.doesNotMatch(h.els["fb-msg"]?.textContent || "", /held draw failed/);
  assert.equal(h.els["fb-go"].hidden, false);
});
