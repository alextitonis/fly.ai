// node discord/src/storetest.ts: saved state that parses but isn't state
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "fly-store-"));
process.env.DATA_DIR = dir;
writeFileSync(join(dir, "seen.json"), "null");
writeFileSync(join(dir, "real.json"), '{"a":1}');
writeFileSync(join(dir, "broken.json"), "{nope");

const { load } = await import("./store.ts");

// JSON null is not the saved object the caller typed: the fallback, not a crash on Object.keys(null)
assert.deepEqual(await load("seen.json", {}), {});
assert.deepEqual(await load("real.json", {}), { a: 1 });
assert.deepEqual(await load("broken.json", {}), {});
assert.deepEqual(await load("missing.json", { b: 2 }), { b: 2 });

console.log("store tests ok");
