import assert from "node:assert/strict";
import { currents, tally } from "./track.ts";

// A DexScreener read that fails says nothing about the tokens: it must not
// come back as "no pools", which tally() counts as every token dead.
const row = { at: 0, symbol: "FOO", chain: "robinhood", ca: "0xabc", level: "clear", price: 1, liq: 5000 };
globalThis.fetch = async () => ({ ok: false, status: 429, json: async () => [] }) as Response;
await assert.rejects(() => currents([row]), /429/);

globalThis.fetch = async () => { throw new Error("network down"); };
await assert.rejects(() => currents([row]), /network down/);

// An answered read with no pairs is different: that token really has no pool.
globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => [] }) as Response;
const none = await currents([row]);
assert.equal(none.size, 0);
assert.equal(tally([row], none, 7, 8 * 86_400_000)[0]?.dead, 1);

// And an answered pair still reads through.
globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => [
  { baseToken: { address: "0xABC" }, liquidity: { usd: 2000 }, priceUsd: "2" },
] }) as Response;
const hit = await currents([row]);
assert.deepEqual(hit.get("robinhood:0xabc"), { liq: 2000, price: 2 });

console.log("track.test.ts: all passed");
