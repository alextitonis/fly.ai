/**
 * burnCall range (src/burns.ts): pure, no network.
 *   npm run test:burns
 */
import { burnCall, BURN_SELECTOR } from "./burns.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

check("zero and a real amount encode as one word",
  burnCall(0n) === `${BURN_SELECTOR}${"0".repeat(64)}` &&
  burnCall(10n ** 18n) === `${BURN_SELECTOR}${(10n ** 18n).toString(16).padStart(64, "0")}`);
for (const [name, wei] of [["negative", -1n], ["overflowing", 2n ** 256n]] as const) {
  let refused = false;
  try { burnCall(wei); } catch { refused = true; }
  check(`a ${name} amount is refused, not encoded`, refused);
}

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
