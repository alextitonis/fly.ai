import { mock, test } from "node:test";
import assert from "node:assert/strict";

mock.module("../src/flinder/i18n.ts", {
  exports: {
    anyOfT: () => "x",
    listOf: () => ["a", "b"],
    t: () => "x",
  },
});

const { randomProfile } = await import("../src/flinder/profiles.ts");

test("a deck that already holds every bot name still gets a profile", () => {
  const real = Math.random;
  Math.random = () => 0;
  try {
    const p = randomProfile(["Hot Mosquito 🩸", "Mosquito_Bae_69", "Crypto Mosquito", "Real Fly (not a mosquito)"]);
    assert.equal(p.bot, false);
  } finally {
    Math.random = real;
  }
});
