import assert from "node:assert/strict";

import { stats } from "./stats.ts";

globalThis.fetch = async (url: string | URL | Request): Promise<Response> => {
  const u = String(url);
  if (u.includes("dexscreener.com")) return new Response(JSON.stringify({ pairs: [{ url: "https://dexscreener.com/robinhood/x", dexId: "uniswap",
    priceUsd: "0.001", priceChange: { h1: 1, h6: 2, h24: 3 }, volume: { h24: 5_000 }, liquidity: { usd: 20_000 },
    marketCap: 400_000, fdv: 900_000, chainId: "robinhood",
    baseToken: { address: "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C" } }] }));
  throw new Error("supply read down");
};

let reply: { embeds: { toJSON(): { fields?: { name: string; value: string }[] } }[] } | undefined;
await stats.run({ reply: async (m: never) => { reply = m; } } as never, []);
const fields = reply!.embeds[0]!.toJSON().fields ?? [];
assert.equal(fields.find((f) => f.name === "Market cap")?.value, "$400,000");
assert.equal(fields.find((f) => f.name === "FDV")?.value, "$900,000");
