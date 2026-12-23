/**
 * Partners on our site (flytrade/PARTNERS.md, user 2026-10-07: "generalise it so we can set up for others easily";
 * first: Bullas on Berachain, "this time will be in our website"): another project's NFTs (any EVM ERC-721) get our
 * Fly Wallets - activated by holding $FLYAI - and a shared pot, on /traderflies/partner?p=<id>. One row of
 * mine.partners per partner (admin API below), read here every PARTNERS_TTL_MS and by the wallets process
 * (flytrade/vaults/partners.py), so a new partner needs no code and no deploy. It never sees a key:
 *
 * - wallets: made by the partner desk when the owner asks (POST .../token/:n/setup -> a 'register' request); keystore
 *   ids "p_<id>:<n>" in mine.vault_wallets. Deposits are plain transfers of ETH or USDG on Robinhood Chain.
 * - its records: ledger / requests under chain "p_<id>", settings "p_<id>:<wallet>", stats "vault:p_<id>:<wallet>",
 *   "leaderboard:p_<id>"; the pot "p_<id>:pool", "p_<id>:pool:holders", "p_<id>:pool:epoch:<n>".
 * - the rules: the NFT's owner (ownerOf on its own chain) decides until money is in; then the holder (who funded it).
 *   The owner's same address holds hold_flyai $FLYAI on Robinhood Chain. Plain wallet sign-in (the site's session).
 * The token view has the Fly Wallets' fly view shape (fly, owner, wallet, ledger, stats, settings) so the site's
 * Fly Wallet panel shows a partner NFT as it shows a fly.
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import type { Pg } from "./pg.ts";
import { multicall } from "./multicall.ts";
import { rpc } from "./orders.ts";
import { selector } from "./staking.ts";
import { checksumAddress } from "./wallet.ts";
import { randomInt } from "node:crypto";

export interface PartnersDeps {
  pg: Pg;
  sessionWallet: (req: IncomingMessage) => Promise<string>;
  adminOnly: (req: IncomingMessage) => void;
  HttpError: new (status: number, message: string) => Error;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  readJson: (req: IncomingMessage) => Promise<any>;
  /** Robinhood Chain (the holders' $FLYAI, the wallets' gas) */
  rpcUrl: string;
  env: NodeJS.ProcessEnv;
  /** a wallet's log by address (src/vaults.ts walletLog): the Partners pot's trades */
  walletLog?: (wallet: string) => Promise<any>;
  /** a holder's $FLYAI staked in FlyStaking + locked in FlyLock, in base units (2026-11-15, the user: for partners "staking
   *  etc should count or locked", as for Trader Flies); left out = the wallet balance alone */
  stakedOf?: (wallet: string) => Promise<bigint>;
}

const FLYAI = "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C";
const USDG = "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168";
const ROBINHOOD = { chain: "robinhood", chainId: 4663, explorer: "https://robinhoodchain.blockscout.com" };
const ADDRESS = /^0x[0-9a-fA-F]{40}$/;
const ID = /^[a-z][a-z0-9]{1,19}$/;
const MAX_DOC = 16_000;
const MAX_ID = 5_000_000;                 // flytrade/vaults/partner.py MAX_ID
// no gas loans (as partner.py NEEDS_GAS_WEI): under this much ETH a wallet waits for its holder to send some
const NEEDS_GAS_WEI = 5n * 10n ** 13n;
const SUGGESTED_GAS_ETH = 0.0005;
const RULES = ["equal"];                  // flytrade/vaults/ruyuirules.py RULES

type Ledger = { holder: string | null; principal_usd: number; locked_usd: number; closing: boolean };
export type Extra = { name: string; contract: string; first_id: number; last_id: number; offset: number; image?: string; url?: string; x?: string;
  /** the collection the main one migrates into (2026-11-24, the locked Bad Bunnz 2): an old token at the burn address
   *  belongs to whoever holds the same number here, and its wallet keeps going (partner.py Partner.successor) */
  successor?: boolean };
export type Partner = {
  id: string; name: string; on: boolean; book: string;
  collection: { chain: string; chain_id: number; rpc: string; contract: string; first_id: number; last_id: number;
                explorer?: string; image?: string; url?: string; x?: string;
                /** OpenSea's chain slug for the per-token art (artOf), when it isn't the chain's name */
                opensea_chain?: string;
                /** more collections of the project on the same chain (2026-10-12: Booga Bullas with the Bullas, "in one
                 *  place together"): their token n is our id offset + n (wallets, books, pot); partner.py extra */
                extra: Extra[] };
  fee_bps: number; partner_fee_to: string | null; partner_share: number; hold_flyai: number;
  /** the partner's own house token on Robinhood Chain (the house option buys its dips instead of FLYAI); null: FLYAI */
  house_token: { address: string; symbol: string } | null;
  wallets: { on: boolean };
  /** the fly chat (2026-11-13): its NFTs' chat id is id_base + our id, the desk's partnerflies.BASES (null: no chat);
   *  persona: one line of the NFT's own voice for the model */
  chat: { id_base: number | null; persona: string };
  /** merges (2026-12-21): two of a holder's NFTs, one burned at random, the other a generation up (mergeStart) */
  merge: { on: boolean };
  pool: { on: boolean; mode: string; asset: string; paper_usd: number; brains: number; rule: string; fee_bps: number;
          house_pct: number; house_dip_pct: number; launch_pct: number; epoch_days: number };
};

/** A row's config checked and filled with the defaults partner.py uses; throws a message saying what is wrong. */
export function parsePartner(row: { id: string; name: string; on: boolean; config: any }): Partner {
  const id = String(row.id ?? "");
  if (!ID.test(id)) throw new Error("id: 2-20 lowercase letters/digits, starting with a letter");
  const c = row.config ?? {};
  const col = c.collection ?? {};
  if (!ADDRESS.test(String(col.contract ?? ""))) throw new Error("collection.contract must be an address");
  if (!/^https?:\/\//.test(String(col.rpc ?? ""))) throw new Error("collection.rpc must be an http(s) URL");
  const first = Number(col.first_id ?? 1), last = Number(col.last_id ?? 0);
  if (!Number.isInteger(first) || !Number.isInteger(last) || first < 0 || first > last || last >= MAX_ID) {
    throw new Error(`collection ids must be 0 <= first_id <= last_id < ${MAX_ID}`);
  }
  const extra: Extra[] = [], spans: [number, number][] = [[first, last]];
  for (const e of Array.isArray(col.extra) ? col.extra : []) {
    const f = Number(e?.first_id ?? 1), l = Number(e?.last_id ?? 0), off = Number(e?.offset ?? 0);
    if (!ADDRESS.test(String(e?.contract ?? "")) || ![f, l, off].every(Number.isInteger) || f < 0 || f > l || off <= 0 || off + l >= MAX_ID) {
      throw new Error(`collection.extra needs contract, 0 <= first_id <= last_id, offset > 0, offset + last_id < ${MAX_ID}`);
    }
    if (spans.some(([a, b]) => off + f <= b && a <= off + l)) throw new Error(`collection.extra offset ${off} overlaps another collection's ids`);
    spans.push([off + f, off + l]);
    extra.push({ name: String(e.name || row.name || id), contract: checksumAddress(String(e.contract)), first_id: f, last_id: l, offset: off,
                 ...(e.image ? { image: String(e.image) } : {}), ...(e.url ? { url: String(e.url) } : {}),
                 ...(e.x ? { x: String(e.x).replace(/^@/, "") } : {}), ...(e.successor ? { successor: true } : {}) });
  }
  const feeTo = c.partner_fee_to ?? null;
  if (feeTo !== null && !ADDRESS.test(String(feeTo))) throw new Error("partner_fee_to must be an address or null");
  const fee = Number(c.fee_bps ?? 400), share = Number(c.partner_share ?? 0.5);
  if (!(fee >= 0 && fee <= 5000) || !(share >= 0 && share <= 1)) throw new Error("fee_bps 0..5000, partner_share 0..1");
  const pool = { on: false, mode: "paper", asset: "USDG", paper_usd: 0, brains: 1, rule: "equal", fee_bps: fee,
                 house_pct: 10, house_dip_pct: 2, launch_pct: 5, epoch_days: 7, ...(c.pool ?? {}) };
  if (pool.mode !== "paper" && pool.mode !== "live") throw new Error("pool.mode is paper or live");
  if (!RULES.includes(pool.rule)) throw new Error(`pool.rule is one of ${RULES.join(", ")}`);
  if (pool.on && pool.mode === "paper" && !(Number(pool.paper_usd) > 0)) throw new Error("a paper pool needs pool.paper_usd > 0");
  const ht = c.house_token ?? null;
  const htAddress = ht == null ? null : typeof ht === "string" ? ht : ht.address;
  if (htAddress != null && !ADDRESS.test(String(htAddress))) throw new Error("house_token.address must be an address or null");
  const hold = Number(c.hold_flyai ?? 200_000);
  if (!(hold >= 0)) throw new Error("hold_flyai must be >= 0");
  const base = c.chat?.id_base ?? CHAT_BASES[id] ?? null;
  if (base !== null && !(Number.isInteger(base) && base >= CHAT_SPAN && base % CHAT_SPAN === 0)) {
    throw new Error(`chat.id_base must be a multiple of ${CHAT_SPAN} (the desk's partnerflies.BASES)`);
  }
  return {
    id, name: String(row.name || id), on: !!row.on,
    // RUYUI keeps its own records from before it was a partner row (flytrade/vaults/ruyui.py BOOK "ruyui", 2026-11-18)
    book: id === "ruyui" ? "ruyui" : `p_${id}`,
    collection: { chain: String(col.chain ?? ""), chain_id: Number(col.chain_id ?? 0), rpc: String(col.rpc),
                  contract: checksumAddress(String(col.contract)), first_id: first, last_id: last,
                  ...(col.explorer ? { explorer: String(col.explorer) } : {}),
                  ...(col.opensea_chain ? { opensea_chain: String(col.opensea_chain) } : {}), ...(col.image ? { image: String(col.image) } : {}),
                  ...(col.url ? { url: String(col.url) } : {}), ...(col.x ? { x: String(col.x) } : {}), extra },
    fee_bps: fee, partner_fee_to: feeTo ? checksumAddress(String(feeTo)) : null, partner_share: share, hold_flyai: hold,
    house_token: htAddress ? { address: checksumAddress(String(htAddress)), symbol: String((typeof ht === "object" && ht?.symbol) || "TOKEN") } : null,
    wallets: { on: (c.wallets?.on ?? true) !== false },
    chat: { id_base: base, persona: String(c.chat?.persona ?? "").replace(/\s+/g, " ").trim().slice(0, 300) },
    merge: { on: (c.merge?.on ?? MERGE_DEFAULT.includes(id)) === true }, pool,
  };
}

/** The partners whose holders can merge unless their row says merge.on false (2026-12-21). Bullas + Booga Bullas (one
 *  row) are built but OFF until their row gets merge.on true (the user: "for boolas and boogabullas ... disable it, with a
 *  flag we will enable later, only enjoyoors for now"). */
export const MERGE_DEFAULT = ["enjoyoors"];

/** What a generation is worth (flytrade/desk/generations.py, the same table the Trader Flies' merges use and what's
 *  actually paid): the Partners pot share x1 / x2.2 / x3.3 / x4.4, the wallet's profit fee 2 points lower a generation. */
export const PERK_CAP = 3;
const capGen = (g: number) => Math.min(PERK_CAP, Math.max(0, Math.floor(g)));
export const payoutMult = (g: number) => (capGen(g) === 0 ? 1 : Math.round((capGen(g) + 1) * 1.1 * 10) / 10);
export const genFeeBps = (base: number, g: number) => Math.max(0, base - 200 * capGen(g));

/** A partner NFT's chat id = its desk id (flytrade/desk/partnerflies.py BASES), far above any Trader Fly id. */
export const CHAT_SPAN = 1_000_000_000;
export const CHAT_BASES: Record<string, number> = { bullas: 1_000_000_000, ruyui: 2_000_000_000, enjoyoors: 3_000_000_000, waifus: 4_000_000_000,
  badbunnz: 5_000_000_000, t00ns: 6_000_000_000, lpcg: 7_000_000_000 };

const word = (v: bigint | number | string) =>
  typeof v === "string" ? v.replace(/^0x/, "").toLowerCase().padStart(64, "0") : BigInt(v).toString(16).padStart(64, "0");
const ZERO = "0x0000000000000000000000000000000000000000";
const DEAD = "0x000000000000000000000000000000000000dead";   // a migration's old token (Extra.successor)
/** The collection the main one migrates into, if any. */
export const successorOf = (p: Partner): Extra | undefined => p.collection.extra.find((e) => e.successor);

/** Every collection of a partner, the main one first (offset 0). */
export function partsOf(p: Partner): Extra[] {
  const c = p.collection;
  return [{ name: p.name, contract: c.contract, first_id: c.first_id, last_id: c.last_id, offset: 0, image: c.image, url: c.url }, ...c.extra];
}
/** Our id -> its collection and its token id on that contract; null outside every collection. */
export function locate(p: Partner, n: number): { part: Extra; token: number } | null {
  if (!Number.isInteger(n)) return null;
  for (const part of partsOf(p)) if (n - part.offset >= part.first_id && n - part.offset <= part.last_id) return { part, token: n - part.offset };
  return null;
}

export function createPartners(d: PartnersDeps) {
  const { pg, HttpError } = d;
  const PARTNERS_TTL_MS = Number(d.env.PARTNERS_TTL_SEC ?? "60") * 1000;
  // the owner of one NFT, cached this long for the views (their pages poll); actions always read fresh
  const OWNER_TTL_MS = Number(d.env.PARTNER_OWNER_TTL_SEC ?? "30") * 1000;
  // a whole collection's owners (a holder's NFTs), read again after this
  const OWNERS_TTL_MS = Number(d.env.PARTNER_OWNERS_TTL_SEC ?? "600") * 1000;
  const RESWEEP_MIN_MS = 60_000;    // a holder seen holding what the last sweep missed re-sweeps at most this often
  const addressOf = (raw: string) => {
    if (!ADDRESS.test(raw)) throw new HttpError(400, "bad address");
    return checksumAddress(raw);
  };

  // ---- the partners table ------------------------------------------------------------------------------------
  // when each was added (2026-11-18, the user: RUYUI "should be last as last one added"): config.added_ms, set on a new
  // row by adminSave; the rows from before it carry their dates here
  const ADDED: Record<string, number> = { bullas: Date.UTC(2026, 9, 7), enjoyoors: Date.UTC(2026, 10, 10), waifus: Date.UTC(2026, 10, 13),
                                          ruyui: Date.UTC(2026, 10, 18) };
  const addedAt = (r: { id: string; config: any }) => Number(r.config?.added_ms ?? ADDED[r.id] ?? Number.MAX_SAFE_INTEGER);
  let table: { at: number; all: Map<string, Partner>; loading?: Promise<Map<string, Partner>> } = { at: 0, all: new Map() };
  async function partners(fresh = false): Promise<Map<string, Partner>> {
    if (!fresh && table.at && Date.now() - table.at < PARTNERS_TTL_MS) return table.all;
    table.loading ??= (async () => {
      try {
        const rows = (await pg.all<{ id: string; name: string; on: boolean; config: any }>('select id, name, "on", config from mine.partners'))
          .sort((a, b) => addedAt(a) - addedAt(b));   // the order they were added: lists, menus, the leaderboard's tabs
        const all = new Map<string, Partner>();
        for (const r of rows) {
          try { all.set(r.id, parsePartner(r)); } catch (err) { console.error(`partner ${r.id} skipped: ${(err as Error).message}`); }
        }
        table = { at: Date.now(), all };
        return all;
      } catch (err) {
        if (table.at) return table.all;               // the last copy beats an error
        throw err;
      } finally {
        table.loading = undefined;
      }
    })();
    return table.loading;
  }
  async function partnerOf(id: string): Promise<Partner> {
    const p = (await partners()).get(id);
    if (!p || !p.on) throw new HttpError(404, "no such partner");
    return p;
  }
  const tokenOf = (p: Partner, raw: string) => {
    const n = Number(raw);
    if (!locate(p, n)) throw new HttpError(400, `not a ${p.name} id`);
    return n;
  };

  // ---- owners on the NFT's chain, $FLYAI and gas on Robinhood ---------------------------------------------------
  const owners1 = new Map<string, { owner: string | null; at: number }>();
  async function ownerOf(p: Partner, n: number, fresh = false): Promise<string | null> {
    const k = `${p.id}:${n}`, hit = owners1.get(k);
    if (!fresh && hit && Date.now() - hit.at < OWNER_TTL_MS) return hit.owner;
    let owner: string | null;
    const at = locate(p, n);
    if (!at) return null;
    try {
      const ret = await rpc(p.collection.rpc, "eth_call", [{ to: at.part.contract, data: `${selector("ownerOf(uint256)")}${word(at.token)}` }, "latest"]) as string;
      owner = checksumAddress(`0x${ret.slice(-40)}`);
      if (owner === ZERO) owner = null;
      const succ = successorOf(p);
      if (owner && owner.toLowerCase() === DEAD && succ && at.part.offset === 0 && n >= succ.first_id && n <= succ.last_id) {
        // migrated: the old wallet belongs to whoever holds the same number in the successor (not minted there yet: dead)
        try {
          const r2 = await rpc(p.collection.rpc, "eth_call", [{ to: succ.contract, data: `${selector("ownerOf(uint256)")}${word(n)}` }, "latest"]) as string;
          const o2 = r2 && r2.length >= 66 ? checksumAddress(`0x${r2.slice(-40)}`) : null;
          if (o2 && o2 !== ZERO && o2.toLowerCase() !== DEAD) owner = o2;
        } catch { /* not minted there: stays at the burn address */ }
      }
    } catch (err) {
      if (/revert/i.test(String((err as Error)?.message ?? err))) owner = null;      // burned or never minted
      else throw new HttpError(502, `${p.name}'s chain can't be read right now; try again`);
    }
    owners1.set(k, { owner, at: Date.now() });
    if (owners1.size > 50_000) owners1.clear();
    return owner;
  }
  // every NFT's owner, for "my NFTs": one Multicall3 sweep per OWNERS_TTL_MS, the last one answering meanwhile
  const sweeps = new Map<string, { at: number; byOwner: Map<string, number[]> | null; loading?: Promise<Map<string, number[]>> }>();
  async function tokensOf(p: Partner, holder: string): Promise<{ tokens: number[]; at: number }> {
    const s = sweeps.get(p.id) ?? { at: 0, byOwner: null };
    sweeps.set(p.id, s);
    if (!s.byOwner || Date.now() - s.at >= OWNERS_TTL_MS) {
      s.loading ??= (async () => {
        try {
          const ids: number[] = [], calls: { to: string; data: string }[] = [];
          const sel = selector("ownerOf(uint256)");
          for (const part of partsOf(p)) {                // every collection, each token on its own contract
            for (let i = part.first_id; i <= part.last_id; i++) { ids.push(part.offset + i); calls.push({ to: part.contract, data: `${sel}${word(i)}` }); }
          }
          const out = await multicall(p.collection.rpc).batch(calls);
          const byOwner = new Map<string, number[]>();
          out.forEach((ret, k) => {
            if (!ret || ret.length < 66) return;
            const o = `0x${ret.slice(-40)}`.toLowerCase();
            if (o === ZERO) return;
            const list = byOwner.get(o) ?? [];
            list.push(ids[k]);
            byOwner.set(o, list);
          });
          await migrated(p, byOwner);
          s.at = Date.now();
          s.byOwner = byOwner;
          return byOwner;
        } finally {
          s.loading = undefined;
        }
      })();
      if (!s.byOwner) {
        try { await s.loading; } catch { throw new HttpError(502, `${p.name}'s chain can't be read right now; try again`); }
      } else {
        s.loading.catch((err) => console.error(`partner ${p.id} owners sweep: ${(err as Error)?.message ?? err}`));
      }
    }
    const tokens = s.byOwner?.get(holder.toLowerCase()) ?? [];
    // a holder the last sweep shows with none, who holds some on chain now (2026-11-21: a Bad Bunnz bought minutes
    // after a sweep stayed invisible for up to OWNERS_TTL_MS - "i can't see them"): one balanceOf per collection, and
    // a fresh sweep at once, at most every RESWEEP_MIN_MS per collection
    if (!tokens.length && s.byOwner && !s.loading && Date.now() - s.at >= RESWEEP_MIN_MS) {
      try {
        let holds = false;
        for (const part of partsOf(p)) {
          const ret = await rpc(p.collection.rpc, "eth_call", [{ to: part.contract, data: `${selector("balanceOf(address)")}${word(holder)}` }, "latest"]) as string;
          if (ret && ret.length >= 66 && BigInt(ret) > 0n) { holds = true; break; }
        }
        if (holds) {
          s.at = 0;
          return await tokensOf(p, holder);
        }
      } catch { /* (the last sweep answers) */ }
    }
    return { tokens, at: s.at };
  }
  /** A holder's successor token whose old token (the same number) is at the burn address and has a wallet still theirs
   *  (no holder yet, or them) is listed as the old id: one NFT, one wallet, the old one keeps going (Extra.successor).
   *  A successor token with its own wallet already set up stays itself. */
  async function migrated(p: Partner, byOwner: Map<string, number[]>) {
    const succ = successorOf(p);
    const dead = new Set(byOwner.get(DEAD) ?? []);
    if (!succ || !dead.size) return;
    const cands: { owner: string; s: number; n: number }[] = [];
    for (const [owner, list] of byOwner) {
      if (owner === DEAD) continue;
      for (const s of list) {
        const n = s - succ.offset;
        if (n >= succ.first_id && n <= succ.last_id && dead.has(n)) cands.push({ owner, s, n });
      }
    }
    if (!cands.length) return;
    const ids = [...new Set(cands.flatMap((c) => [`${p.book}:${c.n}`, `${p.book}:${c.s}`]))];
    const rows = await pg.all<{ id: string; holder: string | null }>(`select w.id, l.holder from mine.vault_wallets w
      left join mine.vault_ledger l on l.wallet = w.address and l.chain = ? where w.id = any(?::text[])`, p.book, `{${ids.join(",")}}`);
    const byId = new Map(rows.map((r) => [r.id, r.holder]));
    for (const c of cands) {
      if (byId.has(`${p.book}:${c.s}`) || !byId.has(`${p.book}:${c.n}`)) continue;   // its own wallet / none to carry on
      const holder = byId.get(`${p.book}:${c.n}`);
      if (holder && holder.toLowerCase() !== c.owner) continue;                     // the old wallet is someone else's
      const list = byOwner.get(c.owner)!;
      list[list.indexOf(c.s)] = c.n;
    }
  }
  async function ethWei(wallet: string): Promise<bigint> {
    return BigInt(await rpc(d.rpcUrl, "eth_getBalance", [wallet, "latest"]) as string);
  }
  /** the holding rule's $FLYAI: in the wallet, plus staked and locked (a failed stake read counts as none) */
  async function flyaiOf(wallet: string): Promise<number> {
    const [ret, staked] = await Promise.all([
      rpc(d.rpcUrl, "eth_call", [{ to: FLYAI, data: `${selector("balanceOf(address)")}${word(wallet)}` }, "latest"]) as Promise<string>,
      d.stakedOf ? d.stakedOf(wallet).catch(() => 0n) : Promise.resolve(0n)]);
    return Number((BigInt(ret) + staked) / 10n ** 14n) / 10_000;
  }

  // ---- the desk's tables --------------------------------------------------------------------------------------
  const walletOf = async (p: Partner, n: number) =>
    (await pg.one<{ address: string }>("select address from mine.vault_wallets where id = ?", `${p.book}:${n}`))?.address ?? null;
  async function tokenOfWallet(p: Partner, wallet: string): Promise<number | null> {
    const row = await pg.one<{ id: string }>("select id from mine.vault_wallets where lower(address) = lower(?) and id like ?", wallet, `${p.book}:%`);
    const m = row ? /:(\d+)$/.exec(row.id) : null;
    return m ? Number(m[1]) : null;
  }
  const ledgerOf = async (p: Partner, wallet: string) =>
    (await pg.one<Ledger>("select holder, principal_usd, locked_usd, closing from mine.vault_ledger where wallet = ? and chain = ?", wallet, p.book)) ?? null;
  const publicOf = async (key: string) =>
    (await pg.one<{ value: any }>("select value from mine.vault_public where key = ?", key))?.value ?? null;
  const settingsOf = async (p: Partner, wallet: string) =>
    (await pg.one<{ doc: any }>("select doc from mine.vault_settings where vault = ?", `${p.book}:${wallet}`))?.doc ?? null;
  const poolHolder = async (p: Partner, wallet: string) =>
    (await pg.one<{ h: any }>("select value->'holders'->? as h from mine.vault_public where key = ?", wallet.toLowerCase(), `${p.book}:pool:holders`))?.h ?? null;
  const openSetup = (p: Partner, n: number) =>
    pg.one<{ id: number; status: string }>(`select id, status from mine.vault_requests where chain = ? and kind = 'register'
      and wallet = ? and status in ('new', 'doing') order by id desc limit 1`, p.book, `${p.book}:${n}`);
  const poolPart = (h: any) => h ? { qualifies: h.qualifies ?? false, epoch_hours: h.epoch_hours ?? 0, epoch_est_usd: h.epoch_est_usd ?? 0,
                                       owed_usd: h.owed_usd ?? 0,
                                       // the stake boost the pot's payout applies (allpool.boosted_estimates, 2026-11-15)
                                       ...(h.stake_boost != null ? { stake_boost: h.stake_boost, staked_flyai: h.staked_flyai ?? 0 } : {}) } : null;

  // ---- views ------------------------------------------------------------------------------------------------------
  function summary(p: Partner) {
    return {
      id: p.id, name: p.name, book: p.book,
      collection: { chain: p.collection.chain, chain_id: p.collection.chain_id, contract: p.collection.contract,
                    first_id: p.collection.first_id, last_id: p.collection.last_id, explorer: p.collection.explorer ?? null,
                    image: p.collection.image ?? null, url: p.collection.url ?? null, x: p.collection.x ?? null,
                    extra: p.collection.extra.map((e) => ({ name: e.name, contract: e.contract, first_id: e.first_id, last_id: e.last_id,
                      offset: e.offset, image: e.image ?? null, url: e.url ?? null, x: e.x ?? null })) },
      fee_bps: p.fee_bps, hold_flyai: p.hold_flyai, house_token: p.house_token, wallets: { on: p.wallets.on },
      chat: { id_base: p.chat.id_base },                // the fly chat: an NFT's chat id is id_base + our id
      merge: { on: mergeOn(p), burn_to: DEAD },
      pool: { on: p.pool.on, mode: p.pool.mode, asset: p.pool.asset, fee_bps: p.pool.fee_bps, epoch_days: p.pool.epoch_days },
    };
  }

  /** The Fly Wallets' config shape (src/vaults.ts config) for the site's wallet panel, plus the partner. */
  async function config(p: Partner) {
    return {
      on: p.wallets.on, grant_usd: 0, starters: await publicOf("starters"), hold_flyai: p.hold_flyai, chains: [],
      partner: summary(p),
      // Perps and Elysium on partner NFT wallets too (2026-11-09, the user: "open to partners"): the desk serves them
      perps: d.env.VAULT_PERPS === "1",
      wallets: {
        chain: ROBINHOOD.chain, chain_id: ROBINHOOD.chainId, explorer: ROBINHOOD.explorer,
        deposit: [{ symbol: "ETH", native: true, decimals: 18 }, { symbol: "USDG", address: USDG, decimals: 6 }],
        withdrawals_paid_in: { symbol: "FLYAI", address: FLYAI, decimals: 18 },
        gas: { min_eth: Number(NEEDS_GAS_WEI) / 1e18, suggested_eth: SUGGESTED_GAS_ETH },
        fee: { profit_bps: p.fee_bps },
      },
    };
  }

  async function tokenView(p: Partner, n: number) {
    const [wallet, owner] = await Promise.all([walletOf(p, n), ownerOf(p, n)]);
    const [elysium, perps, zero] = await Promise.all([wallet ? publicOf(`vault:elysium:${wallet}`) : null,
      wallet && d.env.VAULT_PERPS === "1" ? publicOf(`vault:perps:${wallet}`) : null,
      wallet ? publicOf(`vault:zero:${wallet}`) : null]);         // (Zero, vzero.py: null until the desk's ZERO_LIVE)
    const [ledger, stats, settings, setup, flyai, pool, gasWei] = await Promise.all([
      wallet ? ledgerOf(p, wallet) : null, wallet ? publicOf(`vault:${p.book}:${wallet}`) : null, wallet ? settingsOf(p, wallet) : null,
      wallet ? null : openSetup(p, n), owner && p.hold_flyai > 0 ? flyaiOf(owner).catch(() => null) : null,
      owner ? poolHolder(p, owner) : null, wallet ? ethWei(wallet).catch(() => null) : null,
    ]);
    const needsGas = gasWei != null && gasWei < NEEDS_GAS_WEI;
    const holder = ledger?.holder ?? null;
    const gen = (await gensOf(p, [n]))[n]?.generation ?? 0;
    const holdOk = p.hold_flyai <= 0 ? true : flyai == null ? null : flyai >= p.hold_flyai;
    return {
      // the Fly Wallets' fly view (src/vaults.ts flyView): the site's wallet panel reads these
      fly: n, owner, wallet, chain: p.book, ledger, stats, settings, pass: null, away: [], elysium, perps, zero,
      partner: p.id, token: n, setup: setup ?? null,
      generation: gen, perks: { payout_mult: payoutMult(gen), fee_bps: genFeeBps(p.fee_bps, gen) },
      hold: { flyai, needed: p.hold_flyai, ok: holdOk },
      gas: wallet ? { eth: gasWei == null ? null : Number(gasWei) / 1e18, needs_gas: needsGas, suggested_eth: SUGGESTED_GAS_ETH } : null,
      status: !owner ? "no_owner" : !wallet ? "no_wallet" : ledger?.closing ? "closing" : !holder ? "not_funded"
        : owner.toLowerCase() !== holder.toLowerCase() ? "owner_changed"
        : holdOk === false ? "below_hold" : needsGas ? "needs_gas"
        : settings?.trading === false ? "paused" : "active",
      pool: poolPart(pool),
    };
  }

  async function holderView(p: Partner, raw: string) {
    const address = addressOf(raw);
    const [owned, flyai, pool] = await Promise.all([tokensOf(p, address), p.hold_flyai > 0 ? flyaiOf(address).catch(() => null) : null,
      poolHolder(p, address)]);
    const rows = owned.tokens.length
      ? await pg.all<{ id: string; address: string }>("select id, address from mine.vault_wallets where id = any(?::text[])",
        `{${owned.tokens.map((t) => `${p.book}:${t}`).join(",")}}`)
      : [];
    const [funded, gens, merges] = await Promise.all([pg.all<{ wallet: string; principal_usd: number; closing: boolean }>(
      "select wallet, principal_usd, closing from mine.vault_ledger where chain = ? and lower(holder) = lower(?)", p.book, address),
      gensOf(p, owned.tokens), mergeOn(p) ? mergesOf(p, address) : Promise.resolve([])]);
    return {
      address, partner: p.id, flyai,
      hold: { needed: p.hold_flyai, ok: p.hold_flyai <= 0 ? true : flyai == null ? null : flyai >= p.hold_flyai },
      tokens: owned.tokens, tokens_checked_at: owned.at ? owned.at / 1000 : null,
      wallets: rows.map((r) => ({ token: Number(r.id.slice(r.id.lastIndexOf(":") + 1)), wallet: r.address })),
      holding_money_in: funded, pool: poolPart(pool),
      // merges (2026-12-21): each owned NFT's generation (Gen 0 left out) and this holder's merges of the last week
      gens: Object.fromEntries(Object.entries(gens).map(([k, g]) => [k, g.generation])), merges,
    };
  }

  /**
   * The holder's funded NFT wallets, each with its published numbers and hourly curve, in one read (2026-11-10, the
   * user: "see graphs for bulla trading and for enjoyoors as well ... for now i only see my flies on the graph"): My
   * flies draws them next to the Trader Flies. Only wallets whose money is this holder's (a bought NFT's old wallet
   * is the seller's until it's emptied); the board leaves the curves out, a token view each would be a read per NFT.
   */
  async function holderStats(p: Partner, raw: string) {
    const address = addressOf(raw);
    const tokens = (await tokensOf(p, address)).tokens.slice(0, 200);
    const out: Record<number, unknown> = {};
    if (!tokens.length) return { address, partner: p.id, tokens: out };
    const rows = await pg.all<{ id: string; value: any }>(`select w.id, pub.value from mine.vault_wallets w
      join mine.vault_public pub on pub.key = ?::text || w.address
      where w.id = any(?::text[])`, `vault:${p.book}:`, `{${tokens.map((t) => `${p.book}:${t}`).join(",")}}`);
    for (const r of rows) {
      const s = r.value;
      if (!s || String(s.holder ?? "").toLowerCase() !== address.toLowerCase()) continue;
      out[Number(r.id.slice(r.id.lastIndexOf(":") + 1))] = {
        vault: s.vault, holder: s.holder, flies: s.flies ?? [], value: s.value ?? 0, principal: s.principal ?? 0, profit: s.profit ?? 0,
        profit_pct: s.profit_pct ?? 0, profit_24h: s.profit_24h ?? 0, profit_7d: s.profit_7d ?? 0, trades: s.trades ?? 0,
        win_rate: s.win_rate ?? null, active: s.active ?? false, closing: s.closing ?? false, curve: s.curve ?? [],
      };
    }
    return { address, partner: p.id, tokens: out };
  }

  // ---- the owner's actions (signed in) -----------------------------------------------------------------------
  async function setup(req: IncomingMessage, p: Partner, n: number) {
    if (!p.wallets.on) throw new HttpError(503, `${p.name} wallets aren't open yet`);
    const me = await d.sessionWallet(req);
    const owner = await ownerOf(p, n, true);
    if (!owner || owner.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, `only the ${p.name}'s owner can set up its wallet`);
    const wallet = await walletOf(p, n);
    if (wallet) return { token: n, wallet, status: "ready" };
    const open = await openSetup(p, n);
    if (open) return { token: n, wallet: null, request: open.id, status: open.status };
    const row = await pg.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
      values (?, ?, 'register', ?, ?::text::jsonb) returning id`, `${p.book}:${n}`, p.book, me, JSON.stringify({ token: n }));
    return { token: n, wallet: null, request: row!.id, status: "new" };
  }

  async function partnerWallet(p: Partner, raw: string): Promise<{ wallet: string; n: number }> {
    const wallet = addressOf(raw);
    const n = await tokenOfWallet(p, wallet);
    if (n == null) throw new HttpError(404, `not a ${p.name} wallet`);
    return { wallet, n };
  }

  async function saveSettings(req: IncomingMessage, p: Partner, raw: string, body: any) {
    const me = await d.sessionWallet(req);
    const doc = body?.settings;
    if (!doc || typeof doc !== "object" || Array.isArray(doc)) throw new HttpError(400, "settings must be an object");
    const text = JSON.stringify(doc);
    if (text.length > MAX_DOC) throw new HttpError(400, "settings are too long");
    const { wallet, n } = await partnerWallet(p, raw);
    const holder = (await ledgerOf(p, wallet))?.holder;
    if (holder) {
      if (holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can change its settings");
    } else if ((await ownerOf(p, n, true))?.toLowerCase() !== me.toLowerCase()) {
      throw new HttpError(403, `only the ${p.name}'s owner can set up its wallet`);
    }
    const version = (await import("node:crypto")).createHash("sha1").update(text).digest("hex").slice(0, 12);
    await pg.run(`insert into mine.vault_settings (vault, doc, version, updated_by, updated_at_ms) values (?, ?::text::jsonb, ?, ?, ?)
      on conflict (vault) do update set doc = excluded.doc, version = excluded.version, updated_by = excluded.updated_by,
      updated_at_ms = excluded.updated_at_ms`, `${p.book}:${wallet}`, text, version, me, Date.now());
    return { token: n, wallet, chain: p.book, version, settings: doc };
  }

  async function withdraw(req: IncomingMessage, p: Partner, raw: string, body: any) {
    const me = await d.sessionWallet(req);
    const bps = Number(body?.bps);
    if (!Number.isInteger(bps) || bps < 1 || bps > 10_000) throw new HttpError(400, "bps is 1..10000");
    const { wallet, n } = await partnerWallet(p, raw);
    const led = await ledgerOf(p, wallet);
    if (!led?.holder || led.holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can withdraw");
    if (led.closing) throw new HttpError(409, `this ${p.name} was sold: its money is on its way to you`);
    const open = await pg.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = ? and kind = 'withdraw'
      and status in ('new', 'doing')`, wallet, p.book);
    if (open) throw new HttpError(409, "a withdrawal is already on its way");
    const row = await pg.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
      values (?, ?, 'withdraw', ?, ?::text::jsonb) returning id`, wallet, p.book, me, JSON.stringify({ bps }));
    return { token: n, wallet, id: row!.id, status: "new" };
  }

  /** Sell one position by hand (2026-11-13, as /api/vaults/<wallet>/sell): the holder, under the partner's book. */
  async function sell(req: IncomingMessage, p: Partner, raw: string, body: any) {
    const me = await d.sessionWallet(req);
    const symbol = String(body?.symbol ?? "").trim();
    const pct = Number(body?.pct ?? 100);
    // another chain's token ("bsc:慌啥子嘛", "solana:WIF") and tickers in any script (2026-11-16: a holder's Chinese-named
    // BNB Chain token answered "which token?")
    if (!/^(?:[a-z]{2,12}:)?[\p{L}\p{N}$._-]{1,32}$/u.test(symbol)) throw new HttpError(400, "which token?");
    if (!Number.isInteger(pct) || pct < 1 || pct > 100) throw new HttpError(400, "pct is 1..100");
    const { wallet, n } = await partnerWallet(p, raw);
    const led = await ledgerOf(p, wallet);
    if (!led?.holder || led.holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can sell its positions");
    if (led.closing) throw new HttpError(409, `this ${p.name} was sold: its positions are being closed already`);
    const open = await pg.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = ? and kind = 'sell'
      and status in ('new', 'doing') and params->>'symbol' = ?`, wallet, p.book, symbol);
    if (open) throw new HttpError(409, `a sale of ${symbol} is already on its way`);
    const row = await pg.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
      values (?, ?, 'sell', ?, ?::text::jsonb) returning id`, wallet, p.book, me, JSON.stringify({ symbol, pct }));
    return { token: n, wallet, id: row!.id, status: "new" };
  }

  // ---- Elysium and Perps on a partner NFT wallet (2026-11-09): as /api/vaults/<wallet>/elysium | perps, under p.book ----
  // one of the wallet's minted NFTs sold into its best offer (vmint.py, 2026-12-14): kind nft_sell, the holder only
  async function nftSell(req: IncomingMessage, p: Partner, raw: string, body: any) {
    const me = await d.sessionWallet(req);
    const { wallet, n } = await partnerWallet(p, raw);
    const led = await ledgerOf(p, wallet);
    if (!led?.holder || led.holder.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can sell its NFTs");
    const slug = String(body?.slug ?? ""), tokenId = String(body?.token_id ?? "");
    if (!/^[a-z0-9_-]{1,120}$/.test(slug)) throw new HttpError(400, "slug is the OpenSea collection");
    if (tokenId && !/^\d{1,80}$/.test(tokenId)) throw new HttpError(400, "token_id is a number");
    const open = await pg.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = ? and kind = 'nft_sell'
      and status in ('new', 'doing')`, wallet, p.book);
    if (open) throw new HttpError(409, "an NFT sale is already on its way");
    const r = await pg.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
      values (?, ?, 'nft_sell', ?, ?::text::jsonb) returning id`, wallet, p.book, me, JSON.stringify({ slug, token_id: tokenId }));
    return { token: n, wallet, id: r!.id, status: "new" };
  }

  async function money(req: IncomingMessage, p: Partner, raw: string, body: any, what: "elysium" | "zero" | "perps") {
    const me = await d.sessionWallet(req);
    const { wallet, n } = await partnerWallet(p, raw);
    const led = await ledgerOf(p, wallet);
    const action = String(body?.action ?? "");
    let kind: string, params: Record<string, unknown> = {};
    let who: string | null = led?.holder ?? (led?.closing ? null : await ownerOf(p, n, true));
    const pre = what === "zero" ? "zero" : "ely";               // (Zero is the same book on another chain: vzero.py)
    if (what === "elysium" || what === "zero") {
      const row = await publicOf(`vault:${what}:${wallet}`);
      if (!row?.live) throw new HttpError(503, `${what === "zero" ? "Zero" : "Elysium"} isn't open for this wallet yet`);
      if (action === "in") {
        const usd = Number(body?.usd);
        if (!Number.isFinite(usd) || usd < 5 || usd > 1_000_000) throw new HttpError(400, "usd is at least 5");
        if (!led?.holder) throw new HttpError(403, "only the wallet's holder can move its money");
        if (led.closing) throw new HttpError(409, `this ${p.name} was sold: its money is on its way to you`);
        kind = `${pre}_in`; params = { usd };
      } else if (action === "out") {
        const bps = Number(body?.bps);
        if (!Number.isInteger(bps) || bps < 1 || bps > 10_000) throw new HttpError(400, "bps is 1..10000");
        who = row.holder ?? null;
        kind = `${pre}_out`; params = { bps, mode: body?.mode === "home" ? "home" : "withdraw" };
      } else throw new HttpError(400, "action is in or out");
    } else {
      if (d.env.VAULT_PERPS !== "1") throw new HttpError(503, "Perps isn't open yet");
      const markets = body?.markets === undefined ? undefined : String(body.markets);
      if (markets !== undefined && !["crypto", "stocks", "both"].includes(markets)) throw new HttpError(400, "markets is crypto, stocks or both");
      if (action === "on" || action === "set") { kind = `perp_${action}`; params = markets ? { markets } : {}; }
      else if (action === "off") kind = "perp_off";
      else if (action === "close") {                    // one position closed by its holder (2026-11-18)
        const symbol = String(body?.symbol ?? "");
        if (!/^[A-Z0-9]{1,16}$/.test(symbol)) throw new HttpError(400, "symbol is the position's market");
        kind = "perp_close"; params = { symbol };
      }
      else throw new HttpError(400, "action is on, set, off or close");
    }
    if (!who || who.toLowerCase() !== me.toLowerCase()) throw new HttpError(403, "only the wallet's holder can do this");
    const like = what === "perps" ? "perp\\_%" : `${pre}\\_%`;
    const open = await pg.one<{ id: number }>(`select id from mine.vault_requests where wallet = ? and chain = ? and kind like ?
      and status in ('new', 'doing')`, wallet, p.book, like);
    if (open) throw new HttpError(409, "a request is already on its way");
    const r = await pg.one<{ id: number }>(`insert into mine.vault_requests (wallet, chain, kind, requester, params)
      values (?, ?, ?, ?, ?::text::jsonb) returning id`, wallet, p.book, kind, me, JSON.stringify(params));
    return { token: n, wallet, id: r!.id, status: "new" };
  }

  // ---- merges (2026-12-21, the user: "the burning mechanism for flies ... do the same for Bullas and Enjoyoors, it'll
  // burn 1 randomly (sending to the 0 address as there is no actual burn function) and keep 1 ... same rates with flies").
  // The holder names two NFTs of one collection; one of them is picked at random to burn, and the pick never changes for
  // that pair (asking again can't re-roll it). The holder sends it to the burn address on its own chain (0x...dEaD: most
  // ERC-721s refuse a transfer to the zero address; a contract that allows it counts too, ownerOf then fails), and once
  // ownerOf shows it gone the kept one is one generation past the older of the two, as FlyBreeder does for flies.
  // Its wallet keeps going; the burned one's wallet pays its holder out like a sold NFT's (flytrade/vaults/partner.py).
  // mine.partner_gens is what the pot's share and the wallet fee read (flytrade/vaults/allpool.py, partner.py).
  const MERGE_DAYS = Number(d.env.PARTNER_MERGE_DAYS ?? "7");        // a merge whose burn never came is dropped after
  type MergeRow = { id: number; partner: string; keep_id: number; burn_id: number; holder: string; status: string;
                    generation: number | null; created_at: string; done_at: string | null };
  const deskIdOf = (p: Partner, n: number) => CHAT_BASES[p.id] + n;
  function mergeOn(p: Partner): boolean {
    return p.merge.on && CHAT_BASES[p.id] != null && !successorOf(p);   // (a migrated collection's dead tokens are alive)
  }
  async function gensOf(p: Partner, ids: number[]): Promise<Record<number, { generation: number; merges: number }>> {
    if (!ids.length || CHAT_BASES[p.id] == null) return {};
    const rows = await pg.all<{ token: number; generation: number; merges: number }>(
      "select token, generation, merges from mine.partner_gens where partner = ? and token = any(?::bigint[])", p.id, `{${ids.join(",")}}`);
    return Object.fromEntries(rows.filter((r) => r.generation > 0).map((r) => [Number(r.token), { generation: r.generation, merges: r.merges }]));
  }
  function mergeView(p: Partner, r: MergeRow) {
    const at = locate(p, Number(r.burn_id));
    return { id: Number(r.id), partner: p.id, keep: Number(r.keep_id), burn: Number(r.burn_id), holder: r.holder, status: r.status,
             generation: r.generation, created_at: r.created_at, done_at: r.done_at,
             // what the holder's wallet sends: transferFrom(holder, burn_to, burn_token) on burn_contract, chain chain_id
             chain_id: p.collection.chain_id, burn_contract: at?.part.contract ?? null, burn_token: at?.token ?? null, burn_to: DEAD };
  }
  async function mergesOf(p: Partner, holder: string) {
    const rows = await pg.all<MergeRow>(`select * from mine.partner_merges where partner = ? and holder = ?
      and (status = 'pending' or created_at > now() - interval '7 days') order by id desc limit 20`, p.id, holder.toLowerCase());
    return rows.map((r) => mergeView(p, r));
  }
  const burned = (o: string | null) => !o || o.toLowerCase() === DEAD;
  async function mergeStart(req: IncomingMessage, p: Partner, body: any) {
    if (!mergeOn(p)) throw new HttpError(503, `${p.name} merges aren't open`);
    const me = (await d.sessionWallet(req)).toLowerCase();
    const a = tokenOf(p, String(body?.a ?? "")), b = tokenOf(p, String(body?.b ?? ""));
    if (a === b) throw new HttpError(400, "pick two different NFTs");
    const la = locate(p, a)!, lb = locate(p, b)!;
    if (la.part.contract !== lb.part.contract) throw new HttpError(400, `both have to be ${la.part.name}`);
    const [oa, ob] = await Promise.all([ownerOf(p, a, true), ownerOf(p, b, true)]);
    if (oa?.toLowerCase() !== me || ob?.toLowerCase() !== me) throw new HttpError(403, "both NFTs have to be in your wallet");
    const lo = Math.min(a, b), hi = Math.max(a, b);
    const row = await pg.tx(async (q) => {
      const open = await q.all<MergeRow>(`select * from mine.partner_merges where partner = ? and status = 'pending'
        and (keep_id = any(?::bigint[]) or burn_id = any(?::bigint[]))`, p.id, `{${lo},${hi}}`, `{${lo},${hi}}`);
      const same = open.find((r) => Math.min(Number(r.keep_id), Number(r.burn_id)) === lo && Math.max(Number(r.keep_id), Number(r.burn_id)) === hi);
      if (same) {
        if (same.holder !== me) await q.run("update mine.partner_merges set holder = ? where id = ?", me, same.id);
        return { ...same, holder: me };
      }
      if (open.length) {
        const busy = [lo, hi].find((n) => open.some((r) => Number(r.keep_id) === n || Number(r.burn_id) === n))!;
        throw new HttpError(409, `${p.name} #${locate(p, busy)?.token ?? busy} is in another merge: finish that one first`);
      }
      // the pair's first pick stands for good: asking again (after it expired) can't re-roll which one burns
      const before = await q.one<{ keep_id: number; burn_id: number }>(`select keep_id, burn_id from mine.partner_merges
        where partner = ? and least(keep_id, burn_id) = ? and greatest(keep_id, burn_id) = ? order by id limit 1`, p.id, lo, hi);
      const heads = randomInt(2) === 1;
      const keep = before ? Number(before.keep_id) : heads ? a : b, burn = before ? Number(before.burn_id) : heads ? b : a;
      return (await q.one<MergeRow>(`insert into mine.partner_merges (partner, keep_id, burn_id, holder) values (?, ?, ?, ?)
        returning *`, p.id, keep, burn, me))!;
    }, `pmerge:${p.id}:${lo}`, `pmerge:${p.id}:${hi}`);
    return mergeView(p, row);
  }
  /** Look at a pending merge on chain: its burned NFT gone -> done (the kept one a generation up); the kept one gone
   *  instead -> void (nothing changes); neither after MERGE_DAYS -> expired. */
  async function mergeCheck(p: Partner, r: MergeRow): Promise<MergeRow> {
    if (r.status !== "pending") return r;
    const keep = Number(r.keep_id), burn = Number(r.burn_id);
    const [ok, ob] = await Promise.all([ownerOf(p, keep, true), ownerOf(p, burn, true)]);
    if (burned(ok)) {
      return (await pg.one<MergeRow>(`update mine.partner_merges set status = 'void', done_at = now() where id = ? and status = 'pending'
        returning *`, r.id)) ?? r;
    }
    if (!burned(ob)) {
      if (Date.now() - new Date(r.created_at).getTime() < MERGE_DAYS * 86_400_000) return r;
      return (await pg.one<MergeRow>(`update mine.partner_merges set status = 'expired', done_at = now() where id = ? and status = 'pending'
        returning *`, r.id)) ?? r;
    }
    return pg.tx(async (q) => {
      const cur = await q.one<MergeRow>("select * from mine.partner_merges where id = ? for update", r.id);
      if (!cur || cur.status !== "pending") return cur ?? r;
      const g = await q.all<{ token: number; generation: number; merges: number }>(
        "select token, generation, merges from mine.partner_gens where partner = ? and token = any(?::bigint[])", p.id, `{${keep},${burn}}`);
      const gk = g.find((x) => Number(x.token) === keep), gb = g.find((x) => Number(x.token) === burn);
      const gen = Math.max(gk?.generation ?? 0, gb?.generation ?? 0) + 1;
      await q.run(`insert into mine.partner_gens (desk_id, partner, token, generation, merges, updated_at) values (?, ?, ?, ?, ?, now())
        on conflict (desk_id) do update set generation = excluded.generation, merges = excluded.merges, updated_at = now()`,
        deskIdOf(p, keep), p.id, keep, gen, (gk?.merges ?? 0) + 1);
      return (await q.one<MergeRow>(`update mine.partner_merges set status = 'done', generation = ?, done_at = now() where id = ?
        returning *`, gen, r.id))!;
    }, `pmerge:${p.id}:${Math.min(keep, burn)}`, `pmerge:${p.id}:${Math.max(keep, burn)}`);
  }
  async function mergeCheckOne(p: Partner, id: number) {
    const r = await pg.one<MergeRow>("select * from mine.partner_merges where id = ? and partner = ?", id, p.id);
    if (!r) throw new HttpError(404, "no such merge");
    return mergeView(p, await mergeCheck(p, r));
  }
  /** The holder drops a merge they won't burn for (its NFTs free for another; the pair's pick stays the same). */
  async function mergeCancel(req: IncomingMessage, p: Partner, id: number) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const r = await pg.one<MergeRow>("select * from mine.partner_merges where id = ? and partner = ?", id, p.id);
    if (!r) throw new HttpError(404, "no such merge");
    if (r.holder !== me) throw new HttpError(403, "only the holder who asked can drop it");
    const seen = await mergeCheck(p, r);                // a burn already made counts
    if (seen.status !== "pending") return mergeView(p, seen);
    return mergeView(p, (await pg.one<MergeRow>(`update mine.partner_merges set status = 'expired', done_at = now() where id = ?
      and status = 'pending' returning *`, id)) ?? seen);
  }
  /** The watcher: every pending merge looked at once a minute (the site also asks right after the burn's receipt). */
  let ticking = false;
  async function mergeTick() {
    if (ticking) return;
    ticking = true;
    try {
      const rows = await pg.all<MergeRow>("select * from mine.partner_merges where status = 'pending' order by id limit 200");
      const all = await partners();
      for (const r of rows) {
        const p = all.get(r.partner);
        if (!p) continue;
        try { await mergeCheck(p, r); } catch (err) { console.error(`partner merge ${r.id}: ${(err as Error)?.message ?? err}`); }
      }
    } catch (err) {
      console.error(`partner merges: ${(err as Error)?.message ?? err}`);
    } finally {
      ticking = false;
    }
  }
  function start() {
    setInterval(() => void mergeTick(), Number(d.env.PARTNER_MERGE_TICK_SEC ?? "60") * 1000).unref();
  }

  // ---- admin: add or change a partner (no deploy: both processes re-read the table) ------------------------------
  async function adminList() {
    const rows = await pg.all<any>('select id, name, "on", config, updated_at_ms from mine.partners order by id');
    return { partners: rows.map((r) => { try { parsePartner(r); return { ...r, ok: true }; } catch (err) { return { ...r, ok: false, error: (err as Error).message }; } }) };
  }
  async function adminSave(id: string, body: any) {
    if (!ID.test(id)) throw new HttpError(400, "id: 2-20 lowercase letters/digits, starting with a letter");
    const old = await pg.one<any>('select name, "on", config from mine.partners where id = ?', id);
    const row = { id, name: String(body?.name ?? old?.name ?? id), on: body?.on ?? old?.on ?? false, config: body?.config ?? old?.config };
    if (row.config && !old && row.config.added_ms == null && !ADDED[id]) row.config = { ...row.config, added_ms: Date.now() };
    if (!row.config) throw new HttpError(400, "config is required for a new partner");
    let p: Partner;
    try { p = parsePartner(row); } catch (err) { throw new HttpError(400, (err as Error).message); }
    await pg.run(`insert into mine.partners (id, name, "on", config, updated_at_ms) values (?, ?, ?, ?::text::jsonb, ?)
      on conflict (id) do update set name = excluded.name, "on" = excluded."on", config = excluded.config,
      updated_at_ms = excluded.updated_at_ms`, id, row.name, !!row.on, JSON.stringify(row.config), Date.now());
    await partners(true);
    sweeps.delete(id);
    return { saved: summary(p), on: !!row.on };
  }

  // ---- each NFT's own art (2026-10-12, the user: "the bullas ... show the collection's icon to all of them") ---------
  // From OpenSea (OPENSEA_API_KEY; the Bullas metadata on IPFS isn't served by the public gateways), cached hard as
  // its API is rate-limited (the user: "it has limits, so use caching"): the whole collection is listed (200 a page)
  // at most once a day and kept in vault_public "art:<book>", so a restart reads the database, not OpenSea; a token
  // the listing missed is read on its own once (a miss is remembered for a day too). A failed listing waits 30 min.
  const OPENSEA_CHAINS: Record<string, string> = { berachain: "bera_chain", ethereum: "ethereum", base: "base",
    arbitrum: "arbitrum", abstract: "abstract", polygon: "matic", bsc: "bsc", apechain: "ape_chain" };
  const ART_TTL_MS = 86_400_000, ART_RETRY_MS = 30 * 60_000, ART_SAVE_MS = 5 * 60_000;
  // urls by OUR id (offset + token, see locate); listedAt per contract (a collection added later gets listed at once)
  type Art = { urls: Map<number, string | null>; missAt: Map<number, number>; listedAt: Map<string, number>; triedAt: number;
               loading: Promise<void> | null; listing: Promise<void> | null; savedAt: number; dirty: boolean };
  const arts = new Map<string, Art>();
  async function opensea(path: string): Promise<any> {
    const key = d.env.OPENSEA_API_KEY;
    if (!key) throw new Error("no OPENSEA_API_KEY");
    const r = await fetch(`https://api.opensea.io/api/v2${path}`, { headers: { "x-api-key": key }, signal: AbortSignal.timeout(20_000) });
    if (r.status === 404) return null;
    if (!r.ok) throw new Error(`opensea ${r.status}`);
    return r.json();
  }
  const imageOf = (n: any): string | null => {
    const u = String(n?.display_image_url || n?.image_url || "");
    return /^https:\/\//.test(u) ? u : null;
  };
  async function saveArt(p: Partner, art: Art): Promise<void> {
    art.savedAt = Date.now(); art.dirty = false;
    const urls = Object.fromEntries([...art.urls].filter(([, u]) => u));
    await pg.run(`insert into mine.vault_public (key, value, updated_at) values (?, ?::text::jsonb, now())
      on conflict (key) do update set value = excluded.value, updated_at = now()`,
      `art:${p.book}`, JSON.stringify({ listed: Object.fromEntries(art.listedAt), urls }));
  }
  async function artOf(p: Partner, ids: number[]): Promise<Record<number, string | null>> {
    const c = p.collection, chain = c.opensea_chain ?? OPENSEA_CHAINS[c.chain] ?? c.chain;
    const base = (contract: string) => `/chain/${chain}/contract/${contract.toLowerCase()}/nfts`;
    let art = arts.get(p.id);
    if (!art) {
      const a: Art = art = { urls: new Map(), missAt: new Map(), listedAt: new Map(), triedAt: 0, loading: null, listing: null, savedAt: 0, dirty: false };
      arts.set(p.id, a);
      a.loading = publicOf(`art:${p.book}`).then((v) => {
        for (const [k, u] of Object.entries(v?.urls ?? {})) a.urls.set(Number(k), String(u));
        for (const [k, at] of Object.entries(v?.listed ?? {})) a.listedAt.set(k.toLowerCase(), Number(at));
        if (v?.listed_at) a.listedAt.set(c.contract.toLowerCase(), Number(v.listed_at));   // the first rows: the main collection only
      }).catch(() => {});
    }
    const a = art;
    await a.loading;
    const now = Date.now();
    const stale = partsOf(p).filter((part) => now - (a.listedAt.get(part.contract.toLowerCase()) ?? 0) > ART_TTL_MS);
    if (!a.listing && stale.length && now - a.triedAt > ART_RETRY_MS && d.env.OPENSEA_API_KEY) {
      a.triedAt = now;
      a.listing = (async () => {
        for (const part of stale) {
          let next: string | null = null;
          for (let page = 0; page < 200; page++) {
            const r = await opensea(`${base(part.contract)}?limit=200${next ? `&next=${encodeURIComponent(next)}` : ""}`);
            for (const n of r?.nfts ?? []) { const u = imageOf(n); if (u) a.urls.set(part.offset + Number(n.identifier), u); }
            if (!(next = r?.next ?? null)) break;
          }
          a.listedAt.set(part.contract.toLowerCase(), Date.now());
          await saveArt(p, a);
        }
      })().catch((e) => console.error(`partner ${p.id} art: ${String(e).slice(0, 200)}`)).finally(() => { a.listing = null; });
    }
    // the page's own tokens the listing doesn't have (yet): read alone, a few per call, each at most once a day
    const missing = ids.filter((n) => !a.urls.has(n) && now - (a.missAt.get(n) ?? 0) > ART_TTL_MS).slice(0, 6);
    if (missing.length && d.env.OPENSEA_API_KEY) {
      await Promise.all(missing.map(async (n) => {
        a.missAt.set(n, now);
        const at = locate(p, n);
        if (!at) return;
        try { const u = imageOf((await opensea(`${base(at.part.contract)}/${at.token}`))?.nft); if (u) { a.urls.set(n, u); a.dirty = true; } } catch { /* collection image */ }
      }));
      if (a.dirty && !a.listing && now - a.savedAt > ART_SAVE_MS) void saveArt(p, a).catch(() => {});
    }
    return Object.fromEntries(ids.map((n) => [n, a.urls.get(n) ?? null]));
  }

  // ---- the fly chat (src/flychat.ts, 2026-11-13, the user: "add it" - partner NFTs chat like flies) ------------------
  // A partner NFT's chat id is its desk id: chat.id_base + our id. The chat reads the token view (the fly view's shape),
  // its log, and the holder's NFTs for the inbox; cards go to /api/partners/<id>/wallet/<w>/settings|withdraw.
  async function chatPartner(chat: number): Promise<{ p: Partner; n: number } | null> {
    if (!Number.isInteger(chat) || chat < CHAT_SPAN) return null;
    for (const p of (await partners()).values()) {
      const b = p.chat.id_base;
      if (b == null || !p.on || !p.wallets.on || chat < b || chat >= b + CHAT_SPAN) continue;
      return locate(p, chat - b) ? { p, n: chat - b } : null;
    }
    return null;
  }
  const whoOf = (p: Partner, n: number, image: string | null) => {
    const at = locate(p, n);
    return { partner: p.id, book: p.book, name: at && at.part.offset ? at.part.name : p.name, token: at?.token ?? n, n,
             chat: p.chat.id_base! + n, chain: p.collection.chain, persona: p.chat.persona, hold_flyai: p.hold_flyai,
             image: image ?? at?.part.image ?? p.collection.image ?? null, page: `/traderflies/partner?p=${p.id}&n=${n}` };
  };
  const artFor = async (p: Partner, ids: number[]) => (ids.length ? await artOf(p, ids).catch(() => ({} as Record<number, string | null>)) : {});
  /** The token view for a chat id (null: not a partner NFT), with who it is. */
  async function chatView(chat: number) {
    const at = await chatPartner(chat);
    if (!at) return null;
    const [view, art] = await Promise.all([tokenView(at.p, at.n), artFor(at.p, [at.n])]);
    return { ...view, fly: chat, who: whoOf(at.p, at.n, art[at.n] ?? null) };
  }
  /** Who the chat ids are (the inbox's names and pictures). */
  async function chatWho(chats: number[]) {
    const out = new Map<number, ReturnType<typeof whoOf>>();
    const by = new Map<Partner, number[]>();
    for (const c of chats) {
      const at = await chatPartner(c);
      if (at) by.set(at.p, [...(by.get(at.p) ?? []), at.n]);
    }
    for (const [p, ns] of by) {
      const art = await artFor(p, ns.slice(0, 60));
      for (const n of ns) out.set(p.chat.id_base! + n, whoOf(p, n, art[n] ?? null));
    }
    return out;
  }
  /** The partner NFTs this wallet can talk to: its money is in them, or it owns them while nobody's money is. */
  async function chatMine(me: string): Promise<{ chat: number; funded: boolean }[]> {
    const out = new Map<number, boolean>();
    for (const p of (await partners()).values()) {
      if (p.chat.id_base == null || !p.on || !p.wallets.on) continue;
      const funded = await pg.all<{ id: string }>(`select w.id from mine.vault_ledger l join mine.vault_wallets w on w.address = l.wallet
        where l.chain = ? and lower(l.holder) = lower(?) and not l.closing and w.id like ?`, p.book, me, `${p.book}:%`);
      for (const r of funded) out.set(p.chat.id_base + Number(r.id.slice(r.id.lastIndexOf(":") + 1)), true);
      const owned = await tokensOf(p, me).catch(() => ({ tokens: [] as number[] }));
      if (!owned.tokens.length) continue;
      const rows = await pg.all<{ id: string; holder: string | null }>(`select w.id, l.holder from mine.vault_wallets w
        left join mine.vault_ledger l on l.wallet = w.address and l.chain = ? and not l.closing where w.id = any(?::text[])`,
        p.book, `{${owned.tokens.map((t) => `${p.book}:${t}`).join(",")}}`);
      for (const r of rows) {
        if (r.holder && r.holder.toLowerCase() !== me.toLowerCase()) continue;     // someone else's money is in it
        const c = p.chat.id_base + Number(r.id.slice(r.id.lastIndexOf(":") + 1));
        if (!out.has(c)) out.set(c, false);
      }
    }
    return [...out].map(([chat, funded]) => ({ chat, funded }));
  }

  // ---- feeding a partner NFT's pot share into its own wallet (mine.partner_feed; flytrade/vaults/allpool.py reads it) ----
  async function potTokens(wallet: string): Promise<number[]> {
    const h = await pg.one<{ h: any }>("select value->'holders'->? as h from mine.vault_public where key = 'p_partners:pool:holders'", wallet);
    return ((h?.h?.tokens ?? []) as unknown[]).map(Number).filter((n) => Number.isFinite(n));
  }
  async function feedOf(wallet: string) {
    const tokens = await potTokens(wallet);
    const on = new Set((await pg.all<{ desk_id: string }>(
      'select desk_id::text as desk_id from mine.partner_feed where "on" and owner = ?', wallet)).map((r) => Number(r.desk_id)));
    return { tokens: tokens.map((fly) => ({ fly, on: on.has(fly) })) };
  }
  async function setFeed(req: IncomingMessage, body: any) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const fly = Number(body?.fly), on = body?.on === true;
    if (!Number.isSafeInteger(fly) || fly < 1_000_000_000) throw new HttpError(400, "which partner NFT?");
    if (!(await potTokens(me)).includes(fly)) throw new HttpError(403, "only an NFT of yours that counts in the Partners pot");
    await pg.run(`insert into mine.partner_feed (desk_id, owner, "on", updated_at) values (?, ?, ?, now())
      on conflict (desk_id) do update set owner = excluded.owner, "on" = excluded."on", updated_at = now()`, fly, me, on);
    return feedOf(me);
  }

  // ---- routes ----------------------------------------------------------------------------------------------------
  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    const p = url.pathname;
    let m: RegExpExecArray | null;
    if (req.method === "GET") {
      if (p === "/api/partners") {
        return d.send(res, 200, { partners: [...(await partners()).values()].filter((x) => x.on).map(summary) }), true;
      }
      if (p === "/api/admin/partners") { d.adminOnly(req); return d.send(res, 200, await adminList()), true; }
      // the Fly Pool's pot (flytrade/vaults/vpool.py, POOL-PLAN.md, 2026-11-19): admin only - members see their own part
      if (p === "/api/admin/flypool") {
        d.adminOnly(req);
        const pot = (await publicOf("flypool:pot")) ?? { starting: true, members: {} };
        const w = String(pot?.wallet ?? "");
        const stats = ADDRESS.test(w) ? (await publicOf(`vault:p_flypool_pool:${w}`)) ?? {} : {};
        const log = ADDRESS.test(w) && d.walletLog ? await d.walletLog(w) : { rows: [] };
        return d.send(res, 200, { pot, stats, log }), true;
      }
      // the Partners pot (flytrade/vaults/allpool.py, 2026-11-13): one pot for every collection's activated NFTs
      if (p === "/api/partners-pool") {
        return d.send(res, 200, (await publicOf("p_partners:pool")) ?? { partner: "partners", starting: true, epochs: [], curve: [] }), true;
      }
      // its wallet's published numbers (holdings) and its log (trades), for the Fly Desk page's Partners view
      if (p === "/api/partners-pool/stats" || p === "/api/partners-pool/log") {
        const w = String((await publicOf("p_partners:pool"))?.wallet ?? "");
        if (!ADDRESS.test(w)) return d.send(res, 200, p.endsWith("/log") ? { rows: [] } : {}), true;
        if (p.endsWith("/stats")) return d.send(res, 200, (await publicOf(`vault:p_partners_pool:${w}`)) ?? {}), true;
        return d.send(res, 200, d.walletLog ? await d.walletLog(w) : { rows: [] }), true;
      }
      if (p === "/api/partners-pool/holders") {
        return d.send(res, 200, (await publicOf("p_partners:pool:holders")) ?? { holders: {} }), true;
      }
      if ((m = /^\/api\/partners-pool\/holder\/(0x[0-9a-fA-F]{40})$/.exec(p))) {
        const h = await pg.one<{ h: any }>("select value->'holders'->? as h from mine.vault_public where key = 'p_partners:pool:holders'",
          m[1].toLowerCase());
        return d.send(res, 200, { address: addressOf(m[1]), pool: poolPart(h?.h ?? null) }), true;
      }
      // feeding (2026-11-14, the user: partners "should be able to claim & stake and also feed"): which of a wallet's
      // NFTs in the pot have feeding on - their weekly share goes into the NFT's own wallet instead of the claim
      if ((m = /^\/api\/partners-pool\/feed\/(0x[0-9a-fA-F]{40})$/.exec(p))) {
        return d.send(res, 200, await feedOf(m[1].toLowerCase())), true;
      }
      if ((m = /^\/api\/partners-pool\/epochs\/(\d{1,5})$/.exec(p))) {
        const e = await publicOf(`p_partners:pool:epoch:${Number(m[1])}`);
        if (!e) throw new HttpError(404, "no such epoch");
        return d.send(res, 200, e), true;
      }
      if ((m = /^\/api\/partners\/([a-z][a-z0-9]{1,19})(\/.*)?$/.exec(p))) {
        const pa = await partnerOf(m[1]);
        const rest = m[2] ?? "";
        let r: RegExpExecArray | null;
        if (rest === "" || rest === "/config") return d.send(res, 200, await config(pa)), true;
        if ((r = /^\/token\/(\d{1,7})$/.exec(rest))) return d.send(res, 200, await tokenView(pa, tokenOf(pa, r[1]))), true;
        if ((r = /^\/wallet\/(0x[0-9a-fA-F]{40})$/.exec(rest))) return d.send(res, 200, await tokenView(pa, (await partnerWallet(pa, r[1])).n)), true;
        if ((r = /^\/holder\/(0x[0-9a-fA-F]{40})$/.exec(rest))) return d.send(res, 200, await holderView(pa, r[1])), true;
        if ((r = /^\/holder\/(0x[0-9a-fA-F]{40})\/stats$/.exec(rest))) return d.send(res, 200, await holderStats(pa, r[1])), true;
        if (rest === "/art") {                        // ?ids=1,2,3 -> {art: {id: image url | null}}
          const ids = [...new Set((url.searchParams.get("ids") ?? "").split(",").filter((x) => /^\d{1,7}$/.test(x)).map(Number))]
            .filter((n) => locate(pa, n)).slice(0, 60);
          return d.send(res, 200, { art: await artOf(pa, ids) }), true;
        }
        if ((r = /^\/merges\/(0x[0-9a-fA-F]{40})$/.exec(rest))) return d.send(res, 200, { merges: await mergesOf(pa, addressOf(r[1])) }), true;
        if (rest === "/gens") {                       // ?ids=1,2,3 -> {gens: {id: generation}} (Gen 0 left out)
          const ids = [...new Set((url.searchParams.get("ids") ?? "").split(",").filter((x) => /^\d{1,7}$/.test(x)).map(Number))]
            .filter((n) => locate(pa, n)).slice(0, 200);
          const g = await gensOf(pa, ids);
          return d.send(res, 200, { gens: Object.fromEntries(Object.entries(g).map(([k, v]) => [k, v.generation])) }), true;
        }
        if (rest === "/leaderboard") return d.send(res, 200, (await publicOf(`leaderboard:${pa.book}`)) ?? { all: [], d7: [], h24: [] }), true;
        if (rest === "/pool") {
          return d.send(res, 200, (await publicOf(`${pa.book}:pool`)) ?? { partner: pa.id, mode: pa.pool.mode, asset: pa.pool.asset,
            fee_bps: pa.pool.fee_bps, epoch_days: pa.pool.epoch_days, hold_flyai: pa.hold_flyai, epochs: [], curve: [], starting: true }), true;
        }
        if ((r = /^\/pool\/epochs\/(\d{1,5})$/.exec(rest))) {
          const e = await publicOf(`${pa.book}:pool:epoch:${Number(r[1])}`);
          if (!e) throw new HttpError(404, "no such epoch");
          return d.send(res, 200, e), true;
        }
        throw new HttpError(404, "not found");
      }
    }
    if (req.method === "POST") {
      if (p === "/api/partners-pool/feed") return d.send(res, 200, await setFeed(req, await d.readJson(req))), true;
      if ((m = /^\/api\/admin\/partners\/([^/]+)$/.exec(p))) { d.adminOnly(req); return d.send(res, 200, await adminSave(m[1], await d.readJson(req))), true; }
      if ((m = /^\/api\/partners\/([a-z][a-z0-9]{1,19})\/merge$/.exec(p))) {
        const pa = await partnerOf(m[1]);
        return d.send(res, 200, await mergeStart(req, pa, await d.readJson(req))), true;
      }
      if ((m = /^\/api\/partners\/([a-z][a-z0-9]{1,19})\/merge\/(\d{1,12})\/(check|cancel)$/.exec(p))) {
        const pa = await partnerOf(m[1]);
        return d.send(res, 200, m[3] === "check" ? await mergeCheckOne(pa, Number(m[2])) : await mergeCancel(req, pa, Number(m[2]))), true;
      }
      if ((m = /^\/api\/partners\/([a-z][a-z0-9]{1,19})\/token\/(\d{1,7})\/setup$/.exec(p))) {
        const pa = await partnerOf(m[1]);
        return d.send(res, 200, await setup(req, pa, tokenOf(pa, m[2]))), true;
      }
      if ((m = /^\/api\/partners\/([a-z][a-z0-9]{1,19})\/wallet\/(0x[0-9a-fA-F]{40})\/(settings|withdraw|elysium|zero|perps|sell|nft)$/.exec(p))) {
        const pa = await partnerOf(m[1]);
        const body = await d.readJson(req);
        if (m[3] === "sell") return d.send(res, 200, await sell(req, pa, m[2], body)), true;
        if (m[3] === "nft") return d.send(res, 200, await nftSell(req, pa, m[2], body)), true;
        if (m[3] === "elysium" || m[3] === "zero" || m[3] === "perps") return d.send(res, 200, await money(req, pa, m[2], body, m[3])), true;
        return d.send(res, 200, await (m[3] === "settings" ? saveSettings : withdraw)(req, pa, m[2], body)), true;
      }
    }
    return false;
  }

  async function followWallet(id: string, token: number): Promise<{ wallet: string; vault: string; owner: string | null; holder: string | null } | null> {
    const p = await partnerOf(id);
    if (!locate(p, token)) return null;
    const [wallet, owner] = await Promise.all([walletOf(p, token), ownerOf(p, token, true)]);
    if (!wallet) return null;
    const holder = (await ledgerOf(p, wallet))?.holder?.toLowerCase() ?? null;
    return { wallet: wallet.toLowerCase(), vault: `${p.book}:${wallet.toLowerCase()}`, owner: owner?.toLowerCase() ?? null, holder };
  }
  async function followCandidates(req: IncomingMessage) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const ps = [...(await partners()).values()].filter((p) => p.on && p.wallets.on);
    const out: { partner: string; name: string; token: number; wallet: string }[] = [];
    for (const p of ps) {
      const owned = await tokensOf(p, me);
      for (const token of owned.tokens) {
        const wallet = await walletOf(p, token);
        if (wallet) out.push({ partner: p.id, name: p.name, token, wallet: wallet.toLowerCase() });
      }
    }
    return out;
  }

  return { route, partners, start, mergeTick, followWallet, followCandidates, chatView, chatWho, chatMine,
           /** a partner's config view (/api/partners/<id>/config), for src/ruyui.ts's alias */
           configOf: async (id: string) => config(await partnerOf(id)) };
}
