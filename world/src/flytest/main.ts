/**
 * The Fly Test: drop, paste or pick a picture; the real connectome (brain.worker.ts) watches it scroll into view
 * and its descending neurons say what the fly would do (look.ts). This file only shows it: the picture, where the
 * fly's eyes go, the fly's own low-resolution view playing as a movie while it looks, the result and a card.
 * The picture stays in this tab: it is shrunk to 128 x 72 here and only those numbers go to the worker.
 */
import { connectomeBase, progress } from "../i18n.ts";
import { setupI18n, t } from "./i18n.ts";
import { GH, GW, H, LOOK, W, flyLum, movie, percentile, tileHeat, verdict, type Counts, type Group, type Verdict } from "./look.ts";

await setupI18n();

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const statusEl = $("status"), dropEl = $("drop"), fileIn = $<HTMLInputElement>("file"), pickBtn = $<HTMLButtonElement>("pick");
const stageEl = $("stage"), picCv = $<HTMLCanvasElement>("pic"), heatCv = $<HTMLCanvasElement>("heat"), flyCv = $<HTMLCanvasElement>("flyview");
const heatBtn = $<HTMLButtonElement>("heat-toggle"), againBtn = $<HTMLButtonElement>("again"), cardBtn = $<HTMLButtonElement>("card");
const resultEl = $("result"), waitingEl = $("waiting"), scoreEl = $("score"), beatsEl = $("beats"), verdictEl = $("verdict");
const lineEl = $("line"), spikesEl = $("spikes"), barsEl = $("bars"), historyEl = $("history"), historyBox = $("history-box");
const badEl = $("bad");

// ---- the brain ------------------------------------------------------------------------------------------
const worker = new Worker(new URL("./brain.worker.ts", import.meta.url), { type: "module" });
let ready = false;
let nextId = 1;
const waiting = new Map<number, (r: { counts: Counts; ms: number }) => void>();
worker.onmessage = (e: MessageEvent) => {
  const m = e.data;
  if (m.type === "progress") statusEl.textContent = t("flytest.status.progress", { text: progress("flytest.status", m.text) });
  else if (m.type === "error") statusEl.textContent = t("flytest.status.error", { text: m.text });
  else if (m.type === "ready") {
    ready = true;
    statusEl.textContent = t("flytest.status.ready", { n: m.n.toLocaleString() });
    if (pending) { const p = pending; pending = null; void test(p.img, p.name); }
  } else if (m.type === "looked") {
    const done = waiting.get(m.id);
    waiting.delete(m.id);
    done?.(m);
  }
};
worker.postMessage({ type: "load", base: connectomeBase() });
const look = (lum: Float32Array) => new Promise<{ counts: Counts; ms: number }>((done) => {
  const id = nextId++;
  waiting.set(id, done);
  worker.postMessage({ type: "look", id, lum });
});

// ---- pictures -------------------------------------------------------------------------------------------
/** Any image, cover-cropped to 16:9 at w x h. */
function cover(img: CanvasImageSource & { width: number; height: number }, w: number, h: number): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const g = c.getContext("2d")!;
  const s = Math.max(w / img.width, h / img.height);
  const dw = img.width * s, dh = img.height * s;
  g.imageSmoothingQuality = "high";
  g.drawImage(img, (w - dw) / 2, (h - dh) / 2, dw, dh);
  return c;
}
/** The four samples, drawn here (nobody's thumbnails): each shows a different side of the fly. */
function sample(kind: string): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = 1280; c.height = 720;
  const g = c.getContext("2d")!;
  if (kind === "text") {
    g.fillStyle = "#ffd400"; g.fillRect(0, 0, 1280, 720);
    g.fillStyle = "#111"; g.font = "900 230px Outfit, Impact, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText("WOW!!", 640, 300);
    g.font = "800 90px Outfit, Impact, sans-serif"; g.fillText("YOU WON'T BELIEVE", 640, 560);
  } else if (kind === "spot") {
    g.fillStyle = "#f2f2ee"; g.fillRect(0, 0, 1280, 720);
    g.fillStyle = "#0a0a0a"; g.beginPath(); g.arc(640, 360, 250, 0, Math.PI * 2); g.fill();
  } else if (kind === "sky") {
    const sky = g.createLinearGradient(0, 0, 0, 720);
    sky.addColorStop(0, "#7fb6e8"); sky.addColorStop(1, "#d8ecf7");
    g.fillStyle = sky; g.fillRect(0, 0, 1280, 720);
    g.fillStyle = "rgba(255,255,255,.75)";
    for (const [x, y, r] of [[300, 220, 70], [370, 210, 90], [450, 230, 65], [900, 300, 55], [960, 290, 75]]) { g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill(); }
  } else {
    g.fillStyle = "#c98a5a"; g.fillRect(0, 0, 1280, 720);
    for (const x of [430, 850]) {
      g.fillStyle = "#fff"; g.beginPath(); g.ellipse(x, 330, 150, 110, 0, 0, Math.PI * 2); g.fill();
      g.fillStyle = "#1b120b"; g.beginPath(); g.arc(x, 340, 75, 0, Math.PI * 2); g.fill();
      g.fillStyle = "#fff"; g.beginPath(); g.arc(x + 25, 310, 18, 0, Math.PI * 2); g.fill();
    }
  }
  return c;
}

async function fromFile(f: File): Promise<void> {
  badEl.hidden = true;
  try {
    const bmp = await createImageBitmap(f);
    void test(bmp, f.name);
  } catch {
    badEl.hidden = false;
  }
}

// ---- drawing --------------------------------------------------------------------------------------------
const PW = 640, PH = 360;
picCv.width = heatCv.width = PW; picCv.height = heatCv.height = PH;
flyCv.width = GW; flyCv.height = GH;

function drawHeat(lum: Float32Array): void {
  const hx = 8, hy = 6, heat = tileHeat(lum, hx, hy);
  let max = 0;
  for (const v of heat) max = Math.max(max, v);
  // one pixel per tile, then scaled up smoothly: dark where its eyes pick up little, a mint glow where they pick up most
  const small = document.createElement("canvas");
  small.width = hx; small.height = hy;
  const s = small.getContext("2d")!, im = s.createImageData(hx, hy);
  for (let k = 0; k < hx * hy; k++) {
    const a = max > 0 ? heat[k] / max : 0;
    const glow = Math.max(0, (a - 0.6) / 0.4);
    im.data[4 * k] = 94 * glow; im.data[4 * k + 1] = 242 * glow; im.data[4 * k + 2] = 204 * glow;
    im.data[4 * k + 3] = Math.round(255 * (0.62 * (1 - a) + 0.22 * glow));
  }
  s.putImageData(im, 0, 0);
  const g = heatCv.getContext("2d")!;
  g.clearRect(0, 0, PW, PH);
  g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high";
  g.drawImage(small, 0, 0, PW, PH);
}

/** One frame of the fly's own view: luminance shown in green-blue, the colours it sees best. */
function drawFlyFrame(fr: Float32Array): void {
  const g = flyCv.getContext("2d")!;
  const im = g.createImageData(GW, GH);
  for (let i = 0; i < GW * GH; i++) {
    const v = Math.max(0, Math.min(1, fr[i]));
    im.data[4 * i] = 20 + 40 * v; im.data[4 * i + 1] = 255 * v; im.data[4 * i + 2] = 60 + 170 * v; im.data[4 * i + 3] = 255;
  }
  g.putImageData(im, 0, 0);
}

let playing = 0;
/** Play the movie the fly sees (the picture growing in) until stop() - it loops while the brain works. */
function playMovie(lum: Float32Array): () => void {
  const frames = movie(lum);
  const me = ++playing;
  let f = 0;
  const tick = () => {
    if (me !== playing) return;
    drawFlyFrame(frames[Math.min(f, frames.length - 1)]);
    f = (f + 1) % (frames.length + 4);       // hold the full picture a moment before looping
    setTimeout(tick, (LOOK.perFrame * 20) * 2);
  };
  tick();
  return () => { if (me === playing) { playing++; drawFlyFrame(frames[frames.length - 1]); } };
}

// ---- a test ---------------------------------------------------------------------------------------------
interface Result { name: string; thumb: string; counts: Counts; score: number; verdict: Verdict; z: Record<Group, number>; pic: HTMLCanvasElement; heat: HTMLCanvasElement }
const history: Result[] = [];
let current: Result | null = null;
let pending: { img: CanvasImageSource & { width: number; height: number }; name: string } | null = null;
let busy = false;

const EMOJI: Record<Verdict, string> = { flee: "💨", turn: "👀", back: "↩️", walk: "🚶", shrug: "🤷" };
const GROUP_LABEL: Record<Group, string> = { escape: "flytest.result.escape", turn: "flytest.result.turnG", back: "flytest.result.backG", walk: "flytest.result.walkG" };

async function test(img: CanvasImageSource & { width: number; height: number }, name: string): Promise<void> {
  if (busy) return;
  stageEl.hidden = false;
  dropEl.classList.add("small");
  const big = cover(img, PW, PH);
  picCv.getContext("2d")!.drawImage(big, 0, 0);
  const lum = flyLum(cover(img, W, H).getContext("2d")!.getImageData(0, 0, W, H).data);
  drawHeat(lum);
  if (!ready) { pending = { img, name }; resultEl.hidden = true; waitingEl.hidden = false; return; }
  busy = true;
  againBtn.disabled = cardBtn.disabled = true;
  resultEl.hidden = true; waitingEl.hidden = false;
  waitingEl.textContent = t("flytest.status.looking");
  const stop = playMovie(lum);
  const [r] = await Promise.all([look(lum), new Promise((d) => setTimeout(d, 1200))]);   // let the movie play once
  stop();
  const v = verdict(r.counts);
  const heat = document.createElement("canvas");
  heat.width = PW; heat.height = PH;
  heat.getContext("2d")!.drawImage(heatCv, 0, 0);
  const thumb = cover(img, 96, 54).toDataURL("image/jpeg", 0.8);
  current = { name, thumb, counts: r.counts, score: percentile(r.counts.total), verdict: v.verdict, z: v.z, pic: big, heat };
  history.unshift(current);
  show(current);
  // on a phone the result sits below the picture: bring it up
  if (innerWidth < 900) resultEl.closest(".card")?.scrollIntoView({ behavior: "smooth", block: "start" });
  statusEl.textContent = t("flytest.status.looked", { ms: r.ms });
  busy = false;
  againBtn.disabled = cardBtn.disabled = false;
}

function show(r: Result): void {
  waitingEl.hidden = true; resultEl.hidden = false;
  scoreEl.textContent = String(r.score);
  beatsEl.textContent = t("flytest.result.beats", { p: r.score });
  verdictEl.textContent = `${EMOJI[r.verdict]} ${t(`flytest.result.${r.verdict}`)}`;
  lineEl.textContent = t(`flytest.result.${r.verdict}Line`);
  spikesEl.textContent = t("flytest.result.spikes", { n: Math.round(r.counts.total).toLocaleString() });
  barsEl.innerHTML = "";
  for (const g of Object.keys(GROUP_LABEL) as Group[]) {
    const z = Math.max(-3, Math.min(3, r.z[g]));
    const row = document.createElement("div");
    row.className = "zrow";
    const left = z < 0 ? 50 + (z / 3) * 50 : 50, width = (Math.abs(z) / 3) * 50;
    row.innerHTML = `<span class="zl"></span><span class="zbar"><i style="left:${left}%;width:${width}%" class="${z >= 0 ? "up" : "down"}"></i><b></b></span><span class="zn mono">${z >= 0 ? "+" : ""}${z.toFixed(1)}</span>`;
    row.querySelector(".zl")!.textContent = t(GROUP_LABEL[g]);
    barsEl.append(row);
  }
  renderHistory();
}

function renderHistory(): void {
  historyBox.hidden = history.length < 1;
  historyEl.innerHTML = "";
  const best = Math.max(...history.map((h) => h.score));
  for (const h of history.slice(0, 12)) {
    const li = document.createElement("li");
    if (h === current) li.classList.add("on");
    const img = document.createElement("img");
    img.src = h.thumb; img.alt = "";
    const nm = document.createElement("span");
    nm.className = "nm"; nm.textContent = h.name;
    const sc = document.createElement("b");
    sc.className = "mono"; sc.textContent = `${EMOJI[h.verdict]} ${h.score}${history.length > 1 && h.score === best ? " ★" : ""}`;
    li.append(img, nm, sc);
    li.onclick = () => {
      current = h;
      picCv.getContext("2d")!.drawImage(h.pic, 0, 0);
      heatCv.getContext("2d")!.clearRect(0, 0, PW, PH);
      heatCv.getContext("2d")!.drawImage(h.heat, 0, 0);
      drawFlyFrame(movie(flyLum(cover(h.pic, W, H).getContext("2d")!.getImageData(0, 0, W, H).data))[LOOK.frames - 1]);
      show(h);
    };
    historyEl.append(li);
  }
}

// ---- the card -------------------------------------------------------------------------------------------
async function card(r: Result): Promise<Blob> {
  const S = 1080;
  const c = document.createElement("canvas");
  c.width = S; c.height = S;
  const g = c.getContext("2d")!;
  g.fillStyle = "#000"; g.fillRect(0, 0, S, S);
  const iw = S - 120, ih = Math.round((iw * 9) / 16);
  g.drawImage(r.pic, 60, 150, iw, ih);
  g.globalAlpha = 0.85; g.drawImage(r.heat, 60, 150, iw, ih); g.globalAlpha = 1;
  g.strokeStyle = "#1a1d1c"; g.lineWidth = 2; g.strokeRect(60, 150, iw, ih);
  g.fillStyle = "#f4f7f6"; g.font = "700 64px Outfit, Inter, sans-serif"; g.textBaseline = "alphabetic";
  g.fillText("Fly ", 60, 110);
  const fw = g.measureText("Fly ").width;
  g.fillStyle = "#5ef2cc"; g.fillText("Test", 60 + fw, 110);
  const y = 150 + ih + 100;
  g.fillStyle = "#5ef2cc"; g.font = "700 150px Outfit, Inter, sans-serif";
  g.fillText(String(r.score), 60, y + 40);
  const sw = g.measureText(String(r.score)).width;
  g.fillStyle = "#9ba5a1"; g.font = "500 30px Inter, sans-serif";
  g.fillText(t("flytest.result.score"), 80 + sw, y - 40);
  wrap(g, t("flytest.result.beats", { p: r.score }), 80 + sw, y, S - 140 - sw, 36);
  g.fillStyle = "#f4f7f6"; g.font = "700 54px Outfit, Inter, sans-serif";
  g.fillText(`${EMOJI[r.verdict]} ${t(`flytest.result.${r.verdict}`)}`, 60, y + 140);
  g.fillStyle = "#5f6865"; g.font = "500 28px Inter, sans-serif";
  g.fillText(t("flytest.card.made"), 60, S - 50);
  return new Promise((done) => c.toBlob((b) => done(b!), "image/png"));
}
function wrap(g: CanvasRenderingContext2D, text: string, x: number, y: number, maxW: number, lh: number): void {
  let line = "";
  for (const word of text.split(" ")) {
    const test = line ? `${line} ${word}` : word;
    if (g.measureText(test).width > maxW && line) { g.fillText(line, x, y); y += lh; line = word; } else line = test;
  }
  if (line) g.fillText(line, x, y);
}

// ---- controls -------------------------------------------------------------------------------------------
pickBtn.onclick = () => fileIn.click();
fileIn.onchange = () => { const f = fileIn.files?.[0]; if (f) void fromFile(f); fileIn.value = ""; };
dropEl.addEventListener("dragover", (e) => { e.preventDefault(); dropEl.classList.add("over"); });
dropEl.addEventListener("dragleave", () => dropEl.classList.remove("over"));
dropEl.addEventListener("drop", (e) => {
  e.preventDefault(); dropEl.classList.remove("over");
  const f = [...(e.dataTransfer?.files ?? [])].find((x) => x.type.startsWith("image/"));
  if (f) void fromFile(f); else badEl.hidden = false;
});
window.addEventListener("paste", (e) => {
  const f = [...(e.clipboardData?.files ?? [])].find((x) => x.type.startsWith("image/"));
  if (f) void fromFile(f);
});
for (const b of document.querySelectorAll<HTMLButtonElement>("[data-sample]")) {
  b.onclick = () => void test(sample(b.dataset.sample!), b.textContent ?? "");
}
heatBtn.onclick = () => { heatCv.hidden = !heatCv.hidden; heatBtn.classList.toggle("on", !heatCv.hidden); };
againBtn.onclick = () => fileIn.click();
cardBtn.onclick = async () => {
  if (!current) return;
  const url = URL.createObjectURL(await card(current));
  const a = document.createElement("a");
  a.href = url; a.download = "fly-test.png";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
};
