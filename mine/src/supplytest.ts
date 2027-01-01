// node --disable-warning=ExperimentalWarning src/supplytest.ts : excluded-wallet parsing, offline
import assert from "node:assert/strict";
import { excludedWallets } from "./supply.ts";

// the same wallet twice, in two casings, is one excluded balance with its label either way
assert.deepEqual(
  excludedWallets("0x000000000000000000000000000000000000dead, 0x000000000000000000000000000000000000dEaD"),
  [["0x000000000000000000000000000000000000dead", "dead address"]],
);
assert.equal(excludedWallets(undefined).length, 2);
assert.deepEqual(excludedWallets("0x1111111111111111111111111111111111111111"), [["0x1111111111111111111111111111111111111111", "excluded"]]);
console.log("supplytest OK");
