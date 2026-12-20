"use strict";
// node --test docs/assets/boxdrop.test.js
// One roll response can carry several fresh rolls (mine/src/boxdrop.ts loops
// over the wallet's qualifying buys). Every result has to be shown: a win
// followed by a miss must not be replaced by the miss before it is seen.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "boxdrop.js"), "utf8");
const tick = async () => { await new Promise((r) => setTimeout(r, 0)); await new Promise((r) => setTimeout(r, 0)); };

function load(rolls) {
  const pops = [];
  const timers = [];
  let bought = null;
  const makeEl = () => ({
    className: "", innerHTML: "", textContent: "", removed: false, _btn: { onclick: null },
    querySelector() { return this._btn; },
    remove() { this.removed = true; },
  });
  const reply = (j) => Promise.resolve({ ok: true, json: () => Promise.resolve(j) });
  const sandbox = {
    console,
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    clearTimeout: () => {},
    fetch: (url) => url.includes("/api/boxdrop/roll") ? reply({ on: true, rolls }) : reply({ on: true, end: Date.now() + 3600e3 }),
    document: {
      documentElement: { lang: "en" },
      head: { appendChild() {} },
      body: { appendChild(p) { pops.push(p); } },
      createElement: makeEl,
      querySelector: (sel) => sel === ".bd-pop" ? (pops.find((p) => !p.removed) || null) : null,
    },
    flyNav: { MINE_API: "https://mine.example" },
  };
  sandbox.window = sandbox;
  sandbox.window.addEventListener = (ev, fn) => { if (ev === "flyai:bought") bought = fn; };
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  const visible = () => pops.filter((p) => !p.removed);
  const runTimers = (ms) => { for (const t of timers.splice(0)) if (t.ms === ms) t.fn(); };
  return { pops, timers, visible, runTimers, fire: async () => { await tick(); bought({ detail: { wallet: "0xabc" } }); runTimers(8000); await tick(); } };
}

test("a win followed by a miss in one roll response shows the win first, then the miss", async () => {
  const h = load([{ boxes: 2 }, { boxes: 0 }]);
  await h.fire();
  assert.strictEqual(h.visible().length, 1);
  assert.match(h.visible()[0].innerHTML, /won 2 Fly Boxes/);
  const firstTimer = h.timers.find((t) => t.ms === 25000).fn;
  h.visible()[0]._btn.onclick(); // close it: the miss is next, not lost
  firstTimer(); // the closed popup's timer must not take the miss down with it
  assert.strictEqual(h.visible().length, 1);
  assert.match(h.visible()[0].innerHTML, /No box this time/);
});

test("the queued result also appears when the first popup times out", async () => {
  const h = load([{ boxes: 0 }, { boxes: 1 }]);
  await h.fire();
  assert.match(h.visible()[0].innerHTML, /No box this time/);
  h.runTimers(25000);
  assert.strictEqual(h.visible().length, 1);
  assert.match(h.visible()[0].innerHTML, /won a Fly Box/);
});
