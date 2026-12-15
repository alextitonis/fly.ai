/**
 * The Fly Desk's NFT mint settings from the admin panel (src/deskmint.ts): what is saved.
 *   node --disable-warning=ExperimentalWarning src/deskminttest.ts
 */
import assert from "node:assert/strict";
import { cleanMint, DESK_MINT_DEFAULT, picksOf, slugOf } from "./deskmint.ts";

assert.equal(slugOf("https://opensea.io/collection/Acid-Hounds"), "acid-hounds");
assert.equal(slugOf("https://opensea.io/fr/collection/mace-mob?tab=items"), "mace-mob");
assert.equal(slugOf("bad slug!"), null);

const m = cleanMint({ on: 1, budget_usd: 99999, per_drop: 2.6, take_x: 0, watch: ["acid-hounds", "https://opensea.io/collection/acid-hounds", "x y"], extra: 1 });
assert.deepEqual(m, { ...DESK_MINT_DEFAULT, on: true, budget_usd: 1000, per_drop: 3, take_x: 1.1, watch: ["acid-hounds"] });
assert.equal(cleanMint({ max_usd: 15 }, { on: true, watch: ["a"] }).on, true, "keys not sent keep what was saved");
assert.throws(() => cleanMint({ hold_h: "soon" }), /hold_h must be a number/);
assert.throws(() => cleanMint(null), /mint must be an object/);
// the fly page's countdown (2026-12-15): team picks still to come or live, soonest first; done, minted out and unpicked left out
const now = 1_800_000_000;
const st = (start: number, end: number | null) => ({ start, end });
const out = picksOf({ at: now - 60, items: [
  { slug: "later", name: "Later", chain: "robinhood", team: true, stage: st(now + 7200, null), price_usd: 2, minted: 0, supply: 100 },
  { slug: "live", name: "Live", chain: "base", team: true, free: true, stage: st(now - 60, now + 3600), minted: 5, supply: 100 },
  { slug: "notpick", team: false, stage: st(now + 60, null) },
  { slug: "over", team: true, stage: st(now - 7200, now - 60) },
  { slug: "soldout", team: true, stage: st(now - 60, null), minted: 100, supply: 100 },
] }, now);
assert.deepEqual(out.picks.map((p) => p.slug), ["live", "later"]);
assert.equal(out.picks[0].free, true);
assert.equal(out.picks[1].url, "https://opensea.io/collection/later");
assert.deepEqual(picksOf(undefined, now), { at: null, picks: [] });
console.log("deskmint: ok");
