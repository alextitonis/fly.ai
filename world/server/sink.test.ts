import assert from "node:assert/strict";
import fs from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { FileSink } from "./sink.ts";

test("two checkpoints saved in the same millisecond are both kept", async () => {
  const dir = fs.mkdtempSync(path.join(tmpdir(), "sink-"));
  try {
    const sink = new FileSink(dir);
    await sink.saveCheckpoint("r", 1, "first", 3);
    await sink.saveCheckpoint("r", 2, "second", 3);
    assert.equal(fs.readdirSync(path.join(dir, "checkpoints")).length, 2);
    assert.deepEqual(await sink.latestCheckpoint(), { runId: "r", t: 2, data: "second" });
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
