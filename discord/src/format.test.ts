import assert from "node:assert/strict";
import { test } from "node:test";
import { short } from "./format.ts";

test("an address too short to shorten is shown whole, not doubled", () => {
  assert.equal(short("0x1234"), "0x1234");
  assert.equal(short("0x12345678"), "0x12345678");
  assert.equal(short("0x1234567890abcdef"), "0x1234…cdef");
});
