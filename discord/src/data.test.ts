// flyaiPair(): DexScreener's token endpoint also lists pools where $FLYAI is the quote token (priceUsd is then the
// other token's price) and same-address tokens on other chains. Only $FLYAI's own Robinhood pools may answer !price.
// Run: node src/data.test.ts
import assert from "node:assert";
import { FLYAI, flyaiPair } from "./data.ts";

const pair = (url: string, chainId: string, base: string, liq: number) => ({
  url, dexId: "x", chainId, priceUsd: "1", liquidity: { usd: liq },
  baseToken: { address: base, symbol: "FLYAI" },
  quoteToken: { address: "0x00000000000000000000000000000000000000bb", symbol: "USDG" },
});
const payload = { pairs: [
  // deepest of all, but $FLYAI is the quote side here: priceUsd would be WETH's
  { ...pair("quote-side", "robinhood", "0x00000000000000000000000000000000000000aa", 9_000_000),
    quoteToken: { address: FLYAI, symbol: "FLYAI" } },
  pair("other-chain", "base", FLYAI, 8_000_000),          // the same address elsewhere is a different token
  pair("flyai-shallow", "robinhood", FLYAI, 100_000),
  pair("flyai", "robinhood", FLYAI.toLowerCase(), 500_000),
] };
globalThis.fetch = (async () => ({ ok: true, json: async () => payload })) as typeof fetch;

assert.equal((await flyaiPair())?.url, "flyai", "the deepest of $FLYAI's own Robinhood pools");
console.log("all passed");
