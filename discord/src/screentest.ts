/** Who counts as one group (src/screen.ts arrivals): node --disable-warning=ExperimentalWarning src/screentest.ts */
import { arrivals } from "./screen.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };
const w = (n: number) => `0x${n.toString(16).padStart(40, "0")}`, topic = (a: string) => `0x${a.slice(2).padStart(64, "0")}`;
const move = (block: number, from: string, to: string, amt: bigint) => ({ blockNumber: `0x${block.toString(16)}`,
  topics: ["0xddf2", topic(from), topic(to)], data: `0x${amt.toString(16).padStart(64, "0")}` });
const [pool, troll, whale, a, b, c] = [w(1), w(2), w(3), w(10), w(11), w(12)] as const;
const bal = new Map([[a, 1000n], [b, 1000n], [c, 1000n]]);

const dust = arrivals([...[a, b, c].map((x) => move(5, troll, x, 1n)), move(6, pool, a, 1000n), move(7, pool, b, 1000n), move(8, pool, c, 1000n)], bal);
check("dust doesn't make its sender a funder", !dust.fedBy.has(troll) && dust.fedBy.get(pool)?.size === 3);
check("dust isn't a wallet's first tokens", dust.firstIn.get(a) === 6 && dust.firstIn.get(b) === 7 && dust.firstIn.get(c) === 8);

const real = arrivals([a, b, c].map((x) => move(5, whale, x, 1000n)), bal);
check("one wallet funding three is still a group", real.fedBy.get(whale)?.size === 3 && [a, b, c].every((x) => real.firstIn.get(x) === 5));

const pieces = arrivals([a, b, c].flatMap((x) => Array.from({ length: 200 }, (_, i) => move(5 + i, whale, x, 5n))), bal);
check("a share sent in small pieces still counts", pieces.fedBy.get(whale)?.size === 3);

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
