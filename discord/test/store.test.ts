// Run: node --test test/store.test.ts   (from discord/)
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

const dir = mkdtempSync(join(tmpdir(), "fly-store-"));
process.env.DATA_DIR = dir;   // store.ts reads it once, at import
const { save, load } = await import("../src/store.ts");

test("concurrent saves of one file land in call order, the last one wins", async () => {
  const big = "x".repeat(200_000);   // wide enough that the writes overlap
  await Promise.all(Array.from({ length: 20 }, (_, i) => save("reads.json", { i, big })));
  const got = JSON.parse(readFileSync(join(dir, "reads.json"), "utf8"));
  assert.equal(got.i, 19);
  assert.equal(got.big.length, big.length);
});

test("a queued save keeps the value as it was at call time", async () => {
  const value = { n: 1 };
  const first = save("state.json", { big: "y".repeat(200_000) });
  const second = save("state.json", value);
  value.n = 2;
  await Promise.all([first, second]);
  assert.deepEqual(await load("state.json", null), { n: 1 });
});
