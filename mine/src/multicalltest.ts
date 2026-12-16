// node --disable-warning=ExperimentalWarning src/multicalltest.ts : a failed Multicall3 probe is retried, offline
import assert from "node:assert/strict";
import { multicall } from "./multicall.ts";

const MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11";
const word = (n: number) => n.toString(16).padStart(64, "0");
// aggregate3's answer for one successful call returning the word 1: (bool, bytes)[] with one tuple
const AGGREGATE_ONE = `0x${[32, 1, 32, 1, 64, 32, 1].map(word).join("")}`;
const ONE = `0x${word(1)}`;

let probeDown = true;    // the first eth_getCode never gets an answer
let code = "0x6000";     // Multicall3 is there once the RPC answers
let probes = 0;
const calls: { method: string; to?: string }[] = [];
globalThis.fetch = (async (_u: string, init?: { body?: string }) => {
  const payload = JSON.parse(init?.body ?? "{}");
  calls.push({ method: payload.method, to: payload.params?.[0]?.to?.toLowerCase() });
  if (payload.method === "eth_getCode") {
    probes++;
    if (probeDown) return new Response("", { status: 503 });
    return new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: code }), { status: 200 });
  }
  const result = payload.params[0].to.toLowerCase() === MULTICALL3 ? AGGREGATE_ONE : ONE;
  return new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result }), { status: 200 });
}) as typeof fetch;

const call = [{ to: "0x0000000000000000000000000000000000000001", data: "0x12345678" }];
const mc = multicall("https://rpc.example");

// the probe fails: this batch still goes one call at a time, and gets its answer
assert.deepEqual(await mc.batch(call), [ONE], "a failed probe still answers the batch, call by call");

// the RPC recovers: the next batch probes again and uses Multicall3, instead of staying
// one-at-a-time (the burst the public RPC refuses) for the life of the process
probeDown = false;
calls.length = 0;
assert.deepEqual(await mc.batch(call), [ONE], "the recovered batch answers through Multicall3");
assert.equal(probes, 2, "a failed probe is not remembered: the next batch probes again");
assert.ok(calls.some((c) => c.method === "eth_call" && c.to === MULTICALL3), "the second batch is one aggregate3 call");

// a chain that answers "no code" is remembered: a local chain is probed once, not every batch
code = "0x";
probes = 0;
const local = multicall("https://rpc.example");
assert.deepEqual(await local.batch(call), [ONE]);
assert.deepEqual(await local.batch(call), [ONE]);
assert.equal(probes, 1, "an answered no-code probe is remembered");

console.log("multicall tests pass");
