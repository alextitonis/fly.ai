/**
 * fetchGz gzip-magic check (brainload.ts): stubbed fetch, no network.
 *   node --disable-warning=ExperimentalWarning world/src/brainloadtest.ts
 */
import { fetchGz } from "./brainload.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

const plain = new TextEncoder().encode("connectome-bytes");
const gz = new Uint8Array(await new Response(new Blob([plain]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer());
const serve = (parts: Uint8Array[]) => {
  globalThis.fetch = async () => new Response(new ReadableStream({
    start(c) { for (const p of parts) c.enqueue(p); c.close(); },
  }));
};
serve([gz.slice(0, 1), gz.slice(1)]);   // magic split: 0x1f alone, then 0x8b...
const out = new Uint8Array(await fetchGz(["x"], "x", 0, () => {}));
check("a split gzip magic still decompresses", Buffer.from(out).equals(Buffer.from(plain)), `${out.length} bytes`);
serve([plain]);
const raw = new Uint8Array(await fetchGz(["x"], "x", 0, () => {}));
check("an already-unpacked part is returned as-is", Buffer.from(raw).equals(Buffer.from(plain)));

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
