"use strict";
// node --test docs/assets/launch.test.js
// The create form's busy flag was only set after submit() had awaited the
// account module (and the wallet prompt), so a double-click / Enter + click
// reached the handler twice before either call marked itself busy and the
// same token launch was sent to the wallet twice.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "launch.js"), "utf8")
  .replace(/^import .*i18n.*$/m, 'const t = (k) => k; const locale = () => "en";')
  .replace(/^import .*dexswap.*$/m, [
    'const USDG = "0x0000000000000000000000000000000000000001";',
    'const LAUNCHED_TOPIC = "0xlaunched";',
    'const createTxs = () => [{ to: "0xabc", data: "0xcreate" }];',
    "const devQuote = () => 0n;",
    "const maxDevBuy = () => 10n ** 12n;",
    'const launchProblem = () => "";',
    "const units = () => 0n;",
    'const word = (x) => String(x).padStart(64, "0");',
  ].join("\n"))
  .replace(/^const loadAcct = .*$/m, "const loadAcct = () => Promise.resolve(acct = __acct);");
const tick = async () => { for (let i = 0; i < 10; i++) await new Promise((r) => setTimeout(r, 0)); };

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.listeners = {}; this.attrs = {}; this.dataset = {};
    this.value = ""; this.hidden = false; this.disabled = false; this.textContent = ""; this.className = "";
    this.classList = { add() {}, remove() {}, toggle() {} };
  }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(ev, fn) { this.listeners[ev] = fn; }
  click() {}
}

function load(transactImpl) {
  const byId = {};
  const txs = [];
  const acct = {
    requireWallet: async () => "0x1111111111111111111111111111111111111111",
    transact: (to, data) => { txs.push({ to, data }); return transactImpl(txs.length); },
    mined: async () => {},
    onAccount: () => {},
    errorText: (e) => String((e && e.message) || e),
  };
  const reply = (j, ok = true) => Promise.resolve({ ok, status: ok ? 200 : 400, json: () => Promise.resolve(j) });
  const sandbox = {
    console, setTimeout, clearTimeout, URL, URLSearchParams,
    location: { hostname: "example.com", search: "", href: "" },
    flyI18n: {},
    flyNav: { MINE_API: "https://mine.example", MINE_READ: "https://mine.example",
      session: () => ({ wallet: "0x1111111111111111111111111111111111111111", token: "tok" }) },
    __acct: acct,
    addEventListener: () => {},
    document: {
      getElementById: (id) => byId[id] || (byId[id] = new El("div")),
      createElement: (tag) => new El(tag),
    },
    fetch: (url, opts) => {
      if (String(url).includes("/api/launchpad/markets")) return reply({
        address: "0xabc",
        settings: { create_fee_wei: "0", paused: false, defaults: {
          x0: "1000000", y0: "1000000000000000000000000000", countdown: 60, snipeBps: 100,
          snipeSecs: 60, maxWalletBps: 100, limitSecs: 60, feeBps: 100, maxDevBps: 500 } },
      });
      if (String(url).includes("/api/launchpad/token/")) return reply({ ok: true });
      const body = JSON.parse(opts.body); // the RPC reads
      if (body.method === "eth_getTransactionReceipt")
        return reply({ result: { logs: [{ topics: ["0xlaunched", "0x" + "0".repeat(24) + "a".repeat(40)] }] } });
      return reply({ result: "0x0" });
    },
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(`__done = (async () => { ${SRC} })();`, sandbox);
  return { byId, txs, done: sandbox.__done };
}

async function ready(h) {
  await h.done; await tick();
  h.byId["lc-name"].value = "Fly Test";
  h.byId["lc-symbol"].value = "FLYTEST";
  h.byId["lc-tax"].value = "0";
  h.byId["lc-dev"].value = "";
  h.byId["lc-logo"].value = "";
  return () => h.byId["lc-form"].listeners.submit({ preventDefault() {} });
}

test("a second submit before the first marks busy does not launch the token twice", async () => {
  let release;
  const held = new Promise((r) => { release = r; });
  const h = load(() => held.then(() => "0xhash"));
  const submit = await ready(h);
  submit();
  submit(); // double-click / Enter + click, before any await in the first call lands
  await tick();
  assert.strictEqual(h.txs.length, 1, "only one create transaction is sent");
  assert.strictEqual(h.byId["lc-go"].disabled, true, "launch button disabled while submitting");
  release();
  await tick();
  assert.strictEqual(h.byId["lc-go"].disabled, false, "launch button re-enabled after the launch lands");
});

test("a cancelled launch re-enables the form so it can be retried", async () => {
  const h = load((n) => n === 1
    ? Promise.reject(Object.assign(new Error("user rejected"), { code: 4001 }))
    : new Promise(() => {}));
  const submit = await ready(h);
  submit();
  await tick();
  assert.strictEqual(h.txs.length, 1);
  assert.strictEqual(h.byId["lc-go"].disabled, false, "launch button re-enabled after a cancel");
  submit();
  await tick();
  assert.strictEqual(h.txs.length, 2, "the retry goes through");
});
