/**
 * FileSink checkpoint fallback (sink.ts): local files only, no network.
 *   node --disable-warning=ExperimentalWarning world/server/sinktest.ts
 */
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { FileSink } from "./sink.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

const dir = mkdtempSync(join(tmpdir(), "sinktest-"));
const sink = new FileSink(dir);
await sink.saveCheckpoint("run-1", 10, "{}", 5);
await new Promise((r) => setTimeout(r, 2));
await sink.saveCheckpoint("run-1", 20, "{}", 5);
check("the newest intact checkpoint loads", (await sink.latestCheckpoint())?.t === 20);
// the process dies mid-write of the next checkpoint: truncated JSON, newest name
writeFileSync(join(dir, "checkpoints", `${Date.now() + 1000}.json`), '{"runId":"run-1","t":30,"da');
const back = await sink.latestCheckpoint();
check("a truncated newest checkpoint falls back to the intact one", back?.t === 20, JSON.stringify(back));

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
