"use strict";
// node --test docs/assets/badges.test.js
// claim() disabled the claim button, but draw() — re-run on every
// flyai-session event — unconditionally set go.disabled = false (and
// overwrote the claim status message). A session event landing while a
// claim was still in flight (voucher fetch, wallet confirm, mining —
// easily a minute) re-armed the button, so a second click fetched a
// second voucher and sent a second claim transaction for the same badges.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

// the real script, with only its i18n import and the wallet module stubbed
const ACCT = "({ transact: async () => { globalThis.__transacts++;"
  + " if (globalThis.__holdTransact) await new Promise((r) => { globalThis.__releaseTransact = r; }); return '0xhash'; },"
  + " mined: async () => {}, errorText: (e) => String((e && e.message) || e) })";
const SRC = "(async () => {\n" + fs.readFileSync(path.join(__dirname, "badges.js"), "utf8")
  .replace(/^import .*$/m, "const t = (k, v) => k + (v ? JSON.stringify(v) : '');")
  .replace(/await import\([^)]*\)/g, ACCT) + "\n})();";
const tick = async () => { for (let i = 0; i < 30; i++) await new Promise((r) => setTimeout(r, 0)); };

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.listeners = {}; this.attrs = {};
    this.hidden = false; this.disabled = false; this.className = ""; this._text = "";
  }
  set textContent(v) { this._text = v; if (v === "") this.children = []; }
  get textContent() { return this._text; }
  append(...kids) { this.children.push(...kids.flat()); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(ev, fn) { this.listeners[ev] = fn; }
}

function load() {
  const byId = {};
  for (const id of ["badges-msg", "badges-claim", "badges-contract", "badges-grid", "badges-signin",
    "badges-board", "badges-board-total", "badges-board-empty", "badges-rows"]) byId[id] = new El("div");
  const reply = (j) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(j) });
  const state = { vouchers: 0, releaseVoucher: null, voucherFails: false };
  const fetchStub = (url) => {
    const u = String(url);
    if (u.endsWith("/api/badges/vouchers")) {
      state.vouchers++;
      if (state.voucherFails) return Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve({ error: "nope" }) });
      return new Promise((r) => { state.releaseVoucher = () => r(reply({ to: "0xto", data: "0xdata", chain_id: 4663 })); });
    }
    if (u.endsWith("/api/badges/me")) return reply({ synced: true, badges: [{ key: "larva", state: "claimable" }] });
    if (u.includes("/api/badges/leaderboard")) return reply({ on: false, total: 10, rows: [] });
    if (u.endsWith("/api/badges")) return reply({ on: true, contract: "0xabc", badges: [{ key: "larva", claimed: 5 }] });
    return Promise.reject(new Error("unexpected " + u));
  };
  const handlers = {};
  const sandbox = {
    console, setTimeout, URL, URLSearchParams, __transacts: 0,
    window: { flyI18n: {}, flyNav: { MINE_API: "https://api.test",
      session: () => ({ wallet: "0x1111111111111111111111111111111111111111", token: "tok", expires_at: Date.now() + 1e6 }) } },
    location: { hostname: "fly.ai", search: "" },
    document: { getElementById: (id) => byId[id], createElement: (t) => new El(t) },
    fetch: fetchStub,
    addEventListener: (ev, fn) => { handlers[ev] = fn; },
  };
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  const go = byId["badges-claim"];
  // a real browser cannot click a disabled button
  const clickClaim = () => { if (!go.disabled && !go.hidden) go.listeners.click(); };
  return { byId, go, state, sandbox, clickClaim, sessionEvent: () => handlers["flyai-session"]() };
}

test("a session redraw during a claim does not re-arm the claim button", async () => {
  const { byId, go, state, sandbox, clickClaim, sessionEvent } = load();
  await tick();
  assert.equal(go.hidden, false);
  assert.equal(go.disabled, false);
  sandbox.__holdTransact = true;
  clickClaim();                       // voucher fetch held: claim in flight
  await tick();
  assert.equal(state.vouchers, 1);
  assert.equal(go.disabled, true);
  state.releaseVoucher();             // now waiting on the wallet confirm
  await tick();
  assert.match(byId["badges-msg"].textContent, /badges\.status\.confirm/);
  sessionEvent();                     // nav re-announces the session mid-claim
  await tick();
  assert.equal(go.disabled, true, "redraw must not re-enable the button mid-claim");
  assert.match(byId["badges-msg"].textContent, /badges\.status\.confirm/);
  clickClaim();                       // the impatient second click
  await tick();
  assert.equal(state.vouchers, 1, "no second voucher for the same claim");
  sandbox.__releaseTransact();
  await tick();
  assert.equal(sandbox.__transacts, 1);
  assert.match(byId["badges-msg"].textContent, /badges\.status\.done/);
  // the stub's me still says claimable (not yet synced), so the button is
  // still shown — it must stay disabled after success, not re-arm
  assert.equal(go.hidden, false);
  assert.equal(go.disabled, true, "a successful claim must not re-arm the button");
  clickClaim();
  await tick();
  assert.equal(state.vouchers, 1, "no second voucher after a successful claim");
});

test("a failed claim re-arms the button for a retry", async () => {
  const { byId, go, state, sandbox, clickClaim } = load();
  await tick();
  state.voucherFails = true;
  clickClaim();
  await tick();
  assert.equal(state.vouchers, 1);
  assert.equal(go.disabled, false);
  assert.match(byId["badges-msg"].textContent, /nope/);
  state.voucherFails = false;
  clickClaim();
  await tick();
  assert.equal(state.vouchers, 2);
  state.releaseVoucher();
  await tick();
  assert.equal(sandbox.__transacts, 1);
  assert.match(byId["badges-msg"].textContent, /badges\.status\.done/);
});
