// mine/src/txwatch.ts against a simulated chain: nonces by block, a recent-state window, full blocks on request.
import { startPg } from "./pgtest.ts";
import { createTxWatch } from "./txwatch.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : `  (${detail})`}`); if (!ok) failed++; };

const A = "0x00000000000000000000000000000000000000a1", B = "0x00000000000000000000000000000000000000b2", C = "0x00000000000000000000000000000000000000c3";
const DAY = 86_400;
const day = 20_797;                         // 2026-12-10
let head = 0;
const T0 = day * DAY - 600;                 // block 0 is ten minutes before the day; 1 block a second
const time = (b: number) => T0 + b;
const sent: { from: string; to: string | null; nonce: number; block: number; hash: string }[] = [];
const send = (from: string, to: string | null, block: number) => {
  const nonce = sent.filter((t) => t.from === from).length;
  sent.push({ from, to, nonce, block, hash: `0x${String(sent.length + 1).padStart(64, "0")}` });
};
let window = 4_000, calls = 0;
const hx = (n: number) => `0x${n.toString(16)}`;
const rpcOne = (q: any) => {
  calls++;
  const p = q.params ?? [];
  const at = (t: string) => (t === "latest" ? head : Number(BigInt(t)));
  if (q.method === "eth_blockNumber") return { id: q.id, result: hx(head) };
  if (q.method === "eth_getCode") return { id: q.id, result: p[0] === C ? "0x6001" : "0x" };
  if (q.method === "eth_getTransactionCount") {
    const b = at(p[1]);
    if (head - b > window) return { id: q.id, error: { code: -32000, message: "historical state x is not available" } };
    return { id: q.id, result: hx(sent.filter((t) => t.from === p[0] && t.block <= b).length) };
  }
  if (q.method === "eth_getBlockByNumber") {
    const b = at(p[0]);
    return { id: q.id, result: { number: hx(b), timestamp: hx(time(b)),
      transactions: p[1] ? sent.filter((t) => t.block === b).map((t) => ({ hash: t.hash, from: t.from, to: t.to, nonce: hx(t.nonce) })) : [] } };
  }
  return { id: q.id, error: { message: "no such method" } };
};
const rpc = async (body: any) => (Array.isArray(body) ? body.map(rpcOne) : rpcOne(body));

const PG = await startPg(5612);
try {
  const { pg } = PG;
  let watched = [A, B, C];
  const w = createTxWatch({ pg, rpc, watched: async () => watched });

  head = 100;                                                    // ten minutes before the day: the watch starts
  send(A, B, 50);                                                // before the watch: never claimed
  await w.poll();
  check("the first poll starts each wallet's coverage at the head; nothing before it is claimed",
    (await pg.all("select 1 from mine.tx_watch")).length === 3 && (await pg.all("select 1 from mine.wallet_txs")).length === 0);

  // during the day: A sends two (one to B), B sends one to A, polled every minute
  send(A, B, 700); send(A, null, 701); send(B, A, 3_000);
  for (head = 160; head <= 600 + DAY + 120; head += 60) await w.poll();
  const v = await w.day([A, B, C], day);
  check("every transaction the wallets executed in the day is found, with its block, nonce and target",
    JSON.stringify(v.txs.map((t) => `${t.wallet.slice(-2)}#${t.nonce}@${t.block}>${t.to?.slice(-2) ?? "new"}`)) === JSON.stringify(["a1#1@700>b2", "a1#2@701>new", "b2#0@3000>a1"]),
    JSON.stringify(v.txs));
  check("watched all day with no gap: covered; a wallet with code: never covered", JSON.stringify(v.covered) === JSON.stringify([A, B]), JSON.stringify(v.covered));

  // a gap past the recent-state window (the server was down): coverage restarts, the gap is never claimed
  const gapDay = day + 1;
  send(A, B, 600 + DAY + 500);
  head = 600 + DAY + 500 + 6_000;
  await w.poll();
  for (head += 60; head <= 600 + 2 * DAY + 120; head += 60) await w.poll();
  const g = await w.day([A, B], gapDay);
  check("after a gap the wallet isn't covered for that day and the gap's transaction isn't claimed",
    !g.covered.includes(A) && g.covered.includes(B) && g.txs.length === 0, JSON.stringify(g));
  check("a restart is counted", Number((await pg.one<{ resets: number }>("select resets from mine.tx_watch where wallet = ?", A))?.resets) === 1);

  // a binary search costs about log2(blocks since the last poll) state reads per transaction
  calls = 0;
  send(B, C, head + 30);
  head += 60;
  await w.poll();
  check("one new transaction in a 60-block poll: a handful of reads", calls > 0 && calls < 20, String(calls));
} finally {
  await PG.stop();
}
if (failed) { console.error(`${failed} failed`); process.exit(1); }
console.log("all passed");
