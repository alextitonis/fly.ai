import { test } from "node:test";
import assert from "node:assert/strict";
import { findToken } from "../src/research.ts";

const DAY = 86_400_000;
const now = Date.now();
const pair = (liq: number, ageDays: number, address = "0xAAA", chainId = "robinhood") => ({
  chainId, url: "https://dexscreener.com/robinhood/x", liquidity: { usd: liq }, pairCreatedAt: now - ageDays * DAY,
  baseToken: { address, name: "Foo", symbol: "FOO" },
});

test("the token's age is its oldest pool, not the deepest pool's", async () => {
  const realFetch = globalThis.fetch;
  globalThis.fetch = (async (url: string) => {
    assert.match(String(url), /dexscreener\.com\/latest\/dex\/search/);
    return { ok: true, json: async () => ({ pairs: [pair(500_000, 2), pair(1_000, 400), pair(2_000, 900, "0xBBB", "base")] }) };
  }) as typeof fetch;
  try {
    const found = await findToken("FOO");
    assert.equal(found?.pair.liquidity?.usd, 500_000);
    assert.equal(found?.oldestPoolAt, now - 400 * DAY);
    assert.equal(found?.copies, 1);
  } finally {
    globalThis.fetch = realFetch;
  }
});
