"use strict";
// node --test docs/assets/xp.test.js
// draw() had no ordering guard: it runs on load and on every "flyai-session"
// (sign-in / sign-out / wallet switch). A slow earlier draw can land after a
// newer one and overwrite the board with the previous wallet's standing -
// sign-in/profile visibility, the highlighted "me" row and the status line
// all revert to the stale session. The tab draws (round/pet/streaks) and
// loadBoost had the same shape.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = "(async () => {\n" + fs.readFileSync(path.join(__dirname, "xp.js"), "utf8")
  .replace(/^import .*$/m, "") + "\n})();";   // t() is stubbed below; wrap for top-level await
const tick = async () => { for (let i = 0; i < 30; i++) await new Promise((r) => setTimeout(r, 0)); };
const board = (wallet, xp) => ({ on: true, season: { over: false }, total: xp,
  rows: [{ wallet, rank: 1, level: 2, xp, nickname: "me" }],
  me: { wallet, rank: 1, level: 2, xp } });

function load() {
  const els = {}, listeners = {}, intervals = [];
  const mkEl = (id) => ({ id, textContent: "", innerHTML: "", className: "", hidden: false, children: [],
    classList: { toggle() {} }, setAttribute() {},
    append(...kids) { this.children.push(...kids); },
    replaceChildren(...kids) { this.children = kids; },
    addEventListener: (ev, fn) => { listeners[id + ":" + ev] = fn; } });
  const el = (id) => (els[id] ||= mkEl(id));
  let session = { wallet: "0xAAAA", token: "tok" }, next = board("0xaaaa", 111), hold = false, release;
  const fetchStub = (url) => {
    if (String(url).includes("/api/xp/boost"))
      return Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
    const body = next;
    const reply = () => Promise.resolve({ ok: true, json: () => Promise.resolve(body) });
    if (hold) { hold = false; return new Promise((r) => { release = () => r(reply()); }); }
    return reply();
  };
  const sandbox = {
    console, Date, setTimeout, clearTimeout, URLSearchParams,
    setInterval: (fn, ms) => { intervals.push({ fn, ms }); return intervals.length; },
    t: (k, v) => k + (v ? JSON.stringify(v) : ""),
    window: { flyI18n: {}, flyNav: { session: () => session } },
    document: { getElementById: el, createElement: () => mkEl(""), querySelector: () => null },
    location: { hostname: "fly.ai", search: "", hash: "", pathname: "/xp" },
    history: { state: null, replaceState() {} },
    localStorage: { getItem: () => null },
    addEventListener: (ev, fn) => { listeners[ev] = fn; },
    fetch: fetchStub,
  };
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  return { els, listeners, intervals,
    setSession: (s) => { session = s; },
    setNext: (v) => { next = v; },
    holdNext: () => { hold = true; },
    release: () => release() };
}

test("a slow earlier draw does not overwrite the newer wallet's board", async () => {
  const h = load();
  await tick();                                        // first draw: wallet A, 111
  assert.match(h.els["xp-total"].textContent, /111/);
  assert.equal(h.els["xp-signin"].hidden, true);
  h.holdNext();
  h.listeners["flyai-session"]();                      // redraw for A, held in flight
  await tick();
  h.setSession({ wallet: "0xBBBB", token: "tok" });    // wallet switch meanwhile
  h.setNext(board("0xbbbb", 222));
  h.listeners["flyai-session"]();                      // newer draw renders first
  await tick();
  assert.match(h.els["xp-total"].textContent, /222/);
  assert.match(h.els["xp-msg"].innerHTML, /222/);
  h.release();                                         // stale A draw lands last
  await tick();
  assert.match(h.els["xp-total"].textContent, /222/);
  assert.doesNotMatch(h.els["xp-total"].textContent, /111/);
  assert.match(h.els["xp-msg"].innerHTML, /222/);
  assert.equal(h.els["xp-signin"].hidden, true);
  assert.equal(h.els["xp-profile"].hidden, false);
});

test("a single draw still renders and a later session redraw replaces it", async () => {
  const h = load();
  await tick();
  assert.match(h.els["xp-total"].textContent, /111/);
  h.setNext(board("0xaaaa", 333));
  h.listeners["flyai-session"]();
  await tick();
  assert.match(h.els["xp-total"].textContent, /333/);
  assert.match(h.els["xp-msg"].innerHTML, /333/);
});
