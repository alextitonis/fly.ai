import assert from "node:assert/strict";
import test from "node:test";
import { Turns } from "../src/radio/turns.ts";

test("a chunk belongs to the speaker whose turn it was simulated in", () => {
  const turns = new Turns([2.5, 4.0]);
  const heard = Array.from({ length: 70 }, () => turns.advance(0.1));
  assert.equal(heard.indexOf(1), 25);
  assert.equal(heard.slice(25).indexOf(0), 40);
  assert.equal(heard[69], 0);
});
