import assert from "node:assert/strict";
import test from "node:test";
import { holderCheck } from "../src/screen.ts";

const TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef";
const ZERO = "0x0000000000000000000000000000000000000000";
const OWNER = "0x00000000000000000000000000000000000000a1";
const OLD = "0x00000000000000000000000000000000000000a2";
const BUYER = "0x00000000000000000000000000000000000000a3";
const HEAD = 20_000_000;

const pad = (a: string) => `0x${a.slice(2).padStart(64, "0")}`;
const log = (from: string, to: string, amount: bigint, block: number) => ({
  blockNumber: `0x${block.toString(16)}`,
  topics: [TRANSFER, pad(from), pad(to)],
  data: `0x${amount.toString(16).padStart(64, "0")}`,
});

const histories = new Map<string, ReturnType<typeof log>[]>([
  ["0x00000000000000000000000000000000000000b1", [log(ZERO, OWNER, 1000n, 19_000_000), log(OLD, BUYER, 500n, 19_100_000)]],
  ["0x00000000000000000000000000000000000000b2", [log(ZERO, OWNER, 1000n, 19_000_000), log(OWNER, BUYER, 400n, 19_100_000)]],
]);

globalThis.fetch = (async (_url: string, opts: { body: string }) => {
  const body = JSON.parse(opts.body);
  const reply = (result: unknown) => ({ ok: true, status: 200, json: async () => result });
  if (Array.isArray(body)) return reply(body.map((r: { id: number }) => ({ id: r.id, result: "0x" })));
  if (body.method === "eth_blockNumber") return reply({ result: `0x${HEAD.toString(16)}` });
  if (body.method === "eth_getLogs") return reply({ result: histories.get(body.params[0].address) ?? [] });
  throw new Error(`unexpected RPC ${body.method}`);
}) as typeof fetch;

test("a later mint in the scan window is not the token's whole history", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000b1");
  assert.equal(v.top10, undefined);
  assert.equal(v.cluster, undefined);
  assert.ok(v.holdersSkipped);
});

test("a history that starts at the mint still gives holder shares", async () => {
  const v = await holderCheck("0x00000000000000000000000000000000000000b2");
  assert.equal(v.holdersSkipped, undefined);
  assert.equal(v.holders, 2);
  assert.equal(v.top10, 1);
});
