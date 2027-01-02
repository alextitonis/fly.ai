/**
 * Amount formatting (util.ts fmt): pure, no network.
 *   node --disable-warning=ExperimentalWarning world/src/utiltest.ts
 */
import { fmt } from "./util.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

check("a real amount still formats", fmt("12345.678") === (12345.678).toLocaleString(undefined, { maximumFractionDigits: 2 }));
for (const bad of ["NaN", "Infinity", "-Infinity", "junk"]) {
  check(`fmt(${JSON.stringify(bad)}) is a dash, not a figure`, fmt(bad) === "\u2014", fmt(bad));
}

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
