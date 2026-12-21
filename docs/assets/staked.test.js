"use strict";
// node --test docs/assets/staked.test.js
// A failed read is not an answer: an RPC blip must not cache "nothing staked"
// for a minute, and a price blip must not cache "no price" for two. Failures
// are negative-cached for 5s only, so an outage is not hammered either; only
// real answers (a true zero included) get the full cache.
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
  const clock = { t: 1_000_000 };
  vm.runInNewContext(SRC, { window, fetch, Intl, console, Date: { now: () => clock.t } });
  return { window, counts, advance: (ms) => { clock.t += ms; } };
}
const rpcErr = () => Promise.resolve({ json: () => Promise.resolve({ error: { message: "boom" } }) });
const rpcOk = (result) => () => Promise.resolve({ json: () => Promise.resolve({ result }) });
const priceDown = () => Promise.reject(new Error("down"));
const priceOk = () => Promise.resolve({ json: () => Promise.resolve(PAIRS) });

test("an RPC error is not cached as nothing staked: a call after the 5s negative TTL retries", async () => {
  const { window, counts, advance } = load([rpcErr, rpcOk(FIVE)], [priceOk]);
  assert.equal((await window.flyStaked(WALLET)).wei, 0n);
  advance(5001);
  const st = await window.flyStaked(WALLET);
  assert.equal(st.wei, 5n * 10n ** 18n);
  assert.equal(st.usd, 10);
  assert.equal(counts.rpc, 2);
});

test("a price failure is not cached: a call after the 5s negative TTL prices the stake, without re-reading it", async () => {
  const { window, counts, advance } = load([rpcOk(FIVE)], [priceDown, priceOk]);
  const first = await window.flyStaked(WALLET);
  assert.equal(first.wei, 5n * 10n ** 18n);
  assert.equal(first.usd, null);
  advance(5001);
  const second = await window.flyStaked(WALLET);
  assert.equal(second.usd, 10);
  assert.equal(counts.price, 2);
  assert.equal(counts.rpc, 1);   // the good stake read was kept; only the price was retried
});

test("failures are negative-cached for 5s: an outage is not hammered", async () => {
  const { window, counts, advance } = load([rpcErr], [priceDown]);
  await window.flyStaked(WALLET);
  await window.flyStaked(WALLET);
  await window.flyStaked(WALLET);
  assert.equal(counts.rpc, 1);
  assert.equal(counts.price, 1);
  advance(5001);
  await window.flyStaked(WALLET);
  assert.equal(counts.rpc, 2);
  assert.equal(counts.price, 2);
});

test("a network-level RPC reject and an empty 0x result are unreadable, not zero", async () => {
  const rpcReject = () => Promise.reject(new Error("down"));
  const a = load([rpcReject, rpcOk(FIVE)], [priceOk]);
  assert.equal((await a.window.flyStaked(WALLET)).wei, 0n);
  a.advance(5001);
  assert.equal((await a.window.flyStaked(WALLET)).wei, 5n * 10n ** 18n);
  const b = load([rpcOk("0x"), rpcOk(FIVE)], [priceOk]);
  assert.equal((await b.window.flyStaked(WALLET)).wei, 0n);
  b.advance(5001);
  assert.equal((await b.window.flyStaked(WALLET)).wei, 5n * 10n ** 18n);
});

test("concurrent calls share one in-flight read", async () => {
  const { window, counts } = load([rpcOk(FIVE)], [priceOk]);
  const [a, b] = await Promise.all([window.flyStaked(WALLET), window.flyStaked(WALLET)]);
  assert.equal(a.wei, 5n * 10n ** 18n);
  assert.equal(b.wei, 5n * 10n ** 18n);
  assert.equal(counts.rpc, 1);
  assert.equal(counts.price, 1);
});

test("a true zero stake is worth exactly $0 even with no price", async () => {
  const { window } = load([rpcOk(ZERO)], [priceDown]);
  const st = await window.flyStaked(WALLET);
  assert.equal(st.wei, 0n);
  assert.equal(st.usd, 0);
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
