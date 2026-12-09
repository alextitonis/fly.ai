// A Transfer-topic log with fewer than 2 topics (an odd / non-conforming
// log) must not kill the whole holder read: the balance loop below already
// skips such logs ("ERC-721 style or odd logs"), but the mint check above it
// read topics[1] unguarded, so one odd log failed the screen for the token
// (and, through screen(), the whole verdict) instead of being skipped.
// Run: node --test src/screen.test.ts (Node >= 22, type stripping).
import { describe, it } from "node:test";
import assert from "node:assert/strict";

const TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef";
const ZERO_TOPIC = "0x0000000000000000000000000000000000000000000000000000000000000000";
const HOLDER = "0x0000000000000000000000001111111111111111111111111111111111111111";

const oddLog = { blockNumber: "0x2000001", topics: [TRANSFER], data: "0x" };
const mintLog = {
  blockNumber: "0x2000002",
  topics: [TRANSFER, ZERO_TOPIC, HOLDER],
  data: "0x0000000000000000000000000000000000000000000000000000000000000064",
};

function stubFetch(logs: unknown[]): void {
  globalThis.fetch = (async (_url: unknown, opts: any) => {
    const body = JSON.parse(opts?.body ?? "{}");
    let payload: unknown;
    if (body.method === "eth_blockNumber") payload = { jsonrpc: "2.0", id: 1, result: "0x2000000" };
    else if (body.method === "eth_getLogs") payload = { jsonrpc: "2.0", id: 1, result: logs };
    else if (Array.isArray(body)) payload = body.map((b: any) => ({ jsonrpc: "2.0", id: b.id, result: "0x" }));
    else payload = { jsonrpc: "2.0", id: 1, result: "0x" };
    return { ok: true, status: 200, json: async () => payload } as any;
  }) as any;
}

describe("holderCheck with a short-topic log", () => {
  it("skips a one-topic Transfer log instead of failing the read", async () => {
    stubFetch([oddLog, mintLog]);
    const { holderCheck } = await import("./screen.ts");
    const v = await holderCheck("0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
    assert.equal(v.holdersSkipped, undefined);
    assert.equal(v.holders, 1);
  });

  it("still reads the same holders without the odd log", async () => {
    stubFetch([mintLog]);
    const { holderCheck } = await import("./screen.ts");
    const v = await holderCheck("0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb");
    assert.equal(v.holdersSkipped, undefined);
    assert.equal(v.holders, 1);
  });
});
