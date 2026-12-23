// node --disable-warning=ExperimentalWarning src/screensumtest.ts : screenRates windows, offline
import assert from "node:assert/strict";
import { screenRates } from "./screensum.ts";

const params = { channel: "none" as const, side: "L" as const, amount: 0, gain: 3, tonic: 0.14, steps: 500, warm: 250 };
const result = { hash: "", spikes: 30, base: [10], stim: [20] };
assert.deepEqual(screenRates(params, result, [2], 0.02), { base: [1], stim: [2] });
// warm 0 (orders allowed it before warm had a floor of 1, so older stored jobs may carry it): no base window, so a
// base rate of 0, not 0/0 = NaN folded into the screen sums and spread
assert.deepEqual(screenRates({ ...params, warm: 0 }, { ...result, base: [0] }, [2], 0.02), { base: [0], stim: [1] });
// and a drive that never starts (warm = steps) has a stim rate of 0 the same way
assert.deepEqual(screenRates({ ...params, warm: 500 }, { ...result, stim: [0] }, [2], 0.02), { base: [0.5], stim: [0] });
console.log("screensumtest OK");
