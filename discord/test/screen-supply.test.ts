import assert from "node:assert/strict";
import test from "node:test";
import { holderCheck } from "../src/screen.ts";

const TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef";
const ZERO = "0x0000000000000000000000000000000000000000";
const POOL = "0x0000000000000000000000000000000000000999";   // a contract: its buyers aren't one group
const HEAD = 20_000_000;

const addr = (n: number) => `0x${n.toString(16).padStart(40, "0")}`;
const pad = (a: string) => `0x${a.slice(2).padStart(64, "0")}`;
const log = (from: string, to: string, amount: bigint, block: number) => ({
  blockNumber: `0x${block.toString(16)}`,
  topics: [TRANSFER, pad(from), pad(to)],
  data: `0x${amount.toString(16).padStart(64, "0")}`,
});

// A mint to the pool, then the pool sells `each` to `buyers` wallets, one a block: no group forms.
function sold(minted: bigint, buyers: number, each: bigint, base: number) {
  const logs = [log(ZERO, POOL, minted, 19_000_000)];
  for (let i = 0; i < buyers; i++) logs.push(log(POOL, addr(base + i), each, 19_000_001 + i));
  return logs;
}

// [logs the scan sees, totalSupply on chain (null: the read fails)]
const cases = new Map<string, [ReturnType<typeof log>[], bigint | null]>([
  // A dormant launch holder has 900 of the 1,900 supply (a true top 10 of 56.8%): the scan sees only the
  // later mint of 1,000 and its sales, which read as a 20% top 10. Not a verdict: the scan is partial.
  ["0x00000000000000000000000000000000000000c1", [sold(1000n, 50, 20n, 0x1000), 1900n]],
  // 100 dormant holders of 10 (a true top 10 of 9.1%): the scan sees a mint of 100 sold to 10 buyers,
  // which reads as a 100% top 10. Also partial, also not a verdict.
  ["0x00000000000000000000000000000000000000c2", [sold(100n, 10, 10n, 0x2000), 1100n]],
  // The whole history is in the window: the scan adds up to the supply, so the verdict stands.
  ["0x00000000000000000000000000000000000000c3", [sold(1000n, 50, 20n, 0x3000), 1000n]],
  // One dormant unit is enough to make the history partial.
  ["0x00000000000000000000000000000000000000c4", [sold(1000n, 50, 20n, 0x4000), 1001n]],
  // No totalSupply to read (an NFT without one): the mint rule decides, as before.
  ["0x00000000000000000000000000000000000000c5", [sold(1000n, 50, 20n, 0x5000), null]],
]);

globalThis.fetch = (async (_url: string, opts: { body: string }) => {
  const body = JSON.parse(opts.body);
  const reply = (result: unknown) => ({ ok: true, status: 200, json: async () => result });
  if (Array.isArray(body)) // eth_getCode batches: the pool is a contract, the wallets aren't
    return reply(body.map((r: { id: number; params: [string] }) => ({ id: r.id, result: r.params[0] === POOL ? "0x6000" : "0x" })));
  if (body.method === "eth_blockNumber") return reply({ result: `0x${HEAD.toString(16)}` });
  if (body.method === "eth_getLogs") return reply({ result: cases.get(body.params[0].address)?.[0] ?? [] });
  if (body.method === "eth_call") {
    const supply = cases.get(body.params[0].to)?.[1];
    if (supply == null) return reply({ error: { message: "execution reverted" } });
    return reply({ result: `0x${supply.toString(16).padStart(64, "0")}` });
  }
  throw new Error(`unexpected RPC ${body.method}`);
}) as typeof fetch;

test("a later mint doesn't make a partial history a 20% top 10", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000c1");
  assert.equal(v.holdersSkipped, "the scan doesn't add up to the supply");
  assert.equal(v.top10, undefined);
  assert.deepEqual(v.why, []);
});

test("a partial history doesn't fail a token whose true top 10 is 9.1%", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000c2");
  assert.equal(v.holdersSkipped, "the scan doesn't add up to the supply");
  assert.equal(v.top10, undefined);
  assert.deepEqual(v.why, []);
});

test("a scan that adds up to the supply still verdicts", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000c3");
  assert.equal(v.holdersSkipped, undefined);
  assert.equal(v.top10, 0.2);
  assert.equal(v.cluster, 0);
  assert.deepEqual(v.why, []);
});

test("one dormant unit makes the history partial", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000c4");
  assert.equal(v.holdersSkipped, "the scan doesn't add up to the supply");
  assert.equal(v.top10, undefined);
});

test("a supply that can't be read keeps the mint rule", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000c5");
  assert.equal(v.holdersSkipped, undefined);
  assert.equal(v.top10, 0.2);
  assert.deepEqual(v.why, []);
});
