// What the feeds mean for the fly: new trades and profit moves become reactions (a mood to play, a line to say, whether
// to send a system notification). No page or window code here, so it runs under plain node in the tests.

import { t, type Key } from "./i18n.ts";

export type Mood = "idle" | "walk" | "held" | "fall" | "happy" | "moon" | "sad" | "rugged" | "buy" | "sell" | "sleep" | "eat" | "wave";

export interface Trade { at: number; symbol: string; side: string; usd: number | null; tx: string | null; pnl_pct: number | null }
export interface Fly { id: number; funded: boolean; value: number; profit: number; profit_pct: number; profit_24h: number; profit_7d: number; active: boolean; trades: Trade[] }

/** kind (2026-11-13): what it's about - the chat on the fly shows trades from the log, and keeps the others as the fly's messages */
export interface Reaction { mood: Mood; text: string; notify: boolean; kind?: "trade" | "money" | "price" }

/** where a watcher got to: each fly's newest trade seen, which trades at that time were seen, and the profit last reacted to */
export interface Seen { lastAt: Record<string, number>; lastKeys?: Record<string, string[]>; profit: number | null; ids?: number[] }
export const NO_SEEN: Seen = { lastAt: {}, lastKeys: {}, profit: null };

export const MIN_MOVE_USD = 0.25, MIN_MOVE_SHARE = 0.01, BIG_MOVE_SHARE = 0.05;
export const BIG_WIN_PCT = 20, BIG_LOSS_PCT = -15;
export const PRICE_MOVE_PCT = 3, PRICE_BIG_PCT = 10, PRICE_WINDOW_MS = 3_600_000;
const MAX_ONE_BY_ONE = 3;
export const PACE_PX = 90;

const money = (n: number) => `$${Math.abs(n) >= 100 ? Math.abs(n).toFixed(0) : Math.abs(n).toFixed(2)}`;
const signedPct = (n: number) => `${n >= 0 ? "+" : ""}${n.toFixed(1)}%`;
const ticker = (s: string) => s.split(".")[0];       // "ANY.300a" -> "ANY"

function sellMood(pnl: number | null): Mood {
  if (pnl == null) return "sell";
  return pnl >= BIG_WIN_PCT ? "moon" : pnl > 0 ? "happy" : pnl <= BIG_LOSS_PCT ? "rugged" : pnl < 0 ? "sad" : "sell";
}

export function tradeReaction(fly: number, tr: Trade, notify: boolean, who = `#${fly}`): Reaction {
  const vars = { who, sym: ticker(tr.symbol), usd: tr.usd == null ? "" : money(tr.usd) };
  if (tr.side === "buy") return { mood: "buy", text: t(tr.usd == null ? "bought" : "boughtFor", vars), notify, kind: "trade" };
  const pnl = tr.pnl_pct == null ? "" : ` (${signedPct(tr.pnl_pct)})`;
  return { mood: sellMood(tr.pnl_pct), text: t(tr.usd == null ? "sold" : "soldFor", vars) + pnl, notify, kind: "trade" };
}

const tradeKey = (t: Trade) => JSON.stringify([t.symbol, t.side, t.usd, t.tx, t.pnl_pct]);

/**
 * New trades and the profit move since the last look. The first look only takes the baseline: installing the pet
 * shouldn't replay a day of trades. More than MAX_ONE_BY_ONE trades at once say one line, not a wall of bubbles.
 */
export function readFlies(seen: Seen, flies: Fly[], opts: { notify: boolean; minUsd: number; who?: (id: number) => string }): { seen: Seen; reactions: Reaction[] } {
  if (!flies.length) return { seen, reactions: [] };   // no flies this look (all unticked, none funded): keep the baseline, say nothing
  const first = seen.profit == null;
  const ids = flies.map((f) => f.id).sort((a, b) => a - b);
  // a different set of flies (unticked in settings, a fly gone from the wallet, a new top fly): their summed profit isn't
  // a move, so it becomes the new baseline instead of a "down $..." / "up $..." (#287). A saved Seen without ids is the same set.
  const sameSet = seen.ids == null || (seen.ids.length === ids.length && seen.ids.every((x, i) => x === ids[i]));
  const lastAt = { ...seen.lastAt };
  const lastKeys = { ...seen.lastKeys };
  const fresh: { fly: number; t: Trade }[] = [];
  for (const f of flies) {
    const since = lastAt[f.id];
    if (since != null) {
      // a trade can arrive after the last look with the same timestamp as the newest one already seen;
      // the keys of the trades at that timestamp tell the new ones from the ones already told
      const told = [...(lastKeys[f.id] ?? f.trades.filter((t) => t.at === since).map(tradeKey))];
      for (const t of f.trades.filter((t) => t.at === since)) {
        const i = told.indexOf(tradeKey(t));
        if (i >= 0) told.splice(i, 1);
        else if ((t.usd ?? 0) >= opts.minUsd) fresh.push({ fly: f.id, t });
      }
      for (const t of f.trades) if (t.at > since && (t.usd ?? 0) >= opts.minUsd) fresh.push({ fly: f.id, t });
    }
    lastAt[f.id] = Math.max(since ?? 0, ...f.trades.map((t) => t.at));
    const batch = f.trades.filter((t) => t.at === lastAt[f.id]).map(tradeKey);
    if (since == null || lastAt[f.id] > since) lastKeys[f.id] = batch;
    else if (batch.length) {
      // a poll cut short may show only part of the batch at lastAt (or only older trades, batch empty):
      // keep the keys already told there, plus any new one, or the rest is told again when it shows
      // up — as moneyMoves keeps its keys (#423, #447)
      const kept = [...(lastKeys[f.id] ?? batch)];
      for (const k of batch) if (batch.filter((x) => x === k).length > kept.filter((x) => x === k).length) kept.push(k);
      lastKeys[f.id] = kept;
    }
  }
  fresh.sort((a, b) => a.t.at - b.t.at);

  const profit = flies.reduce((s, f) => s + f.profit, 0), value = flies.reduce((s, f) => s + f.value, 0);
  if (first) return { seen: { lastAt, lastKeys, profit, ids }, reactions: [] };

  const reactions: Reaction[] = [];
  if (fresh.length > MAX_ONE_BY_ONE) {
    const sells = fresh.filter((x) => x.t.side !== "buy" && x.t.pnl_pct != null).map((x) => x.t.pnl_pct as number);
    const best = sells.length ? sells.reduce((a, b) => (Math.abs(b) > Math.abs(a) ? b : a)) : null;
    reactions.push({ mood: best == null ? "buy" : sellMood(best), text: t("trades", { n: fresh.length }), notify: opts.notify, kind: "trade" });
  } else {
    for (const x of fresh) reactions.push(tradeReaction(x.fly, x.t, opts.notify, opts.who?.(x.fly)));
  }

  if (!sameSet) return { seen: { lastAt, lastKeys, profit, ids }, reactions };
  // the money itself: a move big enough to feel, from the last one it reacted to
  const move = profit - (seen.profit as number);
  const enough = Math.max(MIN_MOVE_USD, value * MIN_MOVE_SHARE);
  if (Math.abs(move) < enough) return { seen: { lastAt, lastKeys, profit: seen.profit, ids }, reactions };
  const big = Math.abs(move) >= Math.max(MIN_MOVE_USD, value * BIG_MOVE_SHARE);
  reactions.push(move > 0
    ? { mood: big ? "moon" : "happy", text: t("up", { usd: money(move) }), notify: false, kind: "money" as const }
    : { mood: big ? "rugged" : "sad", text: t("down", { usd: money(move) }), notify: false, kind: "money" as const });
  return { seen: { lastAt, lastKeys, profit, ids }, reactions };
}

export interface PriceSample { at: number; usd: number }

/** $FLYAI against about an hour ago, at most once per window (the samples restart after a reaction). */
export function readPrice(samples: PriceSample[], usd: number, now: number): { samples: PriceSample[]; reaction: Reaction | null } {
  if (!Number.isFinite(now)) return { samples, reaction: null };
  // A glitched feed can hand over Infinity (JSON 1e999) and a stored sample can come back
  // non-finite (Infinity persists as null): neither is a price, and a future-dated sample
  // (the clock was set back) must not sit in the window forever. Drop all three, and
  // never store or react to a non-finite current price ("+Infinity% this hour").
  const kept = samples.filter((s) => Number.isFinite(s.at) && Number.isFinite(s.usd) && s.usd > 0 && s.at <= now && now - s.at <= 2 * PRICE_WINDOW_MS);
  if (!Number.isFinite(usd) || usd <= 0) return { samples: kept, reaction: null };
  kept.push({ at: now, usd });
  // the newest sample at least a window old is the one closest to an hour ago; the oldest kept
  // sample can be nearly two windows old and would report a two-hour move as "this hour"
  const old = kept.filter((s) => now - s.at >= PRICE_WINDOW_MS).sort((a, b) => b.at - a.at)[0];
  if (!old) return { samples: kept, reaction: null };
  const pct = ((usd - old.usd) / old.usd) * 100;
  // a tiny positive subnormal hour-ago sample passes the finite filter yet the
  // computed move overflows to Infinity: that is a glitched sample, not a move
  if (!Number.isFinite(pct) || Math.abs(pct) < PRICE_MOVE_PCT) return { samples: kept, reaction: null };
  const big = Math.abs(pct) >= PRICE_BIG_PCT;
  const mood: Mood = pct > 0 ? (big ? "moon" : "happy") : big ? "rugged" : "sad";
  return { samples: [{ at: now, usd }], reaction: { mood, text: t("price", { pct: signedPct(pct) }), notify: big, kind: "price" } };
}

export const PET_LINES: Key[] = ["pet1", "pet2", "pet3", "pet4", "pet5", "pet6", "pet7"];
export const FEED_LINES: Key[] = ["feed1", "feed2", "feed3", "feed4"];

/** the share card's picture: how the day went against the money in the flies */
export function dayMood(today: number, value: number): Mood {
  const big = Math.abs(today) >= Math.max(MIN_MOVE_USD, value * BIG_MOVE_SHARE);
  return today >= 0 ? (big ? "moon" : "happy") : big ? "rugged" : "sad";
}

/** where to pace to: a short way either side of the spot the fly was put down, never across the screen */
export function paceTarget(home: number, x: number, random: number, min: number, max: number): number {
  const to = home - PACE_PX + random * 2 * PACE_PX;
  return Math.abs(to - x) < 12 ? x : Math.min(max, Math.max(min, to));
}

/** whole days since the fly moved in */
export const daysTogether = (born: number, now: number) => Math.floor((now - born) / 86_400_000);

export const asleepAt = (hour: number) => hour >= 23 || hour < 7;

/**
 * Money in and out of the followed fly (2026-11-16, the user: the pet should show "the buys, sells etc" as notifications
 * and messages): deposits, withdrawals, refunds and bonuses from its log (mine pet.ts flyFeed: type "move"), each a
 * reaction with a notification. The first look only takes the baseline (no replay of old moves). last: the newest
 * move already told, null before the first look.
 */
export const MONEY_KINDS = ["deposit", "withdraw", "refund", "grant", "release"] as const;
const moveKey = (r: { kind?: string; usd?: number | null; at: number; tx?: string | null }) =>
  JSON.stringify([r.kind, r.usd ?? null, r.at, r.tx ?? null]);
export function moneyMoves(last: number | null, lastKeys: string[] | undefined,
    log: { at: number; type: string; kind?: string; usd?: number | null; tx?: string | null }[], notify: boolean):
    { last: number; lastKeys: string[]; reactions: Reaction[] } {
  const moves = log.filter((r) => r.type === "move" && (MONEY_KINDS as readonly string[]).includes(String(r.kind)));
  const newest = Math.max(last ?? 0, ...moves.map((r) => r.at));
  const keysAt = (at: number) => moves.filter((r) => r.at === at).map(moveKey);
  if (last == null) return { last: newest, lastKeys: keysAt(newest), reactions: [] };
  const key: Record<string, Key> = { deposit: "moneyIn", withdraw: "moneyOut", release: "moneyOut", refund: "refundIn", grant: "bonusIn" };
  // a move can arrive after the last look with the same timestamp as the newest one already told (the log is
  // re-read every poll, and moves from one batch share a timestamp): the keys of the moves at that timestamp
  // tell the new ones from the ones already told, as readFlies does for trades
  const told = [...(lastKeys ?? keysAt(last))];
  const fresh: typeof moves = [];
  for (const r of moves.filter((r) => r.at === last)) {
    const i = told.indexOf(moveKey(r));
    if (i >= 0) told.splice(i, 1);
    else fresh.push(r);
  }
  for (const r of moves) if (r.at > last) fresh.push(r);
  const reactions = fresh.sort((a, b) => a.at - b.at).map((r) => {
    const out = r.kind === "withdraw" || r.kind === "release";
    return { mood: (out ? "sad" : "happy") as Mood, text: t(key[String(r.kind)]!, { usd: money(Math.abs(Number(r.usd) || 0)) }), notify, kind: "money" as const };
  });
  // the log is only its newest 60 rows, so a poll may show none or part of the batch at `last`: keep the keys already
  // told there, plus any new move at that timestamp, or the rest is told again when it shows up (#423, #447)
  const kept = newest === last ? [...(lastKeys ?? keysAt(last)), ...fresh.filter((r) => r.at === last).map(moveKey)] : keysAt(newest);
  return { last: newest, lastKeys: kept, reactions };
}
