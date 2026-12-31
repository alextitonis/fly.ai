/** !stats with a pair DexScreener gives no 1h/6h change for: node --disable-warning=ExperimentalWarning src/statstest.ts */
import { stats } from "./commands/stats.ts";
import { FLYAI } from "./data.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };

// DexScreener answers a young pool without every priceChange window (price.ts already treats a missing h24 as
// unknown, not zero); the supply read fails, so the card falls back to DexScreener's market cap.
globalThis.fetch = (async (url: string) => String(url).includes("dexscreener")
  ? Response.json({ pairs: [{ url: "https://dexscreener.com/robinhood/x", dexId: "uniswap", priceUsd: "0.01",
      priceChange: { h24: -2.5 }, volume: { h24: 1234 }, liquidity: { usd: 5678 }, marketCap: 9999,
      chainId: "robinhood", baseToken: { address: FLYAI } }] })
  : new Response("no", { status: 500 })) as typeof fetch;

let sent: { embeds: { data: { fields: { name: string; value: string }[] } }[] } | undefined;
await stats.run({ reply: async (m: typeof sent) => { sent = m; } } as never, []);
const field = (name: string) => sent?.embeds[0]?.data.fields.find((f) => f.name === name)?.value;
check("a missing 1h change is unknown, not +0.00%", field("1h") === "—");
check("a missing 6h change is unknown, not +0.00%", field("6h") === "—");
check("a present 24h change still shows", field("24h") === "-2.50%");

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
