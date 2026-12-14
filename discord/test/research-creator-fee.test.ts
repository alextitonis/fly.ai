import { test } from "node:test";
import assert from "node:assert/strict";
import { readCollection } from "../src/research.ts";

test("the creator fee counts when it is paid to a payout wallet, not the owner", async () => {
  const realFetch = globalThis.fetch;
  globalThis.fetch = (async (url: string) => {
    if (String(url).endsWith("/stats")) return { ok: true, json: async () => ({ total: {}, intervals: [] }) };
    return { ok: true, json: async () => ({
      collection: "foo", name: "Foo", owner: "0xOwner",
      contracts: [{ chain: "ethereum", address: "0xContract" }],
      fees: [
        { required: true, fee: 12.5, recipient: "0xPayoutWallet" },
        { required: false, fee: 2.5, recipient: "0xOpenSea" },
      ],
    }) };
  }) as typeof fetch;
  try {
    const nft = await readCollection("foo");
    assert.equal(nft?.feePct, 12.5);
  } finally {
    globalThis.fetch = realFetch;
  }
});
