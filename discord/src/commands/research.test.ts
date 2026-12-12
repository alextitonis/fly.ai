import assert from "node:assert/strict";

import { numbersOf } from "./research.ts";
import type { Facts } from "../research.ts";

const CA = "0x00000000000000000000000000000000000000aa";
const facts = (chain: string, cluster?: number): Facts => ({ query: "FOO",
  token: { name: "Foo", chain, chainKey: chain, ca: CA, symbol: "FOO", url: "https://dexscreener.com/base/x", price: "1", ageH: 100 },
  verdict: { ok: true, why: [], chain, ca: CA, liq: 20_000, realLiq: 10_000, mcap: 100_000, vol24: 5_000, ageH: 100,
    top10: 0.31, ...(cluster != null ? { cluster } : {}), contractChecked: true, contractClean: true } });

assert.ok(!numbersOf(facts("base")).includes("grouped wallets"));
assert.ok(numbersOf(facts("base")).includes("Top 10 wallets hold 31%."));
assert.ok(numbersOf(facts("robinhood", 0.12)).includes("Top 10 wallets hold 31%, grouped wallets 12%."));
