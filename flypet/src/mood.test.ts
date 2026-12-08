// npm test
import assert from "node:assert/strict";
import { moneyMoves } from "./mood.ts";
import { LANGS, STRINGS, detectLang, setLang, t, type Lang } from "./i18n.ts";
import { NO_SEEN, PACE_PX, dayMood, paceTarget, readFlies, readPrice, tradeReaction, type Fly, type Trade } from "./mood.ts";
import { prefs } from "./store.ts";

const trade = (at: number, side: string, pnl: number | null = null, usd = 5): Trade => ({ at, symbol: "ANY.300a", side, usd, tx: null, pnl_pct: pnl });
const fly = (trades: Trade[], profit = 0, value = 100, id = 318): Fly => ({ id, funded: true, value, profit, profit_pct: 0, profit_24h: 0, profit_7d: 0, active: true, trades });
const opts = { notify: true, minUsd: 0 };

// the first look is only a baseline
let r = readFlies(NO_SEEN, [fly([trade(10, "buy")], 1)], opts);
assert.equal(r.reactions.length, 0);
assert.equal(r.seen.lastAt[318], 10);

// a buy says what it bought; the ticker loses its suffix
r = readFlies(r.seen, [fly([trade(20, "buy"), trade(10, "buy")], 1)], opts);
assert.deepEqual(r.reactions.map((x) => [x.mood, x.text, x.notify]), [["buy", "#318 bought ANY for $5.00", true]]);

// the same trade isn't told twice
r = readFlies(r.seen, [fly([trade(20, "buy")], 1)], opts);
assert.equal(r.reactions.length, 0);

// a trade arriving later with the same timestamp as the newest seen one is still told, once
r = readFlies(r.seen, [fly([trade(20, "sell", 4), trade(20, "buy")], 1)], opts);
assert.deepEqual(r.reactions.map((x) => x.mood), ["happy"]);
r = readFlies(r.seen, [fly([trade(20, "sell", 4), trade(20, "buy")], 1)], opts);
assert.equal(r.reactions.length, 0);

// sells react to their result
assert.equal(tradeReaction(1, trade(1, "sell", 4), true).mood, "happy");
assert.equal(tradeReaction(1, trade(1, "sell", 25), true).mood, "moon");
assert.equal(tradeReaction(1, trade(1, "sell", -4), true).mood, "sad");
assert.equal(tradeReaction(1, trade(1, "sell", -20), true).mood, "rugged");
assert.equal(tradeReaction(1, trade(1, "sell"), true).mood, "sell");
assert.equal(tradeReaction(1, trade(1, "sell", -4), true).text, "#1 sold ANY for $5.00 (-4.0%)");

// a burst is one line, with its strongest result
r = readFlies({ lastAt: { 318: 0 }, profit: 0 }, [fly([1, 2, 3].map((a) => trade(a, "sell", a === 2 ? -30 : 2)).concat(trade(4, "buy")))], opts);
assert.deepEqual(r.reactions.map((x) => [x.mood, x.text]), [["rugged", "4 new trades"]]);

// small trades can be filtered
r = readFlies({ lastAt: { 318: 0 }, profit: 0 }, [fly([trade(1, "buy", null, 1)])], { notify: true, minUsd: 2 });
assert.equal(r.reactions.length, 0);
assert.equal(r.seen.lastAt[318], 1);

// money moves: small ones wait and add up, then gain and loss animate
let seen = { lastAt: {}, profit: 10 };
r = readFlies(seen, [fly([], 10.5)], opts);
assert.equal(r.reactions.length, 0);
assert.equal(r.seen.profit, 10);
r = readFlies(r.seen, [fly([], 11.2)], opts);
assert.deepEqual(r.reactions.map((x) => [x.mood, x.text]), [["happy", "up $1.20!"]]);
assert.equal(r.seen.profit, 11.2);
assert.equal(readFlies(seen, [fly([], 16)], opts).reactions[0].mood, "moon");
assert.equal(readFlies(seen, [fly([], 8.5)], opts).reactions[0].mood, "sad");
assert.deepEqual(readFlies(seen, [fly([], 3)], opts).reactions.map((x) => [x.mood, x.text]), [["rugged", "down $7.00..."]]);

// several flies count together
assert.equal(readFlies(seen, [fly([], 8, 100, 1), fly([], 3, 100, 2)], opts).reactions.length, 0);

// the price: nothing until an hour of samples, then once
const H = 3_600_000;
let p = readPrice([], 1, 0);
assert.equal(p.reaction, null);
p = readPrice(p.samples, 1.5, H / 2);
assert.equal(p.reaction, null);
p = readPrice(p.samples, 1.04, H);
assert.equal(p.reaction?.mood, "happy");
assert.equal(p.reaction?.text, "$FLYAI +4.0% this hour");
assert.equal(p.samples.length, 1);
assert.equal(readPrice([{ at: 0, usd: 1 }], 0.8, H).reaction?.mood, "rugged");
assert.equal(readPrice([{ at: 0, usd: 1 }], 0.8, H).reaction?.notify, true);
assert.equal(readPrice([{ at: 0, usd: 1 }], 1.01, H).reaction, null);
// the comparison is against about an hour ago, not the oldest kept sample: the price rose
// before the hour-ago sample and has been flat since, so there is no move this hour
assert.equal(readPrice([{ at: 0, usd: 1 }, { at: 55 * 60_000, usd: 1.04 }], 1.04, 115 * 60_000).reaction, null);

// pacing stays near home, whatever the dice say, and inside the screen
for (const r of [0, 0.2, 0.5, 0.8, 1]) {
  const to = paceTarget(1000, 950, r, 0, 1800);
  assert.ok(Math.abs(to - 1000) <= PACE_PX, `${to}`);
}
assert.equal(paceTarget(1790, 1790, 1, 0, 1800), 1800);
assert.equal(paceTarget(5, 5, 0, 0, 1800), 0);

// the share card's picture
assert.equal(dayMood(10, 100), "moon");
assert.equal(dayMood(1, 100), "happy");
assert.equal(dayMood(-1, 100), "sad");
assert.equal(dayMood(-10, 100), "rugged");
assert.equal(dayMood(0, 0), "happy");

// every language says everything, with the same blanks
const blanks = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();
for (const lang of Object.keys(LANGS) as Lang[]) {
  assert.deepEqual(Object.keys(STRINGS[lang]).sort(), Object.keys(STRINGS.en).sort(), lang);
  for (const k of Object.keys(STRINGS.en) as (keyof typeof STRINGS.en)[]) {
    assert.equal(blanks(STRINGS[lang][k]), blanks(STRINGS.en[k]), `${lang} ${k}`);
    assert.ok(STRINGS[lang][k].trim(), `${lang} ${k}`);
  }
}
assert.equal(detectLang("zh-TW"), "zh-Hant");
assert.equal(detectLang("zh-CN"), "zh-Hans");
assert.equal(detectLang("tr-TR"), "tr");
assert.equal(detectLang("fr-FR"), "en");
setLang("tr");
assert.equal(t("up", { usd: "$1.00" }), "$1.00 kazandık!");
assert.equal(tradeReaction(1, trade(1, "buy"), true).text, "#1 $5.00 karşılığında ANY aldı");
setLang("en");

// money in and out (2026-11-16): the first look is a baseline; then each new deposit / withdrawal is a notified reaction
{
  const log = [{ at: 100, type: "move", kind: "deposit", usd: 20 }, { at: 50, type: "trade", side: "buy" }];
  const first = moneyMoves(null, undefined, log, true);
  assert.equal(first.reactions.length, 0);
  assert.equal(first.last, 100);
  const next = moneyMoves(first.last, first.lastKeys, [{ at: 200, type: "move", kind: "withdraw", usd: -12.5 }, { at: 150, type: "move", kind: "refund", usd: 1 },
    { at: 160, type: "move", kind: "gas_advance", usd: 0.1 }, ...log], true);
  assert.deepEqual(next.reactions.map((r) => r.text), ["refund in: $1.00", "money out: $12.50"]);
  assert.ok(next.reactions.every((r) => r.notify && r.kind === "money"));
  assert.equal(next.last, 200);
  assert.equal(moneyMoves(next.last, next.lastKeys, log, true).reactions.length, 0);
}

// a move arriving later with the same timestamp as the newest told one is still told, once (as trades are)
{
  const log = [{ at: 100, type: "move", kind: "deposit", usd: 20 }];
  const first = moneyMoves(null, undefined, log, true);
  assert.equal(first.reactions.length, 0);
  const withDraw = [...log, { at: 100, type: "move", kind: "withdraw", usd: 5 }];
  const next = moneyMoves(first.last, first.lastKeys, withDraw, true);
  assert.deepEqual(next.reactions.map((r) => r.text), ["money out: $5.00"]);
  assert.equal(next.last, 100);
  assert.equal(moneyMoves(next.last, next.lastKeys, withDraw, true).reactions.length, 0);
}

// a shape-corrupt saved flies list falls back to "all flies" instead of breaking the wallet-fly
// follow in pet.ts (p.flies.includes throws on every poll until prefs are cleared)
{
  const mem = new Map<string, string>();
  (globalThis as any).localStorage = {
    getItem: (k: string) => mem.get(k) ?? null,
    setItem: (k: string, v: string) => { mem.set(k, String(v)); },
    removeItem: (k: string) => { mem.delete(k); },
    clear: () => { mem.clear(); },
    key: (i: number) => [...mem.keys()][i] ?? null,
    get length() { return mem.size; },
  };
  mem.set("prefs", JSON.stringify({ flies: 5 }));
  assert.equal(prefs().flies, null);
  mem.set("prefs", JSON.stringify({ flies: "1,2" }));
  assert.equal(prefs().flies, null);
  mem.set("prefs", JSON.stringify({ flies: { a: 1 } }));
  assert.equal(prefs().flies, null);
  mem.set("prefs", JSON.stringify({ flies: true }));
  assert.equal(prefs().flies, null);
  // the normal round-trip still works, and no saved choice means all flies
  mem.set("prefs", JSON.stringify({ flies: [1, 2] }));
  assert.deepEqual(prefs().flies, [1, 2]);
  mem.set("prefs", JSON.stringify({}));
  assert.equal(prefs().flies, null);
}

console.log("all passed");
