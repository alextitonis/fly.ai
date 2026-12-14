import { test } from "node:test";
import assert from "node:assert/strict";
import { Chain } from "../src/helper.js";

function chainWithReceipt(status: string): Chain {
  const chain = new Chain({ rpc: "http://127.0.0.1:9" } as any);
  (chain as any).wallet = { writeContract: async () => "0xabc", chain: undefined };
  (chain as any).account = {};
  (chain as any).pub = {
    simulateContract: async () => ({ request: {} }),
    waitForTransactionReceipt: async () => ({ status }),
  };
  return chain;
}

test("ownerCall does not report a reverted withdraw as done", async () => {
  const chain = chainWithReceipt("reverted");
  await assert.rejects(chain.ownerCall("0x0000000000000000000000000000000000000001" as any, "withdraw", ["0x0000000000000000000000000000000000000002"]), /reverted/);
});

test("ownerCall returns the hash when the withdraw lands", async () => {
  const chain = chainWithReceipt("success");
  assert.equal(await chain.ownerCall("0x0000000000000000000000000000000000000001" as any, "withdraw", ["0x0000000000000000000000000000000000000002"]), "0xabc");
});
