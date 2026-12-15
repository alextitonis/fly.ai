import assert from "node:assert/strict";
import test from "node:test";
import { promoDeep, promoOf, promoSegment } from "../src/sources.ts";

const answer = (d: unknown) => {
  globalThis.fetch = (async () => ({ ok: true, status: 200, json: async () => d })) as typeof fetch;
};

// A community takeover hands the token's DexScreener profile from its original team to its holders:
// the profile stays, who speaks for the token there changes. Orders answers read live 2026-12-15.
test("an approved community takeover reads as a community-run profile, not the project's own promotion", async () => {
  // solana 5dAtf9m4ibT8AExdz3RD1g6wukQz5rPtj9ovFZSzr8kZ: takeover approved 2026-12-15, on an approved profile
  answer({ orders: [{ type: "communityTakeover", status: "approved" }, { type: "tokenProfile", status: "approved" }], boosts: [] });
  assert.deepEqual(await promoOf("solana", "5dAtf9m4ibT8AExdz3RD1g6wukQz5rPtj9ovFZSzr8kZ"), { profile: true, boosts: 0, community: true });
});

test("a profile with no takeover is the project's own, as before", async () => {
  // solana ANEvqGDf75obqNuYtze9QE3mai14mqqJmZqTKJdTpump: approved profile, no takeover order
  answer({ orders: [{ type: "tokenProfile", status: "approved" }], boosts: [{ amount: 100, paymentTimestamp: Date.now() }] });
  assert.deepEqual(await promoOf("solana", "ANEvqGDf75obqNuYtze9QE3mai14mqqJmZqTKJdTpump"), { profile: true, boosts: 100, community: false });
});

test("a takeover that was not approved hands over nothing", async () => {
  // solana EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v (USDC): both orders cancelled
  answer({ orders: [{ type: "communityTakeover", status: "cancelled" }, { type: "tokenProfile", status: "cancelled" }], boosts: [] });
  assert.deepEqual(await promoOf("solana", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"), { profile: false, boosts: 0, community: false });
});

test("a takeover approved without a profile order still names who controls the profile", async () => {
  answer({ orders: [{ type: "communityTakeover", status: "approved" }], boosts: [] });
  assert.deepEqual(await promoOf("solana", "5dAtf9m4ibT8AExdz3RD1g6wukQz5rPtj9ovFZSzr8kZ"), { profile: false, boosts: 0, community: true });
});

test("a takeover with no profile order renders as a takeover, not as a profile", () => {
  const promo = { profile: false, boosts: 0, community: true };
  assert.equal(promoSegment(promo), "community takeover approved (no paid profile order: the token's holders, not its original team, speak for it)");
  const deep = promoDeep(promo);
  assert.ok(deep.startsWith("profile no"), deep);
  assert.ok(deep.includes("without a paid profile order"), deep);
  assert.ok(!deep.includes("control the profile"), deep);
});

test("a takeover on a paid profile still renders as a community-run profile", () => {
  const promo = { profile: true, boosts: 0, community: true };
  assert.equal(promoSegment(promo), "profile (community takeover: run by the token's holders, not its original team)");
  assert.ok(promoDeep(promo).startsWith("profile yes (community takeover approved:"), promoDeep(promo));
  assert.equal(promoSegment({ profile: true, boosts: 5, community: false }), "profile");
  assert.equal(promoDeep({ profile: false, boosts: 0, community: false }), "profile no");
});
