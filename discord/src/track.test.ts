import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "fly-track-"));
const now = Date.now();
const lines = Array.from({ length: 350 }, (_, i) =>
  JSON.stringify({
    at: now,
    symbol: "X",
    chain: "robinhood",
    ca: `0x${i.toString(16).padStart(40, "0")}`,
    level: "clear",
    price: 1,
    liq: 5000,
  }),
);
writeFileSync(join(dir, "research-log.jsonl"), `${lines.join("\n")}\n`);
process.env.DATA_DIR = dir;
const { record } = await import("./track.ts");
const r = await record();
assert.equal(r.total, 350);
assert.deepEqual(r.week, []);
assert.deepEqual(r.month, []);
