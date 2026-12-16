/**
 * fixedFrom (src/fixed.ts): the engine constants from the model params. A param outside its
 * range is an error, not a silently different brain.
 *   npm run test:fixed
 */
import { fixedFrom } from "./fixed.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
const lut = new Float32Array([0, 0.5]);
const good = { dt: 0.02, tau: 0.02, noise_hz: 1, noise_amp: 0.1 };
const fx = fixedFrom(lut, good);
check("valid params: decay is exp(-1) in Q16", fx.decay === Math.round(Math.exp(-1) * 65536), String(fx.decay));
check("valid params: noise threshold and amp", fx.noiseThresh === Math.round(0.02 * 2 ** 32) && fx.noiseAmp === Math.round(0.1 * 65536));
for (const [name, p] of [
  ["negative tau (decay would exceed 65536)", { ...good, tau: -0.02 }],
  ["zero tau", { ...good, tau: 0 }],
  ["zero dt", { ...good, dt: 0 }],
  ["infinite dt", { ...good, dt: Infinity }],
  ["negative noise_hz (negative threshold)", { ...good, noise_hz: -5 }],
  ["NaN noise_amp", { ...good, noise_amp: NaN }],
  ["huge noise_amp (wraps int32)", { ...good, noise_amp: 1e9 }],
] as const) {
  let threw = false;
  try { fixedFrom(lut, p); } catch { threw = true; }
  check(`${name} is refused`, threw);
}
console.log(failed ? `${failed} FAILED` : "all passed");
process.exit(failed ? 1 : 0);
