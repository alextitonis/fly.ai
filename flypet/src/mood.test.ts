// npm test
import assert from "node:assert/strict";
import { moneyMoves } from "./mood.ts";
import { LANGS, STRINGS, detectLang, setLang, t, type Lang } from "./i18n.ts";
import { NO_SEEN, PACE_PX, dayMood, paceTarget, readFlies, readPrice, tradeReaction, type Fly, type Trade } from "./mood.ts";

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

// a different set of flies is a new baseline, not a move (#287): untick one, untick all, tick back
let fs = readFlies(NO_SEEN, [fly([], 5, 100, 1), fly([], 3, 100, 2)], opts);
fs = readFlies(fs.seen, [fly([], 3, 100, 2)], opts);
assert.equal(fs.reactions.length, 0); assert.equal(fs.seen.profit, 3);
fs = readFlies(fs.seen, [], opts);
assert.equal(fs.reactions.length, 0); assert.equal(fs.seen.profit, 3);   // an empty look keeps the baseline
fs = readFlies(fs.seen, [fly([], 3, 100, 2)], opts);
assert.equal(fs.reactions.length, 0);
fs = readFlies(fs.seen, [fly([], 4, 100, 2)], opts);          // a real move on the same set still speaks
assert.equal(fs.reactions.length, 1);
// a saved Seen from before ids existed (ids undefined) must not read an empty look as losing everything
const legacy = readFlies({ lastAt: { 318: 0 }, profit: 10 }, [], opts);
assert.equal(legacy.reactions.length, 0); assert.equal(legacy.seen.profit, 10);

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

// an empty/truncated log poll must not forget the keys at `last`: when the full log returns,
// the move already told at that timestamp must not be told again (readFlies keeps its keys too)
{
  const log = [{ at: 100, type: "move", kind: "deposit", usd: 20 }];
  const first = moneyMoves(null, undefined, log, true);
  const empty = moneyMoves(first.last, first.lastKeys, [], true);
  assert.equal(empty.reactions.length, 0);
  assert.equal(empty.last, 100);
  assert.deepEqual(empty.lastKeys, first.lastKeys);
  assert.equal(moneyMoves(empty.last, empty.lastKeys, log, true).reactions.length, 0);
  // a genuinely new move at the same timestamp after the empty poll is still told, once
  const withDraw = [...log, { at: 100, type: "move", kind: "withdraw", usd: 5 }];
  const next = moneyMoves(empty.last, empty.lastKeys, withDraw, true);
  assert.deepEqual(next.reactions.map((r) => r.text), ["money out: $5.00"]);
  assert.equal(moneyMoves(next.last, next.lastKeys, withDraw, true).reactions.length, 0);
}

{
  // a poll cut through a batch of moves with one timestamp: the rest of the batch isn't told again later (#447)
  const log = [{ at: 100, type: "move", kind: "deposit", usd: 20 }, { at: 100, type: "move", kind: "withdraw", usd: 5 }];
  const first = moneyMoves(null, undefined, log, true);
  const part = moneyMoves(first.last, first.lastKeys, [log[0]], true);
  assert.equal(part.reactions.length, 0);
  assert.equal(moneyMoves(part.last, part.lastKeys, log, true).reactions.length, 0);
}

// a poll cut short (only older trades, or part of the newest batch) must not forget the keys
// told at lastAt: when the full log returns, those trades must not be told again
{
  const full = [trade(20, "buy"), trade(20, "sell", 4), trade(10, "buy")];
  let q = readFlies(NO_SEEN, [fly(full, 1)], opts);
  assert.equal(q.reactions.length, 0);
  q = readFlies(q.seen, [fly([trade(10, "buy")], 1)], opts);          // only the older trade shows
  assert.equal(q.reactions.length, 0);
  q = readFlies(q.seen, [fly(full, 1)], opts);
  assert.equal(q.reactions.length, 0);
  q = readFlies(q.seen, [fly([trade(20, "buy")], 1)], opts);          // part of the newest batch
  assert.equal(q.reactions.length, 0);
  q = readFlies(q.seen, [fly(full, 1)], opts);
  assert.equal(q.reactions.length, 0);
  // a genuinely new trade at the same timestamp after a cut-short poll is still told, once
  q = readFlies(q.seen, [fly([trade(10, "buy")], 1)], opts);
  q = readFlies(q.seen, [fly([...full, trade(20, "sell", -4)], 1)], opts);
  assert.deepEqual(q.reactions.map((x) => x.mood), ["sad"]);
  q = readFlies(q.seen, [fly([...full, trade(20, "sell", -4)], 1)], opts);
  assert.equal(q.reactions.length, 0);
}

// a move row with an unparseable timestamp (NaN) does not poison the watermark:
// the deposit after it, and every later one, is still told
{
  const log = [{ at: 100, type: "move", kind: "deposit", usd: 20 }];
  const first = moneyMoves(null, undefined, log, true);
  const bad = [{ at: NaN, type: "move", kind: "deposit", usd: 5 }, { at: 200, type: "move", kind: "deposit", usd: 7 }, ...log];
  const next = moneyMoves(first.last, first.lastKeys, bad, true);
  assert.equal(next.last, 200);
  assert.deepEqual(next.reactions.map((r) => r.text), ["money in: $7.00"]);
  const later = moneyMoves(next.last, next.lastKeys, [{ at: 300, type: "move", kind: "deposit", usd: 9 }, ...bad], true);
  assert.deepEqual(later.reactions.map((r) => r.text), ["money in: $9.00"]);
}

console.log("all passed");
