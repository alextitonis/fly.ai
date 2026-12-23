// Fly Boxes keeper (src/boxkeeper.ts): sends the first step the contract would accept, one a tick, nothing otherwise.
//   node --disable-warning=ExperimentalWarning src/boxkeepertest.ts
import assert from "node:assert/strict";
import { createBoxKeeper, STEPS } from "./boxkeeper.ts";
import { keccak_256 } from "@noble/hashes/sha3.js";

const sel = (sig: string) => `0x${Buffer.from(keccak_256(new TextEncoder().encode(sig))).toString("hex").slice(0, 8)}`;
const name = Object.fromEntries(STEPS.map((s) => [sel(s), s]));

function make(accepts: string[], pending = 0n, l1 = 1000n) {
  const sent: string[] = [];
  const k = createBoxKeeper({
    boxes: "0x138d71e2b5f92c12b8e18c0ea7327cc28d6f679d",
    rh: async (method, params: any[]) => {
      if (method === "eth_getBlockByNumber") return { number: "0x1", l1BlockNumber: "0x" + l1.toString(16) };
      assert.equal(method, "eth_call");
      const data = params[0].data;
      if (data === sel("revealBlock()") || data === sel("batchRevealBlock()")) return "0x" + pending.toString(16).padStart(64, "0");
      if (!accepts.includes(name[data])) throw new Error("execution reverted");
      return "0x";
    },
    sender: { address: "0x" + "1".repeat(40), send: async (_to, data) => { sent.push(name[data]); return "0xabc"; } },
    log: () => {},
  });
  return { k, sent };
}

{ const { k, sent } = make([]); assert.equal(await k.tick(), null); assert.deepEqual(sent, []); }                 // nothing due
{ const { k, sent } = make(["closeMinting()"]); assert.equal(await k.tick(), "closeMinting()"); assert.deepEqual(sent, ["closeMinting()"]); }
{ const { k, sent } = make(["commitReveal()", "commitRound2()"]); await k.tick(); assert.deepEqual(sent, ["commitReveal()"]); }   // one a tick
{ const { k, sent } = make(["reveal()", "commitRound2()"]); await k.tick(); assert.deepEqual(sent, ["reveal()"]); }               // reveals first
// 12-12: a commit waiting for its block isn't redone (that pushed the reveal away every minute)
{ const { k, sent } = make(["commitReveal()"], 1003n, 1000n); assert.equal(await k.tick(), null); assert.deepEqual(sent, []); }   // not reached yet
{ const { k, sent } = make(["commitRound2()"], 990n, 1000n); assert.equal(await k.tick(), null); assert.deepEqual(sent, []); }    // revealable
{ const { k, sent } = make(["commitRound2()"], 500n, 1000n); await k.tick(); assert.deepEqual(sent, ["commitRound2()"]); }        // expired: again
console.log("boxkeeper: all checks pass");
