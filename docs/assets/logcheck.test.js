"use strict";
// node --test docs/assets/logcheck.test.js
// run() had no ordering guard: submitting a second log while the first was
// still fetching/checking let the slow first result land last and overwrite
// the newer verdict, so the page showed one log's result under another's id.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

// the real script, with only its i18n import and the vendor checker stubbed
// (deterministic verify/keccak stand-ins for the dynamic import)
const KIT = "({ ml_dsa65: { verify: () => true }, keccak_256: (b) => { const o = new Uint8Array(32);"
  + " for (let i = 0; i < b.length; i++) o[i % 32] = (o[i % 32] + b[i]) & 255; return o; } })";
const SRC = "(async () => {\n" + fs.readFileSync(path.join(__dirname, "logcheck.js"), "utf8")
  .replace(/^import .*$/m, "const t = (k, v) => k + (v ? JSON.stringify(v) : '');")
  .replace(/await import\([^)]*\)/g, KIT) + "\n})();";
const tick = async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setTimeout(r, 0)); };

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.listeners = {}; this.attrs = {};
    this.value = ""; this.hidden = false; this.className = ""; this._text = "";
  }
  set textContent(v) { this._text = v; if (v === "") this.children = []; }
  get textContent() { return this._text; }
  append(...kids) { this.children.push(...kids.flat()); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(ev, fn) { this.listeners[ev] = fn; }
}
const textOf = (e) => (typeof e === "string" ? e : e ? (e._text || "") + (e.children || []).map(textOf).join("") : "");

function load() {
  const byId = {};
  for (const id of ["pq-form", "pq-kind", "pq-id", "pq-day", "pq-result", "pq-tamper", "pq-back",
    "pq-t-trade", "pq-t-signature", "pq-t-root"]) byId[id] = new El("div");
  byId["pq-kind"].value = "fly"; byId["pq-day"].value = "2026-12-19";
  const log = (n) => ({ fly: n, day: "2026-12-19", trades: [], root: "0x" + "ab".repeat(32),
    message: `LOG-FLY-${n}`, signature: "0x" + "11".repeat(64), public_key: "0x" + "22".repeat(32) });
  const reply = (j) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(j) });
  let releaseFirst;
  const fetchStub = (url) => {
    const u = String(url);
    if (u.endsWith("/api/validate/btc")) return reply({ stamps: [] });
    if (u.includes("/fly/1/")) return new Promise((r) => { releaseFirst = () => r(reply(log(1))); });
    if (u.includes("/fly/2/")) return reply(log(2));
    return Promise.reject(new Error("unexpected " + u));
  };
  const sandbox = {
    console, setTimeout, URL, URLSearchParams, TextEncoder,
    window: { flyI18n: {} },
    location: { hostname: "fly.ai", search: "" },
    document: { getElementById: (id) => byId[id], createElement: (t) => new El(t) },
    fetch: fetchStub, addEventListener: () => {},
  };
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  const submit = (id) => { byId["pq-id"].value = String(id); byId["pq-form"].listeners.submit({ preventDefault() {} }); };
  return { byId, submit, releaseFirst: () => releaseFirst() };
}

test("a slow earlier check does not overwrite the newer log's verdict", async () => {
  const { byId, submit, releaseFirst } = load();
  await tick();
  submit(1);            // slow: fetch held
  submit(2);            // newer submit lands first
  await tick();
  assert.match(textOf(byId["pq-result"]), /LOG-FLY-2/);
  releaseFirst();       // the stale first check finally lands
  await tick();
  assert.match(textOf(byId["pq-result"]), /LOG-FLY-2/);
  assert.doesNotMatch(textOf(byId["pq-result"]), /LOG-FLY-1/);
});

test("a single check still renders, and a later submit replaces it", async () => {
  const { byId, submit, releaseFirst } = load();
  await tick();
  submit(2);
  await tick();
  assert.match(textOf(byId["pq-result"]), /LOG-FLY-2/);
  submit(1);
  releaseFirst();
  await tick();
  assert.match(textOf(byId["pq-result"]), /LOG-FLY-1/);
});
