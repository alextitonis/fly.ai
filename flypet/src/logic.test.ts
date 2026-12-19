// npm test: the pet's own game logic (logic.ts)
import assert from "node:assert/strict";
import { setLang } from "./i18n.ts";
import {
  FOCUS_MS, H, SPRITE, SWAT_MS, W, clampX, crumbDelay, crumbEnd, crumbLanded, crumbOver, crumbSpot, crumbStep, crumbY, CRUMB_MS,
  CRUMB_SIZE, fallsOff, focusClock, focusDay, groundY, hopDelay, hopSpot, landing,
  ROUND_ENDS, holdsEscape, nameIn, perchSpot, perchUntil, span, swatEnd, swatOver, tripState, watchMax, type Win,
} from "./logic.ts";
import { addWatch, applySettingsCard, claimRetry, hasPendingWatch, toggleFly } from "./logic.ts";
import { speakable } from "./voice.ts";
import type { Names6 } from "./store.ts";

const floor = { left: 0, right: 1920, top: 0, bottom: 1040 };       // a 1080p screen with a 40 px taskbar
const win = (x: number, y: number, width = 800, id = "a"): Win => ({ id, x, y, width, height: 600 });

// ---- the screen edges ----
assert.equal(groundY(floor), 1040 - H);
assert.equal(clampX(-1e9, floor), floor.left - W / 2 + SPRITE / 2);   // the sprite, not the window, stays on screen
assert.equal(clampX(1e9, floor), floor.right - W / 2 - SPRITE / 2);
assert.equal(clampX(500, floor), 500);

// ---- falling ----
assert.deepEqual(landing(10, 20), { vx: 6, vy: -7, rest: false });   // a fast fall bounces
assert.deepEqual(landing(10, 6), { vx: 0, vy: 0, rest: true });      // 6 is slow enough to stop
assert.deepEqual(landing(-3, 6.01), { vx: -3 * 0.6, vy: -6.01 * 0.35, rest: false });

// ---- the swat game ----
// it darts between the ground and 600 px above it, inside the screen
assert.deepEqual(hopSpot(floor, 0, 0), { x: clampX(0, floor), y: groundY(floor) });
assert.equal(hopSpot(floor, 0.999, 0.999).y, groundY(floor) - 0.999 * 600);
// a short screen: never above its top (40 px of room kept)
const short = { left: 0, right: 1280, top: 0, bottom: 500 };
assert.equal(hopSpot(short, 0.5, 1).y, groundY(short) - (groundY(short) - 40));
// a screen shorter than the pet's window: it stays on the ground
assert.equal(hopSpot({ left: 0, right: 800, top: 0, bottom: 280 }, 0.5, 1).y, 280 - H);
for (let i = 0; i <= 10; i++) {
  const s = hopSpot(floor, i / 10.01, i / 10.01);
  assert.ok(s.x === clampX(s.x, floor));
  assert.ok(s.y <= groundY(floor) && s.y >= groundY(floor) - 600);
}
// faster as the seconds run out: 1050 ms at the start, 450 ms at the end
const until = 1_000_000 + SWAT_MS;
assert.equal(hopDelay(1_000_000, until), 1050);
assert.equal(hopDelay(1_000_000 + SWAT_MS / 2, until), 750);
assert.equal(hopDelay(until, until), 450);
// the game ending mid-hop: a hop that fires at or after the end ends the game instead of hopping
assert.equal(swatOver(until - 1, until), false);
assert.equal(swatOver(until, until), true);
assert.equal(swatOver(until + 250, until), true);
// game over
assert.deepEqual(swatEnd(7, 4), { best: 7, record: true, mood: "moon", line: "g.newBest", vars: { n: 7 } });
assert.deepEqual(swatEnd(3, 4), { best: 4, record: false, mood: "happy", line: "g.score", vars: { n: 3, best: 4 } });
assert.deepEqual(swatEnd(4, 4), { best: 4, record: false, mood: "happy", line: "g.score", vars: { n: 4, best: 4 } });
// the first game sets a best without the "new best" line
assert.deepEqual(swatEnd(5, 0), { best: 5, record: true, mood: "moon", line: "g.score", vars: { n: 5, best: 5 } });
assert.deepEqual(swatEnd(0, 0), { best: 0, record: false, mood: "happy", line: "g.score", vars: { n: 0, best: 0 } });
// the round borrows Escape from the desktop: a start takes it and every end path hands it back
assert.equal(holdsEscape("start"), true);
for (const e of ROUND_ENDS) assert.equal(holdsEscape(e), false);
assert.equal(ROUND_ENDS.length, 7);

// ---- the crumb game (issue #59) ----
assert.equal(CRUMB_MS, 30_000);
// a crumb spawns across the window, just above the top edge
for (const rx of [0, 0.5, 0.999]) {
  const s = crumbSpot(rx);
  assert.ok(s.x >= 0 && s.x + CRUMB_SIZE <= W, `x=${s.x}`);
  assert.equal(s.y, -CRUMB_SIZE);
}
// it falls 140 px a second
assert.equal(crumbY(0, 1000), 140);
assert.equal(crumbY(-28, 500), 42);
// and by elapsed time, not by tick count (issue #59: a busy machine's ticks arrive every 65-70 ms, so a fixed
// 50 ms step would fall at ~100-108 px/s instead of the stated 140)
// 20 laggy ticks, 67 ms apart: 1340 ms of real time -> 140 * 1.34 = 187.6 px, not the old 20 * 7 = 140 px
let lagY = -CRUMB_SIZE;
for (let i = 1; i <= 20; i++) lagY = crumbStep(lagY, i * 67, (i - 1) * 67);
assert.ok(Math.abs(lagY - (-CRUMB_SIZE + 187.6)) < 0.01, `lagY=${lagY}`);
assert.ok(lagY > -CRUMB_SIZE + 140 + 40, `lagY=${lagY}`);   // the old fixed-50 step fails this line
// a normal 50 ms tick still moves 7 px, and the first tick of a round starts from that round's own start
assert.equal(crumbStep(0, 1050, 1000), 7);
assert.equal(crumbStep(0, 1000, 1000), 0);                  // no time passed, no move
assert.equal(crumbStep(0, 900, 1000), 0);                   // a clock going backwards never moves it up
// a long stall never teleports it past the ground in one tick: the step caps at 250 ms (35 px)
assert.equal(crumbStep(0, 5000, 0), 35);
assert.equal(crumbLanded(crumbStep(H - CRUMB_SIZE - 10, 250, 0)), true); // ...but a crumb near the ground still lands
// and is gone once it reaches the ground
assert.equal(crumbLanded(H - CRUMB_SIZE), true);
assert.equal(crumbLanded(H - CRUMB_SIZE - 1), false);
// faster as the seconds run out: 900 ms at the start, 500 ms at the end
const cUntil = 1_000_000 + CRUMB_MS;
assert.equal(crumbDelay(1_000_000, cUntil), 900);
assert.equal(crumbDelay(1_000_000 + CRUMB_MS / 2, cUntil), 700);
assert.equal(crumbDelay(cUntil, cUntil), 500);
// the game ending mid-fall: a spawn that fires at or after the end ends the game instead of spawning
assert.equal(crumbOver(cUntil - 1, cUntil), false);
assert.equal(crumbOver(cUntil, cUntil), true);
assert.equal(crumbOver(cUntil + 250, cUntil), true);
// game over
assert.deepEqual(crumbEnd(7, 4), { best: 7, record: true, mood: "moon", line: "g.crumbNewBest", vars: { n: 7 } });
assert.deepEqual(crumbEnd(3, 4), { best: 4, record: false, mood: "happy", line: "g.crumbScore", vars: { n: 3, best: 4 } });
assert.deepEqual(crumbEnd(4, 4), { best: 4, record: false, mood: "happy", line: "g.crumbScore", vars: { n: 4, best: 4 } });
// the first game sets a best without the "new best" line
assert.deepEqual(crumbEnd(5, 0), { best: 5, record: true, mood: "moon", line: "g.crumbScore", vars: { n: 5, best: 5 } });
assert.deepEqual(crumbEnd(0, 0), { best: 0, record: false, mood: "happy", line: "g.crumbScore", vars: { n: 0, best: 0 } });

// ---- focus time ----
assert.equal(FOCUS_MS, 25 * 60_000);
assert.equal(focusClock(FOCUS_MS, 0), "25:00");
assert.equal(focusClock(FOCUS_MS, 1), "25:00");                     // rounds up to the second
assert.equal(focusClock(61_000, 0), "1:01");
assert.equal(focusClock(9_000, 0), "0:09");
assert.equal(focusClock(0, 0), "0:00");
assert.equal(focusClock(0, 5_000), "0:00");                         // never below zero
// across midnight: a session from 23:50 to 00:15 (UTC) counts on the day it finished
const start = Date.UTC(2026, 10, 18, 23, 50);
assert.equal(focusDay(start), "focus:2026-11-18");
assert.equal(focusDay(start + FOCUS_MS), "focus:2026-11-19");
assert.equal(focusDay(Date.UTC(2026, 10, 18, 23, 59, 59, 999)), "focus:2026-11-18");
assert.equal(focusDay(Date.UTC(2026, 10, 19)), "focus:2026-11-19");
assert.equal(focusDay(Date.UTC(2026, 11, 31, 23, 59) + FOCUS_MS), "focus:2027-01-01");

// ---- sitting on your windows ----
// its feet on the top edge, somewhere along it
assert.deepEqual(perchSpot(win(400, 500), floor, 0), { x: 400 + 20 - (W - SPRITE) / 2, y: 500 - H + 6 });
assert.equal(perchSpot(win(400, 500), floor, 0.999)!.x, 400 + 20 + 0.999 * (800 - SPRITE - 40) - (W - SPRITE) / 2);
// too close to the top of the screen: no room above it
assert.equal(perchSpot(win(400, H - 8), floor, 0.5)!.y, -2);       // just room: the window may run 2 px off the top
assert.equal(perchSpot(win(400, H - 9), floor, 0.5), null);
assert.equal(perchSpot(win(0, 0), floor, 0.5), null);                // maximized
assert.equal(perchSpot(win(400, 500 + 0), { ...floor, top: 300 }, 0.5), null); // a screen whose top is lower
// too narrow
assert.equal(perchSpot(win(400, 500, SPRITE + 39), floor, 0.5), null);
assert.deepEqual(perchSpot(win(400, 500, SPRITE + 40), floor, 0.7), { x: 400 + 20 - (W - SPRITE) / 2, y: 500 - H + 6 });
// a window at the screen's edge: the sprite stays on screen, over the part of the edge that shows (from #1034)
{
  const vis = floor.right - 1700, x = perchSpot(win(1700, 500, 600), floor, 0.999)!.x;
  assert.equal(x, 1700 + 20 + 0.999 * (vis - SPRITE - 40) - (W - SPRITE) / 2);
  assert.ok(x <= clampX(1e9, floor));
  // hanging off so far that too little of its top edge shows: no perch
  assert.equal(perchSpot(win(floor.right - SPRITE - 39, 500, 600), floor, 0.5), null);
}
// a front window on another display (or below this work area) is not a perch on this screen
assert.equal(perchSpot(win(2500, 500), floor, 0.5), null);
assert.equal(perchSpot(win(-900, 500), floor, 0.5), null);
assert.equal(perchSpot(win(400, 1500), floor, 0.5), null);
// it hops down 45 to 120 s later
assert.equal(perchUntil(1000, 0), 46_000);
assert.equal(perchUntil(1000, 0.5), 1000 + 45_000 + 37_500);
assert.ok(perchUntil(0, 0.999999) < 120_000);
// a window that moves by 1-2 px keeps it sitting; 4 px or more and it falls
const sat = win(400, 500);
assert.equal(fallsOff(sat, sat, win(401, 502)), false);
assert.equal(fallsOff(sat, sat, win(398, 498)), false);
assert.equal(fallsOff(sat, sat, win(403, 497)), false);              // 3 px is still inside
assert.equal(fallsOff(sat, sat, win(404, 500)), true);
assert.equal(fallsOff(sat, sat, win(400, 496)), true);
// narrowed from the right: the top edge it sits on no longer reaches it, so it falls;
// 3 px narrower is still jitter, and a wider window keeps the edge under it
assert.equal(fallsOff(sat, sat, win(400, 500, 300)), true);
assert.equal(fallsOff(sat, sat, win(400, 500, 797)), false);
assert.equal(fallsOff(sat, sat, win(400, 500, 796)), true);
assert.equal(fallsOff(sat, sat, win(400, 500, 1000)), false);
// its window went away
assert.equal(fallsOff(sat, sat, null), true);
assert.equal(fallsOff(sat, win(0, 0, 800, "b"), null), true);
// another window in front after its own: it falls
assert.equal(fallsOff(sat, sat, win(10, 10, 800, "b")), true);
// it is told about a different window while its own was not the last one reported: it stays
assert.equal(fallsOff(sat, win(10, 10, 800, "b"), win(20, 20, 800, "c")), false);
// its own window back in front, unmoved
assert.equal(fallsOff(sat, win(10, 10, 800, "b"), win(400, 500)), false);

// ---- the expeditions card ----
const names: Names6 = ["Garden", "花园", "花園", "정원", "Bahçe", "Jardín"];
assert.equal(nameIn(names, "en"), "Garden");
assert.equal(nameIn(names, "tr"), "Bahçe");
assert.equal(nameIn(names, "es"), "Jardín");
assert.equal(nameIn(names, "xx"), "Garden");                        // a language the data doesn't know
assert.equal(nameIn(["Garden"] as unknown as Names6, "ko"), "Garden"); // a name missing in that language
assert.equal(nameIn(["Garden", "", "", "", "", ""], "ko"), "Garden"); // an empty name in that language
setLang("en");
assert.equal(span(0), "1m");                                          // never less than a minute
assert.equal(span(-5_000), "1m");
assert.equal(span(1), "1m");
assert.equal(span(15 * 60_000), "15m");
assert.equal(span(15 * 60_000 + 1), "16m");                           // rounds up
assert.equal(span(60 * 60_000), "1h");
assert.equal(span(80 * 60_000), "1h 20m");
assert.equal(span(59 * 60_000 + 1), "1h");
// the countdown
const trip = { started_at: 1_000, ends_at: 1_000 + 60 * 60_000 };
assert.deepEqual(tripState(trip, 1_000), { left: 60 * 60_000, done: false, pct: 0 });
assert.deepEqual(tripState(trip, 1_000 + 30 * 60_000), { left: 30 * 60_000, done: false, pct: 50 });
assert.deepEqual(tripState(trip, trip.ends_at), { left: 0, done: true, pct: 100 });
assert.deepEqual(tripState(trip, trip.ends_at + 5_000), { left: -5_000, done: true, pct: 100 }); // never past 100
assert.equal(tripState({ started_at: 5, ends_at: 5 }, 5).pct, 0);    // a zero-length trip doesn't divide by zero
assert.equal(tripState(trip, 0).pct, 0);
assert.deepEqual(tripState(trip, trip.started_at - 30 * 60_000), { left: 90 * 60_000, done: false, pct: 0 });

// ---- the watch list (logic.ts addWatch) ----
// Approving a "watch this token?" card must add the token, never silently drop it: the old inline merge
// ([...new Set([...watch, token])].slice(0, 5)) kept the 5 old tokens and threw the new one away, while the card
// still showed "Done" and the Fly Desk was told the fly "now watches" it.
const A = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", B = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  C = "0xcccccccccccccccccccccccccccccccccccccccc", D = "0xdddddddddddddddddddddddddddddddddddddddd",
  E = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", F = "0xffffffffffffffffffffffffffffffffffffffff";
assert.deepEqual(addWatch(undefined, "0xAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", 5), [A]);   // first watch, lowercased
assert.deepEqual(addWatch([A, B], F, 5), [A, B, F]);
assert.deepEqual(addWatch([A], "0xAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", 5), [A]);        // already watched: no duplicate
assert.equal(addWatch([A, B, C, D, E], F, 5), null);                                          // full + a new token: refused, not dropped
assert.deepEqual(addWatch([A, B, C, D, E], E, 5), [A, B, C, D, E]);                           // full but already watched: fine
assert.equal(hasPendingWatch([{ status: "pending", card: { kind: "watch", token: A } }], "0xAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"), true);
assert.equal(hasPendingWatch([{ status: "declined", card: { kind: "watch", token: A } }], A), false);
assert.equal(hasPendingWatch([{ status: "pending", card: { kind: "settings" } }], A), false);
assert.equal(hasPendingWatch([{ status: "pending", card: { kind: "watch", token: B } }], A), false);
assert.equal(hasPendingWatch([{ status: "pending", card: null }], A), false);

// ---- which flies to follow (settings.ts toggleFly) ----
// null = all of the wallet's flies; a saved choice naming a fly the wallet no longer has
// must not count towards "all", or ticking one fly silently follows every fly.
assert.deepEqual(toggleFly(null, [1, 2], 1, false), [2]);       // untick one of all
assert.equal(toggleFly([2], [1, 2], 1, true), null);            // tick the last one: all again
assert.deepEqual(toggleFly([99], [1, 2], 1, true), [1]);        // 99 is gone from the wallet: only #1
assert.equal(toggleFly([99, 2], [1, 2], 1, true), null);        // stale id aside, that really is all
assert.equal(toggleFly([1, 1], [1, 2], 2, true), null);         // a doubled saved id counts once
assert.deepEqual(toggleFly([], [1, 2], 1, true), [1]);
assert.deepEqual(toggleFly([1], [1, 2], 99, true), [1]);        // ticking a fly the wallet no longer has: not "all", #2 was never ticked
assert.equal(toggleFly(null, [1, 2], 99, true), null);          // already all, and 99 does not join the saved choice

// ---- approving a settings card (talk.ts / panel.ts answer()) ----
// A card is built from `before`; saving its `after` verbatim would undo anything the owner (or another card)
// changed since — the latest settings are fetched for a reason, so only the card's own change moves.
const BEFORE = { trading: true, risk: 3, chains: ["robinhood"], markets: { memes: true, stocks: false },
  exits: { stop_pct: 10, take_profit_pct: 20 }, watch: ["0xaaa"], starter: "steady" };
const AFTER = { ...BEFORE, risk: 2, markets: { memes: false, stocks: false }, starter: "custom", from: "steady" };
// no change since the card was built: the card's copy, as before
assert.deepEqual(applySettingsCard(BEFORE, BEFORE, AFTER), AFTER);
// the owner paused on the site meanwhile: the pause survives, the card's risk change still lands
assert.deepEqual(applySettingsCard({ ...BEFORE, trading: false }, BEFORE, AFTER), { ...AFTER, trading: false });
// the owner flipped another market meanwhile: both changes stand
assert.deepEqual(
  applySettingsCard({ ...BEFORE, markets: { memes: true, stocks: true } }, BEFORE, AFTER),
  { ...AFTER, markets: { memes: false, stocks: true } });
// the owner changed the same key meanwhile: the approved card wins for the keys it touched
assert.deepEqual(applySettingsCard({ ...BEFORE, risk: 4 }, BEFORE, AFTER), { ...AFTER, risk: 2 });
// the owner watched a token meanwhile: the card never touched watch, so it stays
assert.deepEqual(
  applySettingsCard({ ...BEFORE, watch: ["0xaaa", "0xbbb"] }, BEFORE, AFTER),
  { ...AFTER, watch: ["0xaaa", "0xbbb"] });
// a key the card removed stays removed, a key it added is added
assert.deepEqual(
  applySettingsCard({ ...BEFORE, gone: 1 }, { ...BEFORE, gone: 1 }, { ...AFTER, extra: 2 }),
  { ...AFTER, extra: 2 });
// two cards, approved in the other order: the pause lands and the earlier risk change stands
assert.deepEqual(
  applySettingsCard({ ...BEFORE, risk: 2 }, BEFORE, { ...BEFORE, trading: false }),
  { ...BEFORE, risk: 2, trading: false });
// arrays are replaced whole, like the chat's own mergeSettings
assert.deepEqual(
  applySettingsCard(BEFORE, BEFORE, { ...AFTER, chains: ["robinhood", "base"] }),
  { ...AFTER, chains: ["robinhood", "base"] });
// a setting the card never saw is kept
assert.deepEqual(applySettingsCard({ ...BEFORE, newKey: 7 }, BEFORE, AFTER), { ...AFTER, newKey: 7 });
// no settings kept yet, or a card built before there were any: fall back to the card's copy
assert.deepEqual(applySettingsCard(null, BEFORE, AFTER), AFTER);
assert.deepEqual(applySettingsCard({ ...BEFORE, risk: 5 }, null, AFTER), AFTER);
// a card key named __proto__ is stored as a key, not moved onto the prototype: it survives the
// saved JSON, and nothing is inherited from it
const protoCard = JSON.parse('{"__proto__":{"polluted":1}}');
const protoOut = applySettingsCard({ name: "Fly" }, { name: "Fly" }, { name: "Fly", ...protoCard });
assert.equal(Object.prototype.hasOwnProperty.call(protoOut, "__proto__"), true);
assert.equal(JSON.stringify(protoOut), '{"name":"Fly","__proto__":{"polluted":1}}');
assert.equal(({} as any).polluted, undefined);

// ---- the watch-list cap follows the fly's value (issue #89) ----

// The desk's tiers, strictly over: exactly $100 is still 5, exactly $500 is still 10.
assert.equal(watchMax(0), 5);
assert.equal(watchMax(99.99), 5);
assert.equal(watchMax(100), 5);
assert.equal(watchMax(100.01), 10);
assert.equal(watchMax(300), 10);        // the issue's example: a $300 fly is offered a 6th token
assert.equal(watchMax(499.99), 10);
assert.equal(watchMax(500), 10);
assert.equal(watchMax(500.01), 15);
assert.equal(watchMax(null), 5);        // no feed yet: the smallest cap, never a bigger one
assert.equal(watchMax(undefined), 5);

// The cap the card paths actually pass in: a $300 fly's 6th token goes through, a $50 fly's is refused.
assert.deepEqual(addWatch([A, B, C, D, E], F, watchMax(300)), [A, B, C, D, E, F]);
assert.equal(addWatch([A, B, C, D, E], F, watchMax(50)), null);

// a wallet-link claim that got no answer is retried; a server's refusal isn't (#503)
assert.equal(claimRetry(new TypeError("Failed to fetch")), true);
assert.equal(claimRetry(new DOMException("t", "TimeoutError")), true);
assert.equal(claimRetry(new Error("wrong secret")), false);

// the voice skips arrows and check marks instead of reading them out (#455)
assert.equal(speakable("go → left, then up ↑"), "go left, then up");
assert.equal(speakable("✓ good\n→ heal more"), "good heal more");

console.log("logic tests ok");
