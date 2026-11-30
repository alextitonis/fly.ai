/**
 * The fly watches a video: each frame (50 fps = one 20 ms brain step) goes through the Fly Test's eyes
 * (src/flytest/look.ts: fly colours, 32 x 18, ON/OFF/change per eye, the fixed projection onto the visual projection
 * types) into the real connectome, and its descending neurons are counted every step.
 *
 *   node --experimental-strip-types tools/flywatch.ts <spec.json> <out.json> [seeds=8]
 *
 * spec.json: [{"name", "file", "start", "dur"}, ...]. Frames come from ffmpeg (cover-cropped to 16:9).
 * Unlike a still picture (the Fly Test divides the drive by its total, so only the pattern counts), a video's drive
 * keeps its size: one gain G for every clip, set so a typical frame drives as hard as a Fly Test picture, capped at
 * 0.8 - a still scene drives little and a burst of motion drives a lot.
 * out.json: {G, clips: [{name, steps, escape[], turn[], back[], walk[], total[]}]}, per-step means over the seeds.
 */
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { ConnectomeBrain, parseMeta, parseWeights } from "../src/connectome.ts";
import { GH, GW, H, LOOK, W, flyLum, lookCells, shrink, signals } from "../src/flytest/look.ts";

const dir = "public/connectome";
const unpack = (raw: Buffer) => { const b = raw[0] === 0x1f && raw[1] === 0x8b ? gunzipSync(raw) : raw; return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength) as ArrayBuffer; };
const parts: string[] = JSON.parse(readFileSync(`${dir}/brain.json`, "utf8")).parts;
const meta = parseMeta(unpack(readFileSync(`${dir}/meta.bin`)));
const w = parseWeights(unpack(Buffer.concat(parts.map((p) => readFileSync(`${dir}/${p}`)))));
const c = lookCells(meta);
const NIN = (GW / 2) * GH * 3;

const spec: { name: string; file: string; start: number; dur: number }[] = JSON.parse(readFileSync(process.argv[2], "utf8"));
const SEEDS = Number(process.argv[4] ?? 8);

function frames(file: string, start: number, dur: number): Float32Array[] {
  const r = spawnSync("ffmpeg", ["-loglevel", "error", "-ss", String(start), "-t", String(dur), "-i", file, "-vf",
    `fps=50,scale=${W}:${H}:force_original_aspect_ratio=increase,crop=${W}:${H}`, "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
  { maxBuffer: 1 << 30 });
  if (r.status !== 0) throw new Error(`ffmpeg failed on ${file}: ${r.stderr}`);
  const buf = r.stdout as Buffer, per = W * H * 4, out: Float32Array[] = [];
  for (let k = 0; k + per <= buf.length; k += per) out.push(shrink(flyLum(buf.subarray(k, k + per)), GW, GH));
  return out;
}

/** Raw receptor response per eye per frame: (frame, eye) -> per-type amounts, before the gain. */
function responses(fr: Float32Array[]): Float32Array[][] {
  const sig = signals(fr);   // change is against the previous frame
  return sig.map((s) => c.eyes.map((e) => {
    const x = s[e.side], r = new Float32Array(e.nt);
    for (let t = 0; t < e.nt; t++) {
      let a = 0;
      for (let k = 0; k < NIN; k++) { const v = x[k]; if (v) a += v * e.P[k * e.nt + t]; }
      r[t] = Math.max(0, a);
    }
    return r;
  }));
}

const clips = spec.map((s) => { const fr = frames(s.file, s.start, s.dur); console.log(`${s.name}: ${fr.length} frames`); return { ...s, resp: responses(fr) }; });
// one gain for all clips: the median frame's mean drive per type = what a Fly Test picture gives (amount / 8)
const means: number[] = [];
for (const cl of clips) for (const fr of cl.resp) for (const r of fr) { let s = 0; for (const v of r) s += v; means.push(s / r.length); }
means.sort((a, b) => a - b);
const G = (LOOK.amount / 8) / Math.max(1e-9, means[means.length >> 1]);
console.log(`gain ${G.toFixed(4)} (median frame mean response ${means[means.length >> 1].toFixed(3)})`);

const out = { G, clips: [] as Record<string, unknown>[] };
const keys = ["escape", "turn", "back", "walk", "total"] as const;
for (const cl of clips) {
  const n = cl.resp.length;
  const acc: Record<string, Float64Array> = Object.fromEntries(keys.map((k) => [k, new Float64Array(n)]));
  const t0 = performance.now();
  for (let s = 1; s <= SEEDS; s++) {
    const b = new ConnectomeBrain(w, meta.params, s);
    for (let k = 0; k < LOOK.warm; k++) b.step();
    for (let f = 0; f < n; f++) {
      c.eyes.forEach((e, ei) => {
        const r = cl.resp[f][ei];
        for (let t = 0; t < e.nt; t++) { const a = Math.min(0.8, G * r[t]); if (a > 0) b.stimulate(e.cells[t], a); }
      });
      b.step();
      for (let q = 0; q < b.firedCount; q++) {
        const i = b.fired[q];
        if (c.isDn[i]) acc.total[f]++;
        const g = c.group[i];
        if (g) acc[c.names[g - 1]][f]++;
      }
    }
  }
  const row: Record<string, unknown> = { name: cl.name, steps: n };
  for (const k of keys) row[k] = Array.from(acc[k], (v) => +(v / SEEDS).toFixed(3));
  const sum = (k: string) => (row[k] as number[]).reduce((a, b) => a + b, 0) / n;
  console.log(`${cl.name}: ${((performance.now() - t0) / 1000).toFixed(0)} s; per step escape ${sum("escape").toFixed(3)} turn ${sum("turn").toFixed(3)} back ${sum("back").toFixed(3)} walk ${sum("walk").toFixed(3)} total ${sum("total").toFixed(1)}`);
  out.clips.push(row);
}
writeFileSync(process.argv[3], JSON.stringify(out));
