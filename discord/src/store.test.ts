// Regression tests for the concurrent-save race (issue #305): concurrent
// save() calls to the same file used to share one `${path}.tmp`, so all but
// one rename failed with ENOENT and the "save failed" error was swallowed.
//
// Run from discord/: node --disable-warning=ExperimentalWarning src/store.test.ts
// (same plain-assert style as flypet/src/logic.test.ts and discord/src/chatter.test.ts).
// No network, no tokens: DATA_DIR points at a fresh temp dir, removed after.
import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = await mkdtemp(join(tmpdir(), "fly-store-test-"));
// DIR is read once at import, so DATA_DIR has to be set before store.ts loads.
process.env.DATA_DIR = dir;

const { save, load } = await import("./store.ts");

// A failed save logs "save failed" via console.error: collect those instead
// of letting them through, so the test fails if any save silently fails.
const failures: unknown[][] = [];
const origError = console.error;
console.error = (...args: unknown[]) => { failures.push(args); };

try {
  // The issue's probe: 3 concurrent saves to the same file.
  await Promise.all([
    save("reads.json", { n: 1 }),
    save("reads.json", { n: 2 }),
    save("reads.json", { n: 3 }),
  ]);
  // All three landed, in call order: the last write wins, none failed.
  assert.deepEqual(failures, []);
  assert.deepEqual(await load("reads.json", null), { n: 3 });

  // A save to a different file is not blocked by the reads.json queue,
  // and a sequential save after the burst still works.
  await save("other.json", { ok: true });
  assert.deepEqual(await load("other.json", null), { ok: true });
  await save("reads.json", { n: 4 });
  assert.deepEqual(await load("reads.json", null), { n: 4 });
  assert.deepEqual(failures, []);
} finally {
  console.error = origError;
  await rm(dir, { recursive: true, force: true });
}

console.log("store tests ok");
