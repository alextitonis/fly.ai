/**
 * Fly Lab's brain (lab.html, the Hugging Face demo, 2026-12-04): the full MaleCNS connectome running in real time in
 * the visitor's browser, one 20 ms step per 20 ms of wall clock. The page pokes it (touch an antenna, a looming
 * shadow) and reads two well-known circuits back out: antennal grooming (aBN1 = SAD093) and escape (the giant fiber
 * DNp01). The pokes and readouts are the ones the repository's notebooks measured (notebooks/antennal_grooming.ipynb,
 * notebooks/escape_response.ipynb), at the strengths they used, and an "experiment" re-runs their protocol here.
 *
 * in:  {type: "load", base} · {type: "poke", on: {antennaL: true, ...}} · {type: "experiment", id, flies}
 * out: {type: "progress", text} · {type: "ready", n, nnz, groups} · {type: "error", text}
 *      {type: "tick", hz: {aBN1_L, ...}, total, raster: number[] (sampled neurons that fired, per step), steps}
 *      {type: "result", id, flies, stim: {...}, rest: {...}} · {type: "expProgress", id, done, total}
 */
import { loadConnectome } from "../brainload.ts";
import { ConnectomeBrain, cells, type ConnectomeMeta, type ConnectomeWeights } from "../connectome.ts";

const ctx = self as unknown as { postMessage(message: unknown): void; onmessage: ((e: MessageEvent) => void) | null };

const RATE_TAU = 0.25;          // seconds: smoothing of the live meters
const SAMPLE = 2000;            // neurons drawn for the raster

/** what each poke stimulates and how hard: injected voltage per step, as in the notebooks */
const POKES = {
  antennaL: { strength: 1.0 }, antennaR: { strength: 1.0 },     // antennal_grooming.ipynb: JO-CE at 1.0
  loomL: { strength: 0.06 }, loomR: { strength: 0.06 },         // escape_response.ipynb: LC4 + LPLC2 at 0.06
} as const;
type Poke = keyof typeof POKES;
const READ = ["aBN1_L", "aBN1_R", "GF_L", "GF_R"] as const;
type Read = (typeof READ)[number];

/** experiments: the notebooks' protocols (warm-up, window, readouts), on this brain */
const EXPERIMENTS = {
  groom: { poke: "antennaL" as Poke, warm: 10, steps: 50, read: ["aBN1_L", "aBN1_R"] as Read[], kind: "hz" },
  escape: { poke: "loomL" as Poke, warm: 10, steps: 25, read: ["GF_L", "GF_R"] as Read[], kind: "p" },
} as const;

let meta: ConnectomeMeta | null = null;
let weights: ConnectomeWeights | null = null;
let brain: ConnectomeBrain | null = null;
const poke = new Map<Poke, Int32Array>();
const read = new Map<Read, Int32Array>();
let readOf: Int16Array;              // neuron -> readout index + 1 (0 = none)
let sampleOf: Int32Array;            // neuron -> raster row + 1 (0 = not sampled)
const on = new Set<Poke>();
const rate = new Float64Array(READ.length);
let busy = false;

function prefixCells(m: ConnectomeMeta, prefixes: string[], side: "L" | "R"): Int32Array {
  const hit = m.types.map((t) => prefixes.some((p) => t.startsWith(p)));
  const s = side === "L" ? 1 : 2, out: number[] = [];
  for (let i = 0; i < m.n; i++) if (hit[m.typeIdx[i]] && m.side[i] === s) out.push(i);
  return Int32Array.from(out);
}

async function load(base: string): Promise<void> {
  ({ meta, weights } = await loadConnectome(base, ctx, { label: "fly brain" }));
  const m = meta;
  poke.set("antennaL", prefixCells(m, ["JO-C", "JO-E"], "L"));
  poke.set("antennaR", prefixCells(m, ["JO-C", "JO-E"], "R"));
  poke.set("loomL", Int32Array.from([...cells(m, ["LC4"], "L"), ...cells(m, ["LPLC2"], "L")]));
  poke.set("loomR", Int32Array.from([...cells(m, ["LC4"], "R"), ...cells(m, ["LPLC2"], "R")]));
  read.set("aBN1_L", cells(m, ["SAD093"], "L"));
  read.set("aBN1_R", cells(m, ["SAD093"], "R"));
  read.set("GF_L", cells(m, ["DNp01"], "L"));
  read.set("GF_R", cells(m, ["DNp01"], "R"));
  readOf = new Int16Array(m.n);
  READ.forEach((r, k) => read.get(r)!.forEach((i) => { readOf[i] = k + 1; }));
  // the raster: an even draw over the whole brain, ordered by superclass so regions show as bands
  const pick = new Set<number>();
  let x = 12345;
  while (pick.size < SAMPLE) { x = (x * 1103515245 + 12345) >>> 0; pick.add(x % m.n); }
  const rows = [...pick].sort((a, b) => m.classIdx[a] - m.classIdx[b] || a - b);
  sampleOf = new Int32Array(m.n);
  rows.forEach((i, r) => { sampleOf[i] = r + 1; });
  const classes = rows.map((i) => m.superclasses[m.classIdx[i]]);
  brain = new ConnectomeBrain(weights, m.params, 64);
  ctx.postMessage({
    type: "ready", n: weights.n, nnz: weights.nnz, classes,
    groups: Object.fromEntries([...poke, ...read].map(([k, v]): [string, number] => [k, v.length])),
  });
  loop();
}

/** one step of a brain with the given pokes held; returns per-readout spike counts and fills `raster` */
function stepWith(b: ConnectomeBrain, held: Iterable<Poke>, counts: Float64Array, raster?: number[]): number {
  for (const p of held) b.stimulate(poke.get(p)!, POKES[p].strength);
  b.step();
  for (let k = 0; k < b.firedCount; k++) {
    const i = b.fired[k];
    const r = readOf[i];
    if (r) counts[r - 1]++;
    if (raster && sampleOf[i]) raster.push(sampleOf[i] - 1);
  }
  return b.firedCount;
}

/** the live brain: real time, a tick to the page every ~100 ms */
function loop(): void {
  const dt = meta!.params.dt;
  let next = performance.now(), sent = next;
  let raster: number[][] = [], total = 0, steps = 0;
  const counts = new Float64Array(READ.length);
  const run = () => {
    if (busy) { setTimeout(run, 100); next = performance.now(); return; }
    const now = performance.now();
    let n = 0;
    while (next <= now && n < 5) {                 // catch up a little after a slow step, never spiral
      counts.fill(0);
      const r: number[] = [];
      total += stepWith(brain!, on, counts, r);
      raster.push(r);
      steps++;
      const a = 1 - Math.exp(-dt / RATE_TAU);
      READ.forEach((name, k) => { rate[k] += a * (counts[k] / (read.get(name)!.length * dt) - rate[k]); });
      next += dt * 1000;
      n++;
    }
    if (next < now - 1000) next = now;               // a background tab: don't replay the missed seconds
    if (now - sent >= 100 && steps) {
      ctx.postMessage({ type: "tick", hz: Object.fromEntries(READ.map((r, k) => [r, rate[k]])), total: total / steps,
        raster, steps, t: brain!.steps * dt });
      raster = []; total = 0; steps = 0; sent = now;
    }
    setTimeout(run, Math.max(0, next - performance.now()));
  };
  run();
}

/** a notebook's protocol on this brain: `flies` noise seeds with the poke, the same seeds without */
function experiment(id: keyof typeof EXPERIMENTS, flies: number): void {
  const e = EXPERIMENTS[id];
  busy = true;
  const out: Record<string, Record<string, number>> = { stim: {}, rest: {} };
  const total = flies * 2;
  let done = 0;
  for (const cond of ["rest", "stim"] as const) {
    const sum = new Float64Array(READ.length);
    for (let f = 0; f < flies; f++) {
      const b = new ConnectomeBrain(weights!, meta!.params, 1000 + f);
      const scratch = new Float64Array(READ.length);
      for (let s = 0; s < e.warm; s++) stepWith(b, [], scratch);
      const counts = new Float64Array(READ.length);
      for (let s = 0; s < e.steps; s++) stepWith(b, cond === "stim" ? [e.poke] : [], counts);
      READ.forEach((name, k) => {
        sum[k] += e.kind === "hz" ? counts[k] / (read.get(name)!.length * e.steps * meta!.params.dt) : counts[k] > 0 ? 1 : 0;
      });
      ctx.postMessage({ type: "expProgress", id, done: ++done, total });
    }
    for (const r of e.read) out[cond][r] = sum[READ.indexOf(r)] / flies;
  }
  busy = false;
  ctx.postMessage({ type: "result", id, flies, kind: e.kind, ...out });
}

let loading: Promise<void> | null = null;
ctx.onmessage = (e: MessageEvent) => {
  const msg = e.data;
  if (msg.type === "load" && !loading) {
    loading = load(msg.base).catch((err) => ctx.postMessage({ type: "error", text: String(err) }));
  } else if (msg.type === "poke") {
    on.clear();
    for (const [k, v] of Object.entries(msg.on as Record<string, boolean>)) if (v && k in POKES) on.add(k as Poke);
  } else if (msg.type === "experiment" && brain && !busy) {
    // let the reply to this message go out first, then block the worker for the run
    setTimeout(() => experiment(msg.id, msg.flies), 0);
  }
};
