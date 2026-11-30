/**
 * The Fly Test: show a picture to the real fly and read what it does. Shared by the page's worker and
 * tools/flytest.ts, so a look is computed the same way everywhere.
 *
 * In:  the picture scrolls into view - an 8-frame movie of it growing from 55% to full size on a grey field - in
 *      fly colours (mostly green and blue) at fly resolution (32 x 18 over both eyes). Per eye: ON contrast, OFF
 *      contrast and frame-to-frame change, what the fly's early visual system computes. Those go through a FIXED
 *      seeded projection (never fitted) onto the ~320 visual projection cell types of that eye (LC, LPLC, LLPC...).
 *      flybrain/eyes.py notes photoreceptor input fades at the lamina in a spiking model, so like its
 *      FeatureDetectors this drives the visual projection neurons directly. Everything after them is the connectome.
 * Out: descending neurons - the brain's commands to the body - counted over the movie, against the same fly
 *      looking at a blank grey screen: escape (DNp01 giant fibre, DNp02/04/06), turn (DNa01/02), back up (MDN),
 *      walk (DNg100), and every descending neuron together (how stirred up it is).
 * Where its eyes go: tileHeat() sums the eye signals per tile. (Blanking tiles one by one and measuring the brain's
 * drop was tried first: the drive is normalised across cell types, so the drops were noise.)
 *
 * Tested 2026-11-29 on 13,784 YouTube thumbnails: this does NOT predict views (chance, 50.2% within a channel).
 * The page says so. It is a fly's reaction, nothing more.
 */
import type { ConnectomeBrain, ConnectomeMeta } from "../connectome.ts";
import { mulberry32 } from "../rng.ts";

export const W = 128, H = 72;           // the picture as the page hands it over (16:9, cover-cropped)
export const GW = 32, GH = 18;          // fly resolution over both eyes
export const LOOK = {
  frames: 8, perFrame: 3, warm: 10,     // 0.2 s settling, then 8 x 60 ms of the picture growing in
  from: 0.55,                           // first frame's size
  amount: 0.8,                          // drive scale onto the visual projection types (as the research run)
  sparsity: 0.1, seed: 20261129,        // the fixed receptor projection
};
export const GROUPS = { escape: ["DNp01", "DNp02", "DNp04", "DNp06"], turn: ["DNa01", "DNa02"], back: ["MDN"], walk: ["DNg100"] } as const;
export type Group = keyof typeof GROUPS;
export interface Counts { total: number; escape: number; turn: number; back: number; walk: number }

const NIN = (GW / 2) * GH * 3;

/** Fly luminance of an RGBA W x H picture: flies see green and blue far more than red. */
export function flyLum(rgba: Uint8ClampedArray | Uint8Array): Float32Array {
  const out = new Float32Array(W * H);
  for (let i = 0; i < W * H; i++) out[i] = (0.15 * rgba[4 * i] + 0.6 * rgba[4 * i + 1] + 0.25 * rgba[4 * i + 2]) / 255;
  return out;
}

/** Area-average a W x H luminance image down to w x h. */
export function shrink(lum: Float32Array, w: number, h: number): Float32Array {
  const out = new Float32Array(w * h);
  for (let j = 0; j < h; j++) {
    const y0 = (j * H) / h, y1 = ((j + 1) * H) / h;
    for (let i = 0; i < w; i++) {
      const x0 = (i * W) / w, x1 = ((i + 1) * W) / w;
      let s = 0, n = 0;
      for (let y = Math.floor(y0); y < Math.ceil(y1); y++) for (let x = Math.floor(x0); x < Math.ceil(x1); x++) { s += lum[y * W + x]; n++; }
      out[j * w + i] = s / n;
    }
  }
  return out;
}

/** The movie: frames x (GH x GW) fly-resolution luminance, the picture growing on a grey field. null = blank screen. */
export function movie(lum: Float32Array | null): Float32Array[] {
  const out: Float32Array[] = [];
  for (let f = 0; f < LOOK.frames; f++) {
    const fr = new Float32Array(GW * GH).fill(0.5);
    if (lum) {
      const scale = LOOK.from + ((1 - LOOK.from) * f) / (LOOK.frames - 1);
      const w = Math.max(2, Math.round(GW * scale)), h = Math.max(2, Math.round(GH * scale));
      const sub = shrink(lum, w, h);
      const x0 = Math.floor((GW - w) / 2), y0 = Math.floor((GH - h) / 2);
      for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) fr[(y0 + j) * GW + x0 + i] = sub[j * w + i];
    }
    out.push(fr);
  }
  return out;
}

/** Per frame, per eye: ON, OFF and change (NIN values), as fly_eyes.py. */
export function signals(frames: Float32Array[]): { L: Float32Array; R: Float32Array }[] {
  const at = (fr: Float32Array, x: number, y: number) => fr[Math.min(GH - 1, Math.max(0, y)) * GW + Math.min(GW - 1, Math.max(0, x))];
  return frames.map((fr, f) => {
    const prev = frames[Math.max(0, f - 1)];
    const eye = { L: new Float32Array(NIN), R: new Float32Array(NIN) };
    const half = GW / 2, per = half * GH;
    for (let y = 0; y < GH; y++) for (let x = 0; x < GW; x++) {
      let blur = 0;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) blur += at(fr, x + dx, y + dy);
      blur /= 9;
      const v = fr[y * GW + x];
      const e = x < half ? eye.L : eye.R;
      const k = y * half + (x % half);
      e[k] = Math.max(0, v - blur) * 4;
      e[per + k] = Math.max(0, blur - v) * 4;
      e[2 * per + k] = Math.abs(v - prev[y * GW + x]) * 4;
    }
    return eye;
  });
}

/** The cells the fly test uses, built once per brain file. */
export function lookCells(meta: ConnectomeMeta) {
  const vpClass = meta.superclasses.indexOf("visual_projection");
  const dnClass = meta.superclasses.indexOf("descending_neuron");
  const rnd = mulberry32(LOOK.seed);
  const normal = () => Math.sqrt(-2 * Math.log(1 - rnd())) * Math.cos(2 * Math.PI * rnd());
  const eyes = (["L", "R"] as const).map((s) => {
    const sideCode = s === "L" ? 1 : 2;
    const byType = new Map<number, number[]>();
    for (let i = 0; i < meta.n; i++) {
      if (meta.classIdx[i] !== vpClass || meta.side[i] !== sideCode) continue;
      const t = meta.typeIdx[i];
      if (!byType.has(t)) byType.set(t, []);
      byType.get(t)!.push(i);
    }
    const types = [...byType.keys()].sort((a, b) => (meta.types[a] < meta.types[b] ? -1 : 1));
    const nt = types.length;
    const P = new Float32Array(NIN * nt);
    for (let k = 0; k < P.length; k++) { const g = normal(); P[k] = rnd() < LOOK.sparsity ? g : 0; }
    return { side: s, cells: types.map((t) => Int32Array.from(byType.get(t)!)), P, nt };
  });
  const group = new Uint8Array(meta.n);                // 0 none, 1 escape, 2 turn, 3 back, 4 walk
  const names = Object.keys(GROUPS) as Group[];
  names.forEach((g, gi) => {
    const want = new Set<string>(GROUPS[g]);
    for (let i = 0; i < meta.n; i++) if (want.has(meta.types[meta.typeIdx[i]])) group[i] = gi + 1;
  });
  const isDn = new Uint8Array(meta.n);
  for (let i = 0; i < meta.n; i++) if (meta.classIdx[i] === dnClass) isDn[i] = 1;
  return { eyes, group, isDn, names };
}
export type LookCells = ReturnType<typeof lookCells>;

/** One look on a fresh brain: the movie (or a blank screen) in, descending neuron counts out. */
export function runLook(b: ConnectomeBrain, c: LookCells, lum: Float32Array | null): Counts {
  const sig = signals(movie(lum));
  // drive per visual projection type per frame
  const drive = sig.map((s) => c.eyes.map((e) => {
    const x = s[e.side], r = new Float32Array(e.nt);
    let sum = 0;
    for (let t = 0; t < e.nt; t++) {
      let a = 0;
      for (let k = 0; k < NIN; k++) { const v = x[k]; if (v) a += v * e.P[k * e.nt + t]; }
      r[t] = Math.max(0, a); sum += r[t];
    }
    if (sum > 1e-9) for (let t = 0; t < e.nt; t++) r[t] = (LOOK.amount * r[t] / sum) * (e.nt / 8);
    return r;
  }));
  for (let k = 0; k < LOOK.warm; k++) b.step();
  const n: Counts = { total: 0, escape: 0, turn: 0, back: 0, walk: 0 };
  const key = ["", ...c.names] as ("" | Group)[];
  for (let f = 0; f < LOOK.frames; f++) {
    for (let s = 0; s < LOOK.perFrame; s++) {
      c.eyes.forEach((e, ei) => {
        const r = drive[f][ei];
        for (let t = 0; t < e.nt; t++) if (r[t] > 0) b.stimulate(e.cells[t], r[t]);
      });
      b.step();
      for (let q = 0; q < b.firedCount; q++) {
        const i = b.fired[q];
        if (c.isDn[i]) n.total++;
        const g = c.group[i];
        if (g) n[key[g] as Group]++;
      }
    }
  }
  return n;
}

/**
 * A spiking network is chaotic: one look's total moves by about +-25 spikes with the noise seed or a pixel's worth of
 * difference in the picture, about as much as pictures differ from each other. So a result is the mean of SEEDS looks
 * (seeds 1..SEEDS), each on a fresh brain.
 */
export const SEEDS = 8;
export function lookMean(brain: (seed: number) => ConnectomeBrain, c: LookCells, lum: Float32Array | null): Counts {
  const sum: Counts = { total: 0, escape: 0, turn: 0, back: 0, walk: 0 };
  for (let s = 1; s <= SEEDS; s++) {
    const n = runLook(brain(s), c, lum);
    for (const k of Object.keys(sum) as (keyof Counts)[]) sum[k] += n[k];
  }
  for (const k of Object.keys(sum) as (keyof Counts)[]) sum[k] /= SEEDS;
  return sum;
}

// ---- turning counts into a result -------------------------------------------------------------------------

/**
 * What a typical picture does to this fly, measured by tools/flytest.ts on real YouTube thumbnails (seed 1 brain,
 * as the page): quantiles = the k*5-th percentile of all descending spikes; mean/sd per command group.
 */
export const CALIB = {   // 2026-11-29: 400 random thumbnails of the 13,784 in the research run, SEEDS-seed means
  n: 400,
  quantiles: [1090.9, 1180.5, 1191.5, 1198.9, 1204.4, 1211, 1213.8, 1220.5, 1224.6, 1229.9, 1233.8, 1237, 1242.5, 1247.3, 1253.3, 1258.5, 1265.4, 1272.1, 1278.1, 1289.8, 1348.9],
  mean: { escape: 32.85, turn: 3.47, back: 0.69, walk: 0.82 } as Record<Group, number>,
  sd: { escape: 4.66, turn: 0.52, back: 0.27, walk: 0.31 } as Record<Group, number>,
};
// blank grey screen: {"total":654,"escape":2.4,"turn":0.5,"back":0.5,"walk":0.1}. Stability (tools/flytest.ts, 40
// pictures with +-2/255 pixel noise): the stir score moves 6.5 points on average (median 4, worst 31) and the verdict
// stays the same 31/40. With one seed instead of 8, two browsers' renderings of the same sample differed by 30+ points.

/** How stirred up the fly is, as the share of real thumbnails this picture beats. */
export function percentile(total: number): number {
  const q = CALIB.quantiles, excess = total;
  if (q.length < 2) return 50;
  if (excess <= q[0]) return 0;
  if (excess >= q[q.length - 1]) return 100;
  for (let k = 1; k < q.length; k++) {
    if (excess <= q[k]) return Math.round(((k - 1) + (excess - q[k - 1]) / Math.max(1e-9, q[k] - q[k - 1])) * (100 / (q.length - 1)));
  }
  return 100;
}

export type Verdict = "flee" | "turn" | "back" | "walk" | "shrug";
/**
 * What the fly would do: the command that rose most above what a typical thumbnail gets (in standard deviations,
 * so a small group is not drowned by a big one). Any picture that grows into view looms, and looming makes every
 * fly want to escape; that is why the comparison is with other pictures, not with a blank screen.
 * Nothing above typical by FLAT -> it shrugs.
 */
export const FLAT = 0.5;
export function verdict(img: Counts): { verdict: Verdict; z: Record<Group, number> } {
  const z = {} as Record<Group, number>;
  for (const g of Object.keys(GROUPS) as Group[]) z[g] = (img[g] - CALIB.mean[g]) / Math.max(0.5, CALIB.sd[g]);
  const best = (Object.keys(z) as Group[]).reduce((a, b) => (z[b] > z[a] ? b : a));
  const map: Record<Group, Verdict> = { escape: "flee", turn: "turn", back: "back", walk: "walk" };
  return { verdict: z[best] < FLAT ? "shrug" : map[best], z };
}

/**
 * What its eyes pick up, per tile: the ON, OFF and change signals summed over the movie, as shares of the
 * whole (tilesX x tilesY, row by row). This is the fly's early vision, before the brain.
 */
export function tileHeat(lum: Float32Array, tilesX = 8, tilesY = 6): Float32Array {
  const heat = new Float32Array(tilesX * tilesY);
  const frames = movie(lum);
  const sig = signals(frames);
  // only the last frame lines up with the picture's own tiles; the earlier ones are smaller, centred copies
  for (let f = 0; f < frames.length; f++) {
    const scale = LOOK.from + ((1 - LOOK.from) * f) / (LOOK.frames - 1);
    const w = Math.max(2, Math.round(GW * scale)), h = Math.max(2, Math.round(GH * scale));
    const x0 = Math.floor((GW - w) / 2), y0 = Math.floor((GH - h) / 2);
    const half = GW / 2, per = half * GH;
    for (let y = y0; y < y0 + h; y++) for (let x = x0; x < x0 + w; x++) {
      const e = x < half ? sig[f].L : sig[f].R;
      const k = y * half + (x % half);
      const v = e[k] + e[per + k] + e[2 * per + k];
      const tx = Math.min(tilesX - 1, Math.floor(((x - x0) / w) * tilesX)), ty = Math.min(tilesY - 1, Math.floor(((y - y0) / h) * tilesY));
      heat[ty * tilesX + tx] += v;
    }
  }
  let s = 0;
  for (const v of heat) s += v;
  if (s > 0) for (let k = 0; k < heat.length; k++) heat[k] /= s;
  return heat;
}
