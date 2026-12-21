"use strict";
// node --test docs/assets/staked.test.js
// A failed read is not an answer: an RPC blip must not cache "nothing staked"
// for a minute, and a price blip must not cache "no price" for two. The next
// call retries; only real answers (a true zero included) are cached.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "staked.js"), "utf8");
const WALLET = "0x" + "11".repeat(20);
const FIVE = "0x" + (5n * 10n ** 18n).toString(16).padStart(64, "0");
const ZERO = "0x" + "0".repeat(64);
const PAIRS = { pairs: [{ chainId: "robinhood", baseToken: { address: "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C" }, liquidity: { usd: 1000 }, priceUsd: "2" }] };

// rpc/price: queues of handlers; the last one repeats. Counts every fetch.
function load(rpc, price) {
  const counts = { rpc: 0, price: 0 };
  const pick = (q, i) => q[Math.min(i, q.length - 1)];
  const fetch = (url) => {
    if (String(url).includes("dexscreener")) return pick(price, counts.price++)();
    return pick(rpc, counts.rpc++)();
  };
  const window = {};
  vm.runInNewContext(SRC, { window, fetch, Intl, console });
  return { window, counts };
}
const rpcErr = () => Promise.resolve({ json: () => Promise.resolve({ error: { message: "boom" } }) });
const rpcOk = (result) => () => Promise.resolve({ json: () => Promise.resolve({ result }) });
const priceDown = () => Promise.reject(new Error("down"));
const priceOk = () => Promise.resolve({ json: () => Promise.resolve(PAIRS) });

test("an RPC error is not cached as nothing staked: the next call retries", async () => {
  const { window, counts } = load([rpcErr, rpcOk(FIVE)], [priceOk]);
  assert.equal((await window.flyStaked(WALLET)).wei, 0n);
  const st = await window.flyStaked(WALLET);
  assert.equal(st.wei, 5n * 10n ** 18n);
  assert.equal(st.usd, 10);
  assert.equal(counts.rpc, 2);
});

test("a price failure is not cached: the next call prices the stake", async () => {
  const { window, counts } = load([rpcOk(FIVE)], [priceDown, priceOk]);
  const first = await window.flyStaked(WALLET);
  assert.equal(first.wei, 5n * 10n ** 18n);
  assert.equal(first.usd, null);
  const second = await window.flyStaked(WALLET);
  assert.equal(second.usd, 10);
  assert.equal(counts.price, 2);
});

test("a true zero stake is still cached for the minute", async () => {
  const { window, counts } = load([rpcOk(ZERO)], [priceOk]);
  assert.equal((await window.flyStaked(WALLET)).wei, 0n);
  assert.equal((await window.flyStaked(WALLET)).wei, 0n);
  assert.equal(counts.rpc, 1);
});

test("a good price is still cached for the two minutes", async () => {
  const { window, counts } = load([rpcOk(ZERO)], [priceOk]);
  assert.equal(await window.flyaiUsd(), 2);
  assert.equal(await window.flyaiUsd(), 2);
  assert.equal(counts.price, 1);
});
