// Fly Box drop (src/boxdrop.ts): the roll's rules on a fake chain + database.
//   node --disable-warning=ExperimentalWarning src/boxdroptest.ts
import assert from "node:assert/strict";
import { boxesFor, boxDropConfig, createBoxDrop } from "./boxdrop.ts";
import { FLYAI, POOLS } from "./buyweek.ts";

const E18 = 10n ** 18n;
const T0 = Date.parse("2026-12-03T12:00:00Z");
const pad = (a: string) => `0x${a.slice(2).padStart(64, "0")}`;
const TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef";
const ME = "0x1111111111111111111111111111111111111111";
const OTHER = "0x2222222222222222222222222222222222222222";
const TEAM = "0x625862521777e19ad54ce6c7abed9ca54d6589ea";
const POOL = POOLS[0];
const hex = (n: bigint) => `0x${n.toString(16).padStart(64, "0")}`;

// ---- a tiny chain: blocks 1 a second from T0 - 1000 s; logs from `transfers`
type Tr = { tx: string; block: number; from: string; to: string; value: bigint };
function fakeChain(transfers: Tr[], held: Record<string, bigint>, contracts = new Set<string>()) {
  const base = T0 / 1000 - 1000;
  return {
    head: async () => 100_000,
    blockTime: async (n: number) => base + n,
    blockHash: async () => null,
    logs: async (q: { address: string; topics: (string | null)[]; from: number; to: number }) => transfers
      .filter((t) => q.address === FLYAI && t.block >= q.from && t.block <= q.to && (!q.topics[2] || q.topics[2] === pad(t.to)))
      .map((t) => ({ address: FLYAI, topics: [TRANSFER, pad(t.from), pad(t.to)], data: hex(t.value), blockNumber: `0x${t.block.toString(16)}`,
        transactionHash: t.tx, logIndex: "0x0" })) as any,
    holdings: async (w: string[]) => w.map((a) => held[a] ?? 0n),
    isContract: async (a: string) => contracts.has(a),
    decimals: async () => 18,
  };
}
const blockOf = (ms: number) => Math.round((ms / 1000) - (T0 / 1000 - 1000));

// ---- a tiny database for the few queries boxdrop.ts makes
function fakePg(site: { wallet: string; at: number }[]) {
  const rolls: any[] = [];
  return {
    rolls,
    async all(sql: string, ...a: any[]) {
      if (sql.includes("from mine.vault_wallets")) return [];
      if (sql.includes("from mine.swap_events")) return site.filter((s) => s.wallet === a[0]).map((s) => ({ at: new Date(s.at).toISOString() }));
      if (sql.includes("from mine.boxdrop_rolls where wallet")) return rolls.filter((r) => r.wallet === a[0]).map((r) => ({ ...r, flyai: String(r.flyai) }));
      if (sql.includes("where boxes > 0 and sent_tx is null")) return rolls.filter((r) => r.boxes > 0 && !r.sent_tx);
      return [];
    },
    async one(sql: string) {
      if (sql.includes("sum(boxes)")) return { n: String(rolls.reduce((s, r) => s + r.boxes, 0)) };
      return undefined;
    },
    async tx(fn: (q: any) => Promise<any>) { return fn(this); },
    async run(sql: string, ...a: any[]) {
      if (sql.startsWith("insert into mine.boxdrop_rolls")) {
        if (rolls.some((r) => r.tx === a[0])) return 0;
        const notHeld = sql.includes("'not held'");
        rolls.push({ tx: a[0], wallet: a[1], flyai: a[2], boxes: notHeld ? 0 : a[3], at: notHeld ? a[3] : a[4], note: notHeld ? "not held" : a[5], sent_tx: null });
        return 1;
      }
      return 0;
    },
  };
}

class HttpError extends Error { status: number; constructor(status: number, m: string) { super(m); this.status = status; } }
const cfg = { ...boxDropConfig({}), start: T0, end: T0 + 48 * 3600_000 };

function drop(transfers: Tr[], held: Record<string, bigint>, site: { wallet: string; at: number }[], rolls: number[], at = T0 + 3600_000) {
  const pg = fakePg(site);
  const seq = [...rolls];
  const d = createBoxDrop({ pg: pg as any, chain: fakeChain(transfers, held) as any, cfg, HttpError: HttpError as any,
    send: () => {}, readJson: async () => ({}), adminOnly: () => {}, team: [TEAM], relaySources: async () => [],
    now: () => at, roll: () => seq.shift() ?? 99 });
  return { d, pg };
}
const buy = (tx: string, ms: number, to: string, flyai: bigint): Tr => ({ tx, block: blockOf(ms), from: POOL, to, value: flyai * E18 });
const tx = (n: number) => `0x${n.toString(16).padStart(64, "a")}`;

// odds: 15% two, 50% one, 35% none = 65% at least one
{
  let two = 0, one = 0, none = 0;
  for (let r = 0; r < 100; r++) { const b = boxesFor(r, cfg); if (b === 2) two++; else if (b === 1) one++; else none++; }
  assert.deepEqual([two, one, none], [15, 50, 35]);
}

// a 500k website buy in the window rolls once; the same buy never twice
{
  const t = T0 + 600_000;
  const { d, pg } = drop([buy(tx(1), t, ME, 500_000n)], { [ME]: 600_000n * E18 }, [{ wallet: ME, at: t + 5000 }], [10]);
  const r = await d.rollFor(ME);
  assert.equal(r.rolls.length, 1);
  assert.equal(r.rolls[0].boxes, 2);
  assert.equal((await d.rollFor(ME)).rolls.length, 0, "the same buy doesn't roll again");
  assert.equal(pg.rolls.length, 1);
}

// not counted: under 500k, not on the website, outside the window, a plain transfer (no pool)
{
  const t = T0 + 600_000;
  const small = drop([buy(tx(2), t, ME, 499_999n)], { [ME]: 10n ** 30n }, [{ wallet: ME, at: t }], [0]);
  assert.equal((await small.d.rollFor(ME)).rolls.length, 0, "under 500k");
  const notSite = drop([buy(tx(3), t, ME, 500_000n)], { [ME]: 10n ** 30n }, [{ wallet: ME, at: t - 3 * 3600_000 }], [0]);
  assert.equal((await notSite.d.rollFor(ME)).rolls.length, 0, "no swap-box success near the buy");
  const before = drop([buy(tx(4), T0 - 120_000, ME, 500_000n)], { [ME]: 10n ** 30n }, [{ wallet: ME, at: T0 - 100_000 }], [0]);
  assert.equal((await before.d.rollFor(ME)).rolls.length, 0, "before the window");
  const gift = drop([{ tx: tx(5), block: blockOf(t), from: OTHER, to: ME, value: 600_000n * E18 }], { [ME]: 10n ** 30n }, [{ wallet: ME, at: t }], [0]);
  assert.equal((await gift.d.rollFor(ME)).rolls.length, 0, "a transfer from a person isn't a buy");
}

// at most 2 rolls a wallet, and it must still hold 500k a roll (buy - sell - buy doesn't farm)
{
  const t = T0 + 600_000;
  const buys = [buy(tx(6), t, ME, 500_000n), buy(tx(7), t + 60_000, ME, 500_000n), buy(tx(8), t + 120_000, ME, 500_000n)];
  const site = buys.map((b) => ({ wallet: ME, at: T0 / 1 + (b.block - 1000) * 1000 }));
  const rich = drop(buys, { [ME]: 2_000_000n * E18 }, site, [20, 20, 20]);
  const r = await rich.d.rollFor(ME);
  assert.equal(r.rolls.filter((x: any) => !x.note).length, 2, "two rolls at most");
  const poor = drop(buys, { [ME]: 700_000n * E18 }, site, [20, 20, 20]);
  const p = await poor.d.rollFor(ME);
  assert.equal(p.rolls.filter((x: any) => x.boxes > 0).length, 1, "holds 700k: one roll, the next is 'not held'");
  assert.ok(p.rolls.some((x: any) => x.note === "not held"));
}

// a "not held" look is not a roll: it doesn't burn the second roll or raise the held bar for a later buy
{
  const t = T0 + 600_000;
  const buys = [buy(tx(6), t, ME, 500_000n), buy(tx(7), t + 60_000, ME, 500_000n), buy(tx(8), t + 120_000, ME, 500_000n)];
  const site = buys.map((b) => ({ wallet: ME, at: T0 / 1 + (b.block - 1000) * 1000 }));
  const held: Record<string, bigint> = { [ME]: 700_000n * E18 };
  const first = drop(buys, held, site, [20, 20, 20]);
  const p = await first.d.rollFor(ME);
  assert.equal(p.rolls.filter((x: any) => x.boxes > 0).length, 1, "holds 700k: one roll");
  assert.ok(p.rolls.some((x: any) => x.note === "not held"));
  // top up to 1.5M and make a fresh 500k buy: the second roll is still owed (500k x 2 rolls)
  held[ME] = 1_500_000n * E18;
  buys.push(buy(tx(12), t + 180_000, ME, 500_000n));
  site.push({ wallet: ME, at: t + 180_000 });
  const second = drop(buys, held, site, [20]);
  second.pg.rolls.push(...first.pg.rolls);
  const r2 = await second.d.rollFor(ME);
  assert.equal(r2.rolls.filter((x: any) => !x.note).length, 1, "a 'not held' look doesn't burn the second roll");
  assert.equal(r2.rolls[0].boxes, 1);
}

// team wallets and outside the 48 h don't roll; the budget caps the boxes
{
  const t = T0 + 600_000;
  const team = drop([buy(tx(9), t, TEAM, 900_000n)], { [TEAM]: 10n ** 30n }, [{ wallet: TEAM, at: t }], [0]);
  assert.equal((await team.d.rollFor(TEAM)).rolls.length, 0);
  const late = drop([buy(tx(10), t, ME, 500_000n)], { [ME]: 10n ** 30n }, [{ wallet: ME, at: t }], [0], T0 + 49 * 3600_000);
  assert.equal((await late.d.rollFor(ME)).on, false);
  const capped = drop([buy(tx(11), t, ME, 500_000n)], { [ME]: 10n ** 30n }, [{ wallet: ME, at: t }], [0]);
  for (let i = 0; i < 40; i++) capped.pg.rolls.push({ tx: tx(100 + i), wallet: OTHER, flyai: "0", boxes: 2, at: "", note: null, sent_tx: null });
  const c = await capped.d.rollFor(ME);
  assert.equal(c.rolls[0].boxes, 0);
  assert.equal(c.rolls[0].note, "budget");
}

// the 80-box cap under two concurrent rolls: the budget read + insert run in one tx under the
// boxdrop lock, so the second roll sees the first one's boxes (78 given, two 2-box rolls -> 80, not 82)
{
  const t = T0 + 600_000;
  const A = ME, B = OTHER;
  const shared: any[] = [];
  for (let i = 0; i < 39; i++) shared.push({ tx: tx(100 + i), wallet: "0x3333333333333333333333333333333333333333", flyai: "0", boxes: 2, at: "", note: null, sent_tx: null });
  let queue: Promise<unknown> = Promise.resolve();   // the advisory lock, serialised like pg.tx's
  const pg = fakePg([{ wallet: A, at: t + 5000 }, { wallet: B, at: t + 5000 }]);
  for (const r of shared) pg.rolls.push(r);   // the fake's queries close over this same array
  (pg as any).tx = async (fn: (q: any) => Promise<any>) => {
    const run = queue.then(() => fn(pg));
    queue = run.catch(() => {});
    return run;
  };
  const mk = () => createBoxDrop({ pg: pg as any,
    chain: fakeChain([buy(tx(21), t, A, 500_000n), buy(tx(22), t, B, 500_000n)], { [A]: 10n ** 30n, [B]: 10n ** 30n }) as any,
    cfg, HttpError: HttpError as any, send: () => {}, readJson: async () => ({}), adminOnly: () => {}, team: [TEAM],
    relaySources: async () => [], now: () => T0 + 3600_000, roll: () => 10 });
  const [ra, rb] = await Promise.all([mk().rollFor(A), mk().rollFor(B)]);
  assert.equal(pg.rolls.reduce((s: number, r: any) => s + r.boxes, 0), 80, "concurrent rolls must not overshoot the 80 cap");
  assert.equal(ra.rolls[0].boxes + rb.rolls[0].boxes, 2, "one 2-box roll, the other clamped to 0 by the budget");
  assert.ok([ra, rb].some((r: any) => r.rolls[0].note === "budget"));
}

console.log("boxdrop: all checks pass");
