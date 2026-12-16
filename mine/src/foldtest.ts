/**
 * Probe results tables (src/fold.ts): csvCell quoting and the spreadsheet-formula guard.
 *   npm run test:fold
 */
import { csvCell } from "./fold.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

check("plain text passes through", csvCell("wing") === "wing");
check("numbers stay numbers, negative included", csvCell(-1.5) === "-1.5" && csvCell(0) === "0");
check("comma, quote and newline are quoted", csvCell("a,b") === '"a,b"' && csvCell('a"b') === '"a""b"' && csvCell("a\nb") === '"a\nb"');
check("a formula cell is marked as text", csvCell("=2+5") === "'=2+5" && csvCell("@SUM(A1)") === "'@SUM(A1)");
check("plus and minus text cells are marked too", csvCell("+2+5") === "'+2+5" && csvCell("-2+5") === "'-2+5");
check("leading blanks do not hide a formula", csvCell("  =2+5") === "'  =2+5");
check("ordinary signed words are untouched", csvCell("delta") === "delta" && csvCell("") === "");

if (failed) {
  console.log(`${failed} check(s) failed`);
  process.exit(1);
}
console.log("fold ok");
