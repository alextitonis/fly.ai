/**
 * Fly Box drop (2026-12-03, the user: "Make a campaign buying 500k FLYAI from website give a chance to get 1 or 2 boxes
 * for free"; "instant roll, 500k will give 65% though for 1 at least"; 48 hours).
 *
 * A buy of 500k+ $FLYAI made in the site's swap box rolls once, right after it lands:
 *   15% -> 2 Fly Boxes, 50% -> 1 Fly Box, 35% -> none   (65% at least one)
 *
 * What counts (checked here, not trusted from the browser):
 *   - the buy is on chain: a Robinhood Chain tx in the window where $FLYAI left a pool (Pons' v4 PoolManager, our GIGA
 *     pool) or Relay to the wallet (buyweek.ts flowsOf), 500k+ of it to this wallet
 *   - it was made on the website: the swap box logged a `success` for this wallet within 30 minutes of the tx
 *     (mine.swap_events, buy.js track())
 *   - the wallet is a person (not a contract), not a team or fly wallet, and still holds what its rolls need
 *     (500k a roll, held + staked) - so buying, selling and buying again doesn't farm rolls
 *   - at most ROLLS_PER_WALLET rolls a wallet, and the whole drop gives at most BOXDROP_MAX boxes
 *
 * The boxes are minted to the winners from the team's side (FlyBoxes.airdrop, owner = dev wallet): a task on the
 * team's machine (flytrade/contracts/tools/boxdrop-send.sh, every 10 minutes) reads GET /api/admin/boxdrop/pending and
 * reports each send back (POST /api/admin/boxdrop/sent). The owner key never comes to this server.
 *
 *   POST /api/boxdrop/roll { wallet }   -> { on, rolls: [...new rolls], all: [...] }   (after a buy; at most every 10 s)
 *   GET  /api/boxdrop/<wallet>          -> { on, start, end, min, rolls: [...] }
 *   GET  /api/admin/boxdrop/pending     -> unsent wins          (admin)
 *   POST /api/admin/boxdrop/sent { tx, sendTx }                (admin)
 *   GET  /api/admin/boxdrop             -> every roll + totals  (admin)
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import { randomInt } from "node:crypto";
import type { Pg } from "./pg.ts";
import type { Chain } from "./gta.ts";
import { FLYAI, POOLS, flowsOf } from "./buyweek.ts";

const TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef";
const ADDRESS = /^0x[0-9a-f]{40}$/;
const TX = /^0x[0-9a-f]{64}$/;
const E18 = 10n ** 18n;
const WEBSITE_MS = 30 * 60_000;

export type BoxDropConfig = { on: boolean; start: number; end: number; min: bigint; max: number; perWallet: number; two: number; one: number };
export function boxDropConfig(env: NodeJS.ProcessEnv): BoxDropConfig {
  return {
    on: env.BOXDROP_ON !== "0",
    start: Date.parse(env.BOXDROP_START ?? "2026-12-03T12:00:00Z"),
    end: Date.parse(env.BOXDROP_END ?? "2026-12-05T12:00:00Z"),
    min: BigInt(env.BOXDROP_MIN_FLYAI ?? "500000") * E18,
    max: Number(env.BOXDROP_MAX ?? 80),
    perWallet: Number(env.BOXDROP_ROLLS_PER_WALLET ?? 2),
    two: Number(env.BOXDROP_TWO_PCT ?? 15),            // 15% two boxes
    one: Number(env.BOXDROP_ONE_PCT ?? 50),            // + 50% one box = 65% at least one
  };
}

/** One roll: 0..99 -> boxes. */
export const boxesFor = (r: number, cfg: Pick<BoxDropConfig, "two" | "one">) => (r < cfg.two ? 2 : r < cfg.two + cfg.one ? 1 : 0);

type Row = { tx: string; wallet: string; flyai: string; boxes: number; at: string; sent_tx: string | null; note: string | null };

export function createBoxDrop(d: {
  pg: Pg; chain: Chain; cfg: BoxDropConfig;
  HttpError: new (status: number, message: string) => Error;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  readJson: (req: IncomingMessage) => Promise<any>;
  adminOnly: (req: IncomingMessage) => void;
  team: string[];
  /** Relay's contracts + solvers on Robinhood Chain (buyweek.ts reads them the same way) */
  relaySources?: () => Promise<string[]>;
  now?: () => number;
  roll?: () => number;
}) {
  const { pg, chain, cfg, HttpError } = d;
  const now = d.now ?? Date.now;
  const roll = d.roll ?? (() => randomInt(100));
  const team = new Set(d.team.map((w) => w.toLowerCase()));
  const last = new Map<string, number>();
  let startBlock: number | null = null;

  const live = () => cfg.on && now() >= cfg.start && now() < cfg.end;

  async function blockAt(ms: number, head: number): Promise<number> {
    let lo = 0, hi = head;
    while (lo < hi) {
      const mid = Math.floor((lo + hi) / 2);
      if ((await chain.blockTime(mid)) * 1000 >= ms) hi = mid; else lo = mid + 1;
    }
    return lo;
  }

  async function relaySources(): Promise<string[]> {
    if (d.relaySources) return d.relaySources();
    try {
      const r = await fetch("https://api.relay.link/chains", { signal: AbortSignal.timeout(10_000) });
      const c = ((await r.json()).chains ?? []).find((x: any) => Number(x.id) === 4663);
      const k = c?.contracts ?? {};
      return [k.erc20Router, k.approvalProxy, k.relayReceiver, ...Object.values(k.v3 ?? {}), ...Object.values(k["v3.2"] ?? {}),
        ...Object.values(c?.protocol ?? {}).map((v: any) => v?.depository), ...(c?.solverAddresses ?? [])]
        .filter((a): a is string => typeof a === "string" && ADDRESS.test(a.toLowerCase())).map((a) => a.toLowerCase());
    } catch { return []; }
  }

  /** The wallet's $FLYAI coming in since the window opened, by tx -> block. */
  async function incoming(wallet: string): Promise<Map<string, number>> {
    const head = await chain.head();
    startBlock ??= await blockAt(cfg.start, head);
    const topic = `0x${wallet.slice(2).padStart(64, "0")}`;
    const out = new Map<string, number>();
    let from = startBlock, span = 2_000_000;
    while (from <= head) {
      const to = Math.min(head, from + span - 1);
      let logs;
      try {
        logs = await chain.logs({ address: FLYAI, topics: [TRANSFER, null, topic], from, to });
      } catch (err) {
        if (span <= 200 || !/range|span|limit|too many|exceed/i.test(String((err as Error).message))) throw err;
        span = Math.floor(span / 4);
        continue;
      }
      for (const l of logs) out.set(l.transactionHash.toLowerCase(), parseInt(l.blockNumber, 16));
      from = to + 1;
    }
    return out;
  }

  /** How much $FLYAI the wallet bought in `tx` (0 when it wasn't a buy from a pool / Relay). */
  async function boughtIn(tx: string, block: number, wallet: string, sources: string[]): Promise<bigint> {
    const logs = (await chain.logs({ address: FLYAI, topics: [TRANSFER], from: block, to: block }))
      .filter((l) => l.transactionHash.toLowerCase() === tx);
    const flows = flowsOf(logs.map((l) => ({ from: `0x${l.topics[1].slice(-40)}`.toLowerCase(), to: `0x${l.topics[2].slice(-40)}`.toLowerCase(),
      value: BigInt(l.data.slice(0, 66) || "0x0") })), sources);
    return flows.get(wallet) ?? 0n;
  }

  async function rowsOf(wallet: string) {
    return pg.all<Row>(`select tx, wallet, flyai::text as flyai, boxes, at, sent_tx, note from mine.boxdrop_rolls where wallet = ? order by at`, wallet);
  }
  const view = (r: Row) => ({ tx: r.tx, flyai: Number(BigInt(r.flyai) / E18), boxes: r.boxes, at: r.at, sent: !!r.sent_tx, sentTx: r.sent_tx, note: r.note });

  async function rollFor(wallet: string) {
    if (!live()) return { on: false, rolls: [], all: (await rowsOf(wallet)).map(view) };
    if (team.has(wallet)) return { on: true, rolls: [], all: [], note: "team" };
    const fly = await pg.all<{ address: string }>("select lower(address) as address from mine.vault_wallets").catch(() => []);
    if (fly.some((r) => r.address === wallet) || await chain.isContract(wallet)) return { on: true, rolls: [], all: [], note: "not a person" };

    const done = await rowsOf(wallet);
    const seen = new Set(done.map((r) => r.tx));
    // Only rows where a draw actually happened count against the wallet's roll
    // allowance and its held requirement: a "not held" look is recorded so the
    // same buy is never rolled later, but it is not a roll — counting it would
    // burn a roll slot and raise the held bar for the wallet's next real roll.
    const drawn = done.filter((r) => r.note !== "not held").length;
    let left = cfg.perWallet - drawn;
    let rollsSoFar = drawn;
    const fresh: Row[] = [];
    if (left > 0) {
      const sources = [...POOLS, ...(await relaySources())];
      const site = await pg.all<{ at: string }>(`select at from mine.swap_events where wallet = ? and step = 'success' and at >= ?`,
        wallet, new Date(cfg.start - WEBSITE_MS).toISOString());
      const siteAt = site.map((r) => Date.parse(r.at));
      const [held] = await chain.holdings([wallet]);
      for (const [tx, block] of [...(await incoming(wallet))].sort((a, b) => a[1] - b[1])) {
        if (left <= 0 || seen.has(tx)) continue;
        const at = (await chain.blockTime(block)) * 1000;
        if (at < cfg.start || at >= cfg.end) continue;
        const amount = await boughtIn(tx, block, wallet, sources);
        if (amount < cfg.min) continue;
        if (!siteAt.some((s) => Math.abs(s - at) <= WEBSITE_MS)) continue;              // not bought on the website
        // still holds what its rolls need (this one included): no farming by buy - sell - buy
        if (held < cfg.min * BigInt(rollsSoFar + 1)) {
          fresh.push({ tx, wallet, flyai: amount.toString(), boxes: 0, at: new Date(at).toISOString(), sent_tx: null, note: "not held" });
          continue;
        }
        // the budget is one global number: read it and book against it in one transaction under the
        // boxdrop lock, or two rolls at once read the same total and both book past the cap
        const row = await pg.tx(async (q) => {
          const drawnNow = Number((await q.one<{ n: number }>(
            "select count(*)::int as n from mine.boxdrop_rolls where wallet = ? and (note is null or note <> 'not held')", wallet))?.n ?? 0);
          if (drawnNow >= cfg.perWallet) return "capped" as const;
          if (held < cfg.min * BigInt(drawnNow + 1)) {
            const r = { tx, wallet, flyai: amount.toString(), boxes: 0, at: new Date(at).toISOString(), sent_tx: null, note: "not held" };
            const ins = await q.run(`insert into mine.boxdrop_rolls (tx, wallet, flyai, boxes, at, note) values (?, ?, ?, ?, ?, ?) on conflict do nothing`,
              tx, wallet, r.flyai, r.boxes, r.at, r.note);
            return ins === 0 ? null : r;
          }
          const given = Number((await q.one<{ n: string }>("select coalesce(sum(boxes), 0)::text as n from mine.boxdrop_rolls"))?.n ?? 0);
          let boxes = boxesFor(roll(), cfg);
          let note: string | null = null;
          if (given + boxes > cfg.max) { boxes = Math.max(0, cfg.max - given); note = "budget"; }
          const r = { tx, wallet, flyai: amount.toString(), boxes, at: new Date(at).toISOString(), sent_tx: null, note };
          const ins = await q.run(`insert into mine.boxdrop_rolls (tx, wallet, flyai, boxes, at, note) values (?, ?, ?, ?, ?, ?) on conflict do nothing`,
            tx, wallet, r.flyai, boxes, r.at, note);
          return ins === 0 ? null : r;
        }, "boxdrop");
        if (row === "capped") break;
        if (!row) continue;                                             // another request rolled it first
        fresh.push(row);
        if (row.note === "not held") continue;
        rollsSoFar++;
        left--;
      }
      // a "not held" buy is recorded too (one look), so it isn't rolled later after a re-buy
      for (const r of fresh.filter((x) => x.note === "not held")) {
        await pg.run(`insert into mine.boxdrop_rolls (tx, wallet, flyai, boxes, at, note) values (?, ?, ?, 0, ?, 'not held') on conflict do nothing`,
          r.tx, r.wallet, r.flyai, r.at);
      }
    }
    return { on: true, rolls: fresh.map(view), all: (await rowsOf(wallet)).map(view) };
  }

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    const p = url.pathname;
    if (req.method === "POST" && p === "/api/boxdrop/roll") {
      const wallet = String((await d.readJson(req))?.wallet ?? "").toLowerCase();
      if (!ADDRESS.test(wallet)) throw new HttpError(400, "wallet");
      if (now() - (last.get(wallet) ?? 0) < 10_000) throw new HttpError(429, "a moment");
      last.set(wallet, now());
      return d.send(res, 200, await rollFor(wallet)), true;
    }
    const m = /^\/api\/boxdrop\/(0x[0-9a-fA-F]{40})$/.exec(p);
    if (req.method === "GET" && m) {
      const wallet = m[1].toLowerCase();
      return d.send(res, 200, { on: live(), start: cfg.start, end: cfg.end, min: Number(cfg.min / E18), rolls: (await rowsOf(wallet)).map(view) }), true;
    }
    if (req.method === "GET" && p === "/api/admin/boxdrop/pending") {
      d.adminOnly(req);
      const rows = await pg.all<{ tx: string; wallet: string; boxes: number }>(
        `select tx, wallet, boxes from mine.boxdrop_rolls where boxes > 0 and sent_tx is null order by at`);
      return d.send(res, 200, { pending: rows }), true;
    }
    if (req.method === "POST" && p === "/api/admin/boxdrop/sent") {
      d.adminOnly(req);
      const b = await d.readJson(req);
      const tx = String(b?.tx ?? "").toLowerCase(), sendTx = String(b?.sendTx ?? "").toLowerCase();
      if (!TX.test(tx) || !TX.test(sendTx)) throw new HttpError(400, "tx, sendTx");
      await pg.run(`update mine.boxdrop_rolls set sent_tx = ? where tx = ? and sent_tx is null`, sendTx, tx);
      return d.send(res, 200, { ok: true }), true;
    }
    if (req.method === "GET" && p === "/api/admin/boxdrop") {
      d.adminOnly(req);
      const rows = await pg.all<Row>(`select tx, wallet, flyai::text as flyai, boxes, at, sent_tx, note from mine.boxdrop_rolls order by at`);
      const boxes = rows.reduce((s, r) => s + r.boxes, 0);
      return d.send(res, 200, { cfg: { ...cfg, min: Number(cfg.min / E18) }, rolls: rows.length, boxes, sent: rows.filter((r) => r.sent_tx).reduce((s, r) => s + r.boxes, 0),
        rows: rows.map((r) => ({ ...view(r), wallet: r.wallet })) }), true;
    }
    return false;
  }

  /** Creates its table if it isn't there yet (the same SQL as flybook/supabase/migrations/20261203120000_mine_boxdrop.sql). */
  async function start() {
    await pg.run(`create table if not exists mine.boxdrop_rolls (
      tx text primary key check (tx ~ '^0x[0-9a-f]{64}$'),
      wallet text not null check (wallet ~ '^0x[0-9a-f]{40}$'),
      flyai numeric not null,
      boxes int not null check (boxes between 0 and 2),
      at timestamptz not null,
      note text,
      sent_tx text check (sent_tx is null or sent_tx ~ '^0x[0-9a-f]{64}$'),
      rolled_at timestamptz not null default now())`);
    await pg.run(`create index if not exists boxdrop_rolls_wallet on mine.boxdrop_rolls (wallet)`);
  }

  return { route, rollFor, live, start };
}
