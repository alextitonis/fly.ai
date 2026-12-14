import assert from "node:assert/strict";
import test from "node:test";
import { holderCheck } from "../src/screen.ts";

const TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef";
const ZERO = "0x0000000000000000000000000000000000000000";
const HEAD = 20_000_000;

const addr = (n: number) => `0x${n.toString(16).padStart(40, "0")}`;
const pad = (a: string) => `0x${a.slice(2).padStart(64, "0")}`;
const log = (from: string, to: string, amount: bigint, block: number) => ({
  blockNumber: `0x${block.toString(16)}`,
  topics: [TRANSFER, pad(from), pad(to)],
  data: `0x${amount.toString(16).padStart(64, "0")}`,
});

// Each holder is funded by its own minter in its own block, so no wallet group forms unless a case asks for one.
function history(holders: { amount: bigint; block?: number }[], base: number) {
  const logs: ReturnType<typeof log>[] = [];
  let block = 19_000_000;
  holders.forEach((h, i) => {
    const funder = addr(base + i * 2), wallet = addr(base + i * 2 + 1);
    logs.push(log(ZERO, funder, h.amount, block++));
    logs.push(log(funder, wallet, h.amount, h.block ?? block++));
  });
  return logs.sort((a, b) => parseInt(a.blockNumber, 16) - parseInt(b.blockNumber, 16));
}

const histories = new Map<string, ReturnType<typeof log>[]>([
  // top 10 hold 500,050 of 1,000,000 (50.005%): over the "at most half" line, but a share floored to 0.01% reads 0.5
  ["0x00000000000000000000000000000000000000b1", history([
    ...Array.from({ length: 10 }, () => ({ amount: 50_005n })),
    ...Array.from({ length: 10 }, () => ({ amount: 49_995n })),
  ], 0x1000)],
  // top 10 hold exactly half: "at most" still passes
  ["0x00000000000000000000000000000000000000b2", history([
    ...Array.from({ length: 20 }, () => ({ amount: 50_000n })),
  ], 0x2000)],
  // three wallets first funded in one block hold 250,089 of 1,000,000 (25.0089%): a bundled cluster just over a quarter
  ["0x00000000000000000000000000000000000000b3", history([
    ...Array.from({ length: 3 }, () => ({ amount: 83_363n, block: 19_500_000 })),
    { amount: 24_998n },
    ...Array.from({ length: 29 }, () => ({ amount: 24_997n })),
  ], 0x3000)],
]);

globalThis.fetch = (async (_url: string, opts: { body: string }) => {
  const body = JSON.parse(opts.body);
  const reply = (result: unknown) => ({ ok: true, status: 200, json: async () => result });
  if (Array.isArray(body)) return reply(body.map((r: { id: number }) => ({ id: r.id, result: "0x" })));
  if (body.method === "eth_blockNumber") return reply({ result: `0x${HEAD.toString(16)}` });
  if (body.method === "eth_getLogs") return reply({ result: histories.get(body.params[0].address) ?? [] });
  throw new Error(`unexpected RPC ${body.method}`);
}) as typeof fetch;

test("a top 10 holding 50.005% fails the at-most-half line", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000b1");
  assert.equal(v.holdersSkipped, undefined);
  assert.equal(v.top10, 0.50005);
  assert.deepEqual(v.why, ["top 10 wallets hold 50.01%"]);
});

test("a top 10 holding exactly half still passes", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000b2");
  assert.equal(v.holdersSkipped, undefined);
  assert.equal(v.top10, 0.5);
  assert.equal(v.cluster, 0);
  assert.deepEqual(v.why, []);
});

test("a grouped cluster holding 25.0089% fails the at-most-a-quarter line", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000b3");
  assert.equal(v.holdersSkipped, undefined);
  assert.equal(v.cluster, 0.250089);
  assert.deepEqual(v.why, ["grouped wallets hold 25.01%"]);
});
