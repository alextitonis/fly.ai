// Run: node --test skills/flyai-compute/scripts/flyai.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { existsSync, lstatSync, mkdtempSync, readFileSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const script = join(dirname(fileURLToPath(import.meta.url)), "flyai.mjs");

async function withServer(fn) {
  const server = createServer((req, res) => {
    const url = new URL(req.url, "http://localhost");
    const json = (status, body) => {
      res.writeHead(status, { "content-type": "application/json" });
      res.end(JSON.stringify(body));
    };
    if (url.pathname === "/api/orders/badorder/results")
      return json(200, { rows: [{ index: 0, output: { url: "/blob/out0" } }], next: 1, status: "done", jobs: 1, settled: 1, more: false });
    if (url.pathname === "/api/orders/goodorder/results")
      return json(200, { rows: [{ index: 0, output: { url: "/blob/good" } }], next: 1, status: "done", jobs: 1, settled: 1, more: false });
    if (url.pathname === "/blob/out0") return json(500, { error: "blob gone" });
    if (url.pathname === "/blob/good") { res.writeHead(200); return res.end(Buffer.from([1, 2, 3])); }
    if (url.pathname === "/api/runs/badrun")
      return json(200, { id: "badrun00", kind: "train", params: 2, format: "f32", step: 1, theta: { url: "/blob/theta" } });
    if (url.pathname === "/blob/theta") return json(404, { error: "theta expired" });
    if (url.pathname === "/api/blobs") return json(200, { hash: "blobhash" });
    if (url.pathname === "/api/orders/quote") return json(200, { jobs: 1, cached: 0, bid: 1, full_cost: 1 });
    if (url.pathname === "/api/orders") return json(200, { id: "order1234", order_key: "secret-key", webhook_secret: "hook-secret", status: "unpaid", budget: 1, budget_wei: "1", wallet: "0x0000000000000000000000000000000000000001", pay_to: "0x0000000000000000000000000000000000000002", token: "FLYAI" });
    return json(404, { error: "nope" });
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  try {
    await fn(`http://127.0.0.1:${server.address().port}`);
  } finally {
    server.close();
  }
}

function run(args, cwd, server) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [script, ...args], {
      cwd,
      env: { ...process.env, FLYAI_SERVER: server },
    });
    let stdout = "", stderr = "";
    child.stdout.on("data", (d) => (stdout += d));
    child.stderr.on("data", (d) => (stderr += d));
    child.on("close", (code) => resolve({ code, stdout, stderr }));
  });
}

test("watch refuses an HTTP error body instead of saving it as the output", async () => {
  await withServer(async (server) => {
    const cwd = mkdtempSync(join(tmpdir(), "flyai-watch-"));
    const r = await run(["watch", "--order", "badorder", "--out", "results", "--once"], cwd, server);
    assert.notEqual(r.code, 0, r.stderr);
    assert.match(r.stderr, /blob gone/);
    assert.equal(existsSync(join(cwd, "results", "000000.out")), false);
  });
});

test("theta refuses an HTTP error body instead of saving it as parameters", async () => {
  await withServer(async (server) => {
    const cwd = mkdtempSync(join(tmpdir(), "flyai-theta-"));
    const r = await run(["theta", "--run", "badrun", "--out", "theta.f32"], cwd, server);
    assert.notEqual(r.code, 0, r.stderr);
    assert.match(r.stderr, /theta expired/);
    assert.equal(existsSync(join(cwd, "theta.f32")), false);
  });
});

test("watch still saves a successful output byte for byte", async () => {
  await withServer(async (server) => {
    const cwd = mkdtempSync(join(tmpdir(), "flyai-good-"));
    const r = await run(["watch", "--order", "goodorder", "--out", "results", "--once"], cwd, server);
    assert.equal(r.code, 0, r.stderr);
    assert.deepEqual([...readFileSync(join(cwd, "results", "000000.out"))], [1, 2, 3]);
  });
});


test("train-csv drops rows with an empty cell instead of reading it as 0", async () => {
  await withServer(async (server) => {
    const cwd = mkdtempSync(join(tmpdir(), "flyai-csv-"));
    const rows = [];
    for (let i = 0; i < 20; i++) rows.push(`${i},${i + 1},${i % 2}`);
    for (let i = 0; i < 5; i++) rows.push(`${i},,${i % 2}`); // a missing feature value
    writeFileSync(join(cwd, "data.csv"), rows.join("\n") + "\n");
    const r = await run(["quote", "--train-csv", "data.csv"], cwd, server);
    assert.equal(r.code, 0, r.stderr);
    assert.match(r.stderr, /20 rows, 2 features, 2 classes/);
  });
});

test("create saves the order key file readable only by its owner", async () => {
  await withServer(async (server) => {
    const cwd = mkdtempSync(join(tmpdir(), "flyai-create-"));
    writeFileSync(join(cwd, "spec.json"), JSON.stringify({ kind: "wasm", program: "x", count: 1 }));
    // a leftover file from an earlier order with the same prefix, world-readable
    writeFileSync(join(cwd, "order-order123.json"), "{}", { mode: 0o644 });
    const leftoverIno = statSync(join(cwd, "order-order123.json")).ino;
    const r = await run(["create", "--wallet", "0x0000000000000000000000000000000000000001", "--spec", "spec.json"], cwd, server);
    assert.equal(r.code, 0, r.stderr);
    // a fresh inode proves the secret was not written into the 0644 leftover
    // before tightening; it was created owner-only from the first write
    assert.notEqual(statSync(join(cwd, "order-order123.json")).ino, leftoverIno);
    assert.equal(statSync(join(cwd, "order-order123.json")).mode & 0o777, 0o600);
    assert.match(readFileSync(join(cwd, "order-order123.json"), "utf8"), /secret-key/);
  });
});

test("create does not follow a pre-planted symlink at the key file path", async () => {
  await withServer(async (server) => {
    const cwd = mkdtempSync(join(tmpdir(), "flyai-create-link-"));
    writeFileSync(join(cwd, "spec.json"), JSON.stringify({ kind: "wasm", program: "x", count: 1 }));
    writeFileSync(join(cwd, "victim.txt"), "untouched", { mode: 0o644 });
    const victimMode = statSync(join(cwd, "victim.txt")).mode & 0o777;
    symlinkSync(join(cwd, "victim.txt"), join(cwd, "order-order123.json"));
    const r = await run(["create", "--wallet", "0x0000000000000000000000000000000000000001", "--spec", "spec.json"], cwd, server);
    assert.equal(r.code, 0, r.stderr);
    assert.equal(readFileSync(join(cwd, "victim.txt"), "utf8"), "untouched");
    assert.equal(statSync(join(cwd, "victim.txt")).mode & 0o777, victimMode);
    assert.equal(lstatSync(join(cwd, "order-order123.json")).isSymbolicLink(), false);
    assert.equal(statSync(join(cwd, "order-order123.json")).mode & 0o777, 0o600);
    assert.match(readFileSync(join(cwd, "order-order123.json"), "utf8"), /secret-key/);
  });
});
