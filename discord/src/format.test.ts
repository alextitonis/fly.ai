// Run: node src/format.test.ts
import assert from "node:assert/strict";
import { compactUsd } from "./format.ts";

// A figure that rounds up into the next unit is written in that unit, never $1000k or $1000.
assert.equal(compactUsd(999_999), "$1.0M");
assert.equal(compactUsd(999_500), "$1.0M");
assert.equal(compactUsd(999.6), "$1k");
// Just below the spill, and the ordinary shapes, are unchanged.
assert.equal(compactUsd(999_499), "$999k");
assert.equal(compactUsd(999.4), "$999");
assert.equal(compactUsd(1_200_000), "$1.2M");
assert.equal(compactUsd(48_000), "$48k");
assert.equal(compactUsd(950), "$950");
assert.equal(compactUsd(0), "$0");

console.log("format.test.ts: all passed");
