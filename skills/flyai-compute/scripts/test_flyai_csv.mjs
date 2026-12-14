// node --test skills/flyai-compute/scripts/test_flyai_csv.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));

test("train-csv drops rows with a missing value instead of training on 0", async () => {
  const blobs = [];
  const server = createServer((req, res) => {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", () => {
      const body = Buffer.concat(chunks);
      res.setHeader("content-type", "application/json");
      if (req.url === "/api/blobs") {
        blobs.push(body);
        res.end(JSON.stringify({ hash: `h${blobs.length}` }));
      } else {
        res.end(JSON.stringify({ jobs: 1, cached: 0, bid: 1, full_cost: 1 }));
      }
    });
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  try {
    const rows = Array.from({ length: 30 }, (_, i) => `${i},${i * 2},${i % 2}`);
    rows.push("999,,1"); // missing feature: Number("") is 0, not a measurement
    rows.push("888, ,0"); // whitespace-only feature, same trap
    const dir = mkdtempSync(join(tmpdir(), "flyai-csv-"));
    const csv = join(dir, "data.csv");
    writeFileSync(csv, rows.join("\n") + "\n");
    const child = spawn(process.execPath,
      [join(here, "flyai.mjs"), "quote", "--train-csv", csv,
       "--server", `http://127.0.0.1:${server.address().port}`],
      { stdio: ["ignore", "pipe", "pipe"] });
    let stderr = "";
    child.stderr.on("data", (c) => { stderr += c; });
    const code = await new Promise((r) => child.on("close", r));
    assert.equal(code, 0, stderr);
    // every uploaded shard: FLYDATA1 header, then rows/x_dim at 8/12
    let total = 0;
    for (const b of blobs) {
      assert.equal(b.toString("ascii", 0, 8), "FLYDATA1");
      total += b.readUInt32LE(8);
    }
    assert.equal(total, 30, `expected the 2 missing-value rows dropped, shards hold ${total} rows`);
  } finally {
    server.close();
  }
});
