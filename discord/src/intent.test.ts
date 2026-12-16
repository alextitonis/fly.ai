import assert from "node:assert/strict";
import { test } from "node:test";
import { intentOf } from "./intent.ts";

test("a price question naming $fly.ai is the price command, like $FLYAI", () => {
  assert.deepEqual(intentOf("what is the price of $fly.ai"), { command: "price", args: [] });
  assert.deepEqual(intentOf("how much is $fly.ai?"), { command: "price", args: [] });
  assert.deepEqual(intentOf("price of $FLYAI"), { command: "price", args: [] });
});

test("a price question naming another ticker still stays quiet", () => {
  assert.equal(intentOf("price of $doge"), null);
  assert.equal(intentOf("price of $fly.ai2"), null);
  assert.equal(intentOf("price of $fly"), null);
});
