// node discord/src/formattest.ts: non-finite figures
import assert from "node:assert/strict";
import { ago, pct, signed, usd } from "./format.ts";

// unknown, not $NaN / -$NaN / +Infinity% / <t:NaN:R>
for (const n of [NaN, Infinity, -Infinity]) {
  assert.equal(usd(n), "—");
  assert.equal(signed(n), "—");
  assert.equal(pct(n), "—");
  assert.equal(ago(n), "—");
}
// finite figures unchanged
assert.equal(usd(0.000187), "$0.000187");
assert.equal(usd(1234.5), "$1,235");
assert.equal(usd(0), "$0");
assert.equal(signed(-2), "-$2.00");
assert.equal(signed(2), "+$2.00");
assert.equal(pct(1.5), "+1.50%");
assert.equal(pct(-1.5), "-1.50%");
assert.equal(ago(1_700_000_000_000), "<t:1700000000:R>");

console.log("format tests ok");
