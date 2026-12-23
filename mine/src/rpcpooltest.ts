// node --disable-warning=ExperimentalWarning src/rpcpooltest.ts : which RPC a call tries first (2026-11-02), offline
import assert from "node:assert/strict";

process.env.QUICKNODE_RPC = "https://qn.example/secretkey/";
const { postRpc } = await import("./rpcpool.ts");
const PUBLIC = "https://rpc.mainnet.chain.robinhood.com";
const QN = process.env.QUICKNODE_RPC;

const seen: string[] = [];
let down = new Set<string>();
let batchLimited = new Set<string>();   // answers a batch with rate-limit errors instead of results
let batchPartial = false;               // ...or with one result and one rate-limit error
globalThis.fetch = (async (u: string, init?: { body?: string }) => {
  seen.push(u);
  if (down.has(u)) return new Response("", { status: 503 });
  const payload = JSON.parse(init?.body ?? "{}");
  if (Array.isArray(payload)) {
    const limited = (id: number) => ({ jsonrpc: "2.0", id, error: { code: -32007, message: "15/second request limit reached" } });
    const body = batchLimited.has(u)
      ? payload.map((p: any, j: number) => (batchPartial && j === 0 ? { jsonrpc: "2.0", id: p.id, result: "0x" } : limited(p.id)))
      : payload.map((p: any) => ({ jsonrpc: "2.0", id: p.id, result: "0x" }));
    return new Response(JSON.stringify(body), { status: 200 });
  }
  return new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: "0x1" }), { status: 200 });
}) as typeof fetch;
const ask = (method: string, url = PUBLIC) => postRpc(url, { jsonrpc: "2.0", id: 1, method, params: [] });
const askBatch = () => postRpc(PUBLIC, [0, 1].map((j) => ({ jsonrpc: "2.0", id: j, method: "eth_getCode", params: ["0x0000000000000000000000000000000000000000", "latest"] })));

await ask("eth_call");
assert.deepEqual(seen, [PUBLIC], "a routine read goes to the public RPC");

seen.length = 0;
await ask("eth_sendRawTransaction");
assert.deepEqual(seen, [QN], "a transaction goes to QuickNode first");

seen.length = 0;
down = new Set([PUBLIC]);
await ask("eth_call");
assert.deepEqual(seen, [PUBLIC, QN], "QuickNode is the read's backup");

seen.length = 0;
down = new Set([QN]);
await ask("eth_sendRawTransaction");
assert.deepEqual(seen, [QN, PUBLIC], "a send still goes out when QuickNode is down");

seen.length = 0;
down = new Set();
await ask("eth_call", "https://mainnet.base.org");
assert.deepEqual(seen, ["https://mainnet.base.org"], "another chain never touches QuickNode");

seen.length = 0;
down = new Set(["https://mainnet.base.org", "https://base-rpc.publicnode.com", "https://base.drpc.org"]);
await assert.rejects(ask("eth_call", "https://mainnet.base.org"), (e: Error) => !e.message.includes("secretkey"));
assert.ok(!seen.includes(QN));

// a batch answered with rate-limit errors is rate-limited too: the next RPC gets the batch
seen.length = 0;
down = new Set();
batchLimited = new Set([PUBLIC]);
const batch = await askBatch();
assert.deepEqual(seen, [PUBLIC, QN], "a rate-limited batch fails over like a single call");
assert.ok(Array.isArray(batch) && batch.every((x: any) => x.result === "0x"), "the backup's batch answers come back");

// one real answer in the batch: it is the chain's answer, not retried elsewhere
seen.length = 0;
batchPartial = true;
const partial = await askBatch();
assert.deepEqual(seen, [PUBLIC], "a partly answered batch is not retried");
assert.equal(partial[0].result, "0x");
assert.equal(partial[1].error.code, -32007);

console.log("rpcpool tests pass");
