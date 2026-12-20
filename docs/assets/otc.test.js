"use strict";
// node --test docs/assets/otc.test.js
// The "New sale" submit handler awaited the balance and allowance reads
// before run() disabled the button, so a double-click / Enter + click
// reached the handler twice and the same sale (approve + createSale,
// escrowing the FLYAI) was sent to the wallet twice. The buyer's Pay
// button had the same shape (allowance read before run()).
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "otc.js"), "utf8")
  .replace("acct = await import(ACCOUNT_JS);", "acct = __acct;");
const tick = async () => { for (let i = 0; i < 10; i++) await new Promise((r) => setTimeout(r, 0)); };
const WALLET = "0x1111111111111111111111111111111111111111";
const word = (v) => BigInt(v).toString(16).padStart(64, "0");

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.listeners = {}; this.attrs = {}; this.dataset = {};
    this.value = ""; this.hidden = false; this.disabled = false; this.textContent = ""; this.className = "";
    this.classList = { add() {}, remove() {}, toggle() {} };
  }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; if (k === "value") this.value = v; }
  addEventListener(ev, fn) { this.listeners[ev] = fn; }
  querySelector(sel) {
    const want = sel === "button[type=submit]" ? (e) => e.tag === "button" && e.attrs.type === "submit" : () => false;
    const walk = (e) => {
      for (const c of e.children || []) {
        if (c && typeof c === "object") { if (want(c)) return c; const r = walk(c); if (r) return r; }
      }
      return null;
    };
    return walk(this);
  }
  click() {}
}
const findAll = (e, pred, out = []) => {
  for (const c of (e && e.children) || []) {
    if (c && typeof c === "object") { if (pred(c)) out.push(c); findAll(c, pred, out); }
  }
  return out;
};

function load(transactImpl) {
  const byId = {};
  const txs = [];
  const acct = {
    transact: (to, data) => { txs.push({ to, data }); return transactImpl(txs.length); },
    mined: async () => {},
    onAccount: () => {},
    signedIn: () => WALLET,
    errorText: (e) => String((e && e.message) || e),
  };
  const reply = (j) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(j) });
  const sandbox = {
    console, setTimeout, clearTimeout, URL, URLSearchParams,
    location: { hostname: "example.com", search: "", hash: "", origin: "https://example.com", href: "" },
    flyNav: { session: () => ({ wallet: WALLET, token: "tok" }) },
    __acct: acct,
    addEventListener: () => {},
    confirm: () => true,
    FormData: class {
      constructor(form) {
        this.map = {};
        for (const e of findAll(form, (x) => x.attrs && x.attrs.name)) this.map[e.attrs.name] = e.value;
      }
      get(k) { return this.map[k] ?? null; }
    },
    document: {
      getElementById: (id) => byId[id] || (byId[id] = new El("div")),
      createElement: (tag) => new El(tag),
      title: "",
    },
    fetch: (url, opts) => {
      if (String(url).includes("dexscreener")) return reply({ pairs: [] });
      const data = JSON.parse(opts.body).params[0].data;
      const sel = data.slice(0, 10);
      if (sel === "0xee95feaf") return reply({ result: "0x" + word(1) });            // isSeller
      if (sel === "0x8da5cb5b") return reply({ result: "0x" + word(0x2222) });        // owner
      if (sel === "0xa1e89aec") return reply({ result: "0x" + word(0) });             // saleCount
      if (sel === "0x70a08231") return reply({ result: "0x" + word(10n ** 24n) });   // balanceOf
      if (sel === "0xdd62ed3e") return reply({ result: "0x" + word(0) });            // allowance: approve needed
      return reply({ result: "0x" + word(0) });
    },
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(`__done = (async () => { ${SRC} })();`, sandbox);
  return { byId, txs, done: sandbox.__done };
}

async function ready(h) {
  await h.done; await tick();
  const form = findAll(h.byId["otc-main"], (e) => e.tag === "form")[0];
  assert.ok(form, "new-sale form drawn for a seller");
  const set = (name, v) => { findAll(form, (e) => e.attrs.name === name)[0].value = v; };
  set("buyer", "0x3333333333333333333333333333333333333333");
  set("flyai", "100");
  set("pay", "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168");
  set("price", "10");
  set("lock", "0");
  set("expires", "0");
  set("payTo", "");
  const btn = form.querySelector("button[type=submit]");
  return { form, btn, set, submit: () => form.listeners.submit({ preventDefault() {} }) };
}

test("a second create submit before the reads land does not escrow the same sale twice", async () => {
  let release;
  const held = new Promise((r) => { release = r; });
  const h = load(() => held.then(() => "0xhash"));
  const { btn, submit } = await ready(h);
  submit();
  assert.strictEqual(btn.disabled, true, "create button disabled synchronously, before any read lands");
  submit(); // double-click / Enter + click
  await tick();
  assert.strictEqual(h.txs.length, 1, "only the first approve is sent while it is held");
  release();
  await tick();
  assert.strictEqual(h.txs.length, 2, "one approve + one createSale, not two of each");
});

test("a refused validation and a cancelled wallet prompt both re-enable the form", async () => {
  const h = load((n) => n === 1
    ? Promise.reject(Object.assign(new Error("user rejected"), { code: 4001 }))
    : Promise.resolve("0xhash"));
  const { btn, set, submit } = await ready(h);
  set("buyer", "not-an-address");
  submit();
  await tick();
  assert.strictEqual(btn.disabled, false, "re-enabled after a validation refusal");
  assert.strictEqual(h.txs.length, 0);
  set("buyer", "0x3333333333333333333333333333333333333333");
  submit();
  await tick();
  assert.strictEqual(h.txs.length, 1, "the approve was sent and cancelled");
  assert.strictEqual(btn.disabled, false, "re-enabled after the wallet cancel");
  submit();
  await tick();
  assert.strictEqual(h.txs.length, 3, "the retry sends approve + createSale");
});
