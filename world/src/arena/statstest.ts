/**
 * Potion rules in breakdown/statsOf (stats.ts): pure, no network.
 *   node --disable-warning=ExperimentalWarning world/src/arena/statstest.ts
 */
import { statsOf, type PotionId, type Traits } from "./stats.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

const t: Traits = { rarity: 0, pose: 13, colorway: 0, background: 3, gear: 0, extra: 0 };
check("a legal potion list still counts once each", statsOf(t, ["preworkout", "hopium"]).pow === statsOf(t).pow + 4);
for (const [name, potions] of [
  ["the same potion twice", ["preworkout", "preworkout"]],
  ["three potions", ["preworkout", "bubblewrap", "copium"]],
  ["an unknown potion", ["moonshine"]],
] as [string, string[]][]) {
  let refused = false;
  try { statsOf(t, potions as PotionId[]); } catch { refused = true; }
  check(`${name} is refused, not stacked`, refused);
}

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
