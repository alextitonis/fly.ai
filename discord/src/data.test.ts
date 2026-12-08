// Regression tests for the cached-null contractOf defect (issue #310): a
// symbol whose token DexScreener had not indexed yet resolved to null once
// and then never resolved again for the life of the process, because the
// null was stored in caCache.
//
// Run from discord/: node --disable-warning=ExperimentalWarning src/data.test.ts
// (same plain-assert style as flypet/src/logic.test.ts and the #305 store test).
// No network, no tokens: global fetch is stubbed, and Date.now is stubbed so
// the 60 s getJSON cache can be stepped past without waiting.
import assert from "node:assert/strict";

// The search response is cached 60 s by getJSON, so a retry only re-searches
// once that window passes: step the clock past it between the two asks.
const realNow = Date.now;
let now = Date.now();
Date.now = () => now;

type Pair = { chainId: string; baseToken: { symbol: string; address: string }; liquidity?: { usd?: number } };
let fetchCalls = 0;
let fetchFails = false;
let payload: { pairs: Pair[] | null } = { pairs: [] };
const origFetch = globalThis.fetch;
globalThis.fetch = (async () => {
  fetchCalls++;
  if (fetchFails) throw new Error("search failed");
  return { ok: true, json: async () => payload };
}) as unknown as typeof fetch;

const ADDR = "0x88ad11111111111111111111111111111111111111";
const ADDR2 = "0x88ad22222222222222222222222222222222222222";

const { contractOf } = await import("./data.ts");

try {
  // The issue's case: FOO is not indexed yet, then it is.
  assert.equal(await contractOf("FOO"), null);
  assert.equal(fetchCalls, 1);
  now += 61_000;   // past getJSON's 60 s cache, so the next ask searches again
  payload = { pairs: [{ chainId: "robinhood", baseToken: { symbol: "FOO", address: ADDR }, liquidity: { usd: 1000 } }] };
  assert.equal(await contractOf("FOO"), ADDR);
  assert.equal(fetchCalls, 2);

  // A found address stays cached: no new search, and a changed listing is ignored.
  assert.equal(await contractOf("FOO"), ADDR);
  payload = { pairs: [{ chainId: "robinhood", baseToken: { symbol: "FOO", address: ADDR2 }, liquidity: { usd: 2000 } }] };
  assert.equal(await contractOf("FOO"), ADDR);
  assert.equal(fetchCalls, 2);

  // A failed search is still not remembered (pre-existing behaviour, pinned).
  fetchFails = true;
  assert.equal(await contractOf("BAR"), null);
  assert.equal(fetchCalls, 3);
  fetchFails = false;
  payload = { pairs: [{ chainId: "robinhood", baseToken: { symbol: "BAR", address: ADDR2 }, liquidity: { usd: 500 } }] };
  assert.equal(await contractOf("BAR"), ADDR2);
  assert.equal(fetchCalls, 4);
} finally {
  globalThis.fetch = origFetch;
  Date.now = realNow;
}

console.log("data tests ok");
