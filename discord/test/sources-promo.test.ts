import assert from "node:assert/strict";
import test from "node:test";
import { boostsActive, promoOf } from "../src/sources.ts";

const NOW = 1_797_302_100_000;   // 2026-12-15, the day these orders answers were read
const HOUR = 3_600_000;
const pack = (amount: number, hoursAgo: number) => ({ amount, paymentTimestamp: NOW - hoursAgo * HOUR });

test("packs that ran out long ago are not boosts the token still has", () => {
  // A real orders history (Solana ED5nyyWEzpPPiWimP8vYm7sD7TD3LAt3Q3gRTWHzPJBY, read 2026-12-15): 24 packs
  // bought in 2024-2025, the newest a 10-pack at 1753640368581. Summing them reads 4,740 boosts; every pack
  // ran out within a day of being bought, so none is on the token now.
  const history = [1753640368581, 1729950245695, 1729211434956, 1728662741822, 1728512074483, 1728511847578,
    1728495678472, 1728406473215, 1727507294805, 1727406979852, 1727320142546, 1727314482378, 1727286341813,
    1727230819140, 1727185688291, 1727100417538, 1726964400159, 1726964369227, 1726964229257, 1726719854031,
    1726626807500, 1726533450340, 1726257727780, 1725999787093]
    .map((paymentTimestamp, i) => ({ amount: [10, 100, 100, 100, 500, 50, 100, 100, 500, 500, 500, 100, 100, 500, 500, 100, 10, 100, 500, 100, 100, 10, 10, 50][i], paymentTimestamp }));
  assert.equal(boostsActive(history, NOW), 0);
});

test("packs inside their window stack, as DexScreener shows them", () => {
  assert.equal(boostsActive([pack(100, 1), pack(30, 1)], NOW), 130);
  assert.equal(boostsActive([pack(500, 23)], NOW), 500);
});

test("a 12-hour pack is gone at 13 hours while a 24-hour pack is still on", () => {
  assert.equal(boostsActive([pack(30, 13), pack(100, 13)], NOW), 100);
  assert.equal(boostsActive([pack(50, 12)], NOW), 0);   // exactly at the end of its window: run out
  assert.equal(boostsActive([pack(50, 11)], NOW), 50);
});

test("a pack with no payment time can't be shown active, and no packs is no boosts", () => {
  assert.equal(boostsActive([{ amount: 100 }], NOW), 0);
  assert.equal(boostsActive([], NOW), 0);
});

test("promoOf reads the orders answer: an approved profile, and only the boosts still on", async () => {
  globalThis.fetch = (async () => ({ ok: true, status: 200, json: async () => ({
    orders: [{ type: "tokenProfile", status: "approved", paymentTimestamp: NOW - 90 * 24 * HOUR },
      { type: "tokenAd", status: "cancelled", paymentTimestamp: NOW - HOUR }],
    boosts: [pack(100, 2), pack(10, 90 * 24)],
  }) })) as typeof fetch;
  assert.deepEqual(await promoOf("solana", "DTpb42Q9HCnYwWMm1eoEE2CV3BgMD5DpkkSjhWw6pump", NOW), { profile: true, boosts: 100 });
});

test("a pack dated in the future has not started, so it is not on the token yet", () => {
  assert.equal(boostsActive([{ amount: 100, paymentTimestamp: NOW + HOUR }], NOW), 0);
  assert.equal(boostsActive([pack(100, 0)], NOW), 100);   // bought this instant: on
});
