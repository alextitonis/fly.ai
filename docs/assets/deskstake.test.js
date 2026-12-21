"use strict";
// node --test docs/assets/deskstake.test.js
// load() had no ordering guard: the 60s refresh and the 2s wallet-change
// check can both have a load in flight. If the wallet switches while a
// refresh for the old wallet is still reading, the new wallet's load
// renders first and the slow old-wallet load then overwrites s/render
// with the previous wallet's stake and balance - and amount()'s max
// check reads that stale balance.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "deskstake.js"), "utf8");
const tick = async () => { for (let i = 0; i < 30; i++) await new Promise((r) => setTimeout(r, 0)); };
const WEI = 10n ** 18n;
const word = (v) => v.toString(16).padStart(64, "0");
const A = "0x00000000000000000000000000000000000000a1";
const B = "0x00000000000000000000000000000000000000b2";
const STAKED = { [A.slice(2)]: 111111n * WEI, [B.slice(2)]: 222222n * WEI };

function load() {
  const els = {};
  const el = (id) => (els[id] ||= { id, textContent: "", innerHTML: "", hidden: false,
    disabled: false, value: "", dataset: {}, addEventListener: () => {} });
  let wallet = A, holdA = false, releaseA, holdPrice = false, releasePrice, failB = false;
  const BALANCE = { [A.slice(2)]: 333333n * WEI, [B.slice(2)]: 444444n * WEI };
  const fetchStub = (url, opts) => {
    const data = JSON.parse(opts.body).params[0].data;
    const sel = data.slice(0, 10), arg = data.slice(10, 74).replace(/^0+/, "");
    const addr = arg.padStart(40, "0");
    let result = "0x" + word(0n);
    if (sel === "0x817b1cd2") result = "0x" + word(999999n * WEI);            // totalStaked
    else if (sel === "0xaf500ba3") result = "0x" + word(STAKED[addr] || 0n);  // stakedOf
    else if (sel === "0xcb8d751a") result = "0x" + word(0n) + word(0n);       // unstaking
    else if (sel === "0x70a08231") result = "0x" + word(BALANCE[addr] || 0n); // balanceOf
    else if (sel === "0x787a08a6") result = "0x" + word(604800n);             // cooldown
    if (failB && addr === B.slice(2)) return Promise.reject(new Error("rpc down"));
    const reply = () => Promise.resolve({ json: () => Promise.resolve({ result }) });
    if (holdA && sel === "0xaf500ba3" && addr === A.slice(2))
      return new Promise((r) => { releaseA = () => r(reply()); });
    return reply();
  };
  const intervals = [];
  let clickHandler = null;
  const sandbox = {
    console, Intl, Date, setTimeout, clearTimeout,
    setInterval: (fn, ms) => { intervals.push({ fn, ms }); return intervals.length; },
    window: {
      flyI18n: { t: (k, v) => k + (v ? JSON.stringify(v) : ""), lang: "en" },
      flyNav: { session: () => ({ wallet }) },
      flyaiUsd: () => holdPrice
        ? new Promise((r) => { holdPrice = false; releasePrice = () => r(2); })
        : Promise.resolve(2),
      flyUsd: (v) => "$" + v,
      addEventListener: () => {},
    },
    document: {
      getElementById: el, querySelectorAll: () => [], querySelector: () => null,
      addEventListener: (type, fn) => { if (type === "click") clickHandler = fn; },
      visibilityState: "visible",
    },
    fetch: fetchStub,
  };
  sandbox.window.window = sandbox.window;
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  return { els, intervals,
    setWallet: (w) => { wallet = w; },
    holdNextA: () => { holdA = true; },
    releaseA: () => { holdA = false; releaseA(); },
    holdNextPrice: () => { holdPrice = true; },
    releasePrice: () => releasePrice(),
    setFailB: (v) => { failB = v; },
    clickMax: () => clickHandler({ target: { closest: (sel) => (sel === "#stk-max" ? {} : null) } }) };
}

test("a slow refresh for the old wallet does not overwrite the new wallet's stake", async () => {
  const h = load();
  await tick();                                        // first load (wallet A) renders, intervals set
  assert.match(h.els["stk-tiles"].innerHTML, /111,111/);
  const refresh = h.intervals.find((i) => i.ms === 60000).fn;
  const walletCheck = h.intervals.find((i) => i.ms === 2000).fn;
  h.holdNextA();
  refresh();                                           // 60s refresh for A, stakedOf held
  await tick();
  h.setWallet(B);
  walletCheck();                                       // wallet changed: load B
  await tick();
  assert.match(h.els["stk-tiles"].innerHTML, /222,222/);
  h.releaseA();                                        // stale A refresh lands last
  await tick();
  assert.match(h.els["stk-tiles"].innerHTML, /222,222/);
  assert.doesNotMatch(h.els["stk-tiles"].innerHTML, /111,111/);
});

test("a single wallet load still renders and a later refresh replaces it", async () => {
  const h = load();
  await tick();
  assert.match(h.els["stk-tiles"].innerHTML, /111,111/);
  h.setWallet(B);
  h.intervals.find((i) => i.ms === 2000).fn();
  await tick();
  assert.match(h.els["stk-tiles"].innerHTML, /222,222/);
});

test("a load parked on the price fetch does not assign the old wallet's state", async () => {
  const h = load();
  await tick();                                        // wallet A renders (111,111)
  const refresh = h.intervals.find((i) => i.ms === 60000).fn;
  const walletCheck = h.intervals.find((i) => i.ms === 2000).fn;
  h.holdNextPrice();
  refresh();                                           // A refresh parks on flyaiUsd()
  await tick();
  h.setWallet(B);
  walletCheck();                                       // B load completes, renders 222,222
  await tick();
  assert.match(h.els["stk-tiles"].innerHTML, /222,222/);
  h.releasePrice();                                    // stale A load resumes last
  await tick();
  assert.match(h.els["stk-tiles"].innerHTML, /222,222/);
  h.clickMax();                                        // amount() max reads s.balance
  assert.strictEqual(h.els["stk-amt"].value, "444444"); // B's balance, not A's 333333
});

test("a newer load that fails after a price-parked stale load keeps no stale state", async () => {
  const h = load();
  await tick();                                        // wallet A renders
  const refresh = h.intervals.find((i) => i.ms === 60000).fn;
  const walletCheck = h.intervals.find((i) => i.ms === 2000).fn;
  h.holdNextPrice();
  refresh();                                           // A refresh parks on flyaiUsd()
  await tick();
  h.setWallet(B);
  h.setFailB(true);
  walletCheck();                                       // B load fails; s was nulled on switch
  await tick();
  h.releasePrice();                                    // stale A load resumes
  await tick();
  h.clickMax();                                        // no s: max must not fill A's balance
  assert.strictEqual(h.els["stk-amt"].value, "");
});
