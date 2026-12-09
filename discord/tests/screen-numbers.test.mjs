// The screen's numeric gates against non-finite numbers from DexScreener /
// GoPlus: a garbage string used to become NaN, and NaN is neither below the
// minimum nor above the maximum, so the token passed a filter it could not
// be measured against. Run: node --test tests/screen-numbers.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";

const { screen } = await import("../src/screen.ts");

const OTHER = "0x2222222222222222222222222222222222222222";
let n = 0;
const ca = () => `0x${String(++n).padStart(40, "1")}`;

function pair(overrides = {}) {
  return {
    liquidity: { usd: 100000, base: 50000, quote: 50000 },
    priceUsd: "2",
    volume: { h24: 5000 },
    marketCap: 1000000,
    pairCreatedAt: Date.now() - 3600_000,
    baseToken: { address: OTHER },
    quoteToken: { address: "" },
    info: {},
    ...overrides,
  };
}

function goplus(overrides = {}) {
  return {
    is_honeypot: "0", cannot_sell_all: "0", cannot_buy: "0", is_open_source: "1",
    owner_change_balance: "0", hidden_owner: "0", can_take_back_ownership: "0",
    selfdestruct: "0", is_mintable: "0", transfer_pausable: "0", is_blacklisted: "0",
    slippage_modifiable: "0", personal_slippage_modifiable: "0", is_proxy: "0",
    buy_tax: "0", sell_tax: "0",
    owner_address: "0x0000000000000000000000000000000000000000",
    lp_holders: [], holders: [],
    ...overrides,
  };
}

function stub(pairBody, goplusBody) {
  globalThis.fetch = async (url) => {
    const u = String(url);
    if (u.includes("dexscreener.com/tokens/v1")) return { ok: true, json: async () => [pairBody] };
    if (u.includes("gopluslabs.io")) return { ok: true, json: async () => ({ code: 1, result: { [pairBody.quoteToken.address.toLowerCase()]: goplusBody } }) };
    throw new Error("unexpected fetch: " + u);
  };
}

test("a pair whose price is not a number fails the read instead of passing the pool filter", async () => {
  const token = ca();
  const p = pair({ quoteToken: { address: token }, priceUsd: "not-a-number" });
  stub(p, goplus());
  const v = await screen(token, "base");
  assert.equal(v.ok, false);
  assert.equal(v.failed, true);
  assert.ok(v.why.includes("pool numbers unreadable"));
});

test("a GoPlus tax that is not a number fails the token instead of passing the tax gate", async () => {
  const token = ca();
  const p = pair({ quoteToken: { address: token } });
  stub(p, goplus({ buy_tax: "not-a-number" }));
  const v = await screen(token, "base");
  assert.equal(v.ok, false);
  assert.ok(v.why.includes("tax unreadable"));
});

test("a top holder whose share is not a number fails the token instead of passing the top-10 gate", async () => {
  const token = ca();
  const p = pair({ quoteToken: { address: token } });
  stub(p, goplus({ holders: [{ percent: "0.6", is_contract: 0 }, { percent: "junk", is_contract: 0 }] }));
  const v = await screen(token, "base");
  assert.equal(v.ok, false);
  assert.ok(v.why.includes("top holders unreadable"));
});

test("good numbers still pass (control)", async () => {
  const token = ca();
  const p = pair({ quoteToken: { address: token } });
  stub(p, goplus());
  const v = await screen(token, "base");
  assert.equal(v.ok, true);
  assert.deepEqual(v.why, []);
});
