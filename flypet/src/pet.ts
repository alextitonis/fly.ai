// The pet's window: plays the avatar's GIFs, walks along the bottom of the screen, can be grabbed and tossed, and acts out
// what the feeds say (gains, losses, buys and sells). See mood.ts for what makes it react.
import { t } from "./i18n.ts";
import { FEED_LINES, asleepAt, daysTogether, moneyMoves, paceTarget, readFlies, readPrice, type Fly, type Mood, type Reaction } from "./mood.ts";
import { addNote, applyLang, flyFeed, prefs, priceSamples, publicFeed, seenOf, setPrefs, setPriceSamples, setSeen, signedIn, walletFeed } from "./store.ts";
import { setupTalk } from "./talk.ts";
import { setupCoach } from "./coach.ts";
import { itemArt, setupExpeditions } from "./expeditions.ts";
import { CRUMB_MS, CRUMB_SIZE, FOCUS_MS, H, SPRITE, SWAT_MS, W, clampX as clampTo, crumbDelay, crumbEnd, crumbLanded, crumbOver, crumbSpot, crumbStep, fallsOff, focusClock, focusDay, groundY as groundOf, hopDelay, hopSpot, landing, nameOf, perchSpot, perchUntil, span, swatEnd, swatOver, type Win } from "./logic.ts";
import type { ExpView } from "./store.ts";

const native = window.flyNative;                    // vite in a plain browser has no window to move
const fly = document.getElementById("fly") as HTMLImageElement;
const look = document.getElementById("look") as HTMLDivElement;      // the fly + what it wears (mirrored together)
const bubble = document.getElementById("bubble") as HTMLDivElement;
const stage = document.getElementById("stage") as HTMLDivElement;

const POLL_MS = 60_000, PRICE_MS = 5 * 60_000, FRAME_MS = 33, IDLE_TICK_MS = 250;
const WALK_PX = 1.6, GRAVITY = 1.1;
const REACTION_MS = 5_000, QUEUE_MAX = 6;

// ---- the avatar: a folder of GIFs named by public/avatars/<id>/avatar.json; a mood it doesn't have plays idle ----
type Anchors = Record<"head" | "wingL" | "wingR" | "hand" | "feet", [number, number]>;
let avatar = { base: "avatars/default/", moods: {} as Partial<Record<Mood, string>>,
  anchors: { head: [74, 12], wingL: [34, 66], wingR: [124, 66], hand: [46, 118], feet: [80, 150] } as Anchors };
let mood: Mood = "idle", plays = 0;
function play(next: Mood) {
  const file = avatar.moods[next] ?? avatar.moods.idle;
  if (!file) return;
  mood = next;
  fly.src = `${avatar.base}${file}?play=${++plays}`;    // a new URL restarts a GIF from its first frame
  drawHit = null;
}

// ---- saying things ---------------------------------------------------------------------------------------------
let bubbleTimer = 0;
function say(text: string, ms = REACTION_MS) {
  if (prefs().quiet || !prefs().bubbles) return;
  bubble.textContent = text;
  bubble.classList.add("on");
  clearTimeout(bubbleTimer);
  bubbleTimer = window.setTimeout(() => bubble.classList.remove("on"), ms);
}
// the coach's tips (src/coach.ts) show even when the fly is told to be quiet: the player turned the coach on to hear them
function sayCoach(text: string, ms = 9_000) {
  bubble.textContent = text;
  bubble.classList.add("on");
  clearTimeout(bubbleTimer);
  bubbleTimer = window.setTimeout(() => bubble.classList.remove("on"), ms);
}
function notify(text: string) {
  if (prefs().notifications && !prefs().quiet) native?.notify(prefs().name, text);
}

// ---- reactions, one at a time ----------------------------------------------------------------------------------
const queue: Reaction[] = [];
let busyUntil = 0;
function react(r: Reaction) {
  if (queue.length < QUEUE_MAX) queue.push(r);
  if (r.notify) notify(r.text);
  // in the chat on the fly too (2026-11-13): its money and price alerts as its messages (trades come from its log there)
  if (r.kind && r.kind !== "trade") addNote({ at: Date.now(), text: r.text, mood: r.mood, fly: prefs().fly });
  talk.refresh();
}
function nextReaction(now: number) {
  if (now < busyUntil || !queue.length || state === "held" || state === "falling") return;
  const r = queue.shift()!;
  state = "acting";
  busyUntil = now + REACTION_MS;
  play(r.mood);
  say(r.text);
}

// ---- reading the feeds -----------------------------------------------------------------------------------------
async function pollFlies() {
  const p = prefs();
  try {
    // the fly picked in the pet's window (2026-11-13): a Trader Fly or a partner NFT, its trades and its money
    if (p.wallet && p.fly != null) {
      const f = await flyFeed(p.fly);
      if (f.fly) {
        const name = f.who ? `${f.who.name} #${f.who.token}` : null;
        // its money in and out (deposits, withdrawals, refunds, bonuses), told and notified like its trades
        const mkey = `money:${p.fly}`, seen = seenOf(mkey), m = moneyMoves(seen.profit ?? null, seen.lastKeys?.money, f.log ?? [], true);
        setSeen(mkey, { lastAt: {}, lastKeys: { money: m.lastKeys }, profit: m.last });
        m.reactions.forEach(react);
        return follow(`fly:${p.fly}`, [f.fly], true, name ? () => name : undefined);
      }
    }
    if (p.wallet) {
      const flies = (await walletFeed(p.wallet)).flies.filter((f) => f.funded);
      if (flies.length) return follow(`wallet:${p.wallet}`, flies.filter((f) => !p.flies || p.flies.includes(f.id)), true);
    }
    const { top } = await publicFeed();
    if (top) follow("top", [top], false, (id) => t("topFly", { id }));
  } catch { /* offline or the server restarting: the next poll tries again */ }
}
function follow(key: string, flies: Fly[], notifyTrades: boolean, who?: (id: number) => string) {
  const { seen, reactions } = readFlies(seenOf(key), flies, { notify: notifyTrades, minUsd: prefs().minUsd, who });
  setSeen(key, seen);
  reactions.forEach(react);
}
// a newer Fly Pet (electron/main.ts checkUpdate): the fly says so, and it stays in its chat
native?.onUpdate?.((v) => react({ mood: "happy", text: t("updateReady", { v }), notify: false, kind: "money" }));
async function pollPrice() {
  try {
    const { flyai_usd } = await publicFeed();
    if (!(flyai_usd > 0)) return;
    const { samples, reaction } = readPrice(priceSamples(), flyai_usd, Date.now());
    setPriceSamples(samples);
    if (reaction) react(reaction);
  } catch { /* the next poll */ }
}

// ---- moving around ---------------------------------------------------------------------------------------------
type State = "idle" | "walking" | "acting" | "sleeping" | "held" | "falling";
let state: State = "idle";
let x = 0, y = 0, vx = 0, vy = 0, targetX = 0, restUntil = 0;
let floor = { left: 0, right: 1920, top: 0, bottom: 1080 };

async function measure() {
  if (!native) return;
  const a = await native.workArea();
  floor = { left: a.x, right: a.x + a.width, top: a.y, bottom: a.y + a.height };
}
const place = () => native?.place(x, y);
const clampX = (v: number) => clampTo(v, floor);
const groundY = () => groundOf(floor);
/** less motion (issue #58): the setting, or the computer's reduced-motion preference — the same check as talk.ts */
const lessMotion = () => prefs().lessMotion || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
let home = 0;
function setHome(at: number) {
  home = at;
  setPrefs({ homeX: at });
}

let tickTimer = 0;
function wake(): void {
  clearTimeout(tickTimer);
  const busy = state === "falling" || state === "walking" || state === "held";
  // finally, so one throw in tick cannot end the loop and leave the pet frozen
  tickTimer = window.setTimeout(() => { try { tick(); } finally { wake(); } }, busy ? FRAME_MS : IDLE_TICK_MS);
}

function tick() {
  const now = Date.now();
  nextReaction(now);
  if (talking || away || game) return;                 // it stays put under its chat; away on a trip or in the swat game, nothing here
  if (perched && state === "idle") {                   // on a window: it sits, then hops down after a while
    if (now >= perched.until) {
      perched = null;
      if (lessMotion()) { y = groundY(); vx = vy = 0; state = "idle"; restUntil = now + 1500; setHome(x); play("idle"); place(); }
      else { state = "falling"; vx = (Math.random() - 0.5) * 6; vy = -3; play("fall"); }
    }
    return;
  }
  if (state === "falling") {
    if (lessMotion()) { y = groundY(); vx = vy = 0; state = "idle"; restUntil = now + 1500; setHome(x); play("idle"); place(); return; }
    vy += GRAVITY; x = clampX(x + vx); y += vy;
    if (y >= groundY()) {
      y = groundY();
      const l = landing(vx, vy);
      vx = l.vx; vy = l.vy;
      if (l.rest) { state = "idle"; restUntil = now + 1500; setHome(x); play("idle"); }
    }
    place();
  } else if (state === "acting") {
    if (now >= busyUntil && !queue.length) { state = "idle"; restUntil = now + 1500; play("idle"); }
  } else if (state === "walking") {
    if (lessMotion()) { state = "idle"; restUntil = now + 5000; play("idle"); }   // the switch stops it mid-walk
    else {
      const d = targetX - x;
      if (Math.abs(d) <= WALK_PX) { state = "idle"; restUntil = now + 4000 + Math.random() * 15000; play("idle"); }
      else { x += Math.sign(d) * WALK_PX; place(); dropTrail(now); }
    }
  } else if (state === "sleeping") {
    if (!asleepAt(new Date().getHours())) { state = "idle"; restUntil = now + 1000; play("wave"); say(t("gm", { day: daysTogether(prefs().born, now) + 1 })); }
  } else if (state === "idle" && now >= restUntil && !focusUntil && tryPerch(now)) {
    // it flew up onto the window in front (sitting on your windows)
  } else if (state === "idle" && now >= restUntil && focusUntil) {
    restUntil = now + 5000;                            // focus time: it stays put and keeps you company
  } else if (state === "idle" && now >= restUntil) {
    if (asleepAt(new Date().getHours())) { state = "sleeping"; play("sleep"); }
    else if (prefs().quiet || lessMotion() || Math.random() < 0.4) restUntil = now + 8000 + Math.random() * 20000;
    else {
      targetX = paceTarget(home, x, Math.random(), clampX(-Infinity), clampX(Infinity));
      look.classList.toggle("left", targetX < x);
      state = "walking";
      play("walk");
    }
  }
}

// ---- the mouse: grab and toss, a click is a pet ----------------------------------------------------------------
let grab: { dx: number; dy: number; startX: number; startY: number; moved: boolean; lastX: number; lastY: number; lastAt: number } | null = null;
fly.addEventListener("contextmenu", (e) => {
  e.preventDefault();
  native?.menu();
});
fly.addEventListener("pointerdown", (e) => {
  if (e.button !== 0) return;
  if (game) { if (game.kind === "swat") swatHit(); return; }   // the swat game: a click is a swat, not a grab
  fly.setPointerCapture(e.pointerId);
  grab = { dx: e.screenX - x, dy: e.screenY - y, startX: e.screenX, startY: e.screenY, moved: false, lastX: e.screenX, lastY: e.screenY, lastAt: Date.now() };
});
fly.addEventListener("pointermove", (e) => {
  if (!grab) return;
  if (!grab.moved && Math.hypot(e.screenX - grab.startX, e.screenY - grab.startY) < 4) return;
  if (!grab.moved) { if (talking) closeTalk(); perched = null; grab.moved = true; state = "held"; play("held"); }
  const at = Date.now(), dt = Math.max(1, at - grab.lastAt);
  vx = ((e.screenX - grab.lastX) / dt) * FRAME_MS;
  vy = ((e.screenY - grab.lastY) / dt) * FRAME_MS;
  grab.lastX = e.screenX; grab.lastY = e.screenY; grab.lastAt = at;
  x = e.screenX - grab.dx; y = e.screenY - grab.dy;
  place();
});
fly.addEventListener("pointerup", () => {
  const was = grab;
  grab = null;
  if (!was) return;
  if (was.moved) {
    if (lessMotion()) { y = groundY(); vx = vy = 0; state = "idle"; restUntil = Date.now() + 1500; setHome(x); play("idle"); place(); }
    else { state = "falling"; play("fall"); wake(); }
    void measure();
    return;
  }
  // a click opens its chat (2026-11-13, the user: "the chat etc to be on itself"), or closes it
  if (talking) { closeTalk(); return; }
  openTalk();
});
function feed() {
  state = "acting"; busyUntil = Date.now() + 3000;
  play("eat");
  say(t(FEED_LINES[Math.floor(Math.random() * FEED_LINES.length)]), 3000);
  if (signedIn() && prefs().fly != null) void expeditions.feed();   // once a UTC day it's worth a little pet XP
}

// ---- the swat game (2026-11-18): 20 seconds, the fly darts around the screen, every click on it counts ---------------
const BEST = "swatBest";
let game: { kind: "swat" | "crumb"; until: number; score: number; timer: number } | null = null;
function swatGame() {
  if (game || away) return;
  closeTalk();
  perched = null;
  game = { kind: "swat", until: Date.now() + SWAT_MS, score: 0, timer: 0 };
  native?.round?.(SWAT_MS);               // the window cannot take focus, so Escape is held for the round
  sayCoach(t("g.start"), 2500);
  game.timer = window.setTimeout(hop, 1200);
}
function hop() {
  if (!game) return;
  if (swatOver(Date.now(), game.until)) { endGame(); return; }
  if (lessMotion()) { game.timer = window.setTimeout(hop, 500); return; }   // it stays put: still clickable, still timed
  ({ x, y } = hopSpot(floor, Math.random(), Math.random()));
  look.classList.toggle("left", Math.random() < 0.5);
  place(); play("walk");
  // faster as the seconds run out
  game.timer = window.setTimeout(hop, hopDelay(Date.now(), game.until));
}
function swatHit() {
  if (!game) return;
  game.score++;
  play("rugged");
  sayCoach(`💥 ${game.score}`, 700);
  clearTimeout(game.timer);
  game.timer = window.setTimeout(hop, 250);
}
function endGame() {
  if (!game) return;
  const kind = game.kind, score = game.score;
  clearTimeout(game.timer);
  if (kind === "crumb") { clearCrumb(); window.clearTimeout(crumbHardEnd); crumbHardEnd = 0; }   // the falling crumbs go with it
  game = null;
  native?.round?.(0);                     // the round is over: Escape belongs to the rest of the desktop again
  const key = kind === "crumb" ? CRUMB_BEST : BEST;
  let best = 0;
  try { best = Number(localStorage.getItem(key)) || 0; } catch { /* private */ }
  const end = kind === "crumb" ? crumbEnd(score, best) : swatEnd(score, best);
  if (end.record) { try { localStorage.setItem(key, String(end.best)); } catch { /* private */ } }
  x = home; y = groundY(); place();
  state = "acting"; busyUntil = Date.now() + 3000; play(end.mood);
  sayCoach(t(end.line, end.vars), 5000);
}

// ---- the crumb game (issue #59): 30 seconds, crumbs fall inside the pet window, click one to catch it ---------------
const CRUMB_BEST = "crumbBest";
let crumbs: { el: HTMLButtonElement; y: number }[] = [];
let crumbFall = 0;
let crumbLastTick = 0;   // when dropCrumbs last ran (issue #59: the fall is timed from this, not from the tick count)
let crumbHardEnd = 0;   // the round ends at CRUMB_MS even if spawnCrumb hasn't checked yet (it only checks every 500–900 ms)
function crumbGame() {
  if (game || away) return;
  closeTalk();
  perched = null;
  game = { kind: "crumb", until: Date.now() + CRUMB_MS, score: 0, timer: 0 };
  sayCoach(t("g.crumbStart"), 2500);
  game.timer = window.setTimeout(spawnCrumb, 600);
  crumbLastTick = Date.now();   // the fall is timed from this round's start, never from a previous round's last tick
  crumbFall = window.setInterval(dropCrumbs, 50);
  native?.round?.(CRUMB_MS);   // the window cannot take focus, so Escape is held for the round (the #105 mechanism)
  window.clearTimeout(crumbHardEnd);
  crumbHardEnd = window.setTimeout(() => { if (game?.kind === "crumb") endGame(); }, CRUMB_MS);
}
function spawnCrumb() {
  if (!game) return;
  if (crumbOver(Date.now(), game.until)) { endGame(); return; }
  const spot = crumbSpot(Math.random());
  const b = document.createElement("button");
  b.type = "button";
  b.className = "crumb";
  b.textContent = "🍪";
  b.style.left = `${spot.x}px`;
  b.style.top = `${spot.y}px`;
  b.addEventListener("click", () => crumbHit(b));
  stage.append(b);
  crumbs.push({ el: b, y: spot.y });
  // faster as the seconds run out
  game.timer = window.setTimeout(spawnCrumb, crumbDelay(Date.now(), game.until));
}
function dropCrumbs() {
  if (!game) return;
  const now = Date.now();   // one clock read per tick: every crumb steps by the time that actually passed (issue #59)
  for (const c of [...crumbs]) {
    c.y = crumbStep(c.y, now, crumbLastTick);
    if (crumbLanded(c.y)) { c.el.remove(); crumbs = crumbs.filter((x) => x !== c); continue; }   // missed: it just goes
    c.el.style.top = `${c.y}px`;
  }
  crumbLastTick = now;
}
function crumbHit(b: HTMLButtonElement) {
  if (!game) return;
  const c = crumbs.find((x) => x.el === b);
  if (!c) return;
  b.remove();
  crumbs = crumbs.filter((x) => x !== c);
  game.score++;
  play("eat");
  sayCoach(`🍪 ${game.score}`, 700);
}
/** clear the falling crumbs (a game over, or a trip starting mid-game) */
function clearCrumb() {
  window.clearInterval(crumbFall);
  crumbFall = 0;
  crumbLastTick = 0;   // no stale timestamp survives into the next round (crumbGame sets it again at the start)
  for (const c of crumbs) c.el.remove();
  crumbs = [];
}

// ---- focus time (2026-11-18): 25 minutes where it sits still beside you; it cheers when the time is up ---------------
let focusUntil = 0, focusTimer = 0;
const focusTag = document.getElementById("focus") as HTMLDivElement;
function focusStart() {
  if (away || game) return;
  closeTalk();
  comeDown();
  focusUntil = Date.now() + FOCUS_MS;
  if (state === "walking") { state = "idle"; play("idle"); }
  sayCoach(t("f.on"), 4000);
  focusShow();
  window.clearTimeout(focusTimer);                    // the countdown ticks only while focus time runs (issue #60)
  focusTimer = window.setTimeout(focusTick, 1000);
}
function focusTick() {
  focusTimer = 0;
  if (!focusUntil) return;
  if (Date.now() >= focusUntil) { focusStop(true); return; }
  focusShow();
  focusTimer = window.setTimeout(focusTick, 1000);
}
function focusShow() {
  focusTag.hidden = !focusUntil || talking;
  if (focusUntil) {
    focusTag.textContent = t("f.left", { time: focusClock(focusUntil, Date.now()) });
  }
}
function focusStop(done: boolean) {
  if (!focusUntil) return;
  focusUntil = 0;
  window.clearTimeout(focusTimer); focusTimer = 0;
  focusShow();
  if (!done) { say(t("f.stop"), 2500); return; }
  const key = focusDay(Date.now());
  let n = 1;
  try { n = (Number(localStorage.getItem(key)) || 0) + 1; localStorage.setItem(key, String(n)); } catch { /* private */ }
  state = "acting"; busyUntil = Date.now() + 4000; play("moon");
  sayCoach(t("f.done", { n }), 8000);
  notify(t("f.done", { n }));
}
focusTag.addEventListener("click", () => focusStop(false));

// ---- sitting on your windows (2026-11-18, Windows): now and then it flies up onto the title bar of the window in front;
// when you move that window (or switch to another) it falls off and lands back on the ground --------------------------
let front: Win | null = null, perched: (Win & { until: number }) | null = null;
function tryPerch(now: number): boolean {
  const w = front;
  if (!w || !prefs().perch || prefs().quiet || talking || away || game || Math.random() > 0.3) return false;
  const spot = perchSpot(w, floor, Math.random());      // its feet on the window's top edge
  if (!spot) return false;                               // no room above it (maximized-like) or too small
  ({ x, y } = spot);
  perched = { ...w, until: perchUntil(now, Math.random()) };
  place();
  state = "acting"; busyUntil = now + 1500; play("wave");
  return true;
}
function onFront(w: Win | null) {
  const was = front;
  front = w;
  if (!perched) return;
  if (fallsOff(perched, was, w)) {
    // its window moved or went away: it buzzes off and falls to the ground
    perched = null;
    if (lessMotion()) { y = groundY(); vx = vy = 0; state = "idle"; restUntil = Date.now() + 1500; setHome(x); play("idle"); place(); }
    else { state = "falling"; vx = (Math.random() - 0.5) * 8; vy = -5; play("fall"); wake(); }
  }
}
/** a perch cancelled by focus time or the perch/quiet setting: back on the ground, not left at window height (from #386) */
function comeDown() {
  if (!perched) return;
  perched = null;
  vx = vy = 0; y = groundY(); setHome(x);
  if (!talking) place();      // closeTalk() re-places the small window at the grounded y itself
}

// A transparent window still catches clicks, so it lets them through except over the fly's own pixels. The native side
// sends the cursor (electron/main.ts).
let drawHit: ImageData | null = null, drawHitAt = 0;
const probe = document.createElement("canvas");
probe.width = probe.height = SPRITE;
function overFly(cx: number, cy: number): boolean {
  if (away) return false;
  const r = fly.getBoundingClientRect();
  const px = Math.floor(cx - r.left), py = Math.floor(cy - r.top);
  if (px < 0 || py < 0 || px >= SPRITE || py >= SPRITE) return false;
  if (drawHit && Date.now() - drawHitAt >= 500) drawHit = null;   // GIFs move on; the mask follows (checked here, no timer: issue #60)
  if (!drawHit) {
    const c = probe.getContext("2d", { willReadFrequently: true })!;
    c.clearRect(0, 0, SPRITE, SPRITE);
    c.imageSmoothingEnabled = false;
    try { c.drawImage(fly, 0, 0, SPRITE, SPRITE); drawHit = c.getImageData(0, 0, SPRITE, SPRITE); drawHitAt = Date.now(); } catch { return true; }
  }
  const sx = look.classList.contains("left") ? SPRITE - 1 - px : px;
  // a few pixels of slack, so thin legs and antennae can be grabbed
  for (let dy = -3; dy <= 3; dy += 3) for (let dx = -3; dx <= 3; dx += 3) {
    const qx = sx + dx, qy = py + dy;
    if (qx >= 0 && qy >= 0 && qx < SPRITE && qy < SPRITE && drawHit.data[(qy * SPRITE + qx) * 4 + 3] > 40) return true;
  }
  return false;
}
let passing: boolean | null = null;
function pass(through: boolean) {
  if (through === passing) return;
  passing = through;
  native?.setIgnore(through);
}

// ---- its chat, on the fly (src/talk.ts) ---------------------------------------------------------------------------
// The window grows around the fly for the panel (the fly stays where it is on the screen) and takes the keyboard.
const TALK_W = 380, TALK_H = 630;
const talkBox = document.getElementById("talk") as HTMLDivElement;
let talking = false;
// ---- expeditions (src/expeditions.ts): what it wears, and trips on the server's clock ---------------------------------
const wingsBox = document.getElementById("wings") as HTMLDivElement, wearBox = document.getElementById("wear") as HTMLDivElement;
const awayTag = document.getElementById("away") as HTMLDivElement, gift = document.getElementById("gift") as HTMLDivElement;
let away = false, trailItem: { id: string; glyph: string } | null = null;
const lootWaiting = () => { const tr = expeditions.view()?.me.trip; return !!tr && tr.ends_at <= Date.now(); };
/** an item's pixel art pinned at an anchor of the sprite */
const artAt = (it: { id: string; glyph: string }, [ax, ay]: [number, number], px: number, flip = false) => {
  const e = itemArt(it, px);
  e.classList.add("wear-g");
  e.style.left = `${ax}px`; e.style.top = `${ay}px`;
  if (flip) e.style.transform = "translate(-50%, -50%) scaleX(-1)";
  return e;
};
/** put on what it wears: hat on the head, wings behind, an extra by its hand, the bubble's colors, a set's glow */
function dress(v: ExpView | null) {
  const eq = v?.me.equipped ?? {}, item = (id?: string) => (id ? v?.items.find((i) => i.id === id) : undefined);
  const a = avatar.anchors, hat = item(eq.hat), wings = item(eq.wings), acc = item(eq.acc), bub = item(eq.bubble);
  wingsBox.replaceChildren(...(wings ? [artAt(wings, a.wingL, 44, true), artAt(wings, a.wingR, 44)] : []));
  wearBox.replaceChildren(...[hat && artAt(hat, a.head, 44), acc && artAt(acc, a.hand, 30)].filter((n): n is HTMLElement => !!n));
  trailItem = item(eq.trail) ?? null;
  bubble.classList.toggle("skin", !!bub?.colors);
  if (bub?.colors) { bubble.style.setProperty("--bub-bg", bub.colors.bg); bubble.style.setProperty("--bub-ink", bub.colors.ink); }
  look.classList.toggle("set", (v?.me.sets.length ?? 0) > 0);
}
/** its trail: a few glyphs left behind it while it walks (CSS only, gone in a second). Dropped from the
 * walking tick, which already runs at frame rate then, instead of a timer waking all day (issue #60) */
let trailAt = 0;
function dropTrail(now: number) {
  if (!trailItem || away || talking || state !== "walking" || now - trailAt < 380) return;
  trailAt = now;
  const e = itemArt(trailItem, 20), toLeft = look.classList.contains("left");
  e.classList.add("trail");
  e.style.left = `${W / 2 + (toLeft ? 40 : -56)}px`;
  e.style.setProperty("--dx", `${toLeft ? 24 : -24}px`);
  document.getElementById("stage")!.append(e);
  setTimeout(() => e.remove(), 1300);
}

const placeName = (v: ExpView | null, id: string) => { const p = v?.places.find((x) => x.id === id); return p ? nameOf(p.names) : id; };
const NOTIFIED = "expBack";
/** away while a trip runs; back (a gift over its head, one notification) once it ends */
let tripTimer = 0;
function syncTrip(v: ExpView | null) {
  const tr = v?.me.trip ?? null, out = !!tr && tr.ends_at > Date.now();
  // the pill countdown and the moment it's back need a 1 s tick only while a trip runs; a trip starting
  // or ending reaches here through changed()/the left timeout, which re-arms or stops it (issue #60)
  window.clearTimeout(tripTimer); tripTimer = 0;
  if (out && !look.classList.contains("leaving")) tripTimer = window.setTimeout(() => syncTrip(expeditions.view()), 1000);
  if (out && !away) {
    endGame();                                         // it leaves: no round can run while it is away
    away = true;
    if (state === "walking" || state === "falling" || state === "held") { vx = vy = 0; y = groundY(); place(); state = "idle"; }
    document.body.classList.add("away");
  } else if (!out && away) {
    away = false;
    document.body.classList.remove("away");
    look.classList.remove("leaving");
    look.classList.add("landing");
    setTimeout(() => look.classList.remove("landing"), 800);
    if (tr) { state = "acting"; busyUntil = Date.now() + 3000; play("happy"); }
  }
  awayTag.hidden = !out;
  if (out) awayTag.textContent = `🧭 ${placeName(v, tr!.place)} · ${span(tr!.ends_at - Date.now())}`;
  gift.hidden = !(tr && !out);
  if (tr && !out) {
    let told: number | null = null;
    try { told = Number(localStorage.getItem(NOTIFIED)) || null; } catch { /* private */ }
    if (told !== tr.id) {
      try { localStorage.setItem(NOTIFIED, String(tr.id)); } catch { /* private */ }
      const where = placeName(v, tr.place);
      say(t("x.backBubble", { place: where }), 8000);
      notify(t("x.backNote", { place: where }));
      addNote({ at: Date.now(), text: t("x.backNote", { place: where }), mood: "happy", fly: prefs().fly });
    }
  }
}
const expeditions = setupExpeditions({
  changed: (v) => { dress(v); syncTrip(v); },
  left: (where, ms) => {
    // it flies up and away; the chat closes so you see it go
    closeTalk();
    say(t("x.leftBubble", { place: placeName(expeditions.view(), where), time: span(ms) }), 5000);
    play("wave");
    away = true;                                       // still for the take-off; the pill shows once it's gone
    look.classList.add("leaving");
    // less motion: it snaps away at once, so no 1200 ms wait before the trip pill shows
    setTimeout(() => { away = false; look.classList.remove("leaving"); syncTrip(expeditions.view()); }, lessMotion() ? 0 : 1200);
  },
  claimed: () => { gift.hidden = true; talk.refresh(); },
  fed: (xp) => {
    state = "acting"; busyUntil = Date.now() + 3000; play("eat");
    say(xp > 0 ? t("x.fedSay", { n: xp }) : t(FEED_LINES[Math.floor(Math.random() * FEED_LINES.length)]), 3000);
  },
  swat: () => swatGame(),
  crumb: () => crumbGame(),
  focus: () => focusStart(),
  onSignedOut: () => { closeTalk(); native?.openPanel(); },
});
// (the pill countdown timer lives in syncTrip: it runs only while a trip does)
const talk = setupTalk(talkBox, { onClose: () => closeTalk(), onSignedOut: () => { closeTalk(); native?.openPanel(); },
  coach: (q?: string) => coach.hint(q), coachMode: () => coach.toggle(), coachOn: () => coach.isOn(), coachVoice: () => coach.voice(),
  coachCanRate: () => coach.canRate(), coachRate: (good: boolean, why?: string) => coach.rate(good, why), exp: expeditions });
// the game coach (src/coach.ts): looks at the picked game window, suggests in the bubble and in the chat
const coach = setupCoach({
  say: (text) => {
    sayCoach(text);
    if (!talking && (state === "idle" || state === "walking")) { state = "acting"; busyUntil = Date.now() + 2500; play("wave"); }
  },
  note: (text) => { addNote({ at: Date.now(), text, mood: "wave", fly: null }); talk.refresh(); },
  think: (on) => { if (on) sayCoach(t("c.thinking"), 20_000); },
  state: () => talk.refresh(),
});
const inside = (e: HTMLElement, cx: number, cy: number) => {
  if (e.hidden) return false;
  const r = e.getBoundingClientRect();
  return cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom;
};
function openTalk(what?: string) {
  endGame();                                           // the chat takes the keyboard: the round is over
  if (!signedIn() || prefs().fly == null) { native?.openPanel(); return; }
  if (!what && lootWaiting()) what = "exp";           // back from a trip: its finds first
  if (talking) { talk.open(what); return; }
  talking = true;
  if (state === "walking" || state === "falling" || state === "held") { vx = vy = 0; y = groundY(); }
  state = "acting"; busyUntil = Date.now() + 1500;
  play("wave");
  bubble.classList.remove("on");
  document.body.classList.add("talking");
  native?.frame(x + W / 2 - TALK_W / 2, y + H - TALK_H, TALK_W, TALK_H);
  native?.petFocus(true);
  talk.open(what);
}
function closeTalk() {
  if (!talking) return;
  talking = false;
  talk.close();
  document.body.classList.remove("talking");
  native?.petFocus(false);
  place();                                             // back to its own small window
  state = "idle"; restUntil = Date.now() + 3000;
  play("idle");
}

// ---- start -----------------------------------------------------------------------------------------------------
async function start() {
  // the native side starts with mining off and hears the owner's choice from here, at start and when settings change it
  const applyPrefs = () => {
    applyLang();
    native?.compute(prefs().mineOn, prefs().mineAnyTime);
  };
  applyPrefs();
  window.addEventListener("storage", applyPrefs);
  const res = await fetch("avatars/default/avatar.json");
  const a = await res.json();
  avatar = { base: "avatars/default/", moods: a.moods, anchors: { ...avatar.anchors, ...(a.anchors ?? {}) } };
  dress(expeditions.view());                         // the last look kept, before the server answers
  play("wave");
  fly.addEventListener("load", () => { drawHit = null; });

  await measure();
  x = clampX(prefs().homeX ?? floor.right - W - 40);
  home = x;
  y = groundY();
  place();
  state = "acting"; busyUntil = Date.now() + 4000;

  const p = prefs(), day = daysTogether(p.born, Date.now());
  say(day === 0 ? t("hello") : t("missed", { name: p.name, day: day + 1 }), 6000);

  // Full rate only while something is actually moving: a fall needs its physics step, a walk its step,
  // and a held fly follows the pointer. Idle, asleep, perched or away, tick only compares timestamps with
  // the clock, so waking it four times a second instead of thirty looks identical and costs a fraction.
  // wake() is there so a release can start a fall at once instead of waiting for the next idle tick.
  wake();
  setTimeout(() => { void pollFlies(); void pollPrice(); }, 2000);
  // always asks to sign in, then for the fly (2026-11-13): the pet's window opens until both are done
  if (!signedIn() || prefs().fly == null) setTimeout(() => native?.openPanel(), 1500);
  window.addEventListener("storage", () => talk.refresh());
  let followed = prefs().fly;
  window.addEventListener("storage", () => { if (prefs().fly !== followed) { followed = prefs().fly; void pollFlies(); } });
  setInterval(() => { void pollFlies(); }, POLL_MS);
  // expeditions: read at start, when the fly changes, and every few minutes (one small read)
  const expLoad = () => { if (signedIn() && prefs().fly != null) void expeditions.load(); };
  setTimeout(expLoad, 2500);
  setInterval(expLoad, 5 * 60_000);
  let expFly = prefs().fly;
  window.addEventListener("storage", () => { if (prefs().fly !== expFly) { expFly = prefs().fly; expLoad(); } });
  awayTag.addEventListener("click", () => openTalk("exp"));
  gift.addEventListener("click", () => openTalk("exp"));
  setInterval(() => { void pollPrice(); }, PRICE_MS);
  setInterval(() => { void measure(); }, 60_000);

  native?.onCursor((c) => {
    if (grab) return pass(false);
    // while crumbs fall, the whole window catches clicks: a crumb moves ~7 px between cursor polls (up to 35 px
    // when a tick is late), so the hit list can lag it and a click on a crumb that just moved would reach the app
    // behind (issue #59: never send input out)
    if (game?.kind === "crumb") return pass(false);
    pass(!(c.inside && (overFly(c.x, c.y) || inside(talkBox, c.x, c.y) || (bubble.classList.contains("on") && inside(bubble, c.x, c.y))
      || inside(awayTag, c.x, c.y) || inside(gift, c.x, c.y) || inside(focusTag, c.x, c.y)
      || crumbs.some((cr) => inside(cr.el, c.x, c.y)))));   // a falling crumb catches the click, not the app behind
  });
  native?.onOpen((what) => openTalk(what === "exp" ? "exp" : undefined));
  bubble.addEventListener("click", () => openTalk());
  native?.onQuiet((on) => { setPrefs({ quiet: on }); });
  native?.onFeed(feed);
  // sitting on your windows: the native watcher runs only while the setting is on (Windows)
  native?.onPerch?.((w) => onFront(w));
  let perchOn: boolean | null = null;
  const perchSync = () => { const on = prefs().perch !== false && !prefs().quiet; if (on !== perchOn) { perchOn = on; native?.perch?.(on); if (!on) { front = null; comeDown(); } } };
  perchSync();
  window.addEventListener("storage", perchSync);
  native?.onCoach((what) => { if (what === "toggle") coach.toggle(); else if (what === "voice") coach.voice(); else coach.hint(); });
  native?.onEscape?.(() => endGame());     // only arrives while a round runs; otherwise a no-op

  // in a dev browser: flypet.react("rugged", "...") acts anything out, flypet.crumb() starts the crumb game
  if (import.meta.env.DEV) Object.assign(window, { flypet: { react: (m: Mood, text: string) => react({ mood: m, text, notify: false }), feed, crumb: () => crumbGame() } });
}
void start();
