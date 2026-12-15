import assert from "node:assert/strict";
import test from "node:test";
import { numbersOf, pastLines } from "../src/commands/research.ts";
import type { Facts } from "../src/research.ts";
import type { Promo } from "../src/sources.ts";

// The card and the model's numbers must say the same thing about a takeover: with no tokenProfile
// order there is no paid profile to name, only the takeover itself (orders read live 2026-12-15:
// solana 5dAtf9m4ibT8AExdz3RD1g6wukQz5rPtj9ovFZSzr8kZ has both orders approved).
const facts = (promo: Promo): Facts => ({
  query: "T",
  token: { name: "T", symbol: "T", ca: "0x0000000000000000000000000000000000000000", chain: "solana", chainKey: "solana", url: "https://dexscreener.com/solana/x", ageH: 100 },
  deep: { promo },
});

test("a takeover on a paid profile names the holders as who runs it, on the card and in the numbers", () => {
  const f = facts({ profile: true, boosts: 100, community: true });
  assert.deepEqual(pastLines(f), ["Paid DexScreener promotion: profile (community takeover: run by the token's holders, not its original team), 100 boosts"]);
  assert.match(numbersOf(f), /Paid DexScreener promotion: profile yes \(community takeover approved: the token's holders, not its original team, control the profile and the links it lists\), 100 boosts\./);
});

test("a takeover with no tokenProfile order is a takeover, not a profile the card invents and the numbers deny", () => {
  const f = facts({ profile: false, boosts: 0, community: true });
  assert.deepEqual(pastLines(f), ["Paid DexScreener promotion: community takeover approved (no paid profile order: the token's holders, not its original team, speak for it)"]);
  assert.match(numbersOf(f), /Paid DexScreener promotion: profile no \(a community takeover is approved without a paid profile order: the token's holders, not its original team, speak for it, and there is no paid profile for them to control\), 0 boosts\./);
});

test("no takeover renders exactly as before: profile, boosts only, and neither", () => {
  assert.deepEqual(pastLines(facts({ profile: true, boosts: 100, community: false })), ["Paid DexScreener promotion: profile, 100 boosts"]);
  assert.match(numbersOf(facts({ profile: true, boosts: 100, community: false })), /Paid DexScreener promotion: profile yes, 100 boosts\./);
  assert.deepEqual(pastLines(facts({ profile: false, boosts: 50, community: false })), ["Paid DexScreener promotion: 50 boosts"]);
  assert.match(numbersOf(facts({ profile: false, boosts: 50, community: false })), /Paid DexScreener promotion: profile no, 50 boosts\./);
  assert.deepEqual(pastLines(facts({ profile: false, boosts: 0, community: false })), []);
  assert.match(numbersOf(facts({ profile: false, boosts: 0, community: false })), /Paid DexScreener promotion: profile no, 0 boosts\./);
});
