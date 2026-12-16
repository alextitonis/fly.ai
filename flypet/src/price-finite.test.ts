// npm test: a non-finite or future price sample is not a price move (mood.ts readPrice)
import assert from "node:assert/strict";
import { readPrice } from "./mood.ts";

const H = 3_600_000;
// a glitched feed price (JSON 1e999 parses to Infinity) neither reacts nor is stored
assert.deepEqual(readPrice([{ at: 0, usd: 1 }], Infinity, H), { samples: [{ at: 0, usd: 1 }], reaction: null });
assert.deepEqual(readPrice([], NaN, 0), { samples: [], reaction: null });
// a stored non-finite sample does not become the hour-ago comparison ("NaN% this hour")
assert.equal(readPrice([{ at: 0, usd: NaN }], 1, H).reaction, null);
assert.deepEqual(readPrice([{ at: 0, usd: Infinity }], 1, H).samples, [{ at: H, usd: 1 }]);
// a future-dated sample (clock set back) is dropped instead of sitting in the window
assert.deepEqual(readPrice([{ at: 10 * H, usd: 1 }], 1.04, H).samples, [{ at: H, usd: 1.04 }]);
// controls: the ordinary hour move still reacts exactly as before
const p = readPrice([{ at: 0, usd: 1 }], 1.04, H);
assert.equal(p.reaction?.mood, "happy");
assert.equal(p.reaction?.text, "$FLYAI +4.0% this hour");
assert.equal(readPrice([{ at: 0, usd: 1 }], 1.01, H).reaction, null);
// a subnormal hour-ago sample: finite and > 0, but the computed move overflows
assert.equal(readPrice([{ at: 0, usd: 5e-324 }], 1, H).reaction, null);
console.log("price-finite ok");
