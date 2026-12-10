// GeckoTerminal omits days a pool did not trade, so history windows must be
// measured on the calendar, not by counting rows: 31 sparse rows can span
// months, and calling that "30 days" misstates the move and the volume.
import { test } from "node:test";
import assert from "node:assert/strict";
import { historyOf } from "../src/sources.ts";

const DAY_S = 86_400;
const row = (daysAgo: number, close: number, vol: number) =>
  [(1_800_000_000 - daysAgo * DAY_S), 0, 0, 0, close, vol];

test("sparse daily rows are windowed by date, not by row count", () => {
  // One traded day 90 days ago, then daily for the last 30 days.
  const rows = [row(90, 1, 9_000)];
  for (let d = 30; d >= 0; d--) rows.push(row(d, d === 30 ? 2 : 4, d < 7 ? 700 : 300));
  const h = historyOf(rows, 1_800_000_000_000)!;
  assert.equal(h.days, 91);                       // calendar span, not 32 rows
  assert.equal(h.change30d, 1);                   // 4 vs the close 30 days ago (2), not vs 90 days ago (1)
  assert.equal(h.vol7, 700);                      // last 7 calendar days
  assert.equal(h.volBefore, (24 * 300) / 30);     // the 30 days before, quiet days count as 0
});

test("a pool younger than 30 days has no 30-day change, however many rows", () => {
  const rows = [];
  for (let d = 20; d >= 0; d--) rows.push(row(d, 2, 100));
  const h = historyOf(rows, 1_800_000_000_000)!;
  assert.equal(h.change30d, null);
  assert.equal(h.volBefore, null);
});

test("a close far older than 30 days is not a 30-day change", () => {
  // Traded 90 days ago, then only in the last week: no row near day -30,
  // so there is no 30-day change to report, not a 90-day move relabelled.
  const rows = [row(90, 1, 100)];
  for (let d = 6; d >= 0; d--) rows.push(row(d, 4, 100));
  const h = historyOf(rows, 1_800_000_000_000)!;
  assert.equal(h.change30d, null);
});
