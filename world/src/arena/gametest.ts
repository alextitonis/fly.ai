/**
 * Prize split range (game.ts prizes): pure, no network.
 *   node --disable-warning=ExperimentalWarning world/src/arena/gametest.ts
 */
import { prizes } from "./game.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

const ok = prizes(1_000_003n, 250, 3);
check("a real pot still splits fee + prizes = pot",
  ok.fee + ok.prizes.reduce((s, x) => s + x, 0n) === 1_000_003n && ok.prizes.every((x) => x >= 0n));
for (const [name, pot, fee] of [["a fractional fee", 1000n, 2.5], ["a fee over 100%", 1000n, 10_001],
  ["a negative fee", 1000n, -1], ["a negative pot", -1000n, 250]] as [string, bigint, number][]) {
  let refused = false;
  try { prizes(pot, fee, 3); } catch { refused = true; }
  check(`${name} is refused, not paid out`, refused);
}

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
