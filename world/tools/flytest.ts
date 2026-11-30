/**
 * The Fly Test's calibration, measured on the real connectome (the same files and engine the page runs).
 *
 *   node --experimental-strip-types tools/flytest.ts <pictures.rgba> [count=400] [stability=40]
 *
 * pictures.rgba: raw 128 x 72 RGBA pictures back to back (real thumbnails, kept outside the repo). Prints the CALIB
 * block to paste into src/flytest/look.ts and how often each verdict comes up with it, then a stability check: the
 * first `stability` pictures again with +-2/255 of pixel noise (what two browsers' rendering can differ by) - how far
 * the stir score moves and how often the verdict stays the same.
 */
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { ConnectomeBrain, parseMeta, parseWeights } from "../src/connectome.ts";
import { CALIB, GROUPS, H, SEEDS, W, flyLum, lookCells, lookMean, percentile, verdict, type Counts, type Group } from "../src/flytest/look.ts";

const dir = "public/connectome";
const unpack = (raw: Buffer) => { const b = raw[0] === 0x1f && raw[1] === 0x8b ? gunzipSync(raw) : raw; return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength) as ArrayBuffer; };
const parts: string[] = JSON.parse(readFileSync(`${dir}/brain.json`, "utf8")).parts;
const meta = parseMeta(unpack(readFileSync(`${dir}/meta.bin`)));
const w = parseWeights(unpack(Buffer.concat(parts.map((p) => readFileSync(`${dir}/${p}`)))));
const c = lookCells(meta);
const brain = (seed: number) => new ConnectomeBrain(w, meta.params, seed);

const raw = readFileSync(process.argv[2]);
const per = W * H * 4;
const COUNT = Math.min(Number(process.argv[3] ?? 400), Math.floor(raw.length / per));
const STAB = Math.min(Number(process.argv[4] ?? 40), COUNT);
const pic = (k: number) => new Uint8Array(raw.buffer, raw.byteOffset + k * per, per);
console.log(`${SEEDS} seeds per look; blank screen`, JSON.stringify(lookMean(brain, c, null)));

const all: Counts[] = [];
const t0 = performance.now();
for (let k = 0; k < COUNT; k++) {
  all.push(lookMean(brain, c, flyLum(pic(k))));
  if (k % 50 === 49) console.log(`${k + 1}/${COUNT} ${((performance.now() - t0) / 1000).toFixed(0)} s`);
}
const tot = all.map((n) => n.total).sort((a, b) => a - b);
CALIB.n = COUNT;
CALIB.quantiles = Array.from({ length: 21 }, (_, k) => +tot[Math.round((k / 20) * (tot.length - 1))].toFixed(1));
for (const g of Object.keys(GROUPS) as Group[]) {
  const xs = all.map((n) => n[g]);
  const m = xs.reduce((a, b) => a + b, 0) / xs.length;
  CALIB.mean[g] = +m.toFixed(2);
  CALIB.sd[g] = +Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / xs.length).toFixed(2);
}
console.log(`export const CALIB = ${JSON.stringify(CALIB)};`);
const verdicts: Record<string, number> = {};
for (const n of all) { const v = verdict(n).verdict; verdicts[v] = (verdicts[v] ?? 0) + 1; }
console.log("verdicts", verdicts);

// stability: the same pictures with a little pixel noise
let rnd = 7;
const noise = () => ((rnd = (rnd * 1103515245 + 12345) >>> 0) / 2 ** 32) * 4 - 2;
let moved = 0, same = 0;
const diffs: number[] = [];
for (let k = 0; k < STAB; k++) {
  const p = Uint8Array.from(pic(k), (v, i) => (i % 4 === 3 ? v : Math.max(0, Math.min(255, Math.round(v + noise())))));
  const a = all[k], b = lookMean(brain, c, flyLum(p));
  const d = Math.abs(percentile(a.total) - percentile(b.total));
  diffs.push(d); moved += d;
  if (verdict(a).verdict === verdict(b).verdict) same++;
}
diffs.sort((x, y) => x - y);
console.log(`stability over ${STAB} pictures: stir score moves ${(moved / STAB).toFixed(1)} points on average (median ${diffs[STAB >> 1]}, worst ${diffs[STAB - 1]}); verdict unchanged ${same}/${STAB}`);
