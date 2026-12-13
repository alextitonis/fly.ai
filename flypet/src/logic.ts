// The pet's own game logic as small pure functions (issue #57): no DOM, no timers, no storage. pet.ts and expeditions.ts
// call these; logic.test.ts checks them (npm test). Random numbers come in as arguments, so a test can pick them.
import { currentLang, LANGS, t, type Key } from "./i18n.ts";
import type { Names6 } from "./store.ts";

/** the pet's window and the sprite inside it, in px */
export const W = 300, H = 300, SPRITE = 160;
export type Floor = { left: number; right: number; top: number; bottom: number };

/** x kept so the sprite stays on the screen */
export const clampX = (v: number, f: Floor) => Math.min(f.right - W / 2 - SPRITE / 2, Math.max(f.left - W / 2 + SPRITE / 2, v));
/** y of the window when the fly stands on the bottom of the work area */
export const groundY = (f: Floor) => f.bottom - H;

// ---- falling: what happens when it reaches the ground ----------------------------------------------------------
export const BOUNCE = 0.35;
/** a fast fall bounces (35% back up, 60% of its sideways speed); a slow one comes to rest */
export function landing(vx: number, vy: number): { vx: number; vy: number; rest: boolean } {
  return vy > 6 ? { vx: vx * 0.6, vy: -vy * BOUNCE, rest: false } : { vx: 0, vy: 0, rest: true };
}

// ---- the swat game ---------------------------------------------------------------------------------------------
export const SWAT_MS = 20_000;
/** where it darts: anywhere along the screen, up to 600 px above the ground (rx, ry in [0, 1)) */
export function hopSpot(f: Floor, rx: number, ry: number): { x: number; y: number } {
  const spanY = Math.max(0, groundY(f) - f.top - 40);
  return { x: clampX(f.left + rx * (f.right - f.left - W), f), y: groundY(f) - ry * Math.min(spanY, 600) };
}
/** the game is over once its 20 seconds are up */
export const swatOver = (now: number, until: number) => now >= until;
/** the wait before the next hop: 1050 ms at the start, 450 ms at the end */
export const hopDelay = (now: number, until: number) => 450 + 600 * ((until - now) / SWAT_MS);
/** game over: the best score kept, how it reacts and what it says — the two games differ only in their lines */
export function gameEnd(score: number, best: number, recordLine: Key, scoreLine: Key): { best: number; record: boolean; mood: "moon" | "happy"; line: Key; vars: Record<string, number> } {
  const record = score > best;
  return {
    best: Math.max(best, score),
    record,
    mood: record ? "moon" : "happy",
    line: record && best > 0 ? recordLine : scoreLine,
    vars: record && best > 0 ? { n: score } : { n: score, best: Math.max(best, score) },
  };
}
/** game over: the best score kept, how it reacts and what it says */
export const swatEnd = (score: number, best: number) => gameEnd(score, best, "g.newBest", "g.score");

// ---- the crumb game (issue #59): 30 seconds, crumbs fall inside the pet window, click one to catch it ------------
export const CRUMB_MS = 30_000;
export const CRUMB_SPEED = 140;             // px per second, down the 300 px window
export const CRUMB_SIZE = 28;               // px across
/** where a crumb appears: across the window, just above the top edge (rx in [0, 1)) */
export function crumbSpot(rx: number): { x: number; y: number } {
  return { x: 4 + rx * (W - CRUMB_SIZE - 8), y: -CRUMB_SIZE };
}
/** how far down it has fallen after dt ms */
export const crumbY = (y0: number, dtMs: number) => y0 + (CRUMB_SPEED * dtMs) / 1000;
/** the longest one fall tick may count (issue #59): a tab throttled for seconds must not teleport crumbs past the
 * ground in a single tick — 250 ms still covers a busy machine's 65-70 ms ticks in full */
export const CRUMB_DT_MAX = 250;
/** one fall tick from real elapsed time, not the nominal 50 ms: a laggy tick moves the crumb by the time that
 * actually passed, so the fall stays 140 px/s on any machine (now/lastTick are Date.now() ms) */
export const crumbStep = (y0: number, now: number, lastTick: number) => crumbY(y0, Math.min(Math.max(now - lastTick, 0), CRUMB_DT_MAX));
/** it is gone once it reaches the ground (the fly stands on the bottom edge) */
export const crumbLanded = (y: number) => y >= H - CRUMB_SIZE;
/** the game is over once its 30 seconds are up */
export const crumbOver = (now: number, until: number) => now >= until;
/** the wait before the next crumb: 900 ms at the start, 500 ms at the end */
export const crumbDelay = (now: number, until: number) => 500 + 400 * ((until - now) / CRUMB_MS);
/** game over: the best score kept, how it reacts and what it says */
export const crumbEnd = (score: number, best: number) => gameEnd(score, best, "g.crumbNewBest", "g.crumbScore");

/** Every event that ends a Swat round. The round borrows Escape from the desktop for its length, so
 * each of these hands the key back; only a start takes it. */
export type RoundEvent = "start" | "timer" | "escape" | "trip" | "chat" | "crash" | "reload" | "quit";
export const ROUND_ENDS = ["timer", "escape", "trip", "chat", "crash", "reload", "quit"] as const;
/** whether main should be holding Escape after this event: only a start holds it, every end lets go */
export const holdsEscape = (e: RoundEvent): boolean => e === "start";

// ---- focus time ------------------------------------------------------------------------------------------------
export const FOCUS_MS = 25 * 60_000;
/** the time left on the pill, m:ss, never below 0:00 */
export function focusClock(until: number, now: number): string {
  const s = Math.max(0, Math.ceil((until - now) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
/** the storage key a finished session counts against: the UTC day it finished on */
export const focusDay = (now: number) => `focus:${new Date(now).toISOString().slice(0, 10)}`;

// ---- sitting on your windows -----------------------------------------------------------------------------------
export type Win = { id: string; x: number; y: number; width: number; height: number };
/** where it sits on a window's top edge (r in [0, 1)), or null with no room above it or a window too small */
export function perchSpot(w: Win, f: Floor, r: number): { x: number; y: number } | null {
  if (w.y - H + 8 < f.top || w.width < SPRITE + 40) return null;
  return { x: clampX(w.x + 20 + r * Math.max(0, w.width - SPRITE - 40) - (W - SPRITE) / 2, f), y: w.y - H + 6 };
}
/** when it hops down by itself: 45 to 120 s after it landed (r in [0, 1)) */
export const perchUntil = (now: number, r: number) => now + 45_000 + r * 75_000;
/** whether a new front window means it falls off: its window went away, or moved more than 3 px, or another came in
 * front after its own was reported (a 1-2 px jitter keeps it sitting) */
export function fallsOff(perched: Win, was: Win | null, w: Win | null): boolean {
  const moved = !w || w.id !== perched.id || Math.abs(w.x - perched.x) > 3 || Math.abs(w.y - perched.y) > 3;
  return moved && (was?.id === perched.id || !w);
}

// ---- the expeditions card --------------------------------------------------------------------------------------
/** a name in a language (the data keeps them in LANGS order); the English one when that language has none */
export const nameIn = (names: Names6, lang: string) => names[Object.keys(LANGS).indexOf(lang)] || names[0];
/** a name in the app's language */
export const nameOf = (names: Names6) => nameIn(names, currentLang());
/** 15m, 1h, 1h 20m (rounded up to the minute, at least 1m) */
export function span(ms: number): string {
  const m = Math.max(1, Math.ceil(ms / 60_000)), h = Math.floor(m / 60), r = m % 60;
  return h ? (r ? `${t("x.hour", { n: h })} ${t("x.min", { n: r })}` : t("x.hour", { n: h })) : t("x.min", { n: m });
}
/** a trip's countdown: time left, whether it's back, and the bar's percent (0 to 100) */
export function tripState(trip: { started_at: number; ends_at: number }, now: number): { left: number; done: boolean; pct: number } {
  const left = trip.ends_at - now;
  return { left, done: left <= 0, pct: Math.max(0, Math.min(100, Math.round(((now - trip.started_at) / Math.max(1, trip.ends_at - trip.started_at)) * 100))) };
}

// ---- the watch list (panel.ts / talk.ts answer()) ------------------------------------------------------------------
/** the watch list with a token added, or null when the token is new and the list is already full: approving a watch
 * card must never silently drop the token. The old inline merge ([...new Set([...watch, token])].slice(0, max)) kept
 * the old tokens and threw the new one away, while the card still showed "Done" and the Fly Desk was told the fly
 * "now watches" it — and the fly's model can still propose a 6th card, since its own cap is 15, not 5. */
export function addWatch(watch: string[] | undefined, token: string, max: number): string[] | null {
  const lower = token.toLowerCase();
  const have = (watch ?? []).map((x) => x.toLowerCase());
  if (have.includes(lower)) return watch ?? [];
  if (have.length >= max) return null;
  return [...(watch ?? []), lower];
}

// ---- which flies to follow (settings.ts) --------------------------------------------------------
/** the saved choice after ticking or unticking one fly: null = all of the wallet's flies.
 * A saved choice can name a fly the wallet no longer has (sold, moved): that stale id must not
 * count towards "all of them", or ticking one fly silently follows every fly. */
export function toggleFly(chosen: number[] | null, ids: number[], id: number, on: boolean): number[] | null {
  const now = [...new Set((chosen ?? ids).filter((x) => ids.includes(x)))];
  const next = on ? [...new Set([...now, id])] : now.filter((x) => x !== id);
  return next.length === ids.length ? null : next;
}

// ---- approving a settings card (talk.ts / panel.ts answer()) --------------------------------------------------
/** a settings card's change, laid over the latest settings instead of the card's own copy of them. A card is built
 * from `before`, and the owner (or another card) may have changed the settings since — saving `after` verbatim
 * would silently undo those changes while the card still shows "Done" (the server replaces the whole document).
 * Only the keys that differ between `before` and `after` move; everything else stays as it is now. Objects merge
 * key by key, arrays and values are replaced whole (as the chat's mergeSettings does), and a key the card removed
 * stays removed. A key the card changed wins over a change made meanwhile — the owner approved this card last. */
export function applySettingsCard(fresh: any, before: any, after: any): any {
  const isObj = (x: any): x is Record<string, any> => x != null && typeof x === "object" && !Array.isArray(x);
  if (!isObj(fresh)) return after;
  if (!isObj(after)) return after;
  if (!isObj(before)) return { ...fresh, ...after };
  const out: Record<string, any> = { ...fresh };
  const same = (a: any, b: any) => JSON.stringify(a) === JSON.stringify(b);
  for (const k of new Set([...Object.keys(before), ...Object.keys(after)])) {
    if (same(before[k], after[k])) continue;                 // the card didn't touch this key: keep the latest
    if (!(k in after)) { delete out[k]; continue; }          // the card removed it
    if (isObj(before[k]) && isObj(after[k]) && isObj(out[k])) out[k] = applySettingsCard(out[k], before[k], after[k]);
    else out[k] = after[k];
  }
  return out;
}

// ---- linking a wallet (panel.ts) --------------------------------------------------------------------------------
/** Whether a failed claim is worth another poll. A dropped connection or the 15 s timeout carries no status,
 * and 408/429/5xx are the server asking again later, so those retry. Any other status (400/401/403/404/410...)
 * is the server refusing this link for good: polling it for the link's whole life only delays the refusal and
 * buries the server's reason, so it is not retried. store.ts's call() throws ServerRefused, which carries the
 * status; the shape is read structurally so this file stays free of store.ts. */
export function claimRetryable(err: unknown): boolean {
  const status = (err as { status?: unknown } | null)?.status;
  return typeof status !== "number" || status === 408 || status === 429 || status >= 500;
}

/** Poll `claim` every `intervalMs` until it reports linked or the deadline passes: the linked result, or null at
 * the deadline. One transient failure (a dropped connection, a slow server) must not end the wait — the link
 * stays good for its whole life and the owner may still be approving it on the site — so a retryable failure is
 * retried on the next poll instead of aborting the link; the old inline loop let the first rejection escape, so
 * a single network blip in ten minutes of polling killed the connect and the approved link was never claimed.
 * A failure `retryable` refuses is not transient, so it escapes at once with the server's error intact instead
 * of being retried in silence until the deadline. now/sleep come in as arguments, so a test can run the clock
 * by hand. */
export async function pollClaim<T>(claim: () => Promise<T>, linked: (r: T) => boolean, deadline: number,
  now: () => number, sleep: (ms: number) => Promise<void>, intervalMs: number,
  retryable: (err: unknown) => boolean = () => true): Promise<T | null> {
  while (now() < deadline) {
    await sleep(intervalMs);
    let r: T;
    try { r = await claim(); } catch (err) { if (!retryable(err)) throw err; continue; }
    if (linked(r)) return r;
  }
  return null;
}

/** the watch-list cap for a fly worth this much (issue #89): the desk's tiers, strictly over
 * $100 / $500 — exactly $100 is still 5, exactly $500 is still 10. Unknown (null/undefined,
 * before the feed loads) falls back to the smallest cap, never a bigger one. */
export function watchMax(value: number | null | undefined): number {
  if (value == null) return 5;
  if (value > 500) return 15;
  if (value > 100) return 10;
  return 5;
}
