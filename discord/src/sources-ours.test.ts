import assert from "node:assert/strict";
import { oursOn } from "./sources.ts";

const CA = "0x00000000000000000000000000000000000000aa";
const BASE_CA = "0x00000000000000000000000000000000000000bb";
const desk = {
  positions: {},
  recent_trades: [],
  alpha: {
    fomo: {
      at: 0,
      tokens: [
        {
          token: CA,
          symbol: "FOO",
          screened: true,
          buyers_1h: 3,
          sellers_1h: 0,
          buyers_6h: 5,
          sellers_6h: 1,
          buy_usd_1h: 9000,
          sell_usd_1h: 0,
          buy_usd_6h: 12000,
          sell_usd_6h: 500,
        },
      ],
    },
    found: [
      { at: 0, symbol: "FOO", token: CA },
      { at: 0, symbol: "base:BAR", token: BASE_CA },
    ],
  },
};
globalThis.fetch = async (url: string | URL | Request): Promise<Response> => {
  const u = String(url);
  if (u.includes("site.json")) return new Response(JSON.stringify(desk));
  if (u.includes("leaderboard"))
    return new Response(JSON.stringify({ h24: [], d7: [], all: [] }));
  throw new Error(`unexpected fetch ${u}`);
};

const base = await oursOn("base", CA, "FOO");
assert.equal(base.topTraders, null);
assert.equal(base.found, false);
const home = await oursOn("robinhood", CA, "FOO");
assert.equal(home.topTraders?.buyers, 5);
assert.equal(home.found, true);
const baseFound = await oursOn("base", BASE_CA, "BAR");
assert.equal(baseFound.topTraders, null);
assert.equal(baseFound.found, true);
