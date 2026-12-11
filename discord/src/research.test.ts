// findToken's chain rule, with DexScreener stubbed: a named chain means that chain's token or nothing —
// the same contract address on another chain is a different token, however deep its pool.
//   node src/research.test.ts
import assert from "node:assert";
import { findToken } from "./research.ts";

const CA = "0x1111111111111111111111111111111111111111";
const pair = (chainId: string, liq: number) => ({
  chainId, url: `https://dexscreener.com/${chainId}/pool`, pairAddress: "0xpool",
  liquidity: { usd: liq }, baseToken: { address: CA, name: "Foo", symbol: "FOO" },
});

let searchPairs: unknown[] = [];
(globalThis as any).fetch = async (url: string) => ({
  ok: true,
  json: async () => (url.includes("/tokens/v1/") ? [] : { pairs: searchPairs }),
});

// asked for BNB Chain, only a Robinhood pool wears the address: not found, not Robinhood's token
searchPairs = [pair("robinhood", 900_000)];
assert.equal(await findToken(CA, "bsc"), null);

// asked for BNB Chain and both chains have it: the BNB pool, even though Robinhood's is deeper
searchPairs = [pair("robinhood", 900_000), pair("bsc", 5_000)];
assert.equal((await findToken(CA, "bsc"))?.pair.chainId, "bsc");

// no chain named: the Robinhood pool still wins over a deeper copy elsewhere, as before
searchPairs = [pair("bsc", 400_000), pair("robinhood", 5_000)];
assert.equal((await findToken(CA))?.pair.chainId, "robinhood");

console.log("all passed");
