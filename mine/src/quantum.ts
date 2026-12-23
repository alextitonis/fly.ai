/**
 * Quantum-signed flies (2026-12-05, flytrade/QUANTUM-PLAN.md part 2): every Trader Fly signs each day's trade log with
 * its own ML-DSA-65 key (NIST FIPS 204, the audited @noble/post-quantum), and one transaction a day anchors all of
 * them on chain (FlyLogRoots), so a log can't be forged or rewritten afterwards.
 *
 *   key        seed = HKDF-SHA256(QUANTUM_AGENT_SECRET, salt "fly.ai agent ml-dsa v1", info "fly:<id>") -> ml_dsa65.keygen
 *              (nothing to store: the same secret always gives the same keys; the public key is in the agent file)
 *   day log    the fly's filled trades of one UTC day, one line each (tradeLine), Merkle root over leafHash(line)
 *   message    canonical JSON {v, kind, fly, day, trades, root}: what the fly's key signs (deterministically)
 *   day tree   leaf = leafHash(message) for every fly that traded that day, by fly id; its root goes on chain via
 *              (trees: leaf = keccak256(0x00 || data), node = keccak256(0x01 || left || right))
 *              FlyLogRoots.post(day, root, flies) from the keeper (LOGROOTS_KEY, LOGROOTS_CONTRACT)
 *
 *   GET /api/agents/fly/<fly>/quantum              -> { alg, public_key, days: [{ day, trades, root, anchored }] }
 *   GET /api/agents/fly/<fly>/attest?day=YYYY-MM-DD -> everything to check one day: the lines, message, signature,
 *                                                     public key, the Merkle proof to the day's root and its anchor tx
 *
 * Honest scope: this proves a fly's record came from fly.ai and hasn't changed since that day, with a signature quantum
 * computers aren't known to break. The fly's on-chain identity is still an ECDSA wallet, like every wallet on the chain.
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import { hkdf } from "@noble/hashes/hkdf.js";
import { sha256 } from "@noble/hashes/sha2.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import { ml_dsa65 } from "@noble/post-quantum/ml-dsa.js";
import type { Pg } from "./pg.ts";
import type { Log as RawLog } from "./gta.ts";
import { selector } from "./staking.ts";
import { cancelDigest, keyContext, verifyKeyHash, withdrawDigest, accountCancelDigest, executeDigest } from "./wots.ts";
import { canonicalMessage, walletSet } from "./bundlecheck.ts";

export const ALG = "ML-DSA-65";
/** QuantumVault RecoveryStarted(address indexed owner, uint64 at, bytes32 key) */
export const RECOVERY_STARTED = `0x${Buffer.from(keccak_256(new TextEncoder().encode("RecoveryStarted(address,uint64,bytes32)"))).toString("hex")}`;
/** FlyLogRoots Posted(uint32 indexed day, bytes32 root, uint32 flies) */
export const POSTED = `0x${Buffer.from(keccak_256(new TextEncoder().encode("Posted(uint32,bytes32,uint32)"))).toString("hex")}`;
const DAY_MS = 86_400_000;
const hex = (b: Uint8Array) => `0x${Buffer.from(b).toString("hex")}`;
const bytes = (h: string) => Uint8Array.from(Buffer.from(h.replace(/^0x/, ""), "hex"));
const utf8 = (s: string) => new TextEncoder().encode(s);
export const k256 = (b: Uint8Array) => keccak_256(b);
export const dayText = (day: number) => new Date(day * DAY_MS).toISOString().slice(0, 10);
export const dayOf = (text: string): number | null => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return null;
  const ms = Date.parse(`${text}T00:00:00Z`);
  return Number.isFinite(ms) && dayText(ms / DAY_MS) === text ? ms / DAY_MS : null;   // Date.parse rolls Feb 30 over to Mar 2
};

/** One fly's ML-DSA-65 keys, from the server secret. */
export function flyKeys(secret: string, fly: number): { publicKey: Uint8Array; secretKey: Uint8Array } {
  const seed = hkdf(sha256, utf8(secret), utf8("fly.ai agent ml-dsa v1"), utf8(`fly:${fly}`), 32);
  return ml_dsa65.keygen(seed);
}

export type TradeRow = { at: number; symbol: string; side: string; qty: number | null; usd: number | null;
  price: number | null; tx_hash: string | null; tag: string; chain?: string | null; token?: string | null };
/** The vaults' chain names (quote.chain, or a symbol's "bsc:" prefix) as eip155 chain ids. */
const CHAIN_IDS: Record<string, number> = { robinhood: 4663, rh: 4663, base: 8453, bsc: 56, bnb: 56, arbitrum: 42161, arb: 42161, ethereum: 1, eth: 1, polygon: 137 };
/** CAIP-2 for a trade's chain as the vaults record it ("eip155:<id>" already, a name like "bsc", or "solana"); "" when
 *  unknown. 2026-12-17: BNB and Arbitrum trades recorded "bsc"/no chain and came out blank, with the chain only in the
 *  symbol (bsc:DGAI); a blank chain now falls back to that prefix, so ERC-8547 validators read the receipt there. */
export const caipOf = (chain: string | null | undefined, symbol?: string | null) => {
  const c = (chain ?? "").trim().toLowerCase();
  if (/^eip155:\d+$/.test(c)) return c;
  if (c === "solana") return "solana:5eykt4UsFv8P8NJdTREpY1vzqKvzKC";
  if (CHAIN_IDS[c]) return `eip155:${CHAIN_IDS[c]}`;
  const pre = /^([a-z]+):/.exec(String(symbol ?? "").toLowerCase())?.[1];
  return !c && pre && CHAIN_IDS[pre] ? `eip155:${CHAIN_IDS[pre]}` : !c && pre === "solana" ? "solana:5eykt4UsFv8P8NJdTREpY1vzqKvzKC" : "";
};
const field = (v: unknown) => String(v ?? "").replace(/[|\r\n]/g, "");
/**
 * One trade as a signed line: time | symbol | side | qty | usd | price | tx | tag, and from LINE_V2_FROM on also
 * | chain | token (ERC-8547, 2026-12-07 after Zealynx's review: the line names the token contract it moved, so a
 * validator can require that token's own Transfer instead of any event naming the wallet). Days before it keep 8 fields.
 */
export const tradeLine = (r: TradeRow, withToken = false) => {
  const base = [new Date(r.at).toISOString(), r.symbol, r.side, r.qty ?? "", r.usd ?? "", r.price ?? "", r.tx_hash ?? "", r.tag];
  const token = r.token && /^0x[0-9a-fA-F]{40}$/.test(r.token) ? r.token.toLowerCase() : field(r.token);
  const chain = caipOf(r.chain, r.symbol);
  return (withToken ? [...base, chain, chain ? token : ""] : base).map(field).join("|");
};

/** A leaf's hash: keccak256(0x00 || data). Inner nodes use 0x01 (node()), so a node can never pass for a leaf. */
export const leafHash = (data: Uint8Array) => { const b = new Uint8Array(data.length + 1); b.set(data, 1); return k256(b); };
const node = (l: Uint8Array, r: Uint8Array) => { const b = new Uint8Array(65); b[0] = 1; b.set(l, 1); b.set(r, 33); return k256(b); };

/** A Merkle tree over leaf hashes: parent = keccak256(0x01 || left || right); a lone last node moves up as it is. */
export function merkle(leaves: Uint8Array[]): { root: Uint8Array; proof: (i: number) => { hash: string; left: boolean }[] } {
  const levels: Uint8Array[][] = [leaves.length ? leaves : [leafHash(utf8("fly.ai empty day"))]];
  while (levels[levels.length - 1].length > 1) {
    const cur = levels[levels.length - 1], next: Uint8Array[] = [];
    for (let i = 0; i < cur.length; i += 2) next.push(i + 1 === cur.length ? cur[i] : node(cur[i], cur[i + 1]));
    levels.push(next);
  }
  return {
    root: levels[levels.length - 1][0],
    proof: (i) => {
      const out: { hash: string; left: boolean }[] = [];
      for (let l = 0; l < levels.length - 1; l++) {
        const sib = i % 2 ? i - 1 : i + 1;
        if (sib < levels[l].length) out.push({ hash: hex(levels[l][sib]), left: sib < i });
        i = Math.floor(i / 2);
      }
      return out;
    },
  };
}

/** Walks a proof up from a leaf (what the browser does). */
export function rootFromProof(leaf: Uint8Array, proof: { hash: string; left: boolean }[]): Uint8Array {
  let h = leaf;
  for (const p of proof) h = p.left ? node(bytes(p.hash), h) : node(h, bytes(p.hash));
  return h;
}

/** The message a fly's key signs for one day; with its wallet set, version 2; with its ERC-8004 agent too, version 4
 *  (bundlecheck canonicalMessage, ERC-8547). */
export const message = (fly: number, day: number, trades: number, root: string, wallets?: string[] | null, agent?: number | null) =>
  canonicalMessage({ fly, flyAgent: agent ?? null, day: dayText(day), trades, root, wallets: wallets ?? null });

/** The ERC-8004 agent id a fly's signed message names (version 4/5), or null. */
export const signedAgentOf = (msg: string): number | null => {
  try { const m = JSON.parse(msg); return (m.v === 4 || m.v === 5) && Number.isInteger(m.agent) ? m.agent : null; } catch { return null; }
};

/** Deterministic, so a day's signature can be made again on request and always comes out the same. */
export const signMessage = (secretKey: Uint8Array, msg: string) => ml_dsa65.sign(utf8(msg), secretKey, { extraEntropy: false });
export const verifyMessage = (sig: Uint8Array, msg: string, publicKey: Uint8Array) => ml_dsa65.verify(sig, utf8(msg), publicKey);

/** FlyLogRoots.post(uint32 day, bytes32 root, uint32 flies) calldata. */
export const postData = (day: number, root: string, flies: number) =>
  `${selector("post(uint32,bytes32,uint32)")}${day.toString(16).padStart(64, "0")}${root.slice(2)}${flies.toString(16).padStart(64, "0")}`;

export function createQuantum(d: {
  pg: Pg;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  secret: string | null;
  /** the keeper that anchors each day (Relayer from relay.ts); null = days are made but not posted. `onChain(day)`:
   *  the root FlyLogRoots already has for that day and the tx that posted it (a post that landed while our record of
   *  it didn't, e.g. a restart mid-deploy), or null. */
  anchor?: { contract: string; send(to: string, data: string): Promise<string>;
    onChain?(day: number): Promise<{ root: string; tx: string | null } | null> } | null;
  /** the signed-in wallet (server.ts sessionWallet) and the JSON body reader, for the vault's waiting signatures */
  session?: (req: IncomingMessage) => Promise<{ wallet: string } | null>;
  readJson?: (req: IncomingMessage) => Promise<any>;
  /** the Quantum Vault, to check a waiting signature before it is stored: its address, chain id and an owner's
   *  current one-time key on chain (QuantumVault.accounts) */
  vault?: { address: string; chainId: number; account(owner: string): Promise<{ key: string; index: bigint }> } | null;
  /** Quantum Accounts (2026-12-09): the owner's account address (CREATE2, from the factory) and its current key */
  accounts?: { chainId: number; state(owner: string): Promise<{ account: string; exists: boolean; key: string; index: bigint }> } | null;
  /** RecoveryStarted on the Quantum Vault: a bell notice to the owner (review 2026-12-05). */
  recoveries?: { vault: string; fromBlock: number; head(): Promise<number>; logs(from: number, to: number): Promise<RawLog[]> } | null;
  now?: () => number;
  /** the first day whose lines also name chain and token (LINE_V2_FROM); unset = 8-field lines only */
  lineV2FromDay?: number | null;
  /** the first day whose messages are version 2, signing the fly's wallet set (MSG_V2_FROM); unset = version 1 */
  msgV2FromDay?: number | null;
  /** from this day on (with the wallet set), a fly with an ERC-8004 agent signs it: chain, registry, agent (version 4) */
  identityFromDay?: number | null;
  /** fly id -> its ERC-8004 agent id on AGENT_REGISTRY (the agent its own wallet registered) */
  flyAgents?: Map<number, number>;
  /** the first day to make (unix days); default: yesterday when it first runs */
  fromDay?: number;
  /** wait this long after midnight UTC before making a day, so late rows of the day are in (default 2 h) */
  settleMs?: number;
}) {
  const now = d.now ?? Date.now;
  const settle = d.settleMs ?? 2 * 3_600_000;
  // a small cache (review 2026-12-05: an unbounded one let anyone fill the server's memory by walking fly ids)
  const keys = new Map<number, { publicKey: Uint8Array; secretKey: Uint8Array }>();
  const keyOf = (fly: number) => {
    if (!d.secret) throw new Error("QUANTUM_AGENT_SECRET is not set");
    const hit = keys.get(fly);
    if (hit) return hit;
    const k = flyKeys(d.secret, fly);
    keys.set(fly, k);
    if (keys.size > 256) keys.delete(keys.keys().next().value!);
    return k;
  };
  /** Only flies that have a wallet get keys made on request. */
  const isFly = async (fly: number) => !!(await d.pg.one("select 1 from mine.vault_wallets where fly_id = ?", fly));
  const publicKey = (fly: number) => hex(keyOf(fly).publicKey);

  /** Makes (and stores) one finished day: every fly that traded signs its log; the day's tree root is stored. */
  async function makeDay(day: number): Promise<{ root: string; flies: number }> {
    const from = new Date(day * DAY_MS).toISOString(), to = new Date((day + 1) * DAY_MS).toISOString();
    const rows = await d.pg.all<TradeRow & { fly: number; wallet: string }>(`select w.fly_id::int as fly, lower(w.address) as wallet, (extract(epoch from t.at) * 1000)::float8 as at,
        t.symbol, t.side, t.qty, t.usd, t.price, t.tx_hash, t.tag, t.quote->>'chain' as chain, t.quote->>'token' as token
      from mine.vault_trades t join mine.vault_wallets w on lower(w.address) = lower(t.vault)
      where t.at >= ? and t.at < ? and t.status = 'filled' and w.fly_id is not null order by w.fly_id, t.at, t.id`, from, to);   // pots have no fly
    const byFly = new Map<number, string[]>(), walletsOf = new Map<number, Set<string>>();
    const withToken = d.lineV2FromDay != null && day >= d.lineV2FromDay;
    const signsWallets = d.msgV2FromDay != null && day >= d.msgV2FromDay;
    const signsIdentity = signsWallets && d.identityFromDay != null && day >= d.identityFromDay;
    for (const r of rows) {
      (byFly.get(r.fly) ?? byFly.set(r.fly, []).get(r.fly)!).push(tradeLine(r, withToken));
      (walletsOf.get(r.fly) ?? walletsOf.set(r.fly, new Set()).get(r.fly)!).add(r.wallet);   // the wallet the lines came from
    }
    // 2026-12-17: an NFT mint's other transactions (the USDG -> ETH swap and its approval, also when the mint itself then
    // failed), which its row names in reason.prep_txs: one line each, so the log names every transaction the wallet sent
    // (the ERC-8547 completeness check found fly 34's 12-15 mint missing). Side "mint-prep", no amounts: the money is on
    // the mint's own line. Robinhood Chain: mints are paid there.
    const preps = await d.pg.all<{ fly: number; wallet: string; at: number; symbol: string; tx: string }>(`select w.fly_id::int as fly,
        lower(w.address) as wallet, (extract(epoch from t.at) * 1000)::float8 as at, t.symbol, p.tx
      from mine.vault_trades t join mine.vault_wallets w on lower(w.address) = lower(t.vault)
        cross join lateral jsonb_array_elements_text(case when jsonb_typeof(t.reason->'prep_txs') = 'array' then t.reason->'prep_txs' else '[]'::jsonb end) as p(tx)
      where t.at >= ? and t.at < ? and w.fly_id is not null and t.symbol like 'nft:%' order by w.fly_id, t.at, t.id`, from, to);
    const prepFlies = new Set<number>();
    for (const r of preps) {
      if (!/^0x[0-9a-fA-F]{64}$/.test(r.tx)) continue;
      (byFly.get(r.fly) ?? byFly.set(r.fly, []).get(r.fly)!).push(tradeLine({ at: r.at, symbol: r.symbol, side: "mint-prep", qty: null, usd: null,
        price: null, tx_hash: r.tx.toLowerCase(), tag: "mint", chain: "eip155:4663", token: null }, withToken));
      (walletsOf.get(r.fly) ?? walletsOf.set(r.fly, new Set()).get(r.fly)!).add(r.wallet);
      prepFlies.add(r.fly);
    }
    // in time order (a stable sort on the line's time: a day without prep lines keeps its order exactly)
    for (const fly of prepFlies) byFly.set(fly, byFly.get(fly)!.map((l, i) => [l, i] as const)
      .sort((x, y) => (x[0].slice(0, 24) < y[0].slice(0, 24) ? -1 : x[0].slice(0, 24) > y[0].slice(0, 24) ? 1 : x[1] - y[1])).map((x) => x[0]));
    const flies = [...byFly.keys()].sort((a, b) => a - b);
    const leaves: Uint8Array[] = [];
    await d.pg.tx(async (q) => {
      for (const fly of flies) {
        const lines = byFly.get(fly)!;
        const root = hex(merkle(lines.map((l) => leafHash(utf8(l)))).root);
        const wallets = signsWallets ? walletSet([...walletsOf.get(fly)!]) : null;
        const msg = message(fly, day, lines.length, root, wallets, signsIdentity ? d.flyAgents?.get(fly) ?? null : null);
        const leaf = leafHash(utf8(msg));
        leaves.push(leaf);
        await q.run(`insert into mine.quantum_days (fly, day, trades, root, message, leaf, wallets) values (?, ?, ?::text::jsonb, ?, ?, ?, ?::text::jsonb)
          on conflict (fly, day) do nothing`, fly, day, JSON.stringify(lines), root, msg, hex(leaf), wallets ? JSON.stringify(wallets) : null);
      }
      const root = hex(merkle(leaves).root);
      await q.run(`insert into mine.quantum_anchors (day, root, flies) values (?, ?, ?) on conflict (day) do nothing`, day, root, flies.length);
    }, "quantum");
    return { root: hex(merkle(leaves).root), flies: flies.length };
  }

  let running = false, alerting = false;
  /** The day logs and the recovery alerts, each on its own: one failing never stops the other (review 2026-12-05). */
  async function tick(): Promise<void> {
    await Promise.all([
      (async () => { if (running) return; running = true; try { await days(); } catch (e) { console.error("quantum days:", e instanceof Error ? e.message : e); } finally { running = false; } })(),
      (async () => { if (alerting) return; alerting = true; try { await alerts(); } catch (e) { console.error("quantum alerts:", e instanceof Error ? e.message : e); } finally { alerting = false; } })(),
    ]);
  }

  /** Every finished day not made yet, then any made day still waiting for its anchor. A day counts as anchored once
   *  posted_at is set (tx may be unknown: a post found on chain without its log). A day whose on-chain root differs is
   *  set aside with a note and never retried, so it can't block the days after it. */
  async function days(): Promise<void> {
    if (!d.secret) return;
    const last = (await d.pg.one<{ day: number | null }>("select max(day) as day from mine.quantum_anchors"))?.day ?? null;
    const ready = Math.floor((now() - settle) / DAY_MS) - 1;      // the last day whose settle time has passed
    let day = last === null ? (d.fromDay ?? ready) : last + 1;
    for (; day <= ready; day++) await makeDay(day);
    if (!d.anchor) return;
    const waiting = await d.pg.all<{ day: number; root: string; flies: number }>(
      "select day, root, flies from mine.quantum_anchors where posted_at is null and note is null order by day limit 3");
    for (const w of waiting) {
      if (w.flies === 0) { await d.pg.run("update mine.quantum_anchors set posted_at = now(), note = 'no trades' where day = ?", w.day); continue; }
      // already on chain (sent, but the record of it was lost): take it from there instead of failing on AlreadyPosted
      const there = await d.anchor.onChain?.(w.day).catch(() => null);
      if (there && !/^0x0+$/.test(there.root)) {
        if (there.root.toLowerCase() !== w.root) {
          console.error(`quantum: day ${w.day} has another root on chain (${there.root}); set aside`);
          await d.pg.run("update mine.quantum_anchors set note = ? where day = ?", `on chain: ${there.root}`, w.day);
          continue;
        }
        await d.pg.run("update mine.quantum_anchors set tx = ?, posted_at = now() where day = ?", there.tx, w.day);
        continue;
      }
      const tx = await d.anchor.send(d.anchor.contract, postData(w.day, w.root, w.flies));
      await d.pg.run("update mine.quantum_anchors set tx = ?, posted_at = now() where day = ?", tx, w.day);
    }
  }

  /** New RecoveryStarted events: a notice in the owner's bell, so a stolen wallet key can't take a vault quietly.
   *  Reads in windows that shrink when the RPC refuses a range (like gta.ts); starts at the vault's deploy block. */
  async function alerts(): Promise<void> {
    const r = d.recoveries;
    if (!r) return;
    const head = (await r.head()) - 2;
    const cur = (await d.pg.one<{ value: any }>("select value from mine.vault_public where key = 'qvault:recovery_cursor'"))?.value;
    let from = typeof cur === "number" ? cur + 1 : r.fromBlock;
    let span = 2_000_000;
    while (from <= head) {
      const to = Math.min(head, from + span - 1);
      let logs: RawLog[];
      try {
        logs = await r.logs(from, to);
      } catch (e) {
        if (span <= 1_000) throw e;
        span = Math.floor(span / 4);
        continue;
      }
      for (const l of logs) {
        if (l.topics[0] !== RECOVERY_STARTED) continue;
        const owner = `0x${l.topics[1].slice(-40)}`.toLowerCase();
        const at = Number(BigInt(`0x${l.data.slice(2, 66)}`)) * 1000;
        await d.pg.run("insert into mine.notices (wallet, text, href) values (?, ?, ?)", owner,
          `A 30-day recovery was started on your Quantum Vault: a new key takes over on ${new Date(at).toUTCString().slice(5, 22)} UTC. `
          + `If you didn't start it, cancel it now with your quantum phrase.`, "/traderflies/quantum");
      }
      await d.pg.run(`insert into mine.vault_public (key, value, updated_at) values ('qvault:recovery_cursor', ?::text::jsonb, now())
        on conflict (key) do update set value = excluded.value, updated_at = now()`, JSON.stringify(to));
      from = to + 1;
    }
  }

  async function attest(fly: number, day: number) {
    const row = await d.pg.one<{ trades: string[]; root: string; message: string; leaf: string; wallets: string[] | null }>(
      "select trades, root, message, leaf, wallets from mine.quantum_days where fly = ? and day = ?", fly, day);
    if (!row) return null;
    const leaves = (await d.pg.all<{ leaf: string }>("select leaf from mine.quantum_days where day = ? order by fly", day)).map((r) => bytes(r.leaf));
    const idx = leaves.findIndex((l) => hex(l) === row.leaf);
    const tree = merkle(leaves);
    const anchor = await d.pg.one<{ root: string; tx: string | null; posted_at: Date | null; note: string | null }>(
      "select root, tx, posted_at, note from mine.quantum_anchors where day = ?", day);
    const k = keyOf(fly);
    return {
      fly, day: dayText(day), alg: ALG, public_key: hex(k.publicKey),
      trades: row.trades, root: row.root, message: row.message,
      ...(row.wallets ? { signed_wallets: row.wallets } : {}),   // a version 2 message's signed wallet set
      ...(signedAgentOf(row.message) != null ? { fly_agent: signedAgentOf(row.message)! } : {}),   // version 4: its ERC-8004 agent
      signature: hex(signMessage(k.secretKey, row.message)),
      leaf: row.leaf, proof: tree.proof(idx), day_root: anchor?.root ?? hex(tree.root),
      anchor: anchor?.posted_at && !anchor.note ? { contract: d.anchor?.contract ?? null, tx: anchor.tx, posted_at: anchor.posted_at } : null,
    };
  }

  // ---- the Quantum Vault's waiting signatures, for every device (reviews 2026-12-05) ----
  // A one-time key must sign ONE message. The page keeps a signed withdrawal/cancel here (after its dry run, before it
  // is sent) so another device of the same owner sees it and resends it instead of signing something else. A record is
  // CHECKED before it is stored: it must be for the vault's current key on chain, and its one-time signature must verify
  // against that key for exactly this call (src/wots.ts, the contract's own digests). So nothing junk gets in - a stolen
  // wallet key (all a sign-in needs) can't flood the store to hide the real record, or fill the database. ADD-ONLY: no
  // delete, at most 3 rows per key. The page checks again before trusting what it reads.
  const big = (v: any): bigint => (v && typeof v === "object" && typeof v.$b === "string" ? BigInt(v.$b) : BigInt(v));
  const isAddr = (v: any) => typeof v === "string" && /^0x[0-9a-fA-F]{40}$/.test(v);
  const isB32 = (v: any) => typeof v === "string" && /^0x[0-9a-fA-F]{64}$/.test(v);
  /** null = genuine for this owner's current key; else why not */
  async function checkRecord(owner: string, idx: bigint, key: string, fn: string, args: any): Promise<string | null> {
    if (fn === "execute" || fn === "accountCancel") return checkAccountRecord(owner, idx, key, fn, args);
    if (!d.vault) return "the vault isn't set up here";
    const cur = await d.vault.account(owner);
    if (cur.index !== idx || cur.key.toLowerCase() !== key) return "not the vault's current key";
    const v = d.vault;
    try {
      let digest: string, sig: string[];
      if (fn === "withdraw") {
        const [tokens, amounts, to, dl, s, next] = args;
        if (!Array.isArray(tokens) || !Array.isArray(amounts) || tokens.length !== amounts.length || tokens.length < 1 || tokens.length > 32
          || !tokens.every(isAddr) || !isAddr(to) || !isB32(next)) return "bad call";
        digest = withdrawDigest({ chainId: v.chainId, vault: v.address, owner, index: idx, key, tokens, amounts: amounts.map(big), to,
          deadline: big(dl), nextKey: next });
        sig = s;
      } else {
        const [o, dl, s, next] = args;
        if (!isAddr(o) || o.toLowerCase() !== owner || !isB32(next)) return "bad call";
        digest = cancelDigest({ chainId: v.chainId, vault: v.address, owner, index: idx, key, deadline: big(dl), nextKey: next });
        sig = s;
      }
      if (Array.isArray(sig) && sig.length === 0) return null;     // an intent: the call before it is reserved and signed (12-10)
      if (!Array.isArray(sig) || sig.length !== 67 || !sig.every(isB32)) return "bad signature";
      return verifyKeyHash(keyContext(v.chainId, v.address, owner, idx), digest, sig) === key ? null : "the signature doesn't match the key";
    } catch { return "bad call"; }
  }

  /** The same check for a Quantum Account's signed execute / cancelRecovery: the owner's account, its current key,
   *  the account's own digest (args = [calls, deadline, sig, nextKey] or [deadline, sig, nextKey]). */
  async function checkAccountRecord(owner: string, idx: bigint, key: string, fn: string, args: any): Promise<string | null> {
    if (!d.accounts) return "accounts aren't set up here";
    const st = await d.accounts.state(owner);
    if (!st.exists || st.index !== idx || st.key.toLowerCase() !== key) return "not the account's current key";
    const c = d.accounts.chainId;
    try {
      let digest: string, sig: string[];
      if (fn === "execute") {
        const [calls, dl, s, next] = args;
        if (!Array.isArray(calls) || calls.length < 1 || calls.length > 16 || !isB32(next)) return "bad call";
        const norm = calls.map((x: any) => {
          if (!x || !isAddr(x.to) || typeof x.data !== "string" || !/^0x([0-9a-fA-F]{2})*$/.test(x.data)) throw new Error("bad call");
          return { to: x.to, value: big(x.value ?? 0), data: x.data };
        });
        digest = executeDigest({ chainId: c, account: st.account, index: idx, key, calls: norm, deadline: big(dl), nextKey: next });
        sig = s;
      } else {
        const [dl, s, next] = args;
        if (!isB32(next)) return "bad call";
        digest = accountCancelDigest({ chainId: c, account: st.account, index: idx, key, deadline: big(dl), nextKey: next });
        sig = s;
      }
      if (Array.isArray(sig) && sig.length === 0) return null;     // an intent: the call before it is reserved and signed (12-10)
      if (!Array.isArray(sig) || sig.length !== 67 || !sig.every(isB32)) return "bad signature";
      return verifyKeyHash(keyContext(c, st.account, st.account, idx), digest, sig) === key ? null : "the signature doesn't match the key";
    } catch { return "bad call"; }
  }

  async function pendingRoute(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    if (url.pathname !== "/api/qvault/pending") return false;
    const who = d.session ? await d.session(req) : null;
    if (!who) { d.send(res, 401, { error: "sign in first" }); return true; }
    const owner = who.wallet.toLowerCase();
    if (req.method === "GET") {
      const qi = url.searchParams.get("index"), qk = (url.searchParams.get("key") ?? "").toLowerCase();
      const rows = qi !== null && /^\d{1,19}$/.test(qi) && /^0x[0-9a-f]{64}$/.test(qk)
        ? await d.pg.all<{ idx: string; key: string; fn: string; args: unknown }>(
          "select idx::text as idx, key, fn, args from mine.qvault_pending where owner = ? and idx = ?::numeric and key = ? order by at asc limit 6", owner, qi, qk)
        : await d.pg.all<{ idx: string; key: string; fn: string; args: unknown }>(
          "select idx::text as idx, key, fn, args from mine.qvault_pending where owner = ? order by idx desc, at asc limit 10", owner);
      d.send(res, 200, { pending: rows.map((r) => ({ index: r.idx, key: r.key, fn: r.fn, args: r.args })) });
      return true;
    }
    if (req.method !== "POST" || !d.readJson) return false;
    const body = await d.readJson(req);
    const idx = String(body?.index ?? ""), key = String(body?.key ?? "").toLowerCase(), fn = String(body?.fn ?? "");
    if (!/^\d{1,19}$/.test(idx) || !/^0x[0-9a-f]{64}$/.test(key) || !["withdraw", "cancelRecovery", "execute", "accountCancel"].includes(fn)) {
      d.send(res, 400, { error: "index, key and fn" }); return true;
    }
    const args = JSON.stringify(body?.args ?? null);
    // an account's swap carries Relay's calldata: more room than a vault withdrawal
    if (args.length > 64_000) { d.send(res, 400, { error: "too big" }); return true; }
    const why = await checkRecord(owner, BigInt(idx), key, fn, body?.args).catch(() => "couldn't read the vault");
    if (why) { d.send(res, why === "couldn't read the vault" ? 503 : 400, { error: why }); return true; }
    const h = hex(sha256(utf8(args)));
    // already kept (the same call again, or one read back from jsonb with its keys reordered): fine, even at the cap, since the
    // page re-saves a call before resending it (from #377)
    if (await d.pg.one("select 1 from mine.qvault_pending where owner = ? and idx = ?::numeric and key = ? and (h = ? or args = ?::text::jsonb)",
      owner, idx, key, h, args)) { d.send(res, 200, { ok: true }); return true; }
    // signed calls and intents (unsigned, kept before the on-chain reservation, 12-10) each have their own cap of 3, so
    // junk intents from a stolen sign-in can't keep a real signed call out
    const sigAt = ({ withdraw: 4, cancelRecovery: 2, execute: 2, accountCancel: 1 } as Record<string, number>)[fn];
    const signed = !(Array.isArray(body?.args?.[sigAt]) && body.args[sigAt].length === 0);
    const n = (await d.pg.one<{ n: number }>("select count(*)::int as n from mine.qvault_pending where owner = ? and idx = ?::numeric and key = ? and signed = ?",
      owner, idx, key, signed))?.n ?? 0;
    if (n >= 3) { d.send(res, 429, { error: signed ? "this key already has signed calls kept" : "this key already has calls waiting to be signed" }); return true; }
    await d.pg.run(`insert into mine.qvault_pending (owner, idx, key, h, fn, args, signed) values (?, ?::numeric, ?, ?, ?, ?::text::jsonb, ?)
      on conflict do nothing`, owner, idx, key, h, fn, args, signed);
    d.send(res, 200, { ok: true });
    return true;
  }

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    if (await pendingRoute(req, res, url)) return true;
    if (req.method !== "GET") return false;
    const m = /^\/api\/agents\/fly\/(\d{1,6})\/(quantum|attest)$/.exec(url.pathname);
    if (!m) return false;
    if (!d.secret) { d.send(res, 503, { error: "quantum signing is not switched on" }); return true; }
    const fly = Number(m[1]);
    if (!(await isFly(fly))) { d.send(res, 404, { error: "no such fly" }); return true; }
    if (m[2] === "quantum") {
      const days = await d.pg.all<{ day: number; root: string; trades: number; posted_at: Date | null; note: string | null }>(`select q.day, q.root,
          jsonb_array_length(q.trades) as trades, a.posted_at, a.note from mine.quantum_days q left join mine.quantum_anchors a on a.day = q.day
        where q.fly = ? order by q.day desc limit 30`, fly);
      d.send(res, 200, { fly, alg: ALG, public_key: publicKey(fly),
        days: days.map((r) => ({ day: dayText(r.day), trades: r.trades, root: r.root, anchored: !!r.posted_at && !r.note })) });
      return true;
    }
    const day = dayOf(url.searchParams.get("day") ?? "");
    if (day === null) { d.send(res, 400, { error: "?day=YYYY-MM-DD" }); return true; }
    const a = await attest(fly, day);
    d.send(res, a ? 200 : 404, a ?? { error: "no signed trades for this fly that day" });
    return true;
  }

  let timer: NodeJS.Timeout | null = null;
  return {
    tick, makeDay, attest, route, publicKey: (fly: number) => (d.secret ? publicKey(fly) : null),
    /** runs when either half has work: the day logs need the secret, the recovery alerts need the vault */
    start() {
      if (timer || (!d.secret && !d.recoveries)) return;
      const run = () => tick().catch((e) => console.error("quantum:", e instanceof Error ? e.message : e));
      setTimeout(run, 30_000);
      timer = setInterval(run, 10 * 60_000);
    },
  };
}
