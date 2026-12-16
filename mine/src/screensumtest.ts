/**
 * Screen sums (src/screensum.ts): pure, no database.
 *   node --disable-warning=ExperimentalWarning src/screensumtest.ts
 */
import { screenKey } from "./screensum.ts";
import type { TaskParams } from "./runner.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

// the same job, its fields in the order a sender happened to write them
const a = JSON.parse('{"channel":"LC4","side":"L","amount":0.4,"gain":3,"tonic":0.14,"seed":1,"steps":750,"warm":250}') as TaskParams;
const b = JSON.parse('{"warm":250,"steps":750,"seed":2,"tonic":0.14,"gain":3,"amount":0.4,"side":"L","channel":"LC4"}') as TaskParams;
check("same job, shuffled fields, different seed: one key", screenKey(a).key === screenKey(b).key, `${screenKey(a).key} vs ${screenKey(b).key}`);
check("a different amount is a different key", screenKey(a).key !== screenKey({ ...a, amount: 0.8 }).key);
check("params come back without the seed", !("seed" in screenKey(a).params) && screenKey(a).params.steps === 750);

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
