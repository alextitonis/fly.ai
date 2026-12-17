/** Stakes payout signer (src/stakes-sign.ts): pure, no chain. npm run test:stakessign */
import { makeStakeSigner } from "./stakes-sign.ts";
let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };
const CONTRACT = "0x0000000000000000000000000000000000000001";
const KEY = "11".repeat(32);
const signer = makeStakeSigner(KEY, CONTRACT);
check("a 32-byte hex key signs", /^0x[0-9a-f]{130}$/.test(signer.sign("1", CONTRACT, 100n, false)));
check("0x-prefixed key is the same signer", makeStakeSigner("0x" + KEY, CONTRACT).address === signer.address);
for (const bad of [KEY + "f", "zz" + KEY.slice(2), "0X" + KEY, KEY.slice(0, 63)])
  check(`refuses ${JSON.stringify(bad.slice(0, 8))}… (len ${bad.length})`, (() => { try { makeStakeSigner(bad, CONTRACT); return false; } catch { return true; } })());
if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
