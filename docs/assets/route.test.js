// The pre-sign check in route.js: a Permit2 approval is only for the token being paid.
// Run: node --test docs/assets/route.test.js
"use strict";
const { test } = require("node:test");
const assert = require("node:assert");
const route = require("./route.js");

const word = (a) => a.replace(/^0x/, "").toLowerCase().padStart(64, "0");
const num = (n) => BigInt(n).toString(16).padStart(64, "0");
// Permit2 approve(token, spender, amount, expiration)
const permit2 = (token) => ({
  to: route.PERMIT2, value: "0x0",
  data: "0x87517c45" + word(token) + word(route.UR) + num(100) + num(1893456000),
});
const plan = { sym: "USDG", amount: 100n };

test("a Permit2 approval for another token is refused", () => {
  assert.throws(() => route.check([permit2(route.tokens.WETH)], plan), /unexpected Permit2 approval/);
});

test("a Permit2 approval for the token being paid is accepted", () => {
  assert.deepStrictEqual(route.check([permit2(route.tokens.USDG)], plan).length, 1);
});

test("paying ETH needs no Permit2 approval at all", () => {
  assert.throws(() => route.check([permit2(route.tokens.ETH)], { sym: "ETH", amount: 100n }),
    /unexpected Permit2 approval/);
});
