// node --test docs/assets/scan.test.js
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const src = readFileSync(new URL("./scan.js", import.meta.url), "utf8")
  .replace(/^import .*$/m, "")
  .replace(/^if \(!window\.flyI18n\).*$/m, "")
  .replace("\nawait loadConfig();", "\nglobalThis.__ready = loadConfig();")
  + "\nglobalThis.__start = start;\n";

function load(configAnswers) {
  const els = new Map();
  const make = () => ({
    children: [], dataset: {}, hidden: false, textContent: "", className: "", value: "",
    classList: { toggle() {} }, setAttribute() {}, addEventListener() {},
    append(...kids) { this.children.push(...kids); },
    replaceChildren(...kids) { this.children = kids; },
    scrollIntoView() {},
  });
  const document = {
    getElementById: (id) => { if (!els.has(id)) els.set(id, make()); return els.get(id); },
    createElement: () => make(),
    querySelectorAll: () => [],
    querySelector: () => null,
  };
  let configCalls = 0;
  const fetch = async (url) => {
    const reply = (ok, status, body) => ({ ok, status, json: async () => body });
    if (String(url).includes("/api/scan/config")) {
      const answer = configAnswers[Math.min(configCalls++, configAnswers.length - 1)];
      return answer ? reply(true, 200, answer) : reply(false, 500, { error: "down" });
    }
    if (String(url).includes("/api/scan/recent")) return reply(true, 200, { scans: [] });
    if (String(url).includes("/api/scan/nft-flags")) return reply(true, 200, { flags: [] });
    if (String(url).includes("/api/scan/me")) return reply(true, 200, { scans: [] });
    if (String(url).endsWith("/api/scan")) return reply(false, 402, { error: "payment required" });
    return reply(true, 200, {});
  };
  const sandbox = {
    console, URL, URLSearchParams, setTimeout, clearTimeout, fetch, document,
    location: { hostname: "example.test", search: "", href: "https://example.test/scan", origin: "https://example.test" },
    localStorage: { getItem: () => null },
    history: { replaceState() {} },
    addEventListener() {},
    t: (key) => key, locale: () => "en",
  };
  sandbox.window = { flyI18n: {}, flyNav: { session: () => ({ wallet: "0xabc", token: "x" }) } };
  sandbox.globalThis = sandbox;
  vm.runInNewContext(src, sandbox);
  return { els, sandbox };
}

const CFG = { price_usd: 5, flyai_amount: 1000, flyai_usd: 5, free_min: 200000,
  tokens: { usdg: "0x1111111111111111111111111111111111111111", flyai: "0x2222222222222222222222222222222222222222" },
  pay_to: "0x3333333333333333333333333333333333333333" };
const REQ = { kind: "contract", target: "0x4444444444444444444444444444444444444444", chain: "robinhood" };

test("a 402 after the price config failed to load retries it and shows the pay box", async () => {
  const { els, sandbox } = load([null, CFG]);
  await sandbox.__ready;
  await sandbox.__start(REQ);
  assert.equal(els.get("scan-pay").hidden, false);
  assert.ok(els.get("scan-pay").children.length > 0);
});

test("a 402 with the price config still down says so instead of throwing", async () => {
  const { els, sandbox } = load([null]);
  await sandbox.__ready;
  await sandbox.__start(REQ);
  assert.equal(els.get("scan-msg").textContent, "scan.msg.priceUnavailable");
});
