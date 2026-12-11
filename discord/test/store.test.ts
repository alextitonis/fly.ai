// Run: node --test test/store.test.ts
import assert from "node:assert/strict";
import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

const dir = await mkdtemp(join(tmpdir(), "fly-store-"));
process.env.DATA_DIR = dir;
const { save } = await import("../src/store.ts");

test("two saves of one file at once leave the last one's JSON whole", async () => {
  const first = { who: "first", pad: "a".repeat(200_000) };
  const last = { who: "last", pad: "b".repeat(50_000) };
  await Promise.all([save("reads.json", first), save("reads.json", last)]);
  assert.deepEqual(JSON.parse(await readFile(join(dir, "reads.json"), "utf8")), last);
});

test("a queued save keeps the value it was called with", async () => {
  const value = { n: 1, pad: "c".repeat(200_000) };
  const queued = save("state.json", value);
  value.n = 2;
  await queued;
  assert.equal(JSON.parse(await readFile(join(dir, "state.json"), "utf8")).n, 1);
});
