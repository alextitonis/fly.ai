// node test-sign-day-date.js: signDay refuses a day that does not exist (2026-02-31)
import assert from "node:assert/strict";
import { generateKey, signDay } from "./index.js";

const { secretKey } = generateKey("11".repeat(32));
for (const day of ["2026-02-31", "2026-13-01", "2026-00-10", "2025-02-29", "2026-04-31"])
  assert.throws(() => signDay({ agentId: 1, day, lines: [], secretKey }), /day is YYYY-MM-DD/, day);
// controls: real days, including a leap day, still sign
for (const day of ["2026-02-28", "2024-02-29", "2026-12-16"])
  assert.equal(signDay({ agentId: 1, day, lines: [], secretKey }).day, day);
console.log("sign-day-date ok");
