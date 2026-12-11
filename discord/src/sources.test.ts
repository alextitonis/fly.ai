// Run: node src/sources.test.ts
import assert from "node:assert";
import { alphaOn } from "./sources.ts";

const CA = "0x1111111111111111111111111111111111111111";
const alpha = {
  fomo: { at: 0, tokens: [{ token: CA, symbol: "FOO", buyers_1h: 1, sellers_1h: 0, buyers_6h: 3, sellers_6h: 1, buy_usd_1h: 10, sell_usd_1h: 0, buy_usd_6h: 100, sell_usd_6h: 20 }] },
  found: [{ at: 0, symbol: "base:BAR", token: CA }],
};

// FOMO's list is Robinhood's: its numbers belong to the Robinhood token at this address, not a Base namesake.
assert.equal(alphaOn("base", CA, alpha).topTraders, null);
assert.deepEqual(alphaOn("robinhood", CA, alpha).topTraders, { buyers: 3, sellers: 1, buyUsd: 100, sellUsd: 20 });
// A found token's symbol names its chain: found on Base is not found on Robinhood.
assert.equal(alphaOn("robinhood", CA, alpha).found, false);
assert.equal(alphaOn("base", CA, alpha).found, true);
// A bare found symbol is Robinhood's, and case does not matter.
assert.equal(alphaOn("robinhood", CA.toUpperCase().replace("0X", "0x"), { found: [{ at: 0, symbol: "BAZ", token: CA }] }).found, true);
assert.deepEqual(alphaOn("base", CA, undefined), { topTraders: null, found: false });

// Solana base58 addresses are case-sensitive: a case-only difference is a different token, not a found one.
const SOL = "So11111111111111111111111111111111111111112";
assert.equal(alphaOn("solana", SOL, { found: [{ at: 0, symbol: "solana:SOL", token: SOL.toLowerCase() }] }).found, false);
assert.equal(alphaOn("solana", SOL, { found: [{ at: 0, symbol: "solana:SOL", token: SOL }] }).found, true);

console.log("sources.test.ts: all passed");
