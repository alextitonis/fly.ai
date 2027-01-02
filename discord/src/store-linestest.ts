// node discord/src/store-linestest.ts: verdict-log lines that parse but aren't rows
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "fly-lines-"));
process.env.DATA_DIR = dir;
writeFileSync(join(dir, "log.jsonl"), '{"at":1,"ca":"0xa"}\nnull\n42\n"x"\n[1]\n{broken\n{"at":2,"ca":"0xb"}\n');

const { lines } = await import("./store.ts");

// only the two real rows: a null line used to reach before() and throw on r.ca
assert.deepEqual(await lines("log.jsonl"), [{ at: 1, ca: "0xa" }, { at: 2, ca: "0xb" }]);
assert.deepEqual(await lines("missing.jsonl"), []);

console.log("store lines tests ok");
