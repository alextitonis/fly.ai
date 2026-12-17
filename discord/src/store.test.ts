import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

// store.ts reads DATA_DIR once at load, so point it at a temp dir before importing.
const dir = mkdtempSync(join(tmpdir(), "fly-store-"));
process.env.DATA_DIR = dir;
const { lines } = await import("./store.ts");

test("lines() skips a line that parses but is not a row object, like an unparseable one", async () => {
  writeFileSync(join(dir, "rows.jsonl"), '{"ca":"0xabc"}\nnull\n42\n"x"\n[1]\n{bad\n{"ca":"0xdef"}\n');

  assert.deepEqual(await lines("rows.jsonl"), [{ ca: "0xabc" }, { ca: "0xdef" }]);
});
