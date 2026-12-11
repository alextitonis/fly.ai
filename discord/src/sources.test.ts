// historyOf's 30-day change, on daily closes with a long quiet gap: a close far older than the
// 30-day mark is not a 30-day baseline.
//   node src/sources.test.ts
import assert from "node:assert";
import { historyOf } from "./sources.ts";

const DAY = 86_400_000, now = Date.UTC(2026, 11, 11);
const row = (daysAgo: number, close: number) => [(now - daysAgo * DAY) / 1000, 0, 0, 0, close, 0];

// traded 90 days ago and today, nothing between: no 30-day change to report, not "+100% in 30 days"
assert.equal(historyOf([row(90, 1), row(0, 2)], now)?.change30d, null);
// a close on the mark, or a quiet week around it, is the baseline
assert.equal(historyOf([row(30, 1), row(0, 2)], now)?.change30d, 1);
assert.equal(historyOf([row(37, 1), row(0, 2)], now)?.change30d, 1);
assert.equal(historyOf([row(38, 1), row(0, 2)], now)?.change30d, null);
// younger than 30 days: still nothing to compare
assert.equal(historyOf([row(10, 1), row(0, 2)], now)?.change30d, null);

console.log("all passed");
