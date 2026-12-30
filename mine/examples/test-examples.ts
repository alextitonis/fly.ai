/**
 * Every WebAssembly example, run the way miners run it, with its answer checked: pi near 3.14, the hash search finding
 * Bitcoin's genesis nonce, a Mandelbrot tile with the set's edge in it, a valid shortest-of-several TSP tour, and word
 * counts. The Blood versions must give the same bytes as the Rust ones. (matmul.wgsl needs a GPU; mine/src/programtest.ts and the browser tests cover shaders.)
 *
 *   node examples/test-examples.ts        (from mine/; `npm run test:examples`)
 */
import { readFileSync } from "node:fs";
import { inspectWasm } from "../src/wasmcheck.ts";
import { runWasm } from "../web/openjob.ts";
import { DIFF1, GENESIS, input as hashInput } from "./hash-search/make-inputs.ts";
import { stitch, TILE } from "./mandelbrot-tiles/stitch.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
const here = (p: string) => readFileSync(new URL(p, import.meta.url));
const seed = new Uint8Array(32);
const index = (n: number) => new Uint8Array(new Uint32Array([n]).buffer);
const time = async <T>(fn: () => Promise<T>) => {
  const t = performance.now();
  const value = await fn();
  return { value, ms: Math.round(performance.now() - t) };
};

for (const file of ["pi-rust/pi.wasm", "hash-search/hash_search.wasm", "mandelbrot-tiles/mandelbrot_tiles.wasm", "tsp-search/tsp_search.wasm", "wordcount-wasi/wordcount.wasm",
  "blood/pi.wasm", "blood/hash_search.wasm", "blood/mandelbrot.wasm", "blood/wordcount.wasm"]) {
  let ok = true;
  try { inspectWasm(here(file)); } catch { ok = false; }
  check(`${file} passes the miners' checks`, ok);
}

// pi: 20 count jobs
const PI = here("pi-rust/pi.wasm");
let hits = 0;
const pi = await time(async () => {
  for (let j = 0; j < 20; j++) hits += Number(new DataView((await runWasm(PI, index(j), seed, 64)).output.buffer).getBigUint64(0, true));
});
const estimate = (4 * hits) / (20 * 5_000_000);
check("pi: 20 jobs of 5M samples", Math.abs(estimate - Math.PI) < 0.002, `${estimate.toFixed(5)} in ${pi.ms} ms`);

// hash search: the genesis nonce is in the second of four ranges
const HASH = here("hash-search/hash_search.wasm");
const genesis = Buffer.from(GENESIS, "hex");
const found: number[] = [];
const search = await time(async () => {
  for (let j = 0; j < 4; j++) {
    const out = (await runWasm(HASH, hashInput(genesis, 2083236800 - 100 + j * 100, 100, Buffer.from(DIFF1, "hex")), seed, 1 << 16)).output;
    const n = new DataView(out.buffer).getUint32(0, true);
    for (let k = 0; k < n; k++) found.push(new DataView(out.buffer).getUint32(4 + k * 36, true));
    if (n) check("hash search: the winning hash is the genesis block's", Buffer.from(out.subarray(8, 40)).toString("hex") === "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f");
  }
});
check("hash search: 4 ranges of 100 nonces find Bitcoin's genesis nonce", found.length === 1 && found[0] === 2083236893, `${found.join(",")} in ${search.ms} ms`);

// mandelbrot: tile 27 (row 3, column 3) crosses the set's edge
const MANDEL = here("mandelbrot-tiles/mandelbrot_tiles.wasm");
const tile = await time(() => runWasm(MANDEL, index(27), seed, 1 << 20));
const counts = new Uint16Array(tile.value.output.buffer);
const inside = counts.filter((c) => c === 0).length;
check("mandelbrot: a 256 x 256 tile with inside and outside", counts.length === TILE * TILE && inside > 1000 && inside < counts.length - 1000, `${inside} inside, ${tile.ms} ms`);
const header = Buffer.byteLength(["P5", "2048 2048", "255", ""].join("\n"));
check("mandelbrot: stitch makes a 2048 x 2048 PGM", stitch((n) => (n === 27 ? tile.value.output : null)).length === header + 2048 * 2048);

// tsp: 8 restarts, each a valid tour, lengths vary, keep the best
const TSP = here("tsp-search/tsp_search.wasm");
const tours = await time(async () => Promise.all(Array.from({ length: 8 }, (_, j) => runWasm(TSP, index(j), seed, 1024))));
const lengths = tours.value.map((t) => new DataView(t.output.buffer).getUint32(0, true));
const valid = tours.value.every((t) => new Set(t.output.subarray(4)).size === 60 && t.output.length === 64);
check("tsp: 8 restarts give valid 60-city tours of different lengths", valid && new Set(lengths).size > 1, `best ${Math.min(...lengths)}, worst ${Math.max(...lengths)}, ${tours.ms} ms`);

const WC = here("wordcount-wasi/wordcount.wasm");
const wc = new TextDecoder().decode((await runWasm(WC, new TextEncoder().encode("a fly, a fly and a spider"), seed, 1 << 16)).output);
check("wordcount (WASI)", wc === "3 a\n2 fly\n1 and\n1 spider\n", JSON.stringify(wc));

// blood: each program gives exactly the bytes its Rust twin gives
const text = (s: string) => new TextEncoder().encode(s);
const twin = async (name: string, blood: string, rust: string, inputs: Uint8Array[]) => {
  const [B, R] = [here(blood), here(rust)];
  let same = true;
  let bloodMs = 0;
  let rustMs = 0;
  for (const input of inputs) {
    const b = await time(() => runWasm(B, input, seed, 1 << 20));
    const r = await time(() => runWasm(R, input, seed, 1 << 20));
    same &&= b.value.output.length > 0 && Buffer.from(b.value.output).equals(Buffer.from(r.value.output));
    bloodMs += b.ms;
    rustMs += r.ms;
  }
  check(`blood ${name}: ${inputs.length} jobs, the same bytes as Rust`, same, `${bloodMs} ms, Rust ${rustMs} ms`);
};
const custom = new Uint8Array(12);
new DataView(custom.buffer).setBigUint64(0, 0xffff_ffff_ffff_ffffn, true);
new DataView(custom.buffer).setUint32(8, 1_000_000, true);
await twin("pi", "blood/pi.wasm", "pi-rust/pi.wasm", [...Array.from({ length: 10 }, (_, j) => index(j)), index(0xffff_ffff), custom]);
const easy = Buffer.from("00ffffff" + "ff".repeat(28), "hex"); // about 1 nonce in 256 is a hit
await twin("hash search", "blood/hash_search.wasm", "hash-search/hash_search.wasm", [
  hashInput(genesis, 2083236800, 100, Buffer.from(DIFF1, "hex")), // the genesis nonce
  hashInput(genesis, 0, 2000, easy), // a few hits
  hashInput(genesis, 0, 200_000, easy), // stops at 64 hits
  hashInput(genesis, 0xffff_ff00, 200_000, Buffer.from(DIFF1, "hex")), // the nonce wraps past 2^32
]);
await twin("mandelbrot", "blood/mandelbrot.wasm", "mandelbrot-tiles/mandelbrot_tiles.wasm", [0, 27, 28, 63].map(index));
// (not a final Greek Σ or a Turkish İ: Blood lowercases those one letter at a time, Rust by the full Unicode rules)
await twin("wordcount", "blood/wordcount.wasm", "wordcount-wasi/wordcount.wasm", [
  text("a fly, a fly and a spider"),
  text("Ünïcode ÇA ça; x1 X1 1x\n\t日本 日本! ΣΑ straße STRASSE no-end"),
  text("the quick brown fly jumps over the lazy spider ".repeat(5000)),
]);

console.log(failed ? `${failed} FAILED` : "example checks passed");
process.exit(failed ? 1 : 0);
