import assert from "node:assert/strict";
import test from "node:test";
import { intentOf } from "./intent.ts";

// "floor" is the marketplace's word (the marketplace rule below), so a floor
// price question is about the NFT floor, not the $FLYAI token price.
test("a floor price question goes to the marketplace, not the token price", () => {
  assert.equal(intentOf("what is the floor price?")?.command, "marketplace");
  assert.equal(intentOf("nft floor price")?.command, "marketplace");
  assert.equal(intentOf("what are the floor prices?")?.command, "marketplace");
  assert.equal(intentOf("floor-price?")?.command, "marketplace");
});

test("a plain price question still goes to the token price", () => {
  assert.equal(intentOf("how is the price?")?.command, "price");
  assert.equal(intentOf("what is the floor?")?.command, "marketplace");
});
