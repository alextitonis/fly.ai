// Trading leaderboard scoring (src/tradeboard.ts): the old rules, plus linked wallets don't score off each other and win once.
import { createTradeboard, score, seasonStart, SIGS, TEAM, type Sale } from "./tradeboard.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };
const S = 4, t0 = seasonStart(S) + 3_600_000;
const w = (n: number) => `0x${n.toString(16).padStart(40, "0")}`;
let n = 0;
const sale = (buyer: string, seller: string, amount: number, fly: number, hoursIn: number): Sale =>
  ({ tx: `0x${(++n).toString(16)}`, market: "m", id: String(fly), buyer, seller, amount, block: n, at: t0 + hoursIn * 3_600_000 });

const [A, B, C, D, E, F] = [1, 2, 3, 4, 5, 6].map(w);
const sales = [
  sale(A, B, 200_000, 1, 0),      // A-B linked: dropped
  sale(A, C, 200_000, 2, 1),
  sale(C, D, 150_000, 3, 2),
  sale(E, F, 100_000, 4, 3),
  sale(D, E, 100_000, 5, 4),
  sale(A, C, 200_000, 6, 5),
  sale(A, C, 200_000, 7, 6),      // third A-C trade: over the pair max
  sale(D, F, 10_000, 8, 7),       // under MIN_TRADE
  sale(F, "0x625862521777e19ad54ce6c7abed9ca54d6589ea", 20_000, 9, 8),   // with the dev wallet: F scores, dev isn't ranked
];
const links = new Set([[A, B].sort().join("|")]);
const roots: Record<string, string> = { [A]: A, [B]: A, [C]: A, [D]: D, [E]: E, [F]: F };   // C shares A's funding root
const r = score(sales, S, (a, b) => links.has([a, b].sort().join("|")) || roots[a] === roots[b] && !!roots[a], (x) => roots[x] ?? x);

const pts = Object.fromEntries(r.rows.map((x) => [x.wallet, x.points]));
check("a linked pair scores nothing", !pts[B] && r.droppedLinked >= 1);
check("same funding root: A-C trades dropped too", !pts[A] && !pts[C] || (pts[A] ?? 0) === 0);
check("C scores only its unlinked trade with D", pts[C] === 150_000);
check("D: C + E trades", pts[D] === 250_000);
check("E: F + D trades", pts[E] === 200_000);
check("team wallet not ranked, its counterparty scores", !pts["0x625862521777e19ad54ce6c7abed9ca54d6589ea"] && pts[F] === 120_000);
check("small sale ignored", r.rows.every((x) => x.trades <= 2));
check("places: one per funding root", new Set(r.places.map((p) => roots[p] ?? p)).size === r.places.length);
check("places are D, E, then C's root", r.places[0] === D && r.places[1] === E && r.places[2] === C);
check("team list holds the dev wallet", TEAM.has("0x625862521777e19ad54ce6c7abed9ca54d6589ea"));

// linked wallets win once: two wallets of one root both high on the board
const r2 = score([sale(D, A, 300_000, 20, 10), sale(E, C, 290_000, 21, 11), sale(F, D, 100_000, 22, 12)], S,
  () => false, (x) => roots[x] ?? x);
check("A and C share a root: only A takes a place", r2.places.includes(A) && !r2.places.includes(C));

// the cap is 4x the middle counting sale: linked sales dropped from the board must not lift it.
// Five real sales at 100k and one at 1M count; ten linked sales at 10M are dropped. The middle
// counting sale is 100k, so the 1M sale counts for the 400k cap - not in full.
const [G, H, I, J, K, L, M, N] = [7, 8, 9, 10, 11, 12, 13, 14].map(w);
const wash = [
  sale(A, B, 1_000_000, 30, 20),
  sale(C, D, 100_000, 31, 21), sale(E, F, 100_000, 32, 22), sale(G, H, 100_000, 33, 23),
  sale(I, J, 100_000, 34, 24), sale(K, L, 100_000, 35, 25),
  ...Array.from({ length: 10 }, (_, i) => sale(M, N, 10_000_000, 40 + i, 26 + i)),
];
const r3 = score(wash, S, (a, b) => [a, b].sort().join("|") === [M, N].sort().join("|"), (x) => x);
const pts3 = Object.fromEntries(r3.rows.map((x) => [x.wallet, x.points]));
check("dropped linked sales do not lift the cap", r3.cap === 400_000 && pts3[A] === 400_000 && !pts3[M]);

// a readSales tick that fails on the second market is retried from the same cursor:
// the first market's sale must be counted once, not once per attempt
{
  const FLYAI = "0x0088ce7905025c4b5ea1d49ab6179b6aaadb3b9c";
  const word = (a: string) => `0x${a.slice(2).padStart(64, "0")}`;
  const offer = { blockNumber: "0xa", logIndex: "0x0", transactionHash: `0x${"ab".repeat(32)}`,
    topics: [SIGS.offer, `0x${(7).toString(16).padStart(64, "0")}`, word(B), word(D)],
    data: `0x${FLYAI.slice(2).padStart(64, "0")}${(100_000n * 10n ** 18n).toString(16).padStart(64, "0")}` };
  let failSecond = true;
  const chain: any = {
    head: async () => 10, blockTime: async () => Math.floor(t0 / 1000), blockHash: async () => null,
    logs: async (q: any) => {
      if (q.address === w(0x2222) && failSecond) throw new Error("rpc hiccup");
      return q.address === w(0x1111) && q.topics[0] === SIGS.offer ? [offer] : [];
    },
    holdings: async (ws: string[]) => ws.map(() => 0n), isContract: async () => false, decimals: async () => 18,
  };
  class HttpError extends Error { status = 500; }
  const tb = createTradeboard({ chain, HttpError: HttpError as any, send: () => {},
    markets: [{ market: w(0x1111), fromBlock: 1 }, { market: w(0x2222), fromBlock: 1 }], now: () => t0 });
  await tb.readSales(10).catch(() => {});   // second market fails: nothing committed
  failSecond = false;
  await tb.readSales(10);                   // the retry reads both markets
  const board = await tb.season(S, 10);
  check("a failed sales read retried counts the sale once", board.sales === 1);
}

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
