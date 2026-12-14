import { test } from "node:test";
import assert from "node:assert/strict";
import { log, record } from "../src/track.ts";

test("a token on the quote side of its pool is priced and alive, not dead", async () => {
  const ca = "0x1111111111111111111111111111111111111111";
  await log({ symbol: "TOK", chain: "robinhood", ca, level: "green", price: 2, liq: 50_000 },
    Date.now() - 8 * 86_400_000);
  const realFetch = globalThis.fetch;
  globalThis.fetch = (async () => ({
    ok: true,
    json: async () => [{
      baseToken: { address: "0x2222222222222222222222222222222222222222" },
      quoteToken: { address: ca },
      priceUsd: "3000",
      priceNative: "750",
      liquidity: { usd: 50_000 },
    }],
  })) as any;
  try {
    const r = await record();
    assert.deepEqual(r.week, [{ level: "green", n: 1, dead: 0, medianChange: 1 }]);
  } finally {
    globalThis.fetch = realFetch;
  }
});
