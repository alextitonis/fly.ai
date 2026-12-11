import assert from "node:assert/strict";
import test from "node:test";

const { screen } = await import("./screen.ts");

const OTHER = "0x1111111111111111111111111111111111111111";
// volume stays under the 24h minimum, so the filter stops at the pool read and never asks GoPlus
const pair = (base: string, quote: string, liqUsd: number, marketCap: number, imageUrl?: string) => ({
  url: "https://dexscreener.com/base/x", dexId: "uniswap", priceUsd: "2",
  volume: { h24: 5 }, liquidity: { usd: liqUsd, base: liqUsd / 4, quote: 1 },
  marketCap, pairCreatedAt: Date.now() - 86_400_000,
  baseToken: { address: base }, quoteToken: { address: quote },
  ...(imageUrl ? { info: { imageUrl } } : {}),
});

async function screened(ca: string, pairs: unknown[]) {
  const realFetch = globalThis.fetch;
  globalThis.fetch = (async () => ({ ok: true, status: 200, json: async () => pairs }) as Response) as typeof fetch;
  try {
    return await screen(ca, "base");
  } finally {
    globalThis.fetch = realFetch;
  }
}

test("the market cap is this token's, not the base token's of a deeper pool it only quotes", async () => {
  const ca = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
  const v = await screened(ca, [
    pair(OTHER, ca, 80_000, 900_000_000),   // deepest pool: this token is the quote side
    pair(ca, OTHER, 20_000, 3_000_000),     // its own pool
  ]);
  assert.equal(v.mcap, 3_000_000);
});

test("a token that only ever quotes other pools has no market cap to show", async () => {
  const ca = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
  const v = await screened(ca, [pair(OTHER, ca, 80_000, 900_000_000)]);
  assert.equal(v.mcap, null);
});

test("the deepest of its own pools still gives the market cap", async () => {
  const ca = "0xcccccccccccccccccccccccccccccccccccccccc";
  const v = await screened(ca, [
    pair(ca, OTHER, 20_000, 3_000_000),
    pair(ca, OTHER, 50_000, 3_200_000),
  ]);
  assert.equal(v.mcap, 3_200_000);
});

test("the picture is this token's, not the base token's of a pool it only quotes", async () => {
  const ca = "0xdddddddddddddddddddddddddddddddddddddddd";
  const v = await screened(ca, [
    pair(OTHER, ca, 80_000, 900_000_000, "https://img.example/other.png"),
    pair(ca, OTHER, 20_000, 3_000_000, "https://img.example/mine.png"),
  ]);
  assert.equal(v.image, "https://img.example/mine.png");
});

test("a token that only ever quotes other pools has no picture to show", async () => {
  const ca = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee";
  const v = await screened(ca, [pair(OTHER, ca, 80_000, 900_000_000, "https://img.example/other.png")]);
  assert.equal(v.image, undefined);
});
