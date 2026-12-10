/**
 * The transactions outside agents' wallets execute on Robinhood Chain (ERC-8547 tx-from source and direct-transaction
 * links, 2026-12-10, after a LinkedIn review). No public index lists a wallet's transactions (Blockscout refuses
 * servers, the RPC has no trace methods, Etherscan wants a paid plan for chain 4663), and reading every block is about
 * 10 blocks and 130 transactions a second. So the server watches only the agents' wallets: about once a minute it reads
 * each one's nonce at the head; a nonce that moved is found transaction by transaction, by a binary search over the
 * blocks since the last poll (the RPC serves recent state, some thousands of blocks back) and one block read.
 *
 * Coverage: a wallet is covered from since_at to last_at with no gap. When the last poll is past the recent-state
 * window (the server was down), or a search fails, coverage restarts at the head: nothing in between is claimed.
 * A wallet with code (a Safe, a 4337 account, a 7702-delegated address) acts in transactions others send, which a
 * nonce can't see: it is never covered.
 */
import type { Pg } from "./pg.ts";

type Rpc = (body: any) => Promise<any>;
export type WalletTx = { hash: string; wallet: string; nonce: number; block: number; at: string; to: string | null };

const WINDOW = 4_000;       // blocks back the search may go (~7 min at 0.1 s; the public RPC served 5 000, not 20 000)
const MAX_NEW = 200;        // more new transactions than this in one poll: too many to search, coverage restarts

const hx = (n: number) => `0x${n.toString(16)}`;

export function createTxWatch(d: { pg: Pg; rpc: Rpc; watched: () => Promise<string[]> }) {
  const one = async (method: string, params: unknown[]) => {
    const r = await d.rpc({ jsonrpc: "2.0", id: 1, method, params });
    if (!r || r.error || r.result === undefined || r.result === null) throw new Error(`${method}: ${r?.error?.message ?? "no result"}`);
    return r.result;
  };
  const nonceAt = async (w: string, b: number) => Number(BigInt(await one("eth_getTransactionCount", [w, hx(b)])));

  /** The block holding the wallet's transaction with this nonce: the first block in (lo, hi] whose nonce passes it. */
  async function findTx(w: string, nonce: number, lo: number, hi: number): Promise<WalletTx> {
    while (hi - lo > 1) {
      const mid = Math.floor((lo + hi) / 2);
      if ((await nonceAt(w, mid)) > nonce) hi = mid; else lo = mid;
    }
    const blk = await one("eth_getBlockByNumber", [hx(hi), true]);
    const t = (blk.transactions ?? []).find((x: any) => String(x.from).toLowerCase() === w && Number(BigInt(x.nonce)) === nonce);
    if (!t) throw new Error(`nonce ${nonce} of ${w} not in block ${hi}`);
    return { hash: String(t.hash).toLowerCase(), wallet: w, nonce, block: hi, at: new Date(Number(BigInt(blk.timestamp)) * 1000).toISOString(),
      to: t.to ? String(t.to).toLowerCase() : null };
  }

  async function restart(w: string, head: number, at: string, nonce: number, code: boolean) {
    await d.pg.run(`insert into mine.tx_watch (wallet, since_block, since_at, last_block, last_at, nonce, has_code) values (?, ?, ?, ?, ?, ?, ?)
      on conflict (wallet) do update set since_block = excluded.since_block, since_at = excluded.since_at, last_block = excluded.last_block,
      last_at = excluded.last_at, nonce = excluded.nonce, has_code = excluded.has_code, resets = mine.tx_watch.resets + 1`, w, head, at, head, at, nonce, code);
  }

  /** One pass over the watched wallets. Returns how many transactions it found. */
  async function poll(): Promise<number> {
    const wallets = [...new Set((await d.watched()).map((w) => w.toLowerCase()).filter((w) => /^0x[0-9a-f]{40}$/.test(w)))].slice(0, 500);
    if (!wallets.length) return 0;
    const head = Number(BigInt(await one("eth_blockNumber", [])));
    const hb = await one("eth_getBlockByNumber", [hx(head), false]);
    const at = new Date(Number(BigInt(hb.timestamp)) * 1000).toISOString();
    const rows = new Map((await d.pg.all<{ wallet: string; last_block: string; nonce: string }>(
      "select wallet, last_block, nonce from mine.tx_watch where wallet = any(?::text[])", `{${wallets.join(",")}}`)).map((r) => [r.wallet, r]));
    let found = 0;
    for (let i = 0; i < wallets.length; i += 50) {
      const part = wallets.slice(i, i + 50);
      const r = await d.rpc(part.flatMap((w, j) => [
        { jsonrpc: "2.0", id: 2 * j, method: "eth_getTransactionCount", params: [w, hx(head)] },
        { jsonrpc: "2.0", id: 2 * j + 1, method: "eth_getCode", params: [w, hx(head)] }]));
      if (!Array.isArray(r)) continue;
      const by = new Map(r.map((x: any) => [Number(x?.id), x?.result]));
      for (const [j, w] of part.entries()) {
        const n = by.get(2 * j), code = by.get(2 * j + 1);
        if (typeof n !== "string" || typeof code !== "string") continue;      // not read this time: coverage just doesn't advance
        const nonce = Number(BigInt(n)), hasCode = code.length > 2;
        const row = rows.get(w);
        if (!row || hasCode) { await restart(w, head, at, nonce, hasCode); continue; }
        const last = Number(row.last_block), had = Number(row.nonce);
        if (nonce === had) { await d.pg.run("update mine.tx_watch set last_block = ?, last_at = ? where wallet = ?", head, at, w); continue; }
        if (nonce < had || nonce - had > MAX_NEW || head - last > WINDOW) { await restart(w, head, at, nonce, false); continue; }
        try {
          let lo = last;
          for (let k = had; k < nonce; k++) {
            const t = await findTx(w, k, lo, head);
            await d.pg.run(`insert into mine.wallet_txs (hash, wallet, nonce, block, at, to_addr) values (?, ?, ?, ?, ?, ?) on conflict (hash) do nothing`,
              t.hash, t.wallet, t.nonce, t.block, t.at, t.to);
            lo = t.block - 1; found++;
          }
          await d.pg.run("update mine.tx_watch set last_block = ?, last_at = ?, nonce = ? where wallet = ?", head, at, nonce, w);
        } catch (e) {
          console.error("txwatch:", w, e instanceof Error ? e.message : e);
          await restart(w, head, at, nonce, false);
        }
      }
    }
    return found;
  }

  /**
   * The day's view for these wallets: which were covered all day (since before it began, polled after it ended, no
   * code), and the transactions any of them executed in it.
   */
  async function day(wallets: string[], day: number): Promise<{ covered: string[]; txs: WalletTx[] }> {
    const ws = [...new Set(wallets.map((w) => w.toLowerCase()))];
    if (!ws.length) return { covered: [], txs: [] };
    const start = new Date(day * 86_400_000).toISOString(), end = new Date((day + 1) * 86_400_000).toISOString();
    const cov = await d.pg.all<{ wallet: string }>(
      "select wallet from mine.tx_watch where wallet = any(?::text[]) and not has_code and since_at < ? and last_at >= ?", `{${ws.join(",")}}`, start, end);
    const txs = await d.pg.all<{ hash: string; wallet: string; nonce: string; block: string; at: Date; to_addr: string | null }>(
      "select hash, wallet, nonce, block, at, to_addr from mine.wallet_txs where wallet = any(?::text[]) and at >= ? and at < ? order by block, nonce",
      `{${ws.join(",")}}`, start, end);
    return { covered: cov.map((c) => c.wallet).sort(),
      txs: txs.map((t) => ({ hash: t.hash, wallet: t.wallet, nonce: Number(t.nonce), block: Number(t.block), at: new Date(t.at).toISOString(), to: t.to_addr })) };
  }

  return { poll, day };
}
