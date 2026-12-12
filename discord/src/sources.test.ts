import assert from "node:assert/strict";
import { historyOf } from "./sources.ts";

const now = Date.UTC(2026, 11, 12);
const row = (daysAgo: number, close: number): number[] => [now / 1000 - daysAgo * 86_400, close, close, close, close, 100];

assert.equal(historyOf([row(31, 1), row(0, 2)], now)?.change30d, 1);
assert.equal(historyOf([row(36, 1), row(6, 2)], now)?.change30d, 1);
assert.equal(historyOf([row(180, 1), row(0, 2)], now)?.change30d, null);
assert.equal(historyOf([row(120, 1), row(90, 2)], now)?.change30d, null);
