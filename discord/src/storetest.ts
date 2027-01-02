import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

process.env.DATA_DIR = await mkdtemp(join(tmpdir(), "fly-store-"));
const { load, save } = await import("./store.ts");

test("concurrent saves of one file land in call order, newest last", async () => {
  // chatter persist() is fire-and-forget (void persist()), so two reads finishing
  // together save reads.json concurrently; the slow older write must not win.
  const older = save("reads.json", { n: 1, pad: "x".repeat(8_000_000) });
  const newer = save("reads.json", { n: 2 });
  await Promise.all([older, newer]);
  const got = await load<{ n: number }>("reads.json", { n: 0 });
  assert.equal(got.n, 2);
});
