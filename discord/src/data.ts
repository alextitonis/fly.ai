// The live numbers the commands show, from the same public sources the website reads. Every answer is kept for
// CACHE_MS, so a busy channel is still one request per source a minute.
const CACHE_MS = 60_000;
const cache = new Map<string, { at: number; value: unknown }>();
const inflight = new Map<string, Promise<unknown>>();

export const SITE = "https://flyaiworld.com";
export const FLYAI = "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C";   // the only $FLYAI (Robinhood Chain), docs/token.html
// the mine server's public reads through the site (vercel.json /mapi/*): Vercel's edge keeps each answer ~30 s, as for the pages
const MINE = "https://www.flyaiworld.com/mapi";
const DESK = "https://flytrade-desk.fly.dev";

async function getJSON<T>(url: string): Promise<T> {
  const hit = cache.get(url);
  if (hit && Date.now() - hit.at < CACHE_MS) return hit.value as T;
  const flying = inflight.get(url);
  if (flying) return flying as Promise<T>;   // one request per source, however busy the channel
  const run = (async (): Promise<T> => {
    try {
      const res = await fetch(url, { headers: { accept: "application/json" }, signal: AbortSignal.timeout(30_000) });
      if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
      const value = (await res.json()) as T;
      for (const [k, v] of cache) if (Date.now() - v.at >= CACHE_MS) cache.delete(k);
      cache.set(url, { at: Date.now(), value });
      return value;
    } catch (err) {
      if (hit) return hit.value as T;   // a slow or restarting source: the last answer beats none
      throw err;
    } finally {
      inflight.delete(url);
    }
  })();
  inflight.set(url, run);
  return run;
}

// ---------------------------------------------------------------- $FLYAI price (DexScreener, the deepest pool)
export type Pair = {
  url: string;
  dexId: string;
  priceUsd?: string;
  priceChange?: { h1?: number; h6?: number; h24?: number };
  volume?: { h24?: number };
  liquidity?: { usd?: number };
  marketCap?: number;
  chainId?: string;
  baseToken?: { address?: string };
};

export async function flyaiPair(): Promise<Pair | null> {
  const d = await getJSON<{ pairs: Pair[] | null }>(`https://api.dexscreener.com/latest/dex/tokens/${FLYAI}`);
  // only pools where $FLYAI is the base token on Robinhood: a deeper X/FLYAI pool would quote X's price (from #428)
  const pairs = (d.pairs ?? []).filter((p) => p.chainId === "robinhood" && p.baseToken?.address?.toLowerCase() === FLYAI.toLowerCase())
    .sort((a, b) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0));
  return pairs[0] ?? null;
}

// ---------------------------------------------------------------- $FLYAI supply (mine/src/supply.ts: on chain, burns lower it)
export type Supply = {
  total: string;         // whole tokens as decimal strings
  circulating: string;   // total minus the Pons locker and 0x…dEaD
  burned: string;
  minted: string;
  excluded: { label: string; balance: string }[];
};

export const supply = () => getJSON<Supply>(`${MINE}/api/supply`);

// ---------------------------------------------------------------- the Fly Desk (flytrade/desk/publish.py site_view)
export type Desk = {
  updated: string;
  pot_usd: number;
  capital_usd: number;
  positions: Record<string, { rows: { symbol: string; value_usd: number; pnl_pct: number; price?: number }[] }>;
  ath?: { pot_usd: number; at: string };
  recent_trades: { at: string; book: string; symbol: string; side: string; usd: number }[];
  fills?: { trades: number };
  universe?: { tokens: number };
  payout?: { settles_at: number; holders_usd: number };
  labels?: Record<string, string>;   // Azuro bet ids -> "Team A – Team B (market)"
  launches?: { items: Launch[] };
  alpha?: { fomo?: { at: number; tokens: FomoToken[] }; found?: Found[] };   // flytrade/desk engine.alpha_fomo / alpha_found
  chains?: { azuro?: { bets?: OpenBet[]; settled?: SettledBet[] } };          // publish.chain_view: poly_bets, poly_settled
};
/** An open bet (publish.poly_bets): stake, odds = cost per share (1/odds is the multiple), pays if right, ends (unix s). */
export type OpenBet = { book: string; symbol: string; stake: number; odds: number | null; pays: number; now?: number | null; ends?: number | null };
/** A finished bet: payout 1 = won, 0 = lost; usd = what came back. */
export type SettledBet = { symbol: string; usd: number; cost_usd: number; payout: number; refund: boolean; label?: string };
/** What FOMO's top traders did with a token in the last 1 h / 6 h (distinct traders, dollars). */
export type FomoToken = {
  token: string; symbol: string | null; screened: boolean;
  buyers_1h: number | null; sellers_1h: number | null; buyers_6h: number | null; sellers_6h: number | null;
  buy_usd_1h: number | null; sell_usd_1h: number | null; buy_usd_6h: number | null; sell_usd_6h: number | null;
};
/** A token the desk's new-pool watcher added to what the flies can trade. */
export type Found = { at: number; symbol: string; token: string; source?: string | null; liquidity?: number | null };
export type Trade = Desk["recent_trades"][number];
export type Launch = { at: number; name: string; symbol: string; token: string; tx?: string };

export const desk = () => getJSON<Desk>(`${DESK}/public/site.json`);

/** The sniper's picks (desk publish.snipes_view, /public/snipes.json, fresh every 30 s): launches it holds and its exits. */
export type Snipe = { chain: string; token: string; symbol: string; at: number; fdv?: number | null; liq?: number | null; age_s?: number | null };
export type SnipeExit = { chain: string; token: string; symbol: string; why: string; cost: number; got: number; at: number; held_min: number };
export const snipes = () => getJSON<{ at: number; open: Snipe[]; closed: SnipeExit[] }>(`${DESK}/public/snipes.json`);

/** The Fly Wallets' Elysium snipes (flytrade/vaults/velysium.py "elysium_snipes", mine /api/vaults/elysium/snipes, 2026-11-09):
 *  each buy a fly made of a new launch there, and each exit. Empty until the desk's ELYSIUM_LIVE switch is on. */
export type ElySnipe = { chain: "elysium"; token: string; symbol: string; fly: number; at: number; usd: number; liq?: number; why?: string | null };
export type ElyExit = { chain: "elysium"; token: string; symbol: string; fly: number; at: number; usd: number; why?: string | null; pnl_pct: number | null };
export const elysiumSnipes = () => getJSON<{ at: number; open: ElySnipe[]; closed: ElyExit[] }>(`${MINE}/api/vaults/elysium/snipes`);

// ---------------------------------------------------------------- Fly Wallets leaderboard (mine /api/vaults/leaderboard)
export type Wallet = {
  flies: number[];
  holder: string;
  profit: number;
  profit_24h: number;
  profit_7d: number;
  active: boolean;
};
export type Board = { h24: Wallet[]; d7: Wallet[]; all: Wallet[] };

// ---------------------------------------------------------------- partner NFT collections (mine /api/partners)
export type Partner = {
  id: string; name: string; fee_bps: number; hold_flyai: number; wallets: { on: boolean };
  house_token: { symbol: string } | null;
  collection: { chain: string; image: string | null; url: string | null; extra?: { name: string; url?: string | null }[] };
};
export const partners = () => getJSON<{ partners: Partner[] }>(`${MINE}/api/partners`).then((r) => r.partners);

export const board = () => getJSON<Board>(`${MINE}/api/vaults/leaderboard?chain=robinhood`);
/** A partner collection's NFT wallets (mine /api/partners/<id>/leaderboard), ranked with the Fly Wallets on the site. */
export const partnerBoard = (id: string) => getJSON<Board>(`${MINE}/api/partners/${id}/leaderboard`);

/** One line of a Fly Wallet's terminal (mine /api/vaults/fly/:id/log; flytrade/web/src/vaults.ts LogRow), newest first. */
export type LogTrade = {
  at: number; type: "trade"; tag: string; symbol: string; side: string; status: string;
  usd: number | null; price: number | null; tx: string | null; why: string | null; pnl_pct: number | null;
  first_at?: number;   // a refusal repeated since then (the server collapses repeats into one line)
};
export type FlyLog = { fly: number; rows: (LogTrade | { at: number; type: "move" | "event" })[] };

export const flyLog = (fly: number) => getJSON<FlyLog>(`${MINE}/api/vaults/fly/${fly}/log`);

const DEX_CHAIN: Record<string, string> = { "": "robinhood", base: "base", bsc: "bsc", arbitrum: "arbitrum" };
const caCache = new Map<string, { ca: string | null; at: number }>();
const NO_PAIR_RETRY_MS = 15 * 60_000;   // a symbol DexScreener has no pair for yet is searched again after this (#310)

/** A traded symbol's contract address from DexScreener's search (free, no RPC): the symbol's chain, the ".88ad"
 *  suffix matched against the address when there is one, else the deepest pool. null when nothing matches. */
export async function contractOf(sym: string): Promise<string | null> {
  const known = caCache.get(sym);
  if (known && (known.ca || Date.now() - known.at < NO_PAIR_RETRY_MS)) return known.ca;
  const i = sym.indexOf(":");
  const chain = DEX_CHAIN[i > 0 ? sym.slice(0, i) : ""];
  const m = /^(.*?)(?:\.([0-9a-f]{4}))?$/i.exec(sym.slice(i + 1))!;
  const [ticker, suffix] = [m[1]!, m[2]];
  if (!chain || sym.startsWith("azuro:")) return null;
  const d = await getJSON<{ pairs: (Pair & { chainId: string; baseToken: { symbol: string; address: string } })[] | null }>(
    `https://api.dexscreener.com/latest/dex/search?q=${encodeURIComponent(ticker)}`,
  ).catch(() => null);
  if (!d) return null;   // a failed search isn't remembered: the next post tries again
  const hit = (d.pairs ?? [])
    .filter((p) => p.chainId === chain && p.baseToken.symbol.toUpperCase() === ticker.toUpperCase())
    .filter((p) => !suffix || p.baseToken.address.toLowerCase().startsWith(`0x${suffix.toLowerCase()}`))
    .sort((a, b) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0))[0];
  const ca = hit?.baseToken.address ?? null;
  caCache.set(sym, { ca, at: Date.now() });
  return ca;
}

/** Nicknames people set on the site, lowercase address -> name; none on a failed read. */
export async function nicknames(wallets: string[]): Promise<Record<string, string>> {
  if (!wallets.length) return {};
  return getJSON<Record<string, string>>(`${MINE}/api/profiles?wallets=${wallets.join(",")}`).catch(() => ({}));
}
