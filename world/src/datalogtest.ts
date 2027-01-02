/**
 * CSV quoting (datalog.ts toCsv): pure, no network.
 *   node --disable-warning=ExperimentalWarning world/src/datalogtest.ts
 */
import { toCsv } from "./datalog.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

check("an ordinary export is unchanged", toCsv([{ a: 1, b: "x" }]) === "a,b\n1,x\n");
check("a carriage return in a cell is quoted", toCsv([{ a: "x\ry" }]) === 'a\n"x\ry"\n', JSON.stringify(toCsv([{ a: "x\ry" }])));
check("a comma in a column name is quoted in the header",
  toCsv([{ "a,b": 1 }]) === '"a,b"\n1\n', JSON.stringify(toCsv([{ "a,b": 1 }])));

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
