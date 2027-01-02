/**
 * jobFixed range checks (src/fixed.ts): pure, no model.
 *   npm run test:fixed
 */
import { jobFixed } from "./fixed.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
const job = (over: object) => ({ channel: "LC4", side: "R", amount: 0.8, gain: 3, tonic: 0.14,
  seed: 1, steps: 10, warm: 5, ...over }) as any;

const ok = jobFixed(job({}));
check("a real job converts as before", ok.gain === 12288 && ok.tonic === Math.round(0.14 * 65536) &&
  ok.inject === Math.round(0.8 * 65536), JSON.stringify(ok));
for (const [name, over] of [["a NaN tonic", { tonic: NaN }], ["an infinite amount", { amount: Infinity }],
                            ["a wrapping tonic", { tonic: 1e9 }]] as const) {
  let refused = false;
  try { jobFixed(job(over)); } catch { refused = true; }
  check(`${name} is refused, not zeroed/wrapped`, refused);
}
check("a none-channel job still ignores its amount",
  jobFixed(job({ channel: "none", amount: NaN })).inject === 0);

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
