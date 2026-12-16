import assert from "node:assert/strict";
import test from "node:test";
import { exactTarget } from "./research.ts";
import { intentOf } from "./intent.ts";

const ADDR = "0x" + "ab".repeat(20);          // a 40-hex contract address
const TX = "0x" + "ab".repeat(32);            // a 64-hex transaction hash

test("a transaction hash is not read as its first 40 hex chars", () => {
  assert.equal(exactTarget(`check ${TX}`), null);
  assert.equal(intentOf(`scan ${TX}`), null);
});

test("a plain contract address still resolves", () => {
  assert.deepEqual(exactTarget(`check ${ADDR}`), { kind: "token", value: ADDR });
  assert.deepEqual(intentOf(`scan ${ADDR}`), { command: "scan", args: [ADDR] });
});
