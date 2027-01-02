// node discord/src/sourcestest.ts: price history from malformed rows
import assert from "node:assert/strict";
import { historyOf } from "./sources.ts";

const now = Date.UTC(2027, 0, 2), day = 86_400;
const rows = Array.from({ length: 40 }, (_, i) => [now / 1000 - (39 - i) * day, 1, 1, 1, 2, 700]);

// one garbled volume: the week still sums the readable days instead of going NaN
const garbled = rows.map((r) => [...r]);
garbled[38]![5] = NaN;
const h = historyOf(garbled, now)!;
assert.ok(Number.isFinite(h.vol7), `vol7 finite, got ${h.vol7}`);
assert.equal(h.peak, 2);

// a row with no timestamp is not the period high, however big its close
const timeless = [...rows.map((r) => [...r]), [NaN, 1, 1, 1, 999, 700]];
assert.equal(historyOf(timeless, now)!.peak, 2);

// well-formed history unchanged
const clean = historyOf(rows, now)!;
assert.equal(clean.vol7, 700);
assert.equal(clean.fromPeak, 0);

console.log("sources tests ok");
