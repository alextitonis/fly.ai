// A transaction hash is 0x + 64 hex digits; its first 40 are not a contract
// address. Reading them as one researches a token nobody named.
import { test } from "node:test";
import assert from "node:assert/strict";
import { exactTarget } from "../src/research.ts";
import { intentOf } from "../src/intent.ts";

const CA = "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C";
const TX = "0x" + "ab".repeat(32);   // 64 hex digits

test("a contract address is a token target, a tx hash is not", () => {
  assert.deepEqual(exactTarget(`check ${CA}`), { kind: "token", value: CA });
  assert.equal(exactTarget(`check ${TX}`), null);
  assert.equal(exactTarget(`check ${CA}ff`), null);   // 42 hex digits: not this contract either
});

test("scan takes a contract, not the head of a tx hash", () => {
  assert.deepEqual(intentOf(`scan ${CA}`), { command: "scan", args: [CA] });
  assert.notEqual(intentOf(`scan ${TX}`)?.command, "scan");
});
