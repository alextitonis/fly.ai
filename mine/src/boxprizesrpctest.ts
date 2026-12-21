import test from "node:test";
import assert from "node:assert/strict";
import { createBoxPrizes } from "./boxprizes.ts";

const PRIZE = `0x${"aa".repeat(20)}`;
const WINNER = `0x${"bb".repeat(20)}`;
const COL = `0x${"cc".repeat(20)}`;
const pad = (a: string) => `0x${a.slice(2).padStart(64, "0")}`;

function fakePg(initial: any) {
  const row = { ...initial };
  const pg: any = {
    all: async (sql: string) => (sql.includes("'pending'") && row.status === "pending" ? [row] : []),
    one: async () => undefined,
    run: async (sql: string, ...args: any[]) => {
      if (sql.includes("'failed'")) { row.status = "failed"; row.error = args[0]; return 1; }
      if (sql.includes("'sending'")) { if (row.status !== "pending") return 0; row.status = "sending"; return 1; }
      if (sql.includes("'sent'")) { row.status = "sent"; row.tx = args[0]; row.error = null; return 1; }
      return 0;
    },
    tx: async (fn: any) => fn(pg),
  };
  return { pg, row };
}

test("transient ownerOf RPC error keeps ERC-721 prize pending and delivers on retry", async () => {
  const { pg, row } = fakePg({
    id: 1, tier: 1, kind: "nft", chain: "ethereum", collection: COL, token_id: "42",
    label: "Prize #42", box_id: 7, recipient: WINNER, status: "pending", tx: null, error: null,
  });
  let ownerCalls = 0, sentTxs = 0;
  const bp = createBoxPrizes({
    pg, send: () => {}, readJson: async () => ({}), isAdmin: () => false,
    boxes: `0x${"11".repeat(20)}`, fromBlock: 0, rh: async () => "0x0",
    chains: {
      ethereum: async (m: string, p: any[]) => {
        if (m === "eth_getCode") return "0x";
        if (p[0].data.startsWith("0x01ffc9a7")) return `0x${"0".repeat(64)}`; // ERC-721
        if (++ownerCalls === 1) throw new Error("RPC timeout");
        return pad(PRIZE);
      },
    },
    senders: { ethereum: { address: PRIZE, send: async () => { sentTxs++; return `0x${"99".repeat(32)}`; } } },
  });

  assert.equal(await bp.deliver(), 0);
  assert.equal(row.status, "pending");
  assert.equal(await bp.deliver(), 1);
  assert.equal(row.status, "sent");
  assert.equal(sentTxs, 1);
});

test("transient eth_getCode RPC error skips item instead of failing open to send to a contract", async () => {
  const { pg, row } = fakePg({
    id: 2, tier: 1, kind: "nft", chain: "ethereum", collection: COL, token_id: "43",
    label: "Prize #43", box_id: 8, recipient: WINNER, status: "pending", tx: null, error: null,
  });
  let sentTxs = 0;
  const bp = createBoxPrizes({
    pg, send: () => {}, readJson: async () => ({}), isAdmin: () => false,
    boxes: `0x${"11".repeat(20)}`, fromBlock: 0, rh: async () => "0x0",
    chains: {
      ethereum: async (m: string, p: any[]) => {
        if (m === "eth_getCode") throw new Error("RPC 503");
        if (p[0].data.startsWith("0x01ffc9a7")) return `0x${"0".repeat(64)}`;
        return pad(PRIZE);
      },
    },
    senders: { ethereum: { address: PRIZE, send: async () => { sentTxs++; return `0x${"88".repeat(32)}`; } } },
  });

  assert.equal(await bp.deliver(), 0);
  assert.equal(sentTxs, 0);
  assert.equal(row.status, "pending");
});
