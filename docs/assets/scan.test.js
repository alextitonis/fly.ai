// node --test docs/assets/scan.test.js
// A second pay click while one scan payment is pending must not pay twice.
const { test } = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

function makeEl(tag, created) {
  const el = {
    tag, children: [], dataset: {}, style: {}, hidden: false, value: "", textContent: "", className: "",
    classList: { toggle() {}, add() {}, remove() {} },
    setAttribute() {}, getAttribute() { return null; },
    append(...kids) { this.children.push(...kids.flat()); },
    replaceChildren(...kids) { this.children = kids.flat(); },
    addEventListener(ev, fn) { (this.handlers ||= {})[ev] = fn; },
    querySelectorAll() { return []; },
    scrollIntoView() {}, click() { this.handlers?.click?.(); },
  };
  created.push(el);
  return el;
}

async function loadScan() {
  const created = [];
  const byId = {};
  const sends = [];
  let releaseSend;
  const sendGate = new Promise((r) => { releaseSend = r; });
  const cfg = { price_usd: 5, flyai_amount: 1000, flyai_usd: 5, free_min: 200000, pay_to: "0x" + "11".repeat(20),
    tokens: { usdg: "0x" + "22".repeat(20), flyai: "0x" + "33".repeat(20) } };
  const fetchStub = async (url) => {
    const u = String(url);
    if (u.includes("/api/scan/config")) return { ok: true, json: async () => cfg };
    if (u.includes("/api/scan/lookup")) return { ok: true, json: async () => ({}) };
    if (u.endsWith("/api/scan")) return { ok: false, status: 402, json: async () => ({ error: "payment required" }) };
    return { ok: true, json: async () => ({ scans: [], flags: [] }) };
  };
  const sandbox = {
    console, URL, URLSearchParams, Event: class { constructor(type) { this.type = type; } },
    setTimeout, clearTimeout, fetch: fetchStub,
    location: { hostname: "flyaiworld.com", search: "", href: "https://flyaiworld.com/scan", origin: "https://flyaiworld.com" },
    history: { replaceState() {} },
    localStorage: { getItem: () => null },
    navigator: {},
    document: {
      getElementById(id) { return byId[id] ||= makeEl("div", created); },
      createElement(tag) { return makeEl(tag, created); },
      querySelectorAll() { return []; },
      querySelector() { return null; },
    },
  };
  sandbox.window = sandbox;
  sandbox.flyI18n = {};
  sandbox.flyNav = { MINE_API: "https://mine.example", session: () => ({ wallet: "0x" + "44".repeat(20), token: "tok", expires_at: Date.now() + 1e6 }) };
  sandbox.ethereum = {
    request: async ({ method }) => {
      if (method === "eth_chainId") return "0x1237"; // 4663
      if (method === "eth_sendTransaction") { sends.push(method); await sendGate; return "0x" + "ab".repeat(32); }
      throw new Error(method);
    },
  };
  sandbox.addEventListener = () => {};
  let src = fs.readFileSync(process.env.SCAN_SRC || path.join(__dirname, "scan.js"), "utf8");
  src = src.replace(/^import .*$/m, "const t=(k)=>k, locale=()=>'en';");
  vm.createContext(sandbox);
  await vm.runInContext(`(async () => { ${src} })()`, sandbox);
  return { byId, created, sends, releaseSend };
}

const tick = () => new Promise((r) => setTimeout(r, 20));

test("second pay click while a payment is pending does not pay twice", async () => {
  const { byId, created, sends, releaseSend } = await loadScan();
  byId["scan-target"].value = "example.com";
  await byId["scan-form"].handlers.submit({ preventDefault() {} });
  await tick();
  const payButtons = created.filter((e) => e.tag === "button" && e.handlers?.click);
  assert.ok(payButtons.length >= 2, "pay box shows both token buttons");
  payButtons[0].click();
  await tick();
  payButtons[1].click(); // other token, while the first payment is still pending
  payButtons[0].click(); // and the same token again
  await tick();
  assert.strictEqual(sends.length, 1, "only one payment transaction was sent");
  releaseSend();
  await tick();
});
