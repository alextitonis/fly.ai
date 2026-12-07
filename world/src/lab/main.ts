/**
 * Fly Lab (lab.html): the page side. Starts the brain worker (brain.worker.ts), wires the poke buttons, draws the four
 * readout meters with sparklines and a spike raster of 2,000 sampled neurons, and runs the two experiments.
 * Notebook reference numbers (MaleCNS, flybrain 0.1.1, 32 flies) are shown next to what the visitor's tab measures.
 */
const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const BASE = new URL(`${import.meta.env.BASE_URL}connectome/`, document.baseURI).href;
const READ = ["aBN1_L", "aBN1_R", "GF_L", "GF_R"] as const;
const HISTORY = 60;                    // sparkline points (one per tick, ~6 s)
const RASTER_STEPS = 300;              // 6 s of 20 ms steps

// the notebooks' numbers for the same protocol (notebooks/antennal_grooming/grooming_neurons.csv,
// notebooks/escape_response/curves.csv, both/L at 0.06)
const NOTEBOOK = {
  groom: { rest: { aBN1_L: 0.125, aBN1_R: 0.406 }, stim: { aBN1_L: 12.94, aBN1_R: 0.53 } },
  escape: { rest: { GF_L: 0.156, GF_R: 0.188 }, stim: { GF_L: 1.0, GF_R: 0.31 } },
} as Record<string, Record<string, Record<string, number>>>;
const LABEL: Record<string, string> = { aBN1_L: "aBN1 left", aBN1_R: "aBN1 right", GF_L: "giant fiber left", GF_R: "giant fiber right" };

const worker = new Worker(new URL("./brain.worker.ts", import.meta.url), { type: "module" });
const history: Record<string, number[]> = Object.fromEntries(READ.map((r) => [r, []]));
const raster: number[][] = [];
let classes: string[] = [];
const on: Record<string, boolean> = {};

worker.onmessage = (e: MessageEvent) => {
  const m = e.data;
  if (m.type === "progress") {
    $("loadtext").textContent = m.text.replace(/^fly brain/, "Loading the brain:");
    const got = /([\d.]+) \/ ([\d.]+) MB/.exec(m.text);
    if (got) $("loadbar").style.width = `${Math.min(100, (100 * +got[1]) / +got[2])}%`;
  } else if (m.type === "ready") {
    classes = m.classes;
    const counts = new Map<string, number>();
    for (const k of classes) counts.set(groupOf(k), (counts.get(groupOf(k)) ?? 0) + 1);
    $("legend").innerHTML = GROUPS.filter(([g]) => counts.has(g)).map(([g, color]) =>
      `<span><i style="background:${color}"></i>${g} (${counts.get(g)})</span>`).join("");
    $("nnz").textContent = `${(m.nnz / 1e6).toFixed(1)} M`;
    $("loading").hidden = true;
    for (const [k, n] of Object.entries(m.groups as Record<string, number>)) {
      const el = document.getElementById(`g-${k}`);
      if (el) el.textContent += ` · ${n} cells`;
    }
    document.querySelectorAll<HTMLButtonElement>("button[disabled]").forEach((b) => { b.disabled = false; });
  } else if (m.type === "error") {
    $("loadtext").textContent = `Couldn't load the brain: ${m.text}`;
  } else if (m.type === "tick") {
    for (const r of READ) {
      const hz = m.hz[r] as number;
      history[r].push(hz);
      if (history[r].length > HISTORY) history[r].shift();
      $(`hz-${r}`).textContent = `${hz.toFixed(1)} Hz`;
      spark($(`sp-${r}`), history[r], r.startsWith("GF") ? "#ffc83d" : "#5ef2cc");
    }
    raster.push(...m.raster);
    if (raster.length > RASTER_STEPS) raster.splice(0, raster.length - RASTER_STEPS);
    drawRaster();
    $("whole").textContent = `whole brain: ${Math.round(m.total).toLocaleString()} spikes per step`;
  } else if (m.type === "expProgress") {
    const b = document.querySelector<HTMLButtonElement>(`button[data-exp="${m.id}"]`)!;
    b.textContent = `Running… ${m.done} / ${m.total} flies`;
  } else if (m.type === "result") {
    showResult(m);
  }
};
worker.postMessage({ type: "load", base: BASE });
// the drone clips load after the brain has started downloading (data-src keeps the build from bundling them)
document.querySelectorAll<HTMLVideoElement>("video[data-src]").forEach((v) => {
  v.src = new URL(v.dataset.src!, document.baseURI).href;
  void v.play().catch(() => {});
});

document.querySelectorAll<HTMLButtonElement>("button.poke").forEach((b) => {
  b.addEventListener("click", () => {
    const k = b.dataset.poke!;
    on[k] = !on[k];
    b.classList.toggle("on", on[k]);
    worker.postMessage({ type: "poke", on });
  });
});

document.querySelectorAll<HTMLButtonElement>("button[data-exp]").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll<HTMLButtonElement>("button[data-exp], button.poke").forEach((x) => { x.disabled = true; });
    b.textContent = "Starting…";
    worker.postMessage({ type: "experiment", id: b.dataset.exp, flies: 16 });
  });
});

function showResult(m: { id: string; flies: number; kind: string; rest: Record<string, number>; stim: Record<string, number> }): void {
  const nb = NOTEBOOK[m.id];
  const fmt = (x: number) => (m.kind === "hz" ? `${x.toFixed(2)} Hz` : `${Math.round(x * 100)}%`);
  const head = m.kind === "hz" ? "firing rate" : "fired within 0.5 s";
  const rows = Object.keys(m.stim).map((r) => `<tr><td>${LABEL[r]}</td><td>${fmt(m.rest[r])}</td><td>${fmt(m.stim[r])}</td>
    <td>${fmt(nb.rest[r])} → ${fmt(nb.stim[r])}</td></tr>`).join("");
  const poke = m.id === "groom" ? "left antenna" : "left shadow";
  $(`res-${m.id}`).innerHTML = `<table><tr><th>${head}</th><th>no poke</th><th>${poke}</th><th>notebook (32 flies)</th></tr>${rows}</table>
    <p class="hint">Your tab: ${m.flies} flies, each with its own noise seed. Small differences from the notebook are noise
    and the browser's compressed weights (mean weight error 2%).</p>`;
  document.querySelectorAll<HTMLButtonElement>("button[data-exp], button.poke").forEach((x) => { x.disabled = false; });
  const b = document.querySelector<HTMLButtonElement>(`button[data-exp="${m.id}"]`)!;
  b.textContent = "Run it again";
}

function fit(c: HTMLCanvasElement): CanvasRenderingContext2D {
  const r = devicePixelRatio || 1;
  const w = Math.round(c.clientWidth * r), h = Math.round(c.clientHeight * r);
  if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
  return c.getContext("2d")!;
}

function spark(c: HTMLCanvasElement, xs: number[], color: string): void {
  const g = fit(c), w = c.width, h = c.height;
  g.clearRect(0, 0, w, h);
  const top = Math.max(15, ...xs);
  g.strokeStyle = color;
  g.lineWidth = 2 * (devicePixelRatio || 1);
  g.beginPath();
  xs.forEach((x, i) => {
    const px = (i / (HISTORY - 1)) * w, py = h - 2 - (x / top) * (h - 4);
    i ? g.lineTo(px, py) : g.moveTo(px, py);
  });
  g.stroke();
}

/** the connectome's 19 superclasses, folded into six regions for the raster's colours */
const GROUPS: [string, string][] = [["sensory", "#ff8bd1"], ["optic lobe", "#7aa7ff"], ["central brain", "#5ef2cc"],
  ["descending / ascending", "#ffc83d"], ["nerve cord", "#b48cff"], ["motor and other output", "#ff9f5a"]];
function groupOf(k: string): string {
  if (/motor|efferent|endocrine/.test(k)) return "motor and other output";
  if (/sensory/.test(k)) return "sensory";
  if (/^ol_|^visual/.test(k)) return "optic lobe";
  if (/descending|ascending/.test(k)) return "descending / ascending";
  if (/^vnc/.test(k)) return "nerve cord";
  return "central brain";
}
function drawRaster(): void {
  const c = $("raster") as HTMLCanvasElement;
  const g = fit(c), w = c.width, h = c.height;
  g.fillStyle = "#030404";
  g.fillRect(0, 0, w, h);
  if (!classes.length) return;
  const colorOf = classes.map((k) => GROUPS.find(([n]) => n === groupOf(k))![1]);
  const dx = w / RASTER_STEPS, dy = h / classes.length, s = Math.max(1, Math.round(dx));
  raster.forEach((fired, t) => {
    const x = Math.round(t * dx);
    for (const row of fired) {
      g.fillStyle = colorOf[row];
      g.fillRect(x, Math.round(row * dy), s, Math.max(1, Math.round(dy)));
    }
  });
}
