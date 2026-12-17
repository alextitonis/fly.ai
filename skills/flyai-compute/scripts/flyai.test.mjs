// Run: node --test skills/flyai-compute/scripts/flyai.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, symlinkSync, writeFileSync } from "node:fs";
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
    if (url.pathname === "/api/blobs" && req.method === "POST") { req.resume(); return req.on("end", () => json(200, { hash: "h1" })); }
    if (url.pathname === "/api/orders/quote" && req.method === "POST") { let b = ""; req.on("data", (d) => b += d); return req.on("end", () => json(200, { jobs: JSON.parse(b).spec.inputs.length, cached: 0, bid: 1, full_cost: 1 })); }
    if (url.pathname === "/api/runs/badrun")
      return json(200, { id: "badrun00", kind: "train", params: 2, format: "f32", step: 1, theta: { url: "/blob/theta" } });
    if (url.pathname === "/blob/theta") return json(404, { error: "theta expired" });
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

test("quote --inputs uploads the files in a directory that also holds a subdirectory", async () => {
  await withServer(async (server) => {
    const cwd = mkdtempSync(join(tmpdir(), "flyai-inputs-"));
    mkdirSync(join(cwd, "inputs", "nested"), { recursive: true });
    writeFileSync(join(cwd, "inputs", "a.bin"), Buffer.from([1]));
    writeFileSync(join(cwd, "job.wasm"), Buffer.from([0, 97, 115, 109]));
    const r = await run(["quote", "--program", "job.wasm", "--inputs", "inputs"], cwd, server);
    assert.equal(r.code, 0, r.stderr);
    assert.equal(JSON.parse(r.stdout.trim().split("\n").at(-1)).jobs, 1);
  });
});

test("quote --inputs skips a broken symlink and still uploads the real files", async () => {
  await withServer(async (server) => {
    const cwd = mkdtempSync(join(tmpdir(), "flyai-inputs-"));
    mkdirSync(join(cwd, "inputs", "nested"), { recursive: true });
    writeFileSync(join(cwd, "inputs", "a.bin"), Buffer.from([1]));
    symlinkSync(join(cwd, "inputs", "gone.bin"), join(cwd, "inputs", "dangling.bin"));
    writeFileSync(join(cwd, "job.wasm"), Buffer.from([0, 97, 115, 109]));
    const r = await run(["quote", "--program", "job.wasm", "--inputs", "inputs"], cwd, server);
    assert.equal(r.code, 0, r.stderr);
    assert.equal(JSON.parse(r.stdout.trim().split("\n").at(-1)).jobs, 1);
  });
});

test("quote --inputs with no input files fails up front, whatever else the directory holds", async () => {
  await withServer(async (server) => {
    for (const fill of ["empty", "only-subdirectory", "only-hidden"]) {
      const cwd = mkdtempSync(join(tmpdir(), "flyai-inputs-"));
      mkdirSync(join(cwd, "inputs"), { recursive: true });
      if (fill === "only-subdirectory") mkdirSync(join(cwd, "inputs", "nested"));
      if (fill === "only-hidden") writeFileSync(join(cwd, "inputs", ".hidden"), Buffer.from([1]));
      writeFileSync(join(cwd, "job.wasm"), Buffer.from([0, 97, 115, 109]));
      const r = await run(["quote", "--program", "job.wasm", "--inputs", "inputs"], cwd, server);
      assert.notEqual(r.code, 0, fill);
      assert.match(r.stderr + r.stdout, /no input files/, fill);
    }
  });
});

test("quote --inputs follows a symlink to a regular file and uploads it under the link name", async () => {
  await withServer(async (server) => {
    const cwd = mkdtempSync(join(tmpdir(), "flyai-inputs-"));
    mkdirSync(join(cwd, "inputs"), { recursive: true });
    writeFileSync(join(cwd, "outside.bin"), Buffer.from([7]));
    symlinkSync(join(cwd, "outside.bin"), join(cwd, "inputs", "linked.bin"));
    writeFileSync(join(cwd, "job.wasm"), Buffer.from([0, 97, 115, 109]));
    const r = await run(["quote", "--program", "job.wasm", "--inputs", "inputs"], cwd, server);
    assert.equal(r.code, 0, r.stderr);
    assert.equal(JSON.parse(r.stdout.trim().split("\n").at(-1)).jobs, 1);
  });
});
