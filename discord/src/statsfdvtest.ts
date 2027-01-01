import test from "node:test";
import assert from "node:assert/strict";

// The supply read fails, so !stats falls back to DexScreener's own figures:
// market cap and FDV are different numbers there, and the FDV field must not
// repeat the market cap.
const pair = { url: "https://dexscreener.com/robinhood/x", dexId: "uniswap", priceUsd: "0.001",
  priceChange: { h1: 1, h6: 2, h24: 3 }, volume: { h24: 1000 }, liquidity: { usd: 5000 },
  marketCap: 800_000, fdv: 1_000_000, chainId: "robinhood",
  baseToken: { address: "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C" } };
globalThis.fetch = (async (u: string | URL | Request) => String(u).includes("dexscreener")
  ? new Response(JSON.stringify({ pairs: [pair] }), { status: 200 })
  : new Response("{}", { status: 503 })) as typeof fetch;

const { stats } = await import("./commands/stats.ts");

test("stats FDV fallback uses DexScreener's fdv, not its market cap", async () => {
  let sent: any;
  await stats.run({ reply: async (m: any) => { sent = m; } } as any, []);
  const fields = Object.fromEntries(sent.embeds[0].data.fields.map((f: any) => [f.name, f.value]));
  assert.equal(fields["Market cap"], "$800,000");
  assert.equal(fields["FDV"], "$1,000,000");
});
