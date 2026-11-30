/**
 * The Fly Test's brain, in the viewer's browser: the real connectome (the Simulation's files). Every look is the mean
 * of look.ts SEEDS runs on fresh brains (seeds 1..SEEDS), so the same picture gets the same reaction.
 *
 * in:  {type: "load", base} · {type: "look", id, lum}   lum: Float32Array, W x H fly luminance (look.ts flyLum)
 * out: {type: "progress", text} · {type: "ready", n} · {type: "error", text} · {type: "looked", id, counts, ms}
 */
import { loadConnectome } from "../brainload.ts";
import { ConnectomeBrain, type ConnectomeMeta, type ConnectomeWeights } from "../connectome.ts";
import { lookCells, lookMean, type LookCells } from "./look.ts";

const ctx = self as unknown as { postMessage(message: unknown): void; onmessage: ((e: MessageEvent) => void) | null };

let meta: ConnectomeMeta | null = null;
let weights: ConnectomeWeights | null = null;
let c: LookCells | null = null;
let loading: Promise<void> | null = null;

async function load(base: string): Promise<void> {
  ({ meta, weights } = await loadConnectome(base, ctx));
  c = lookCells(meta);
  ctx.postMessage({ type: "ready", n: weights.n });
}

ctx.onmessage = (e: MessageEvent) => {
  const msg = e.data;
  if (msg.type === "load" && !loading) {
    loading = load(msg.base).catch((err) => ctx.postMessage({ type: "error", text: String(err) }));
  } else if (msg.type === "look") {
    void loading?.then(() => {
      if (!weights || !meta || !c) return;
      const t0 = performance.now();
      const w = weights, p = meta.params;
      const counts = lookMean((seed) => new ConnectomeBrain(w, p, seed), c, msg.lum as Float32Array);
      ctx.postMessage({ type: "looked", id: msg.id, counts, ms: Math.round(performance.now() - t0) });
    });
  }
};
