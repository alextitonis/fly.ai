// node --test docs/assets/deskvote.test.js
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const WALLET = "0x1111111111111111111111111111111111111111";
let signCalls = 0;
let clickHandler = null;

function stubEl() {
  return {
    innerHTML: "", textContent: "", hidden: false, dataset: {},
    classList: { toggle() {}, add() {}, remove() {} },
  };
}
const els = {};
global.window = globalThis;
global.location = { hostname: "fly.ai", search: "" };
global.localStorage = { getItem: () => null, setItem() {} };
global.setInterval = () => 0;
global.addEventListener = () => {};
global.document = {
  getElementById: (id) => (els[id] ||= stubEl()),
  querySelector: () => null,
  addEventListener: (ev, fn) => { if (ev === "click") clickHandler = fn; },
};
global.flyI18n = { lang: "en", t: (k, vars) => k + (vars ? JSON.stringify(vars) : "") };
global.flyNav = { session: () => ({ wallet: WALLET }) };
global.ethereum = {
  request: async ({ method }) => {
    if (method === "eth_requestAccounts") {
      await new Promise((r) => setTimeout(r, 20)); // wallet app takes a moment
      return [WALLET];
    }
    if (method === "personal_sign") { signCalls++; return "0xsig"; }
    throw new Error(method);
  },
};
const votes = {
  day: "2026-12-21", closes_at: new Date(Date.now() + 3600e3).toISOString(),
  today: { mode: "balanced" }, tally: { usd: {}, voters: {} }, history: [],
  message: "vote {day} {mode} {wallet}",
};
global.fetch = async (url) => ({
  ok: true,
  json: async () => (String(url).includes("votes.json") ? votes : { usd: 10 }),
});

vm.runInThisContext(fs.readFileSync(path.join(__dirname, "deskvote.js"), "utf8"));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const click = (mode) => clickHandler({
  target: { closest: (sel) => (sel.includes("vote-cards") ? { dataset: { mode } } : null) },
});

test("clicking two modes while the wallet check is pending signs only once", async () => {
  await sleep(30); // start(): load + render
  click("safe");
  click("risky"); // before eth_requestAccounts resolves: busy must already be set
  await sleep(80);
  assert.strictEqual(signCalls, 1);
});

test("busy clears after a vote, so changing the vote still works", async () => {
  click("risky");
  await sleep(80);
  assert.strictEqual(signCalls, 2);
});
