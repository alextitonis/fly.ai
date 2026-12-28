/**
 * Fly Wallets (flytrade/FLYWALLET-PLAN.md): every Trader Fly trades its own plain wallet. Redesign 2026-10-02 (user):
 * one wallet per fly whose key the vault desk keeps encrypted (flytrade/vaults/keystore.py) - no vault contracts. The
 * same address serves every chain. This module is the site's side; it never sees a key:
 *
 * - views: the fly's wallet address (mine.vault_wallets, made by the desk for every minted fly), whose money is in it
 *   per chain (mine.vault_ledger: holder, principal, locked, closing), the desk's stats and leaderboards
 *   (mine.vault_public). Depositing is just sending coins to that address: the desk credits the fly's owner.
 * - settings: the owner's document per wallet per chain (mine.vault_settings, key "<address>" on Robinhood Chain,
 *   "<chain>:<address>" elsewhere). Only the holder may save it - or, while nobody's money is in it, the fly's owner.
 * - withdrawals: the signed-in holder asks (mine.vault_requests); the desk pays it in kind within a bar, minus the
 *   profit fee. GET /api/vaults/requests/:id follows it.
 * - moves: the holder moves some of the fly's cash to another chain (the desk bridges it through Relay, relay.link,
 *   into the same wallet address there).
 * - Solana (2026-10-30, flytrade/SOLANA-PLAN.md): off until the fly's owner turns it on; the desk makes its Solana address and
 *   runs its own balance there (flytrade/vaults/vsolana.py). POST /api/vaults/<wallet>/solana asks (on, off, in, out); the fly's
 *   view carries the desk's public row. VAULT_SOLANA=1 opens it on the site. Individual Trader Flies only.
 * - Perps (2026-11-03, flytrade/PERPS-PLAN.md): longs and shorts on Lighter from the fly's own wallet address, off until
 *   its holder turns it on; the fly moves the money in and out itself (flytrade/vaults/vperps.py). POST
 *   /api/vaults/<wallet>/perps asks (on, set, off; markets crypto | stocks | both); the fly's view carries "vault:perps:<wallet>". VAULT_PERPS=1 opens it.
 * - FlightPass burns: the owner of a fly and a pass registers the burn, sends the pass to 0x...dEaD, and this worker
 *   then pays the pass's whole balance plus the house grant (VAULT_GRANT_USD of FLYAI, $10) from the granter wallet into
 *   the fly's wallet, and asks the desk to lock that much (kind pass_burn). The pass's ledger is emptied first (one row,
 *   tx "vault-grant:<pass>"), so it is paid once; one pass per fly, ever.
 * - the deposit competition ("promo", 2026-10-04): the first PROMO_SLOTS wallets whose deposits since PROMO_START_MS
 *   reached PROMO_MIN_USD become candidates (mine.vault_promos); an admin approves each, this worker pays PROMO_BONUS_USD
 *   of FLYAI from the granter into the fly's wallet and asks the desk to lock it for PROMO_HOLD_DAYS (kind promo_grant).
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import { lockWallet, type Pg, type Q } from "./pg.ts";
import { rpc } from "./orders.ts";
import { selector } from "./staking.ts";
import { checksumAddress } from "./wallet.ts";
import { TEAM, flyLevels, type FlyStats, type Moves } from "./flylevels.ts";

export interface VaultsDeps {
  pg: Pg;
  book: (q: Q, wallet: string, orderId: string | null, kind: string, amount: bigint, extra?: { tx?: string }) => Promise<void>;
  balanceOf: (q: Q, wallet: string) => Promise<bigint>;
  sessionWallet: (req: IncomingMessage) => Promise<string>;
  adminOnly: (req: IncomingMessage) => void;
  HttpError: new (status: number, message: string) => Error;
  fromWei: (w: bigint) => string;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  readJson: (req: IncomingMessage) => Promise<any>;
  rpcUrl: string;
  env: NodeJS.ProcessEnv;
  /** the FLYAI token */
  token: string;
  /** the wallet that pays FlightPass grants into fly wallets (holds a FLYAI float and gas) */
  granter: { address: string; send: (to: string, data: string) => Promise<string> } | null;
  /** true when the request carries the ADMIN_TOKEN bearer (no throw) */
  isAdminToken: (req: IncomingMessage) => boolean;
  /** wallets that may run the promo when signed in (BOUNTY_ADMINS) */
  admins: string[];
}

const word = (v: bigint | number | string) =>
  typeof v === "string" ? v.replace(/^0x/, "").toLowerCase().padStart(64, "0") : BigInt(v).toString(16).padStart(64, "0");
const ADDRESS = /^0x[0-9a-fA-F]{40}$/;
const MAX_DOC = 16_000;
/** the most a holder's NFT buy or bid may spend (flytrade/vaults/vmint.py BUY_MAX_USD) */
export const NFT_BUY_MAX_USD = 250;
const DEAD = "0x000000000000000000000000000000000000dEaD";

/** The chains a fly's wallet trades on besides Robinhood Chain (switched on with VAULT_CHAINS=base,arbitrum,...). */
const NETS: Record<string, { chainId: number; native: string; stable: string; stableDec: number; stableSym: string; poly?: boolean }> = {
  base: { chainId: 8453, native: "ETH", stable: "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", stableDec: 6, stableSym: "USDC" },
  arbitrum: { chainId: 42161, native: "ETH", stable: "0xaf88d065e77c8cC2239327C5EDb3A432268e5831", stableDec: 6, stableSym: "USDC" },
  bsc: { chainId: 56, native: "BNB", stable: "0x55d398326f99059fF775485246999027B3197955", stableDec: 18, stableSym: "USDT" },
  polygon: { chainId: 137, native: "POL", stable: "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174", stableDec: 6, stableSym: "USDC.e", poly: true },
};

type Ledger = { holder: string | null; principal_usd: number; locked_usd: number; closing: boolean };

export function createVaults(d: VaultsDeps) {
  const { pg, HttpError, fromWei } = d;
  const CFG = {
    traderFly: checksumAddress(d.env.ARENA_TRADERFLY ?? "0x18d4D831cA89672126172B73bA05f5A318ad5A72"),
    flightPass: checksumAddress(d.env.VAULT_FLIGHTPASS ?? "0x89eFFb63578A09065c2BbfDd729E161be7D479Da"),
    grantUsd: Number(d.env.VAULT_GRANT_USD ?? "10"),
    tickMs: Number(d.env.VAULT_TICK_SEC ?? "60") * 1000,
  };
  // the deposit competition (2026-10-04, flytrade/FLYWALLET-PLAN.md "promo")
  const PROMO = {
    on: d.env.PROMO_ON === "1",
    startMs: Number(d.env.PROMO_START_MS ?? "0"),
    slots: Number(d.env.PROMO_SLOTS ?? "10"),
    // the Ruyui wallets' own slots in the same round (2026-10-05, the user: "5 for us and 5 for the ruyui")
    ruyuiSlots: Number(d.env.PROMO_RUYUI_SLOTS ?? "0"),
    // partner collections' own slots, "<partner id>:<n>,..." (2026-10-12, the user: "5 only for the Bullas nft
    // holders"): their wallets compete under the partner's book "p_<id>" (partners.ts)
    partnerSlots: Object.fromEntries((d.env.PROMO_PARTNER_SLOTS ?? "").split(",").map((x) => x.trim().split(":"))
      .filter(([id, n]) => /^[a-z0-9_]+$/.test(id ?? "") && Number(n) > 0).map(([id, n]) => [`p_${id}`, Number(n)])) as Record<string, number>,
    // one cap over all of the above (2026-11-03, the user: "both for flys or bullas not both"): 0 = each its own;
    // n > 0 = the round's first n across the Fly Wallets, Ruyui and partners, first come first served
    sharedSlots: Number(d.env.PROMO_SHARED_SLOTS ?? "0"),
    minUsd: Number(d.env.PROMO_MIN_USD ?? "20"),
    bonusUsd: Number(d.env.PROMO_BONUS_USD ?? "20"),
    holdDays: Number(d.env.PROMO_HOLD_DAYS ?? "14"),
    // bonuses waiting for a deposit (2026-10-20, the user: "once they are deposited, they will get them instantly"):
    // fly ids, "462,463,...". Once a listed fly's wallet has a holder and their own money reaches minUsd, a manual
    // bonus of bonusUsd locked holdDays is made for it (once: decided_by "on-deposit") and paid in the same tick.
    // "fly:usd:min" sets that fly's own bonus and deposit (2026-10-31, the X reply bonus: "786:1:5")
    onDeposit: (d.env.PROMO_ON_DEPOSIT ?? "").split(",").map((x) => x.trim().split(":").map(Number))
      .filter(([n]) => Number.isInteger(n) && n > 0)
      .map(([fly, usd, min]) => ({ fly, usd: usd || Number(d.env.PROMO_BONUS_USD ?? "20"), min: min || Number(d.env.PROMO_MIN_USD ?? "20") })),
    // one bonus per holder in a round; PROMO_ONE_PER_HOLDER=0 (2026-10-20, the user: "holders can get for multiple
    // deposits/flies") lets a holder win once per wallet
    onePerHolder: d.env.PROMO_ONE_PER_HOLDER !== "0",
    nearMs: Number(d.env.PROMO_NEAR_MIN ?? "5") * 60_000,   // candidates qualifying this close together get flagged
    // paid without the admin (2026-10-04, the user: "make it automatic actually so i don't need to do the give"):
    // after PROMO_SETTLE_MIN with their own money still in and the wallet trading (its holder holds the $FLYAI the
    // desk asks for); candidates flagged as near another one wait for the admin. PROMO_AUTO=0 goes back to approving.
    auto: d.env.PROMO_AUTO !== "0",
    settleMs: Number(d.env.PROMO_SETTLE_MIN ?? "60") * 60_000,
  };
  const admins = new Set(d.admins.map((w) => w.trim().toLowerCase()).filter((w) => ADDRESS.test(w)));
  const on = d.env.VAULT_ON === "1";
  const SOLANA = d.env.VAULT_SOLANA === "1";
  const PERPS = d.env.VAULT_PERPS === "1";
  const PERP_MARKETS = new Set(["crypto", "stocks", "both"]);
  const AWAY = (d.env.VAULT_CHAINS ?? "").split(",").map((c) => c.trim().toLowerCase()).filter((c) => NETS[c]);
  const call = (to: string, data: string) => rpc(d.rpcUrl, "eth_call", [{ to, data }, "latest"]) as Promise<string>;
  const addr = (ret: string) => checksumAddress(`0x${ret.slice(-40)}`);
  const isOn = () => { if (!on) throw new HttpError(503, "Fly Wallets aren't open yet"); };
  const chainOf = (c: unknown) => {
    const chain = c && c !== "robinhood" ? String(c) : "robinhood";
    if (chain !== "robinhood" && !AWAY.includes(chain)) throw new HttpError(400, "that chain isn't offered");
    return chain;
  };
  const settingsKey = (wallet: string, chain: string) => (chain === "robinhood" ? wallet : `${chain}:${wallet}`);
  const statsKey = (wallet: string, chain: string) => (chain === "robinhood" ? `vault:${wallet}` : `vault:${chain}:${wallet}`);

  async function ownerOfFly(fly: number): Promise<string | null> {
    try { return addr(await call(CFG.traderFly, `${selector("ownerOf(uint256)")}${word(fly)}`)); } catch { return null; }
  }
  async function walletOf(fly: number): Promise<string | null> {
    return (await pg.one<{ address: string }>("select address from mine.vault_wallets where fly_id = ?", fly))?.address ?? null;
  }
  async function flyOfWallet(wallet: string): Promise<number | null> {
    return (await pg.one<{ fly_id: number }>("select fly_id from mine.vault_wallets where lower(address) = lower(?)", wallet))?.fly_id ?? null;
  }
  async function ledgerOf(wallet: string, chain: string): Promise<Ledger | null> {
    return (await pg.one<Ledger>("select holder, principal_usd, locked_usd, closing from mine.vault_ledger where wallet = ? and chain = ?",
      wallet, chain)) ?? null;
  }
  /**
   * The holder's own money still in a wallet (put in less what is locked), counting what our desks parked elsewhere
   * for it: a Fly Pool join ("pool_in") and a Perps move to Lighter ("move_out" to_chain lighter) lower the ledger's
   * principal_usd, though the money is still the holder's (2026-11-21: Bad Bunnz #2582's $11 went to Lighter and two
   * others' $21 into the Fly Pool, so their bonuses waited). Parked = what went there less what came home; a pool_in
   * written twice counts once by its ticket. A move to another chain is not counted: from there it can be withdrawn.
   */
  async function ownMoneyIn(wallet: string, chain: string, led: Ledger): Promise<number> {
    const r = await pg.one<{ parked: number }>(`
      with m as (select distinct on (kind, coalesce(detail->>'ticket', id::text)) kind, usd from mine.vault_moves
                 where lower(wallet) = lower(?) and chain = ? and (kind in ('pool_in', 'pool_home', 'perp_home')
                   or (kind = 'move_out' and detail->>'to_chain' = 'lighter')))
      select coalesce(sum(case when kind in ('pool_in', 'move_out') then usd else -usd end), 0)::float8 as parked from m`,
      wallet, chain);
    return Number(led.principal_usd) - Number(led.locked_usd) + Math.max(0, Number(r?.parked ?? 0));
  }
  const publicOf = async (key: string) =>
    (await pg.one<{ value: any }>("select value from mine.vault_public where key = ?", key))?.value ?? null;
  /**
   * The leaderboard from memory (2026-10-03, the user: "Fly Wallets leaderboard ... slow loading ... couldn't load"):
   * one database read every BOARD_TTL_MS at most - the desk republishes it every 5 minutes - and the last copy is kept
   * when the database is slow or failing (after a mine deploy it took 13 s and then nothing answered).
   */
  const BOARD_TTL_MS = 30_000, FEED_TTL_MS = 10_000;
  const boards = new Map<string, { at: number; value: any; loading?: Promise<any> }>();
  const boardOf = (key: string) => cached(key, BOARD_TTL_MS, () => publicOf(key));
  /** a read kept in memory for ttl (the leaderboard; the terminal's feed): one database read at a time, the last copy
   *  kept when the database is slow or failing */
  async function cached(key: string, ttl: number, read: () => Promise<any>) {
    const hit = boards.get(key);
    if (hit && Date.now() - hit.at < ttl) return hit.value;
    if (hit?.loading) return hit.value ?? hit.loading;      // one read at a time; the others get the last copy
    const loading = read().then((value) => {
      boards.set(key, { at: Date.now(), value });
      return value;
    }, (err) => {
      boards.set(key, { at: hit?.at ?? 0, value: hit?.value ?? null });
      if (hit?.value != null) return hit.value;              // stale beats an error
      throw err;
    });
    boards.set(key, { at: hit?.at ?? 0, value: hit?.value ?? null, loading });
    return hit?.value != null ? hit.value : loading;          // a copy in hand answers at once; the read refreshes it
  }
  const settingsOf = async (key: string) =>
    (await pg.one<{ doc: any; updated_at_ms: number }>("select doc, updated_at_ms from mine.vault_settings where vault = ?", key)) ?? null;

  // ---- views -------------------------------------------------------------------------------------------------
  async function config() {
    return { on, grant_usd: CFG.grantUsd, starters: await publicOf("starters"), flightpass: CFG.flightPass, dead: DEAD,
             hold_flyai: Number(d.env.VAULT_HOLD_FLYAI ?? "200000"), solana: SOLANA, perps: PERPS,
             chains: AWAY.map((chain) => { const n = NETS[chain]; return { chain, chain_id: n.chainId, native: n.native,
               stable: n.stable, stable_dec: n.stableDec, stable_sym: n.stableSym, ...(n.poly ? { poly: true } : {}) }; }) };
  }

  async function flyView(fly: number) {
    isOn();
    const [wallet, owner, granted] = await Promise.all([walletOf(fly), ownerOfFly(fly),
      pg.one<{ pass_id: number; status: string; holder: string; created_at_ms: number }>(
        "select pass_id, status, holder, created_at_ms::float8 as created_at_ms from mine.vault_grants where fly_id = ?", fly)]);
    // "on its way" only for the owner who asked, for a day: a burn that was never sent stays 'pending' (a later one is still
    // picked up), and showed forever, to a buyer of the fly too (2026-12-28, #1969: pass 48 on fly #54)
    const pass = granted && (granted.status !== "pending" || (owner && granted.holder.toLowerCase() === owner.toLowerCase()
      && Date.now() - Number(granted.created_at_ms) < 86_400_000)) ? { pass_id: granted.pass_id, status: granted.status } : null;
    // every read at once (2026-10-03: one after another took 1.3-2 s)
    const one = async (chain: string) => {
      if (!wallet) return { chain, ledger: null, stats: null, settings: null };
      const [ledger, stats, settings] = await Promise.all([ledgerOf(wallet, chain), publicOf(statsKey(wallet, chain)),
        settingsOf(settingsKey(wallet, chain))]);
      return { chain, ledger, stats, settings: settings?.doc ?? null };
    };
    const [home, ...away] = await Promise.all([one("robinhood"), ...AWAY.map(one)]);
    const [solana, perps, agent, elysium, zero] = await Promise.all([SOLANA && wallet ? publicOf(`vault:solana:${wallet}`) : null,
      PERPS && wallet ? publicOf(`vault:perps:${wallet}`) : null,
      wallet ? publicOf(`vault:agent:${wallet}`) : null,            // its ERC-8004 agent id (flytrade/vaults/vagents.py)
      // its Elysium balance (flytrade/vaults/velysium.py, 2026-11-09): only once the desk serves it (ELYSIUM_LIVE), else null
      wallet ? publicOf(`vault:elysium:${wallet}`) : null,
      // its Zero balance (flytrade/vaults/vzero.py, 2026-11-10): the same, null until the desk's ZERO_LIVE
      wallet ? publicOf(`vault:zero:${wallet}`) : null]);
    return { fly, owner, wallet, ...home, pass, away, solana, perps, agent, elysium, zero };
  }

  /**
   * A fly's terminal (2026-10-04, the user: "a terminal view tab in each fly"; holders: "having a hard time tracking what
   * my flies are doing"): everything its wallet did, newest first - trades (filled, and skipped with the reason),
   * money in and out, and a few wallet events. Public like the trades already on its page; raw chain errors are worded.
   */
  const LOG_TTL_MS = 10_000;
  const LOG_EVENTS = ["settings_applied", "no_gas", "promo_revoked", "promo_returned", "promo_unlocked", "released"];
  const plainWhy = (w: unknown): string | null => {
    const s = typeof w === "string" ? w.trim() : w == null ? "" : JSON.stringify(w);
    if (!s) return null;
    if (/return amount is not enough|too little received|slippage/i.test(s)) return "the price moved past its slippage limit";
    if (/no receipt yet/i.test(s)) return "sent; waiting for the chain to confirm";
    // a token whose pool was drained (2026-10-08: fly #318's launch tokens read "the swap failed on chain" ~27 times a
    // day each, though nothing was ever sent): nothing to sell into; the desk retries it once a day
    if (/has no liquidity|no liquidity|route breaks|route ends|no pool will quote|will not quote/i.test(s)) {
      return "can't sell: its pool has no liquidity left (nothing was sent; it's retried once a day)";
    }
    if (/^(RuntimeError|Exception|ValueError|KeyError|TypeError)\b|eth_|execution reverted/i.test(s)) return "the swap failed on chain";
    return s.slice(0, 160);
  };
  async function flyLog(fly: number) {
    isOn();
    const wallet = await walletOf(fly);
    if (!wallet) return { fly, wallet: null, rows: [] };
    return { fly, ...(await walletLog(wallet)) };
  }
  /** Any wallet's log, by address (2026-11-13: a partner NFT's wallet for the fly chat). */
  async function walletLog(wallet: string) {
    const [trades, moves, events] = await Promise.all([
      pg.all<any>(`select (extract(epoch from at) * 1000)::float8 as at, tag, symbol, side, qty, usd, price, status, tx_hash, reason
        from mine.vault_trades where vault = ? order by at desc limit 150`, wallet),
      pg.all<any>(`select (extract(epoch from at) * 1000)::float8 as at, kind, chain, token, amount, usd, tx_hash
        from mine.vault_moves where wallet = ? and kind <> 'deposit_void' order by at desc limit 80`, wallet),
      pg.all<any>(`select (extract(epoch from at) * 1000)::float8 as at, kind, detail from mine.vault_events
        where vault = ? and at > now() - interval '14 days' and kind in (${LOG_EVENTS.map((k) => `'${k}'`).join(", ")}) order by at desc limit 40`, wallet),
    ]);
    // the same refusal over and over (a dead token, a closed market) shows once, newest, with how many times
    const tradeRows: any[] = [];
    const sameAs = new Map<string, any>();
    for (const r of trades) {
      const why = plainWhy(r.reason?.why ?? r.reason?.reason ?? null);
      if (r.status === "refused") {
        const k = `${r.symbol}|${r.side}|${(why ?? "").replace(/\(failed \d+x[^)]*\)|\d+x, next try in \d+ min/g, "")}`;
        const had = sameAs.get(k);
        if (had) { had.repeats = (had.repeats ?? 1) + 1; had.first_at = r.at; continue; }
        const row = { at: r.at, type: "trade", tag: r.tag, symbol: r.symbol, side: r.side, status: r.status, qty: r.qty, usd: r.usd,
          price: r.price, tx: r.tx_hash ?? null, why, rule: r.reason?.rule ?? null, pnl_pct: r.reason?.pnl_pct ?? null };
        sameAs.set(k, row);
        tradeRows.push(row);
        continue;
      }
      tradeRows.push({ at: r.at, type: "trade", tag: r.tag, symbol: r.symbol, side: r.side, status: r.status,
        qty: r.qty, usd: r.usd, price: r.price, tx: r.tx_hash ?? null, why, rule: r.reason?.rule ?? null,
        pnl_pct: r.reason?.pnl_pct ?? null });
    }
    const rows = [
      ...tradeRows,
      ...moves.map((r) => ({ at: r.at, type: "move", kind: r.kind, chain: r.chain, token: r.token, amount: r.amount, usd: r.usd,
        tx: r.tx_hash ?? null })),
      ...events.map((r) => ({ at: r.at, type: "event", kind: r.kind,
        usd: typeof r.detail?.usd === "number" ? r.detail.usd : null })),
    ].sort((a, b) => b.at - a.at).slice(0, 200);
    return { wallet, rows };
  }

  /**
   * Private fly labels (2026-10-04, a holder testing strategies: "label their own flies ... only i can see"): a note of
   * up to 40 characters a signed-in wallet puts on any fly; only that wallet reads them back. "" removes one.
   */
  const LABEL_MAX = 40, LABELS_PER_WALLET = 2000;
  async function labelsOf(req: IncomingMessage) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const rows = await pg.all<{ fly_id: number; label: string }>("select fly_id, label from mine.fly_labels where wallet = ?", me);
    return { wallet: me, labels: Object.fromEntries(rows.map((r) => [String(r.fly_id), r.label])) };
  }
  async function saveLabel(req: IncomingMessage, body: any) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const fly = Number(body?.fly);
    if (!Number.isInteger(fly) || fly < 1 || fly > 999_999) throw new HttpError(400, "fly must be a fly id");
    // one line of plain text: control characters out, spaces squeezed
    const label = String(body?.label ?? "").replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim();
    if ([...label].length > LABEL_MAX) throw new HttpError(400, `a label is at most ${LABEL_MAX} characters`);
    if (!label) {
      await pg.run("delete from mine.fly_labels where wallet = ? and fly_id = ?", me, fly);
      return { fly, label: null };
    }
    const n = (await pg.one<{ n: number }>("select count(*)::int as n from mine.fly_labels where wallet = ?", me))?.n ?? 0;
    if (n >= LABELS_PER_WALLET && !(await pg.one("select 1 from mine.fly_labels where wallet = ? and fly_id = ?", me, fly)))
      throw new HttpError(400, "too many labels");
    await pg.run(`insert into mine.fly_labels (wallet, fly_id, label) values (?, ?, ?)
      on conflict (wallet, fly_id) do update set label = excluded.label, updated_at = now()`, me, fly, label);
    return { fly, label };
  }

  // ---- the owner's settings ---------------------------------------------------------------------------------
  async function saveSettings(req: IncomingMessage, wallet: string, body: any) {
    isOn();
    const me = await d.sessionWallet(req);
    const doc = body?.settings;
    if (!doc || typeof doc !== "object" || Array.isArray(doc)) throw new HttpError(400, "settings must be an object");
    const text = JSON.stringify(doc);
    if (text.length > MAX_DOC) throw new HttpError(400, "settings are too long");
    const chain = chainOf(body?.chain);
    const fly = await flyOfWallet(wallet);
    if (fly == null) throw new HttpError(404, "no such fly wallet");
    const holder = (await ledgerOf(wallet, chain))?.holder;
    if (holder) {
      if (holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can change its settings");
    } else if ((await ownerOfFly(fly))?.toLowerCase() !== me.toLowerCase()) {
      throw new HttpError(403, "only the fly's owner can set up its wallet");
    }
    const key = settingsKey(wallet, chain);
    const version = (await import("node:crypto")).createHash("sha1").update(text).digest("hex").slice(0, 12);
    await pg.run(`insert into mine.vault_settings (vault, doc, version, updated_by, updated_at_ms) values (?, ?::text::jsonb, ?, ?, ?)
      on conflict (vault) do update set doc = excluded.doc, version = excluded.version, updated_by = excluded.updated_by,
      updated_at_ms = excluded.updated_at_ms`, key, text, version, me, Date.now());   // (text, cast: a jsonb param would be stored as a JSON string)
    return { wallet, chain, version, settings: doc };
  }

  /**
   * Money already on its way out of this wallet on this chain: a withdrawal, a move to another chain, a transfer to
   * another fly, or cash into Solana / Elysium / Zero. Every one of them draws on the same balance the desk sizes each
   * request against, so two live ones can overdraw it — the same hole as a withdrawal queued on top of a move. Each
   * book used to refuse only another of its own kind, so a move-in to one book sailed past an open withdrawal or a
   * move-in to another. "Out" of the other books pays from that book's money, not this wallet's, so it keeps its own guard.
   */
  async function openMoneyOut(q: Q, wallet: string, chain: string): Promise<{ id: number } | null> {
    return (await q.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = ? and kind in
      ('withdraw', 'move', 'transfer', 'sol_in', 'ely_in', 'zero_in') and status in ('new', 'doing')`, wallet, chain)) ?? null;
  }

  /**
   * One money-out request for this wallet, atomically: the check and the insert run in one transaction under the
   * wallet's lock (pg.ts: anything that checks a balance and then books against it runs in tx() under lockWallet),
   * so two requests at once cannot both pass the check before either insert lands (review on #309).
   */
  async function bookMoneyOut(wallet: string, chain: string, kind: string, requester: string,
    params: Record<string, unknown>): Promise<{ id: number }> {
    return pg.tx(async (q) => {
      if (await openMoneyOut(q, wallet, chain)) throw new HttpError(409, "money from this wallet is already on its way out");
      return (await q.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
        values (?, ?, ?, ?, ?::text::jsonb) returning id`, wallet, chain, kind, requester, JSON.stringify(params)))!;
    }, lockWallet(wallet));
  }

  // ---- withdrawals: the holder asks, the desk pays ----------------------------------------------------------
  async function withdraw(req: IncomingMessage, wallet: string, body: any) {
    isOn();
    const me = await d.sessionWallet(req);
    const chain = chainOf(body?.chain);
    const bps = Number(body?.bps);
    if (!Number.isInteger(bps) || bps < 1 || bps > 10_000) throw new HttpError(400, "bps is 1..10000");
    const led = await ledgerOf(wallet, chain);
    if (!led?.holder || led.holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can withdraw");
    // a sold fly is paid out to its old holder by itself (the desk's release); a withdrawal meanwhile could take the new
    // owner's deposits (review 2026-10-03)
    if (led.closing) throw new HttpError(409, "this fly was sold: its money is on its way to you");
    const row = await bookMoneyOut(wallet, chain, "withdraw", me, { bps });
    return { id: row.id, status: "new" };
  }

  /**
   * Sell one of the fly's positions by hand (2026-11-13, the user: "option to close trades manually for flies via the
   * ui, if you want to make it sell something"): the holder names the token and how much (1-100%); the desk sells it
   * into the chain's dollar at its next bar, from every book holding it (walletdesk.manual_sell).
   */
  async function sell(req: IncomingMessage, wallet: string, body: any) {
    isOn();
    const me = await d.sessionWallet(req);
    const chain = chainOf(body?.chain);
    const symbol = String(body?.symbol ?? "").trim();
    const pct = Number(body?.pct ?? 100);
    // another chain's token ("bsc:慌啥子嘛", "solana:WIF") and tickers in any script (2026-11-16: a holder's Chinese-named
    // BNB Chain token answered "which token?")
    if (!/^(?:[a-z]{2,12}:)?[\p{L}\p{N}$._-]{1,32}$/u.test(symbol)) throw new HttpError(400, "which token?");
    if (!Number.isInteger(pct) || pct < 1 || pct > 100) throw new HttpError(400, "pct is 1..100");
    const led = await ledgerOf(wallet, chain);
    if (!led?.holder || led.holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can sell its positions");
    if (led.closing) throw new HttpError(409, "this fly was sold: its positions are being closed already");
    const open = await pg.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = ? and kind = 'sell'
      and status in ('new', 'doing') and params->>'symbol' = ?`, wallet, chain, symbol);
    if (open) throw new HttpError(409, `a sale of ${symbol} is already on its way`);
    const row = await pg.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
      values (?, ?, 'sell', ?, ?::text::jsonb) returning id`, wallet, chain, me, JSON.stringify({ symbol, pct }));
    return { id: row!.id, status: "new" };
  }

  async function move(req: IncomingMessage, wallet: string, body: any) {
    isOn();
    const me = await d.sessionWallet(req);
    const chain = chainOf(body?.chain);
    const to = chainOf(body?.to_chain);
    if (to === chain) throw new HttpError(400, "pick another chain");
    const usd = Number(body?.usd);
    if (!Number.isFinite(usd) || usd < 5 || usd > 1_000_000) throw new HttpError(400, "usd is at least 5");
    const led = await ledgerOf(wallet, chain);
    if (!led?.holder || led.holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can move its money");
    if (led.closing) throw new HttpError(409, "this fly was sold: its money is on its way to you");
    const row = await bookMoneyOut(wallet, chain, "move", me, { to_chain: to, usd });
    return { id: row.id, status: "new" };
  }

  /**
   * Move money to other flies (2026-11-06, a holder: "move funds quickly from one fly to another", "redistribution of
   * funds"): from this fly's wallet straight to the others', in dollars, on Robinhood Chain. Only between flies the
   * signed-in wallet holds (or owns, for an empty one). The desk (walletdesk.py transfer) raises the cash, takes the
   * profit fee on the profit part as a withdrawal would, and books it at the other end as a transfer, not a deposit
   * (no deposit XP, top-up quest or promo for moving your own money). Locked FlightPass money and $FLYAI stay.
   * body: { to: [{ fly, usd }] } (1-20 flies, $5+ each)
   */
  async function transfer(req: IncomingMessage, wallet: string, body: any) {
    isOn();
    const me = (await d.sessionWallet(req)).toLowerCase();
    const chain = chainOf(body?.chain);
    if (chain !== "robinhood") throw new HttpError(400, "moving between flies is on Robinhood Chain only");
    const list = Array.isArray(body?.to) ? body.to : [];
    if (!list.length || list.length > 20) throw new HttpError(400, "to is 1-20 flies");
    const led = await ledgerOf(wallet, chain);
    if (!led?.holder || led.holder.toLowerCase() !== me) throw new HttpError(403, "only the wallet's holder can move its money");
    if (led.closing) throw new HttpError(409, "this fly was sold: its money is on its way to you");
    // fast path, before the destination checks below: a transfer to a fly that isn't yours is 403, but one while
    // another money-out request is open is 409 (the order the callers see). The authoritative check is the one in
    // bookMoneyOut, in the same transaction as the insert.
    if (await openMoneyOut(pg, wallet, chain)) throw new HttpError(409, "money from this wallet is already on its way out");
    const from = await flyOfWallet(wallet);
    const to: { fly: number; wallet: string; usd: number }[] = [];
    for (const x of list) {
      const fly = Number(x?.fly), usd = Math.round(Number(x?.usd) * 100) / 100;
      if (!Number.isInteger(fly) || fly < 1) throw new HttpError(400, "fly is a Trader Fly number");
      if (!Number.isFinite(usd) || usd < 5 || usd > 1_000_000) throw new HttpError(400, "each move is at least $5");
      if (fly === from || to.some((t) => t.fly === fly)) throw new HttpError(400, "each fly once, and not this one");
      const dest = await walletOf(fly);
      if (!dest) throw new HttpError(409, `fly #${fly}'s wallet is still being made`);
      const dl = await ledgerOf(dest, chain);
      if (dl?.closing) throw new HttpError(409, `fly #${fly} was sold`);
      const mine = dl?.holder ? dl.holder.toLowerCase() === me : (await ownerOfFly(fly))?.toLowerCase() === me;
      if (!mine) throw new HttpError(403, `fly #${fly} isn't yours`);
      to.push({ fly, wallet: dest, usd });
    }
    // the shared guard is checked here, in the same transaction as the insert (bookMoneyOut): a withdrawal or
    // move-in that landed while the destinations above were being validated still refuses this one
    const row = await bookMoneyOut(wallet, chain, "transfer", me, { to });
    return { id: row.id, status: "new" };
  }

  // ---- Solana: the fly's owner (its money's holder, once there is some) asks, the desk does it ----------------------
  async function solana(req: IncomingMessage, wallet: string, body: any) {
    isOn();
    if (!SOLANA) throw new HttpError(503, "Solana isn't open yet");
    const me = await d.sessionWallet(req);
    const fly = await flyOfWallet(wallet);
    if (fly == null) throw new HttpError(404, "no such fly wallet");
    const holder: string | null = (await publicOf(`vault:solana:${wallet}`))?.holder ?? null;
    if ((holder ?? (await ownerOfFly(fly)))?.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the fly's owner can do this");
    const action = String(body?.action ?? "");
    let kind: string, params: Record<string, unknown> = {};
    if (action === "on" || action === "off") {
      kind = `sol_${action}`;
    } else if (action === "in") {
      const usd = Number(body?.usd);
      if (!Number.isFinite(usd) || usd < 5 || usd > 1_000_000) throw new HttpError(400, "usd is at least 5");
      const led = await ledgerOf(wallet, "robinhood");
      if (!led?.holder || led.holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can move its money");
      if (led.closing) throw new HttpError(409, "this fly was sold: its money is on its way to you");
      kind = "sol_in";
      params = { usd };
    } else if (action === "out") {
      const bps = Number(body?.bps);
      if (!Number.isInteger(bps) || bps < 1 || bps > 10_000) throw new HttpError(400, "bps is 1..10000");
      // 2026-11-06 (the user: every withdrawal in $FLYAI): "withdraw" pays the holder $FLYAI on Robinhood Chain
      // (flytrade/vaults/vsolana.py out_request); no Solana address any more. "home" moves it to the fly's own wallet.
      kind = "sol_out";
      params = { bps, mode: body?.mode === "withdraw" ? "withdraw" : "home" };
    } else {
      throw new HttpError(400, "action is on, off, in or out");
    }
    // a move-in draws on the Robinhood wallet, like a withdrawal or a move: it waits behind any of those, or a
    // move-in to another book (its own guard only ever saw another Solana request). Both guards and the insert run
    // in one transaction under the wallet's lock, so two requests at once cannot both pass a guard before either
    // insert lands (review on #309).
    const row = await pg.tx(async (q) => {
      if (kind === "sol_in" && await openMoneyOut(q, wallet, "robinhood")) throw new HttpError(409, "money from this wallet is already on its way out");
      const open = await q.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = 'robinhood'
        and kind like 'sol\\_%' and status in ('new', 'doing')`, wallet);
      if (open) throw new HttpError(409, "a Solana request is already on its way");
      return (await q.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
        values (?, 'robinhood', ?, ?, ?::text::jsonb) returning id`, wallet, kind, me, JSON.stringify(params)))!;
    }, lockWallet(wallet));
    return { id: row.id, status: "new" };
  }

  // ---- Elysium: the fly's owner asks, the desk does it (velysium.py, 2026-11-09) ------------------------------------
  // On/off is the settings' elysium.on. "in" {usd}: the wallet's USDG to HYPE at the same address on Elysium (Relay), asked
  // by the Robinhood wallet's holder. "out" {bps, mode}: withdraw = $FLYAI on Robinhood to the holder (as Solana's), home =
  // USDG back to the fly's Robinhood wallet; asked by the holder of the Elysium money. Only once the desk serves the wallet.
  // Zero (vzero.py, 2026-11-10) is the same book on another chain: the same asks, its own kinds (zero_in / zero_out)
  const BOOKS = { elysium: { pre: "ely", title: "Elysium" }, zero: { pre: "zero", title: "Zero" } } as const;
  const elysium = (req: IncomingMessage, wallet: string, body: any) => chainBook("elysium", req, wallet, body);
  const zero = (req: IncomingMessage, wallet: string, body: any) => chainBook("zero", req, wallet, body);
  async function chainBook(which: keyof typeof BOOKS, req: IncomingMessage, wallet: string, body: any) {
    isOn();
    const { pre, title } = BOOKS[which];
    const me = await d.sessionWallet(req);
    if ((await flyOfWallet(wallet)) == null) throw new HttpError(404, "no such fly wallet");
    const row = await publicOf(`vault:${which}:${wallet}`);
    if (!row?.live) throw new HttpError(503, `${title} isn't open for this fly yet`);
    const action = String(body?.action ?? "");
    let kind: string, params: Record<string, unknown>;
    if (action === "in") {
      const usd = Number(body?.usd);
      if (!Number.isFinite(usd) || usd < 5 || usd > 1_000_000) throw new HttpError(400, "usd is at least 5");
      const led = await ledgerOf(wallet, "robinhood");
      if (!led?.holder || led.holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can move its money");
      if (led.closing) throw new HttpError(409, "this fly was sold: its money is on its way to you");
      kind = `${pre}_in`;
      params = { usd };
    } else if (action === "out") {
      if (!row.holder || String(row.holder).toLowerCase() !== me.toLowerCase()) throw new HttpError(403, `only the holder of this fly's ${title} money can do this`);
      const bps = Number(body?.bps);
      if (!Number.isInteger(bps) || bps < 1 || bps > 10_000) throw new HttpError(400, "bps is 1..10000");
      kind = `${pre}_out`;
      params = { bps, mode: body?.mode === "home" ? "home" : "withdraw" };
    } else {
      throw new HttpError(400, "action is in or out");
    }
    // a move-in draws on the Robinhood wallet, like a withdrawal or a move: it waits behind any of those, or a
    // move-in to another book (its own guard only ever saw another request to this book). Both guards and the insert
    // run in one transaction under the wallet's lock, so two requests at once cannot both pass a guard before either
    // insert lands (review on #309).
    const r = await pg.tx(async (q) => {
      if (kind === `${pre}_in` && await openMoneyOut(q, wallet, "robinhood")) throw new HttpError(409, "money from this wallet is already on its way out");
      const open = await q.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = 'robinhood'
        and kind like ? and status in ('new', 'doing')`, wallet, `${pre}\\_%`);
      if (open) throw new HttpError(409, `${title === "Elysium" ? "an" : "a"} ${title} request is already on its way`);
      return (await q.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
        values (?, 'robinhood', ?, ?, ?::text::jsonb) returning id`, wallet, kind, me, JSON.stringify(params)))!;
    }, lockWallet(wallet));
    return { id: r.id, status: "new" };
  }

  // ---- NFT mints: the holder sells one of the fly's NFTs into its best offer (vmint.py, MINT-PLAN.md, 2026-12-14) --
  async function nftSell(req: IncomingMessage, wallet: string, body: any) {
    isOn();
    const me = await d.sessionWallet(req);
    const led = await ledgerOf(wallet, "robinhood");
    if (!led?.holder || led.holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can sell its NFTs");
    const slug = String(body?.slug ?? ""), tokenId = String(body?.token_id ?? "");
    if (!/^[a-z0-9_-]{1,120}$/.test(slug)) throw new HttpError(400, "slug is the OpenSea collection");
    if (tokenId && !/^\d{1,80}$/.test(tokenId)) throw new HttpError(400, "token_id is a number");
    // buy or bid on NFTs that exist already (2026-12-18, the user: "add option to Buy/Bid NFTs that exist already ... if
    // user says in chat"): vmint.ask does them, with the wallet's cash checked there (vmint.BUY_MAX_USD the most)
    const action = String(body?.action ?? "sell");
    if (!["sell", "buy", "bid"].includes(action)) throw new HttpError(400, "action is sell, buy or bid");
    const kind = `nft_${action}`;
    let params: Record<string, unknown> = { slug, token_id: tokenId };
    if (action === "buy") {
      const max = Number(body?.max_usd);
      if (!(max > 0 && max <= NFT_BUY_MAX_USD)) throw new HttpError(400, `max_usd is the most to pay, up to $${NFT_BUY_MAX_USD}`);
      params = { slug, token_id: tokenId, max_usd: max };
    } else if (action === "bid") {
      const usd = Number(body?.usd), hours = Number(body?.hours ?? 24);
      if (!(usd > 0 && usd <= NFT_BUY_MAX_USD)) throw new HttpError(400, `usd is the bid, up to $${NFT_BUY_MAX_USD}`);
      if (!(hours >= 1 && hours <= 72)) throw new HttpError(400, "hours is 1 to 72");
      params = { slug, usd, hours };
    }
    const open = await pg.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = 'robinhood'
      and kind = ? and status in ('new', 'doing')`, wallet, kind);
    if (open) throw new HttpError(409, `an NFT ${action} is already on its way`);
    const row = await pg.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
      values (?, 'robinhood', ?, ?, ?::text::jsonb) returning id`, wallet, kind, me, JSON.stringify(params));
    return { id: row!.id, status: "new" };
  }

  // ---- Perps: the wallet's holder asks, the desk does it (vperps.py) --------------------------------------------
  async function perps(req: IncomingMessage, wallet: string, body: any) {
    isOn();
    if (!PERPS) throw new HttpError(503, "Perps isn't open yet");
    const me = await d.sessionWallet(req);
    const fly = await flyOfWallet(wallet);
    if (fly == null) throw new HttpError(404, "no such fly wallet");
    const led = await ledgerOf(wallet, "robinhood");
    // no holder yet (a new fly, or one just sold and paid out): its owner, as for settings (2026-11-09, fly #85: the new
    // owner picked Longs & Shorts before the first deposit - the style saved, Perps was refused)
    const who = led?.holder ?? (led?.closing ? null : await ownerOfFly(fly));
    if (!who || who.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can do this");
    const action = String(body?.action ?? "");
    const markets = body?.markets === undefined ? undefined : String(body.markets);
    if (markets !== undefined && !PERP_MARKETS.has(markets)) throw new HttpError(400, "markets is crypto, stocks or both");
    let kind: string, params: Record<string, unknown> = {};
    if (action === "on" || action === "set") {
      kind = `perp_${action}`;
      params = markets ? { markets } : {};
    } else if (action === "off") {
      kind = "perp_off";
    } else if (action === "close") {
      // one position closed by its holder (2026-11-18, the user: "sell option for perps ... like we have for the tokens")
      const symbol = String(body?.symbol ?? "");
      if (!/^[A-Z0-9]{1,16}$/.test(symbol)) throw new HttpError(400, "symbol is the position's market");
      kind = "perp_close";
      params = { symbol };
    } else {
      // (no in / out: the fly moves its Perps money itself, by its rule - the user, 2026-11-03)
      throw new HttpError(400, "action is on, set, off or close");
    }
    const open = await pg.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = 'robinhood'
      and kind like 'perp\\_%' and status in ('new', 'doing')`, wallet);
    if (open) throw new HttpError(409, "a Perps request is already on its way");
    const row = await pg.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
      values (?, 'robinhood', ?, ?, ?::text::jsonb) returning id`, wallet, kind, me, JSON.stringify(params));
    return { id: row!.id, status: "new" };
  }

  /**
   * Every funded fly's published stats in one read, for the terminal (docs/terminal.html, 2026-10-04): its trades,
   * holdings and curve, keyed by fly. One query every FEED_TTL_MS however many people watch (it read each fly's view
   * before: ~0.25 requests a second per visitor).
   */
  async function feed(chain: string) {
    const prefix = chain === "robinhood" ? "vault:" : `vault:${chain}:`;
    // (the P&L chart's 15 min and day series stay on each fly's own view: every fly's would double this read, 2026-11-15)
    const rows = await pg.all<{ fly_id: number; value: any }>(`select w.fly_id, p.value - 'pnl' as value from mine.vault_ledger l
      join mine.vault_wallets w on lower(w.address) = lower(l.wallet)
      join mine.vault_public p on p.key = ?::text || w.address
      where l.chain = ? and l.holder is not null and w.fly_id is not null`, prefix, chain);
    const flies: Record<number, unknown> = {};
    for (const r of rows) if (r.value) flies[r.fly_id] = r.value;
    // each fly's last long / short / close on Lighter (vperps.py's public row), in a field of its own: `recent` is the
    // wallet's own buys and sells (2026-11-22: the home page's latest trade never showed a short)
    if (chain === "robinhood" && PERPS) {
      const perp = await pg.all<{ fly_id: number; recent: any }>(`select w.fly_id, p.value->'recent' as recent from mine.vault_public p
        join mine.vault_wallets w on p.key = 'vault:perps:' || w.address where p.key like 'vault:perps:%' and w.fly_id is not null`);
      for (const r of perp) {
        const f = flies[r.fly_id] as Record<string, unknown> | undefined;
        const done = (Array.isArray(r.recent) ? r.recent : []).filter((t: any) => t?.status === "filled").slice(0, 5);
        if (f && done.length) f.perps_recent = done.map((t: any) => ({ at: t.at, symbol: t.symbol, side: t.side, usd: t.usd, pnl_pct: t.pnl_pct ?? null, tx: t.tx ?? null }));
      }
    }
    // flies whose money is only on Solana (no holder on the Robinhood ledger): the leaderboard's Solana entry and the
    // Solana side's trades and wallet (2026-11-08, the user: My flies, levels and squads didn't count them)
    if (chain === "robinhood" && SOLANA) {
      const board = await boardOf("leaderboard");
      for (const e of (board?.all ?? []) as any[]) {
        const fly = Number(e?.flies?.[0]);
        if (e?.starter !== "solana" || !Number.isInteger(fly) || flies[fly]) continue;
        const sol = await publicOf(`vault:solana:${e.vault}`);
        flies[fly] = { ...e, curve: [], recent: sol?.recent ?? [], wallet: sol?.wallet ?? [], solana_only: true };
      }
    }
    return { updated: Date.now() / 1000, chain, flies };
  }

  /**
   * Fly levels, titles and squads (src/flylevels.ts, 2026-11-06, flytrade/GAMIFY-PLAN.md): from the Robinhood feed and
   * each current holder's first deposit / last withdrawal on its fly's wallet. Team wallets (XP_EXCLUDE, as xp.ts) keep
   * their levels but stay off the squad board.
   */
  async function levels() {
    const f = await cached("feed:robinhood", FEED_TTL_MS, () => feed("robinhood"));
    const rows = await pg.all<{ fly_id: number; holder: string; first_ms: number | null; last_ms: number | null }>(`select w.fly_id, lower(m.holder) as holder,
        (extract(epoch from min(m.at) filter (where m.kind in ('deposit', 'sol_deposit'))) * 1000)::float8 as first_ms,
        (extract(epoch from max(m.at) filter (where m.kind in ('withdraw', 'sol_withdraw'))) * 1000)::float8 as last_ms
      from mine.vault_moves m join mine.vault_wallets w on lower(w.address) = lower(m.wallet)
      where m.chain in ('robinhood', 'solana') and m.holder is not null and w.fly_id is not null group by w.fly_id, lower(m.holder)`);
    const moves = new Map<string, Moves>(rows.map((r) => [`${r.fly_id}:${r.holder}`, { firstDeposit: r.first_ms, lastWithdraw: r.last_ms }]));
    const exclude = (process.env.XP_EXCLUDE ?? TEAM).toLowerCase().split(",").map((x) => x.trim()).filter(Boolean);
    return { updated: Date.now() / 1000, ...flyLevels(f.flies as Record<string, FlyStats>, moves, Date.now(), exclude) };
  }

  /**
   * A holder's wallet with real money left in it. A full withdrawal leaves the holder on the ledger (only a sale or a
   * burn clears it) plus gas and dust the withdraw can't sell, so the Breed page refused emptied flies for good (fly
   * #179, 2026-11-08: ~$3 of ETH gas, POL gas and dust, 14 flies like it). Gas rows don't count; the rest must reach
   * FUNDED_MIN_USD. No published stats yet, locked money, a closing fly, a maker pool or an unpriced token: funded.
   * Breeding burns the parents, and a burned fly's leftovers still go to its holder (walletdesk release).
   */
  const FUNDED_MIN_USD = Number(d.env.VAULT_FUNDED_MIN_USD ?? 1);
  function holdsMoney(r: { wallet: any; locked: any; closing: any; maker: any }): boolean {
    if (!Array.isArray(r.wallet)) return true;
    if (Number(r.locked) > 0 || r.closing === true || Number(r.maker) > 0) return true;
    let own = 0;
    for (const w of r.wallet) {
      if (w?.kind === "gas" || (w?.kind !== "token" && /gas/i.test(String(w?.label ?? "")))) continue;   // (ETH for gas, "Polygon gas (POL)")
      if (w?.value == null) { if (Number(w?.qty) > 0) return true; continue; }
      own += Number(w.value) || 0;
    }
    return own >= FUNDED_MIN_USD;
  }

  /** Flies whose wallet holds someone's money on any chain (the Breed page refuses to merge them, user 2026-10-02). */
  async function funded() {
    if (!on) return { flies: [] };
    // only the published bits we need (not the curve): the wallet rows, locked money, a closing fly, the maker's pool
    const rows = await pg.all<{ fly_id: number; wallet: any; locked: any; closing: any; maker: any }>(`select w.fly_id,
        p.value->'wallet' as wallet, p.value->'locked' as locked, p.value->'closing' as closing, p.value->'maker'->'value' as maker
      from mine.vault_ledger l join mine.vault_wallets w on lower(w.address) = lower(l.wallet)
      left join mine.vault_public p on p.key = case when l.chain = 'robinhood' then 'vault:' else 'vault:' || l.chain || ':' end || w.address
      where l.holder is not null and w.fly_id is not null`);
    const sol: number[] = (SOLANA ? (await publicOf("solana_funded"))?.flies : null) ?? [];   // (their Solana money counts too)
    const per: number[] = (PERPS ? (await publicOf("perps_funded"))?.flies : null) ?? [];      // (and their Perps money)
    const ely: number[] = (await publicOf("elysium_funded"))?.flies ?? [];                     // (and their Elysium money)
    const zro: number[] = (await publicOf("zero_funded"))?.flies ?? [];                        // (and their Zero money)
    return { flies: [...new Set([...rows.filter(holdsMoney).map((r) => r.fly_id), ...sol, ...per, ...ely, ...zro])] };
  }

  async function requestView(id: number) {
    const r = await pg.one<any>("select id, wallet, chain, kind, status, result, extract(epoch from at) as at from mine.vault_requests where id = ?", id);
    if (!r) throw new HttpError(404, "no such request");
    return r;
  }

  // ---- FlightPass burns: the pass's balance and the grant into the fly's wallet ----------------------------
  async function registerBurn(req: IncomingMessage, fly: number, body: any) {
    isOn();
    const me = await d.sessionWallet(req);
    const pass = Number(body?.pass);
    if (!Number.isInteger(pass) || pass < 1) throw new HttpError(400, "pass is the FlightPass id");
    const wallet = await walletOf(fly);
    if (!wallet) throw new HttpError(409, "this fly's wallet is still being made");
    if ((await ownerOfFly(fly))?.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the fly's owner");
    // a registration whose burn never happened (the wallet prompt cancelled, a failed send) is replaced, not a dead end:
    // left 'pending', the fly showed "on its way" forever and a retry got 409 (review 2026-10-03)
    if (await pg.one("select 1 from mine.vault_grants where fly_id = ? and status <> 'pending'", fly)) throw new HttpError(409, "this fly already took a FlightPass");
    const passOwner = addr(await call(CFG.flightPass, `${selector("ownerOf(uint256)")}${word(pass)}`));
    if (passOwner.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "that pass isn't yours");
    // only 'pending' rows go, and only while the pass is still its holder's (checked above): a burnt pass is past them
    await pg.run("delete from mine.vault_grants where status = 'pending' and (fly_id = ? or pass_id = ?)", fly, pass);
    await pg.run(`insert into mine.vault_grants (pass_id, fly_id, holder, vault, burn_tx, status, created_at_ms)
      values (?, ?, ?, ?, '', 'pending', ?) on conflict (pass_id) do nothing`, pass, fly, me, wallet, Date.now());
    return { pass, fly, wallet, send_to: DEAD };
  }

  /** Registered burns whose pass now sits at 0x...dEaD become grants to pay (status 'new'). */
  async function seeBurns(): Promise<void> {
    for (const g of await pg.all<{ pass_id: number }>("select pass_id from mine.vault_grants where status = 'pending'")) {
      try {
        const owner = addr(await call(CFG.flightPass, `${selector("ownerOf(uint256)")}${word(g.pass_id)}`));
        if (owner.toLowerCase() === DEAD.toLowerCase()) {
          await pg.run("update mine.vault_grants set status = 'new', burn_tx = 'dead' where pass_id = ? and status = 'pending'", g.pass_id);
        }
      } catch { /* not readable now: next tick */ }
    }
  }

  /** FLYAI base units per dollar at TraderFly's posted price. */
  const perDollar = async () => BigInt(await call(CFG.traderFly, `${selector("flyaiPerDollar()")}`));

  async function payGrants(): Promise<void> {
    if (!d.granter) return;
    // empty each new burn's pass first (claimed once: the ledger row's tx is unique per pass)
    for (const g of await pg.all<{ pass_id: number }>("select pass_id from mine.vault_grants where status = 'new' order by pass_id")) {
      const grant = await perDollar() * BigInt(Math.round(CFG.grantUsd * 100)) / 100n;
      await pg.tx(async (q) => {
        const row = await q.one<{ status: string }>("select status from mine.vault_grants where pass_id = ?", g.pass_id);
        if (row?.status !== "new") return;
        const key = `pass:${g.pass_id}`;
        const bal = await d.balanceOf(q, key);
        if (bal > 0n) await d.book(q, key, null, "withdraw", bal, { tx: `vault-grant:${g.pass_id}` });
        await q.run("update mine.vault_grants set status = 'claimed', pass_wei = ?, grant_wei = ? where pass_id = ?",
          (bal > 0n ? bal : 0n).toString(), grant.toString(), g.pass_id);
      }, `pass:${g.pass_id}`);
    }
    for (const g of await pg.all<{ pass_id: number; fly_id: number; vault: string; pass_wei: string; grant_wei: string }>(
      "select pass_id, fly_id, vault, pass_wei, grant_wei from mine.vault_grants where status = 'claimed' order by pass_id")) {
      const amount = BigInt(g.pass_wei) + BigInt(g.grant_wei);
      const usd = Number(amount * 10_000n / (await perDollar())) / 10_000;
      if (await pg.run("update mine.vault_grants set status = 'sending' where pass_id = ? and status = 'claimed'", g.pass_id) !== 1) continue;
      try {
        const tx = await d.granter.send(d.token, `${selector("transfer(address,uint256)")}${word(g.vault)}${word(amount)}`);
        await pg.run("update mine.vault_grants set status = 'paid', grant_tx = ?, done_at_ms = ? where pass_id = ?", tx.toLowerCase(), Date.now(), g.pass_id);
        // the desk locks it (all of it: the pass's balance and the grant, user 2026-10-02)
        await pg.run(`insert into mine.vault_requests (wallet, chain, kind, requester, params) values (?, 'robinhood', 'pass_burn', 'mine', ?::text::jsonb)`,
          g.vault, JSON.stringify({ pass: g.pass_id, fly: g.fly_id, grant_usd: usd, wei: amount.toString(), tx }));
        console.log(`vault grant: pass #${g.pass_id} -> fly #${g.fly_id}: ${fromWei(amount)} FLYAI (${tx})`);
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        const unsent = (err as { unsent?: boolean }).unsent;
        await pg.run("update mine.vault_grants set status = ?, error = ? where pass_id = ? and status = 'sending'", unsent ? "claimed" : "error", msg, g.pass_id);
        console.error(`vault grant for pass #${g.pass_id} ${unsent ? "not sent, retried later" : "may have been sent; the operator settles it"}: ${msg}`);
        return;
      }
    }
  }

  // ---- the deposit competition ("promo", 2026-10-04) -----------------------------------------------------------
  /** Who may run it: the admin token, or a signed-in BOUNTY_ADMINS wallet ("admin-token" | the wallet). */
  async function promoAdmin(req: IncomingMessage): Promise<string> {
    if (d.isAdminToken(req)) return "admin-token";
    if (admins.size && req.headers["x-flyai-session"]) {
      try { const me = (await d.sessionWallet(req)).toLowerCase(); if (admins.has(me)) return me; } catch { /* below */ }
    }
    throw new HttpError(403, "admins only");
  }

  const promoPublic = () => cached("promo", BOARD_TTL_MS, async () => {
    const taken = PROMO.on ? await promoTaken(pg, "robinhood") : 0;
    const rtaken = PROMO.on && PROMO.ruyuiSlots ? await promoTaken(pg, "ruyui") : 0;
    const stotal = PROMO.on && PROMO.sharedSlots ? await promoTaken(pg) : 0;
    // with a shared cap, a chain's slots left are never more than the round's
    const left = (slots: number, n: number) => Math.max(0, PROMO.sharedSlots ? Math.min(slots - n, PROMO.sharedSlots - stotal) : slots - n);
    const partners: Record<string, { slots: number; taken: number; left: number }> = {};
    for (const [book, slots] of Object.entries(PROMO.partnerSlots)) {
      const n = PROMO.on ? await promoTaken(pg, book) : 0;
      partners[book.slice(2)] = { slots, taken: n, left: left(slots, n) };
    }
    return { on: PROMO.on, slots: PROMO.slots, taken, left: left(PROMO.slots, taken), min_usd: PROMO.minUsd,
             bonus_usd: PROMO.bonusUsd, hold_days: PROMO.holdDays, start_ms: PROMO.startMs,
             ruyui: { slots: PROMO.ruyuiSlots, taken: rtaken, left: left(PROMO.ruyuiSlots, rtaken) }, partners,
             ...(PROMO.sharedSlots ? { shared: { slots: PROMO.sharedSlots, taken: stotal, left: Math.max(0, PROMO.sharedSlots - stotal) } } : {}) };
  });
  const promoChanged = () => boards.delete("promo");
  /** This round's rows not rejected, for the Fly Wallets ("robinhood"), the Ruyui wallets ("ruyui") or a partner's ("p_<id>"); no chain = all. */
  async function promoTaken(q: { one: typeof pg.one }, chain?: string): Promise<number> {
    if (!chain) return (await q.one<{ n: number }>("select count(*)::int as n from mine.vault_promos where status <> 'rejected' and round_ms = ?",
      PROMO.startMs))?.n ?? 0;
    return (await q.one<{ n: number }>("select count(*)::int as n from mine.vault_promos where status <> 'rejected' and round_ms = ? and chain = ?",
      PROMO.startMs, chain))?.n ?? 0;
  }

  /**
   * New candidates, first come first served: per wallet and holder, Robinhood deposits since the start (not the new
   * owner's money arriving during a sale) summed in time order; the moment the sum first reached the minimum is the
   * place in the queue. One per wallet and per holder (unless PROMO.onePerHolder is off) in a round (round_ms = PROMO_START_MS; rejected rows keep theirs;
   * 2026-10-05: a new round lets earlier winners in again), until the round's rows not rejected fill the slots. Under
   * one lock: two processes never fill the same slot.
   */
  async function findPromos(): Promise<void> {
    if (!PROMO.startMs || Date.now() < PROMO.startMs) return;
    let added = 0;
    await pg.tx(async (q) => {
      // each chain's queue up to its own slots, then all of them in time order under the shared cap (if any)
      const picks: { chain: string; wallet: string; holder: string; at_ms: number; run: number; fly_id: number | null }[] = [];
      for (const [chain, slots] of [["robinhood", PROMO.slots], ["ruyui", PROMO.ruyuiSlots], ...Object.entries(PROMO.partnerSlots)] as [string, number][]) {
        let taken = await promoTaken(q, chain);
        if (taken >= slots) continue;
        const rows = await q.all<{ wallet: string; holder: string; at_ms: number; run: number; fly_id: number | null }>(`
          with d as (
            select id, wallet, holder, at, sum(usd) over (partition by wallet, lower(holder) order by at, id) as run
            from mine.vault_moves
            where chain = ? and kind = 'deposit' and holder is not null and usd > 0
              and at >= to_timestamp(?::double precision / 1000)
              and coalesce(detail->>'while_closing', 'false') <> 'true'
          ), q as (
            select distinct on (wallet, lower(holder)) wallet, holder, at, id, run from d where run >= ?::double precision
            order by wallet, lower(holder), at, id
          )
          select q.wallet, q.holder, (extract(epoch from q.at) * 1000)::float8 as at_ms, q.run, w.fly_id from q
          left join mine.vault_wallets w on lower(w.address) = lower(q.wallet)
          where not exists (select 1 from mine.vault_promos p where p.round_ms = ?::bigint and p.chain = ?
            and (lower(p.wallet) = lower(q.wallet) or (?::boolean and lower(p.holder) = lower(q.holder))))
          order by q.at, q.id`, chain, PROMO.startMs, PROMO.minUsd, PROMO.startMs, chain, PROMO.onePerHolder);
        const seen = new Set<string>();
        for (const r of rows) {
          if (taken >= slots) break;
          const w = r.wallet.toLowerCase(), h = r.holder.toLowerCase();
          if (seen.has(w) || (PROMO.onePerHolder && seen.has(h))) continue;   // a wallet two holders filled, or a holder's second fly
          seen.add(w); seen.add(h);
          picks.push({ chain, ...r }); taken++;
        }
      }
      picks.sort((a, b) => a.at_ms - b.at_ms);
      let total = PROMO.sharedSlots ? await promoTaken(q) : 0;
      for (const r of picks) {
        if (PROMO.sharedSlots && total >= PROMO.sharedSlots) break;
        const n = await q.run(`insert into mine.vault_promos (wallet, fly_id, holder, deposit_usd, qualified_at, round_ms, chain)
          values (?, ?, ?, ?, to_timestamp(?::double precision / 1000), ?, ?) on conflict do nothing`, r.wallet, r.fly_id, r.holder, r.run, r.at_ms, PROMO.startMs, r.chain);
        if (n === 1) { total++; added++; console.log(`promo: ${r.chain} candidate ${r.wallet} (fly #${r.fly_id}, ${r.holder}, $${r.run.toFixed(2)})`); }
      }
    }, "vault-promo");
    if (added) promoChanged();
  }

  /**
   * Approved promos paid from the granter, once: the row goes 'sending' (one update that only one tick can win) before
   * the transfer; a transfer that never left goes back to 'approved', any other failure stops at 'error' for the
   * operator (it may have been sent). Paid rows then get the desk's 'promo_grant' request in the same transaction that
   * records its id, so a crash between the two retries the request, never the payment.
   */
  async function payPromos(): Promise<void> {
    if (!d.granter) return;
    for (const p of await pg.all<{ id: number; wallet: string; holder: string; chain: string; bonus_usd: number | null; manual: boolean }>(
      "select id, wallet, holder, chain, bonus_usd, manual from mine.vault_promos where status = 'approved' order by qualified_at, id")) {
      // the fly sold or emptied since the approval: back to the admin, nothing sent
      const led = await ledgerOf(p.wallet, p.chain);
      if (!led?.holder || led.holder.toLowerCase() !== p.holder.toLowerCase() || led.closing) {
        await pg.run("update mine.vault_promos set status = 'candidate', error = ? where id = ? and status = 'approved'",
          "the wallet's holder changed (or it is being paid out) since the approval", p.id);
        promoChanged();
        continue;
      }
      // their own money must still be in when the bonus goes (2026-10-04, the user: "the others ... can get their $
      // out, right?"): deposit, qualify, withdraw before the approval, and the bonus would have landed in an empty
      // wallet and unlocked to them 14 days later. Own money = what was put in less what is locked (FlightPass grants).
      // (a manual bonus is a gift: no deposit asked)
      if (!p.manual && await ownMoneyIn(p.wallet, p.chain, led) < PROMO.minUsd) {
        await pg.run("update mine.vault_promos set status = 'candidate', error = ? where id = ? and status = 'approved'",
          `their own money in the wallet is under $${PROMO.minUsd} now (withdrawn since qualifying?)`, p.id);
        promoChanged();
        continue;
      }
      const usd = p.bonus_usd ?? PROMO.bonusUsd;
      const wei = await perDollar() * BigInt(Math.round(usd * 100)) / 100n;
      if (await pg.run("update mine.vault_promos set status = 'sending', grant_usd = ?, grant_wei = ?, error = null where id = ? and status = 'approved'",
        usd, wei.toString(), p.id) !== 1) continue;
      try {
        const tx = await d.granter.send(d.token, `${selector("transfer(address,uint256)")}${word(p.wallet)}${word(wei)}`);
        await pg.run("update mine.vault_promos set status = 'paid', grant_tx = ?, paid_at = now() where id = ?", tx.toLowerCase(), p.id);
        console.log(`promo #${p.id}: ${fromWei(wei)} FLYAI -> ${p.wallet} (${tx})`);
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        const unsent = (err as { unsent?: boolean }).unsent;
        await pg.run("update mine.vault_promos set status = ?, error = ? where id = ?", unsent ? "approved" : "error", msg, p.id);
        console.error(`promo #${p.id} ${unsent ? "not sent, retried later" : "may have been sent; the operator settles it"}: ${msg}`);
        return;
      }
    }
    for (const p of await pg.all<{ id: number }>("select id from mine.vault_promos where status = 'paid' and request_id is null order by id")) {
      await pg.tx(async (q) => {
        const r = await q.one<{ wallet: string; chain: string; grant_usd: number; grant_wei: string; grant_tx: string; paid_ms: number; request_id: number | null; hold_days: number | null }>(
          `select wallet, chain, grant_usd, grant_wei, grant_tx, (extract(epoch from paid_at) * 1000)::float8 as paid_ms, request_id, hold_days
           from mine.vault_promos where id = ? and status = 'paid' for update`, p.id);
        if (!r || r.request_id != null) return;
        const until = Math.round(r.paid_ms) + (r.hold_days ?? PROMO.holdDays) * 86_400_000;
        const req = await q.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
          values (?, ?, 'promo_grant', 'mine', ?::text::jsonb) returning id`, r.wallet, r.chain,
          JSON.stringify({ promo_id: Number(p.id), usd: r.grant_usd, wei: r.grant_wei, tx: r.grant_tx, until_ms: until }));
        await q.run("update mine.vault_promos set request_id = ? where id = ?", req!.id, p.id);
      }, `vault-promo:${p.id}`);
    }
  }

  /** Every promo row with what the sybil check needs, from the database only (no RPC). */
  async function promoAdminView() {
    const rows = await pg.all<any>(`
      select p.*, (extract(epoch from p.qualified_at) * 1000)::float8 as qualified_ms,
        (extract(epoch from p.paid_at) * 1000)::float8 as paid_ms,
        (select nickname from mine.profiles pr where pr.wallet = lower(p.holder)) as nickname,
        (select count(distinct l.wallet)::int from mine.vault_ledger l where lower(l.holder) = lower(p.holder)) as holder_wallets,
        (select coalesce(json_agg(json_build_object('at_ms', (extract(epoch from m.at) * 1000)::float8, 'usd', m.usd,
            'while_closing', coalesce(m.detail->>'while_closing', 'false') = 'true') order by m.at), '[]'::json)
          from mine.vault_moves m where lower(m.wallet) = lower(p.wallet) and m.chain = p.chain and m.kind = 'deposit'
            and m.at >= to_timestamp(?::double precision / 1000)) as deposits,
        (select json_build_object('holder', l.holder, 'principal_usd', l.principal_usd, 'locked_usd', l.locked_usd, 'closing', l.closing)
          from mine.vault_ledger l where l.wallet = p.wallet and l.chain = p.chain) as ledger,
        (select json_build_object('pass', g.pass_id, 'status', g.status) from mine.vault_grants g
          where lower(g.vault) = lower(p.wallet)) as flightpass
      from mine.vault_promos p order by p.round_ms = ?::bigint desc, p.qualified_at, p.id`, PROMO.startMs, PROMO.startMs);   // this round first
    // holders qualifying minutes apart: maybe one person's wallets (the 2026-09-28 farmer ring)
    for (const r of rows) {
      r.id = Number(r.id); r.request_id = r.request_id == null ? null : Number(r.request_id);   // bigint comes as text
    }
    for (const r of rows) {
      r.near = rows.filter((o) => o.id !== r.id && o.status !== "rejected" && String(o.round_ms) === String(r.round_ms) && o.chain === r.chain
        && Math.abs(o.qualified_ms - r.qualified_ms) <= PROMO.nearMs).map((o) => o.id);
    }
    return { promo: await promoPublic(), near_min: PROMO.nearMs / 60_000, rows };
  }

  /** Candidates that pass on their own (PROMO.auto): settled, own money still in, the wallet trading, not near another. */
  async function autoPromos(): Promise<void> {
    if (!PROMO.auto) return;
    const rows = await pg.all<{ id: number; wallet: string; holder: string; chain: string; qualified_ms: number; near: number }>(`
      select p.id, p.wallet, p.holder, p.chain, (extract(epoch from p.qualified_at) * 1000)::float8 as qualified_ms,
        (select count(*)::int from mine.vault_promos o where o.id <> p.id and o.status <> 'rejected' and o.round_ms = p.round_ms and o.chain = p.chain
           and abs(extract(epoch from o.qualified_at - p.qualified_at)) * 1000 < ?) as near
      from mine.vault_promos p where p.status = 'candidate' order by p.qualified_at, p.id`, PROMO.nearMs);
    for (const p of rows) {
      if (p.near > 0 || Date.now() - p.qualified_ms < PROMO.settleMs) continue;
      const led = await ledgerOf(p.wallet, p.chain);
      if (!led?.holder || led.holder.toLowerCase() !== p.holder.toLowerCase() || led.closing) continue;
      if (await ownMoneyIn(p.wallet, p.chain, led) < PROMO.minUsd) continue;
      const stats = await publicOf(statsKey(p.wallet, p.chain));
      if (!stats?.active) continue;                       // under the $FLYAI hold (or trading switched off): not yet
      if (await pg.run(`update mine.vault_promos set status = 'approved', decided_by = 'auto', decided_at = now(), error = null
        where id = ? and status = 'candidate'`, p.id) === 1) promoChanged();
    }
  }

  async function decidePromo(req: IncomingMessage, id: number, verb: string) {
    const by = await promoAdmin(req);
    const p = await pg.one<{ wallet: string; holder: string; status: string; chain: string }>("select wallet, holder, status, chain from mine.vault_promos where id = ?", id);
    if (!p) throw new HttpError(404, "no such promo");
    if (verb === "approve") {
      if (p.status !== "candidate") throw new HttpError(409, `it is ${p.status}`);
      const led = await ledgerOf(p.wallet, p.chain);
      if (!led?.holder || led.holder.toLowerCase() !== p.holder.toLowerCase() || led.closing) {
        throw new HttpError(409, "the wallet's holder changed since it qualified (or it is being paid out)");
      }
    } else if (p.status !== "candidate" && p.status !== "approved") {
      throw new HttpError(409, `it is ${p.status}`);       // sending or paid: too late; error: the operator settles it
    }
    const to = verb === "approve" ? "approved" : "rejected";
    if (await pg.run(`update mine.vault_promos set status = ?, decided_by = ?, decided_at = now(), error = null
      where id = ? and status = ?`, to, by, id, p.status) !== 1) throw new HttpError(409, "it changed meanwhile, reload");
    promoChanged();
    return { id, status: to };
  }

  /**
   * A manual bonus (2026-10-17, the user: "set to specific fly nfts the bonus manually (from the $$pool we have already
   * for these bonuses)"): POST /api/admin/promo/manual {fly_id, usd, hold_days?}. The fly's Robinhood wallet must have
   * a holder (its owner set it up); the row goes in approved, in a round of its own, and the payer sends `usd` of FLYAI
   * from the granter and asks the desk to lock it for hold_days, exactly as a competition win (a withdrawal of their own
   * money while it is locked sends it back to the house).
   */
  async function manualPromo(req: IncomingMessage, body: any) {
    const by = await promoAdmin(req);
    const fly = Number(body?.fly_id), usd = Number(body?.usd);
    const hold = body?.hold_days === undefined || body?.hold_days === null || body?.hold_days === "" ? PROMO.holdDays : Number(body.hold_days);
    if (!Number.isInteger(fly) || fly < 1 || fly > 1_000_000) throw new HttpError(400, "fly_id is a fly number");
    if (!(usd >= 1 && usd <= MANUAL_MAX_USD)) throw new HttpError(400, `usd is 1 to ${MANUAL_MAX_USD}`);
    if (!Number.isInteger(hold) || hold < 0 || hold > 3650) throw new HttpError(400, "hold_days is 0 to 3650");
    const w = await pg.one<{ wallet: string; holder: string; principal_usd: number; closing: boolean }>(
      `select l.wallet, l.holder, l.principal_usd, l.closing from mine.vault_wallets v
         join mine.vault_ledger l on lower(l.wallet) = lower(v.address) and l.chain = 'robinhood'
       where v.fly_id = ? and l.holder is not null order by l.principal_usd desc limit 1`, fly);
    if (!w) throw new HttpError(409, `fly #${fly}'s wallet isn't set up by its owner yet (no holder): nothing to lock a bonus to`);
    if (w.closing) throw new HttpError(409, `fly #${fly}'s wallet is being paid out`);
    const id = await insertManual(w, fly, usd, hold, by);
    return { id, fly_id: fly, wallet: w.wallet, holder: w.holder, usd, hold_days: hold, status: "approved" };
  }
  async function insertManual(w: { wallet: string; holder: string; principal_usd: number }, fly: number, usd: number,
                              hold: number, by: string): Promise<number> {
    const row = await pg.one<{ id: number }>(`insert into mine.vault_promos (wallet, fly_id, holder, deposit_usd, qualified_at, round_ms,
        chain, status, decided_by, decided_at, bonus_usd, hold_days, manual)
      values (?, ?, ?, ?, now(), ?, 'robinhood', 'approved', ?, now(), ?, ?, true) returning id`,
      w.wallet, fly, w.holder, Number(w.principal_usd), Date.now(), by, usd, hold);
    promoChanged();
    console.log(`promo: manual #${row!.id} for fly #${fly} (${w.wallet}): $${usd} locked ${hold} d, by ${by}`);
    return Number(row!.id);
  }
  /** PROMO.onDeposit: each listed fly gets its bonus once its owner's own money in the wallet reaches its minimum. */
  async function onDepositPromos(): Promise<void> {
    for (const { fly, usd, min } of PROMO.onDeposit) {
      if (await pg.one("select 1 from mine.vault_promos where fly_id = ? and decided_by = 'on-deposit'", fly)) continue;
      const w = await pg.one<{ wallet: string; holder: string; principal_usd: number; locked_usd: number; closing: boolean }>(
        `select l.wallet, l.holder, l.principal_usd, l.locked_usd, l.closing from mine.vault_wallets v
           join mine.vault_ledger l on lower(l.wallet) = lower(v.address) and l.chain = 'robinhood'
         where v.fly_id = ? and l.holder is not null order by l.principal_usd desc limit 1`, fly);
      if (!w || w.closing || Number(w.principal_usd) - Number(w.locked_usd) < min) continue;
      await insertManual(w, fly, usd, PROMO.holdDays, "on-deposit");
    }
  }
  const MANUAL_MAX_USD = Number(d.env.PROMO_MANUAL_MAX_USD ?? "100");

  let ticking = false;
  async function tick(): Promise<void> {
    if (ticking) return;
    ticking = true;
    try {
      await seeBurns();
      await payGrants();
      if (PROMO.on) { await findPromos(); await autoPromos(); }
      await onDepositPromos();                             // bonuses waiting for a listed fly's deposit
      await payPromos();                                   // competition wins and manual bonuses (approved rows only)
    } catch (err) {
      console.error("vaults tick:", (err as Error)?.message ?? err);
    } finally {
      ticking = false;
    }
  }
  function start(): void {
    if (!on) return;
    void tick();
    setInterval(() => void tick(), CFG.tickMs).unref();
  }

  async function admin() {
    return {
      on, chains: AWAY, granter: d.granter?.address ?? null,
      wallets: (await pg.one<{ n: number }>("select count(*)::int as n from mine.vault_wallets"))?.n ?? 0,
      funded: await pg.all("select * from mine.vault_ledger where holder is not null order by principal_usd desc limit 100"),
      requests: await pg.all("select * from mine.vault_requests order by id desc limit 100"),
      grants: await pg.all("select * from mine.vault_grants order by pass_id desc limit 100"),
    };
  }

  // ---- routes ------------------------------------------------------------------------------------------------
  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    const p = url.pathname;
    let m: RegExpExecArray | null;
    if (req.method === "GET") {
      if (p === "/api/vaults/config") return d.send(res, 200, await config()), true;
      if (p === "/api/vaults/funded") return d.send(res, 200, await funded()), true;
      if (p === "/api/vaults/leaderboard") {
        isOn();
        const chain = chainOf(url.searchParams.get("chain"));
        const key = chain === "robinhood" ? "leaderboard" : `leaderboard:${chain}`;
        return d.send(res, 200, (await boardOf(key)) ?? { all: [], d7: [], h24: [] }), true;
      }
      if (p === "/api/vaults/feed") {
        isOn();
        const chain = chainOf(url.searchParams.get("chain"));
        return d.send(res, 200, await cached(`feed:${chain}`, FEED_TTL_MS, () => feed(chain))), true;
      }
      if (p === "/api/vaults/levels") { isOn(); return d.send(res, 200, await cached("levels", 300_000, levels)), true; }
      // the fly wallets' Elysium snipes, buys and exits (velysium.py "elysium_snipes"): Discord's alpha feed reads it
      if (p === "/api/vaults/elysium/snipes") return d.send(res, 200, (await publicOf("elysium_snipes")) ?? { at: 0, open: [], closed: [] }), true;
      if (p === "/api/vaults/zero/snipes") return d.send(res, 200, (await publicOf("zero_snipes")) ?? { at: 0, open: [], closed: [] }), true;
      if ((m = /^\/api\/vaults\/fly\/(\d{1,6})$/.exec(p))) return d.send(res, 200, await flyView(Number(m[1]))), true;
      if ((m = /^\/api\/vaults\/fly\/(\d{1,6})\/log$/.exec(p))) {
        const fly = Number(m[1]);
        return d.send(res, 200, await cached(`log:${fly}`, LOG_TTL_MS, () => flyLog(fly))), true;
      }
      if ((m = /^\/api\/vaults\/requests\/(\d{1,12})$/.exec(p))) return d.send(res, 200, await requestView(Number(m[1]))), true;
      if (p === "/api/admin/vaults") { d.adminOnly(req); return d.send(res, 200, await admin()), true; }
      if (p === "/api/vaults/promo") return d.send(res, 200, await promoPublic()), true;
      if (p === "/api/vaults/labels") return d.send(res, 200, await labelsOf(req)), true;   // the signed-in wallet's own
      if (p === "/api/admin/promo") { await promoAdmin(req); return d.send(res, 200, await promoAdminView()), true; }
    }
    if (req.method === "POST") {
      if (p === "/api/vaults/labels") return d.send(res, 200, await saveLabel(req, await d.readJson(req))), true;
      if ((m = /^\/api\/vaults\/(0x[0-9a-fA-F]{40})\/(settings|withdraw|move|transfer|solana|perps|elysium|zero|sell|nft)$/.exec(p))) {
        if (!ADDRESS.test(m[1])) throw new HttpError(400, "bad wallet address");
        const wallet = checksumAddress(m[1]);
        const body = await d.readJson(req);
        const go = m[2] === "settings" ? saveSettings : m[2] === "withdraw" ? withdraw : m[2] === "sell" ? sell : m[2] === "transfer" ? transfer : m[2] === "solana" ? solana
          : m[2] === "perps" ? perps : m[2] === "elysium" ? elysium : m[2] === "zero" ? zero : m[2] === "nft" ? nftSell : move;
        return d.send(res, 200, await go(req, wallet, body)), true;
      }
      if (p === "/api/admin/promo/manual") return d.send(res, 200, await manualPromo(req, await d.readJson(req))), true;
      if ((m = /^\/api\/admin\/promo\/(\d{1,12})\/(approve|reject)$/.exec(p))) {
        return d.send(res, 200, await decidePromo(req, Number(m[1]), m[2])), true;
      }
      if ((m = /^\/api\/vaults\/fly\/(\d{1,6})\/pass$/.exec(p))) {
        return d.send(res, 200, await registerBurn(req, Number(m[1]), await d.readJson(req))), true;
      }
    }
    return false;
  }

  // the fly chat's reads (src/flychat.ts, 2026-10-27)
  // for the MCP server (mcp.ts, 2026-12-10): the same public board and feed the routes above serve
  const board = () => boardOf("leaderboard");
  const feedRows = () => cached("feed:robinhood", FEED_TTL_MS, () => feed("robinhood"));
  return { route, start, on, CFG, flyView, flyLog, walletLog, config, board, feedRows };
}
