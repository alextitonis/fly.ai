// node --test scripts/format-compact.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

// mine/web/format.ts imports ./i18n.ts, whose top level loads the site's strings and
// translates the page; stub the page so the pure formatter can be imported in Node.
globalThis.document = {
  querySelector: () => null,
  querySelectorAll: () => [],
  getElementById: () => null,
  documentElement: { classList: { remove() {} } },
};
const { compact } = await import("../mine/web/format.ts");

test("amounts that would round to 1,000 of a unit promote to the next unit", () => {
  assert.equal(compact(999_999), "1M");
  assert.equal(compact(999_950), "1M");
  assert.equal(compact(-999_999), "-1M");
  assert.equal(compact(999_999_999), "1B");
});

test("amounts below the rounding boundary keep their unit", () => {
  assert.equal(compact(999_499), "999K");
  assert.equal(compact(12_345), "12.3K");
  assert.equal(compact(2_500_000), "2.5M");
});

test("small and non-finite amounts are unchanged", () => {
  assert.equal(compact(12.5), "12.5");
  assert.equal(compact(2_000), "2,000");
  assert.equal(compact(Number.NaN), "–");
});
