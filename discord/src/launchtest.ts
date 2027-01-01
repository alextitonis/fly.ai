/** Past launches (src/sources.ts): node --disable-warning=ExperimentalWarning src/launchtest.ts */
import { launchesBy } from "./sources.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };

const NOW = 1_800_000_000_000, DAY = 86_400_000;
const TOKEN = "0x1111111111111111111111111111111111111111";
let logs = 0;
globalThis.fetch = async (url: any, opts: any = {}) => {
  const reply = (body: any) => ({ ok: true, status: 200, json: async () => body });
  if (String(url).includes("dexscreener")) return reply([
    { baseToken: { address: TOKEN, symbol: "OLD" }, liquidity: { usd: 5000 }, volume: { h24: 100 }, pairCreatedAt: NOW - 30 * DAY },
    { baseToken: { address: TOKEN, symbol: "OLD" }, liquidity: { usd: 6000 }, volume: { h24: 200 }, pairCreatedAt: NOW - 1 * DAY },
  ]);
  const body = JSON.parse(opts.body);
  if (body.method === "eth_blockNumber") return reply({ result: "0x800000" });
  if (body.method === "eth_getLogs") return reply({ result: logs++ === 0
    ? [{ topics: ["0x8d", "0x" + "0".repeat(24) + TOKEN.slice(2)], blockNumber: "0x7fffff" }] : [] });
  throw new Error("unexpected " + url);
};
const r = await launchesBy("0x2222222222222222222222222222222222222222", "0x3333333333333333333333333333333333333333", NOW);
check("a past launch is as old as its oldest pool, not the last-listed one", r.others[0]?.ageDays === 30);
check("its pools' liquidity still adds up", r.others[0]?.liq === 11000);

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
