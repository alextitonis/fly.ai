import assert from "node:assert/strict";
import test from "node:test";
import { flowOf, poolsOf, priceHistory } from "../src/sources.ts";

const USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
const WSOL = "So11111111111111111111111111111111111111112";
const MOODENG = "ED5nyyWEzpPPiWimP8vYm7sD7TD3LAt3Q3gRTWHzPJBY";

// GeckoTerminal counts a pool's buys and sells from its base token's side. In SOL/USDC the base token is SOL,
// so read as USDC the pool's 38,377 buys are USDC sells (live figures, 2026-12-15).
test("a pool where the token is the quote token reads buys and sells from the token's side", async () => {
  globalThis.fetch = (async () => ({ ok: true, status: 200, json: async () => ({ data: [
    { attributes: { address: "pool-usdc", name: "SOL / USDC", reserve_in_usd: "1000", volume_usd: { h24: "70746884" },
        transactions: { h24: { buys: 38377, sells: 33064, buyers: 5179, sellers: 3911 } }, price_change_percentage: { h24: "2.5" } },
      relationships: { base_token: { data: { id: `solana_${WSOL}` } }, quote_token: { data: { id: `solana_${USDC}` } } } },
    { attributes: { address: "pool-base", name: "USDC / SOL", reserve_in_usd: "500", volume_usd: { h24: "10" },
        transactions: { h24: { buys: 7, sells: 3, buyers: 5, sellers: 2 } }, price_change_percentage: { h24: "1" } },
      relationships: { base_token: { data: { id: `solana_${USDC}` } }, quote_token: { data: { id: `solana_${WSOL}` } } } },
  ] }) })) as typeof fetch;
  const pools = await poolsOf("solana", USDC);
  assert.equal(pools[0]?.quoted, true);
  assert.deepEqual([pools[0]?.buys, pools[0]?.sells, pools[0]?.buyers, pools[0]?.sellers], [33064, 38377, 3911, 5179]);
  assert.ok(Math.abs((pools[0]?.h24 ?? 0) - (1 / 1.025 - 1) * 100) < 1e-9);   // SOL +2.5% against USDC is USDC -2.44% against SOL
  assert.equal(pools[1]?.quoted, false);
  assert.deepEqual([pools[1]?.buys, pools[1]?.sells, pools[1]?.h24], [7, 3, 1]);   // a base-side pool is read as before
});

test("the tape of a quoted pool counts a base-token buy as this token sold", () => {
  const tape = [
    { kind: "buy", volume_in_usd: "30000", tx_from_address: "A" }, { kind: "buy", volume_in_usd: "17470", tx_from_address: "B" },
    { kind: "sell", volume_in_usd: "60000", tx_from_address: "C" }, { kind: "sell", volume_in_usd: "52028", tx_from_address: "A" },
  ];
  assert.deepEqual([flowOf(tape, true)?.buyUsd, flowOf(tape, true)?.sellUsd], [112028, 47470]);
  assert.deepEqual([flowOf(tape)?.buyUsd, flowOf(tape)?.sellUsd], [47470, 112028]);
  assert.equal(flowOf(tape, true)?.wallets, flowOf(tape)?.wallets);   // orientation moves only the buy/sell split
  assert.equal(flowOf(tape, true)?.top3, flowOf(tape)?.top3);
});

test("a quoted pool's price history is the token's, not the base token's", async () => {
  const day = 86_400, now = Math.floor(Date.now() / 1000);
  globalThis.fetch = (async () => ({ ok: true, status: 200, json: async () => ({ data: { attributes: { ohlcv_list: [
    [now - day, 2, 2, 2, 2, 10], [now, 4, 4, 4, 4, 10],   // the base token doubled against this token
  ] } } }) })) as typeof fetch;
  const quoted = await priceHistory("solana", "pool", true);
  assert.ok(Math.abs((quoted?.fromPeak ?? 0) - -0.5) < 1e-9);   // so this token halved against the base token
  const base = await priceHistory("solana", "pool");
  assert.equal(base?.fromPeak, 0);
});

test("a quoted pool whose base token fell to nothing has no price change, not an infinite one", async () => {
  globalThis.fetch = (async () => ({ ok: true, status: 200, json: async () => ({ data: [
    { attributes: { address: "pool-dead", name: "DFN / MOODENG", transactions: { h24: { buys: 14, sells: 35, buyers: 3, sellers: 8 } },
        price_change_percentage: { h24: "-100" } },
      relationships: { quote_token: { data: { id: `solana_${MOODENG}` } } } },
  ] }) })) as typeof fetch;
  const pools = await poolsOf("solana", MOODENG);
  assert.deepEqual([pools[0]?.buys, pools[0]?.sells], [35, 14]);
  assert.equal(pools[0]?.h24, null);
});
