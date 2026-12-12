import assert from "node:assert/strict";

import { candidates } from "./scout.ts";
import { findToken } from "./research.ts";

const CA = "0x00000000000000000000000000000000000000aa";
const desk = { alpha: { found: [{ at: 2, symbol: "base:FOO", token: CA }, { at: 1, symbol: "BAR", token: "0x00000000000000000000000000000000000000bb" }],
  fomo: { at: 0, tokens: [{ token: "0x00000000000000000000000000000000000000cc", symbol: "BAZ", screened: true, buyers_1h: 3, sellers_1h: 0, buyers_6h: 5, sellers_6h: 1, buy_usd_1h: 9000, sell_usd_1h: 0, buy_usd_6h: 12000, sell_usd_6h: 500 }] } } };
const todo = candidates(desk as never, {}, Date.now());
assert.equal(todo[0]?.chain, "base");
assert.equal(todo[1]?.chain, "robinhood");
assert.equal(todo[2]?.chain, "robinhood");

const pair = (chainId: string, liq: number) => ({ chainId, url: `https://dexscreener.com/${chainId}/${CA}`, liquidity: { usd: liq },
  baseToken: { address: CA, name: "Foo", symbol: "FOO" } });
globalThis.fetch = async (url: string | URL | Request): Promise<Response> => {
  const u = String(url);
  if (u.includes("/tokens/v1/base/")) return new Response(JSON.stringify([pair("base", 20_000)]));
  if (u.includes("dexscreener.com/latest/dex/search")) return new Response(JSON.stringify({ pairs: [pair("robinhood", 5_000), pair("base", 20_000)] }));
  throw new Error(`unexpected fetch ${u}`);
};
assert.equal((await findToken(CA, todo[0]?.chain))?.pair.chainId, "base");
