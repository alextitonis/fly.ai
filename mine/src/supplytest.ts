// node --disable-warning=ExperimentalWarning src/supplytest.ts : units() formatting, offline
import assert from "node:assert/strict";
import { units } from "./supply.ts";

assert.equal(units(0n), "0");
assert.equal(units(950_000_000n * 10n ** 18n), "950000000");
assert.equal(units(1_500_000_000_000_000_000n), "1.5");
assert.equal(units(1n), "0.000000000000000001");
// a sub-token shortfall (excluded balances a hair over total, or total a hair over minted)
// is a plain negative number, not a garbled string the text endpoints would cut to "-"
assert.equal(units(-1n), "-0.000000000000000001");
assert.equal(units(-500_000_000_000_000_000n), "-0.5");
assert.equal(units(-1_500_000_000_000_000_000n), "-1.5");
console.log("supplytest OK");
