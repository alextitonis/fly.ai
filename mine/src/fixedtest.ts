// node --disable-warning=ExperimentalWarning src/fixedtest.ts : jobFixed Q16 encoding, offline
import assert from "node:assert/strict";
import { jobFixed } from "./fixed.ts";

const params = { channel: "LPLC2" as const, side: "L" as const, amount: 0.8, gain: 3, tonic: 0.14, seed: 1, steps: 500, warm: 250 };
assert.deepEqual(jobFixed(params), { gain: 12288, tonic: 9175, inject: 52429 });
// the exact i32 floor is encodable and stays
assert.equal(jobFixed({ ...params, tonic: -32768 }).tonic, -2147483648);
// past the Q16 i32 range, | 0 used to wrap silently: 32768 -> -2147483648, 65536 -> 0, NaN/Infinity -> 0
for (const tonic of [32768, 65536, NaN, Infinity, -Infinity]) {
  assert.throws(() => jobFixed({ ...params, tonic }), /tonic .* out of range/);
}
for (const amount of [32768, -32769, NaN, Infinity]) {
  assert.throws(() => jobFixed({ ...params, amount }), /amount .* out of range/);
}
// an undriven control encodes no inject, so its amount is not checked (probe.ts passes amount: 0)
assert.equal(jobFixed({ ...params, channel: "none", amount: NaN }).inject, 0);
// gain keeps its existing check
assert.throws(() => jobFixed({ ...params, gain: NaN }), /gain NaN out of range/);
console.log("fixedtest OK");
