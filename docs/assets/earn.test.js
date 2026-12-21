"use strict";
// node --test docs/assets/earn.test.js
// The unpaid-fee rows are removed by identity, not by the index captured when the row was drawn:
// while a fee payment is in flight the list can shift (an earlier row dismissed), and removing by
// the stale index would drop a different, still-unpaid fee and keep the one just paid.
const test = require("node:test");
const assert = require("node:assert/strict");
const { withoutUnpaid } = require("./earn.js");

const A = { venue: "steakhouse", fee: "10000", at: 1000 };
const B = { venue: "steakhouse", fee: "20000", at: 2000 };
const C = { venue: "steakhouse", fee: "30000", at: 3000 };

test("paying B after A was dismissed mid-payment removes B, not C", () => {
  const afterDismiss = withoutUnpaid([A, B, C], A); // [B, C]; B's captured index was 1
  assert.deepEqual(withoutUnpaid(afterDismiss, B), [C]);
});

test("an entry already gone leaves the list untouched", () => {
  assert.deepEqual(withoutUnpaid([B, C], A), [B, C]);
});

test("same venue and fee are told apart by when they were recorded, one copy only", () => {
  const B2 = { venue: "steakhouse", fee: "20000", at: 2500 };
  assert.deepEqual(withoutUnpaid([B, B2], B2), [B]);
  assert.deepEqual(withoutUnpaid([B, { ...B }], B), [B]);
});

test("the input list is not mutated", () => {
  const list = [A, B];
  withoutUnpaid(list, A);
  assert.deepEqual(list, [A, B]);
});
