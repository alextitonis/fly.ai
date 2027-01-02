// What !research knows about a token beyond its contract (2026-11-02, the user: "better research like on X, web, pools and staff,
// maybe past activity"): its pools and price history (GeckoTerminal), who made it and what else they launched (GeckoTerminal + the
// Pons factory's logs), paid promotion (DexScreener), how old its site is (RDAP), its code (GitHub), its CoinGecko page, and what
// our own desk and wallets did with it. All free and all optional: whatever fails is left out, and never counts for or against it.
import { board, contractOf, desk, flyLog, type LogTrade } from "./data.ts";
import { call } from "./screen.ts";

const GT = "https://api.geckoterminal.com/api/v2/networks";
const NET: Record<string, string> = { robinhood: "robinhood", base: "base", bsc: "bsc", arbitrum: "arbitrum", ethereum: "eth", solana: "solana" };
const GT_GAP_MS = 2_500;                 // the free API: ~30 calls a minute in theory, 429s much sooner on a burst
const PONS = "0x7ed598bcef8bd9edd8c97a195c6d13f40801ec7e";     // flytrade/desk/memegate.py: creators are in its launch logs
const LAUNCHED = "0x8d4aad4953d0ca700d468f3753aa14432d1b35b43ec6409f051fb6aa43a89607";   // TokenLaunched(address,address,address,address,uint256,uint256)
const LOG_WINDOW = 9_900_000, LOG_WINDOWS = 12;                 // as screen.ts: ~11.5 days a window, the chain's whole life
const DEAD_LIQ_USD = 1_000;
const DAY = 86_400_000;

const json = async (url: string, timeout = 15_000): Promise<any> => {
  const r = await fetch(url, { signal: AbortSignal.timeout(timeout), headers: { accept: "application/json", "user-agent": "Mozilla/5.0 (fly.ai discord bot)" } });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
};

let gtQueue: Promise<unknown> = Promise.resolve();

/** One GeckoTerminal call at a time; a 429 waits and tries once more. */
function gt(path: string): Promise<any> {
  const run = gtQueue.then(async () => {
    await new Promise((r) => setTimeout(r, GT_GAP_MS));
    const r = await fetch(`${GT}${path}`, { signal: AbortSignal.timeout(15_000), headers: { accept: "application/json" } });
    if (r.status === 429) {
      await new Promise((res) => setTimeout(res, 20_000));
      return json(`${GT}${path}`);
    }
    if (!r.ok) throw new Error(`GeckoTerminal HTTP ${r.status}`);
    return r.json();
  });
  gtQueue = run.catch(() => {});
  return run;
}

const num = (x: unknown) => (x == null || !Number.isFinite(Number(x)) ? null : Number(x));

// ---------------------------------------------------------------- the token on GeckoTerminal

export type TokenInfo = { dev: string | null; devPct: number | null; score: number | null; top10: number | null; holders: number | null; launchpad: boolean; graduated: boolean; coin: string | null; website: string | null; twitter: string | null };

export async function tokenInfo(chain: string, ca: string): Promise<TokenInfo | null> {
  if (!NET[chain]) return null;
  const a = (await gt(`/${NET[chain]}/tokens/${ca}/info`)).data?.attributes;
  if (!a) return null;
  return { dev: a.developer_address?.toLowerCase() ?? null, devPct: num(a.developer_holding_percentage), score: num(a.gt_score), top10: num(a.holders?.distribution_percentage?.top_10),
    holders: num(a.holders?.count), launchpad: !!a.launchpad_details, graduated: !!a.launchpad_details?.completed, coin: a.coingecko_coin_id ?? null, website: a.websites?.[0] ?? null, twitter: a.twitter_handle ?? null };
}

export type Pool = { address: string; name: string; ageDays: number | null; liq: number; vol24: number; buys: number; sells: number; buyers: number; sellers: number; h24: number | null; quoted: boolean };

export async function poolsOf(chain: string, ca: string, now = Date.now()): Promise<Pool[]> {
  if (!NET[chain]) return [];
  const rows: any[] = (await gt(`/${NET[chain]}/tokens/${ca}/pools?page=1`)).data ?? [];
  return rows.map((p) => {
    const a = p.attributes ?? {}, t = a.transactions?.h24 ?? {}, born = Date.parse(a.pool_created_at ?? "");
    // GeckoTerminal counts a pool's buys, sells and price change from its base token's side, and a token's pools
    // include pools where it is the quote token (SOL/USDC read as USDC, a pool quoted in another memecoin): there
    // the token's buys are the pool's sells, and its price move is the reciprocal of the pool's.
    const quoted = String(p.relationships?.quote_token?.data?.id ?? "").toLowerCase().endsWith(ca.toLowerCase());
    const h24 = num(a.price_change_percentage?.h24);
    return { address: String(a.address ?? ""), name: String(a.name ?? "?"), ageDays: Number.isFinite(born) ? (now - born) / DAY : null, liq: num(a.reserve_in_usd) ?? 0, vol24: num(a.volume_usd?.h24) ?? 0,
      buys: num(quoted ? t.sells : t.buys) ?? 0, sells: num(quoted ? t.buys : t.sells) ?? 0, buyers: num(quoted ? t.sellers : t.buyers) ?? 0, sellers: num(quoted ? t.buyers : t.sellers) ?? 0,
      h24: quoted ? (h24 != null && h24 > -100 ? (1 / (1 + h24 / 100) - 1) * 100 : null) : h24, quoted };
  }).filter((p) => p.address);
}

export type PriceHistory = { days: number; peak: number; peakDaysAgo: number; fromPeak: number; change30d: number | null; vol7: number; volBefore: number | null };

/** Daily closes of its busiest pool: how far from its peak, and whether trading is drying up. Closes, not highs: one wick isn't a peak. */
export function historyOf(rows: number[][], now = Date.now()): PriceHistory | null {
  const days = [...rows].filter((r) => Number.isFinite(r[4]) && r[4]! > 0).sort((a, b) => a[0]! - b[0]!);
  if (days.length < 2) return null;
  const last = days[days.length - 1]!, top = days.reduce((m, r) => (r[4]! > m[4]! ? r : m));
  // GeckoTerminal leaves out days a pool didn't trade: windows go by the calendar from now, not by counting rows, so a
  // token that stopped trading shows as dried up (from #399)
  const at = (d: number) => (now - d * DAY) / 1000;
  // the 30-day change needs a close near both ends of the window: with a long gap in trading the newest close at
  // or before 30 days ago can be months old (or the latest close itself weeks old), and that move is not "in 30 days"
  const ago30 = [...days].reverse().find((r) => r[0]! <= at(30) && r[0]! > at(37));
  const sum = (from: number, to: number) => days.filter((r) => r[0]! > at(from) && r[0]! <= at(to)).reduce((s, r) => s + (r[5] ?? 0), 0);
  return { days: Math.max(1, Math.round((now / 1000 - days[0]![0]!) * 1000 / DAY)), peak: top[4]!, peakDaysAgo: Math.round((now - top[0]! * 1000) / DAY),
    fromPeak: last[4]! / top[4]! - 1, change30d: ago30 && last[0]! > at(7) ? last[4]! / ago30[4]! - 1 : null,
    vol7: sum(7, 0) / 7, volBefore: days[0]![0]! <= at(37) ? sum(37, 7) / 30 : null };
}

// The closes are the base token's price in the quote token, so a quoted token's closes are their reciprocals.
export const priceHistory = async (chain: string, pool: string, quoted = false) => historyOf(((await gt(`/${NET[chain]}/pools/${pool}/ohlcv/day?limit=180`)).data?.attributes?.ohlcv_list ?? [])
  .map((r: number[]) => (quoted && r[4]! > 0 ? [...r.slice(0, 4), 1 / r[4]!, ...r.slice(5)] : r)));

export type Flow = { trades: number; wallets: number; top3: number; buyUsd: number; sellUsd: number };

/** Who's trading it: a few wallets making nearly all the volume is what wash trading looks like. */
export function flowOf(rows: { kind?: string; volume_in_usd?: string; tx_from_address?: string }[], quoted = false): Flow | null {
  if (!rows.length) return null;
  const by = new Map<string, number>();
  let buyUsd = 0, sellUsd = 0;
  for (const t of rows) {
    const usd = num(t.volume_in_usd) ?? 0;
    // A trade's kind is from the pool's base token's side too: in a quoted pool a "buy" bought the base token with this one.
    if ((t.kind === "buy") !== quoted) buyUsd += usd; else sellUsd += usd;
    const who = String(t.tx_from_address ?? "?").toLowerCase();
    by.set(who, (by.get(who) ?? 0) + usd);
  }
  const total = buyUsd + sellUsd;
  const top = [...by.values()].sort((a, b) => b - a).slice(0, 3).reduce((s, x) => s + x, 0);
  return { trades: rows.length, wallets: by.size, top3: total ? top / total : 0, buyUsd, sellUsd };
}

export const flow = async (chain: string, pool: string, quoted = false) => flowOf(((await gt(`/${NET[chain]}/pools/${pool}/trades`)).data ?? []).map((t: any) => t.attributes ?? {}), quoted);

// ---------------------------------------------------------------- who made it, and what else they launched

export type PastLaunch = { symbol: string; ca: string; liq: number; vol24: number; ageDays: number | null };
export type Launches = { creator: string; count: number; last7d: number; dead: number; others: PastLaunch[] };

const topicOf = (addr: string) => `0x${addr.slice(2).toLowerCase().padStart(64, "0")}`;
const addrOf = (topic: string) => `0x${topic.slice(26).toLowerCase()}`;

/** The launches on Pons (Robinhood's launchpad) by one wallet, and how each is doing now. Other launchpads and plain deploys aren't seen. */
export async function launchesBy(creator: string, skip: string, now = Date.now()): Promise<Launches> {
  let to = parseInt(await call<string>("eth_blockNumber", []), 16);
  const head = to;
  const seen: { token: string; block: number }[] = [];
  for (let i = 0; i < LOG_WINDOWS && to > 0; i++) {
    const from = Math.max(0, to - LOG_WINDOW);
    const logs = await call<{ topics: string[]; blockNumber: string }[]>("eth_getLogs",
      [{ address: PONS, topics: [LAUNCHED, null, null, topicOf(creator)], fromBlock: `0x${from.toString(16)}`, toBlock: `0x${to.toString(16)}` }]);
    for (const l of logs) seen.push({ token: addrOf(l.topics[1]!), block: parseInt(l.blockNumber, 16) });
    to = from - 1;
  }
  const others = seen.filter((s) => s.token !== skip.toLowerCase()).sort((a, b) => b.block - a.block);
  const week = head - (7 * DAY / 1000) / 0.105;     // Robinhood's block time (memegate.py)
  const pairs: any[] = others.length ? await json(`https://api.dexscreener.com/tokens/v1/robinhood/${others.slice(0, 30).map((s) => s.token).join(",")}`) : [];   // a failed read throws to the caller, which leaves the creator check out instead of calling every launch dead (#316)
  const now_ = new Map<string, PastLaunch>();
  for (const p of pairs) {
    const ca = String(p.baseToken?.address ?? "").toLowerCase();
    if (!others.some((o) => o.token === ca)) continue;
    const had = now_.get(ca);
    now_.set(ca, { symbol: p.baseToken?.symbol ?? "?", ca, liq: (had?.liq ?? 0) + (p.liquidity?.usd ?? 0), vol24: (had?.vol24 ?? 0) + (p.volume?.h24 ?? 0), ageDays: p.pairCreatedAt ? (now - p.pairCreatedAt) / DAY : had?.ageDays ?? null });
  }
  const read = others.slice(0, 30).map((o) => now_.get(o.token) ?? { symbol: "?", ca: o.token, liq: 0, vol24: 0, ageDays: null });
  return { creator, count: others.length, last7d: others.filter((o) => o.block >= week).length, dead: read.filter((r) => r.liq < DEAD_LIQ_USD).length, others: read.sort((a, b) => b.liq - a.liq).slice(0, 5) };
}

// ---------------------------------------------------------------- promotion, site age, code, CoinGecko

export type Promo = { profile: boolean; boosts: number };

export async function promoOf(chain: string, ca: string): Promise<Promo> {
  const d = await json(`https://api.dexscreener.com/orders/v1/${chain}/${ca}`);
  return { profile: (d.orders ?? []).some((o: { type?: string; status?: string }) => o.type === "tokenProfile" && o.status === "approved"),
    boosts: (d.boosts ?? []).reduce((s: number, b: { amount?: number }) => s + Number(b.amount ?? 0), 0) };
}

// a profile, link-in-bio, app-store or shortener page is on someone else's platform: its domain age isn't the project's (from #743)
const SOCIAL = /(^|\.)(x\.com|twitter\.com|t\.me|telegram\.(me|org)|discord\.(gg|com)|github\.com|medium\.com|youtube\.com|youtu\.be|instagram\.com|tiktok\.com|linktr\.ee|opensea\.io|dexscreener\.com|coingecko\.com|gitbook\.io|facebook\.com|reddit\.com|twitch\.tv|threads\.(net|com)|bsky\.app|warpcast\.com|farcaster\.xyz|hey\.xyz|discordapp\.com|beacons\.ai|bio\.link|taplink\.cc|allmylinks\.com|campsite\.bio|hoo\.be|solo\.to|linkin\.bio|substack\.com|notion\.(so|site)|apps\.apple\.com|play\.google\.com|sites\.google\.com|bit\.ly|tinyurl\.com|cutt\.ly|rebrand\.ly)$/i;

// Data pages, launchpads, swap pages and explorers a token lists beside its own links: the page is about
// the token, it is not the project's site, so its domain's age (CoinMarketCap's, an explorer's) must not
// read as the project's track record, and Fly Scan must not scan it as the project's site.
const THIRD_PARTY = /(^|\.)(coinmarketcap\.com|geckoterminal\.com|dextools\.io|birdeye\.so|pump\.fun|raydium\.io|jup\.ag|uniswap\.org|pancakeswap\.finance|solscan\.io|etherscan\.io|bscscan\.com|basescan\.org|arbiscan\.io|polygonscan\.com|forms\.gle|dex\.guru|gmgn\.ai|four\.meme|(letsbonk|bonk)\.fun|solana\.fm|tronscan\.(org|io)|magiceden\.io)$/i;
const SHARED_DOCS = /^(docs|drive)\.google\.com$/i;

/** The project's own site out of what it lists, if any: socials and data pages aren't one. */
export function websiteOf(urls: (string | null | undefined)[]): string | null {
  for (const u of urls) {
    const host = hostOf(u);
    if (host && !SOCIAL.test(host) && !THIRD_PARTY.test(host) && !SHARED_DOCS.test(host)) return u!;
  }
  return null;
}

export const hostOf = (u: string | null | undefined) => { try { return new URL(u ?? "").hostname.toLowerCase(); } catch { return null; } };

// hosts that hand out subdomains to anyone: x.vercel.app is as old as its owner's deploy, not as vercel.app (from #429)
const SHARED_HOST = new Set(["github.io", "gitlab.io", "vercel.app", "netlify.app", "pages.dev", "workers.dev", "web.app", "firebaseapp.com",
  "herokuapp.com", "onrender.com", "railway.app", "fly.dev", "glitch.me", "surge.sh", "replit.app", "notion.site", "carrd.co", "webflow.io", "framer.website",
  "blogspot.com", "wordpress.com", "tumblr.com", "wixsite.com", "weebly.com", "squarespace.com", "ghost.io", "substack.com", "neocities.org", "readthedocs.io",
  // more site builders and app hosts (from #781, #820)
  "framer.app", "deno.dev", "codeberg.page", "typedream.app", "softr.app", "w3spaces.com", "mystrikingly.com", "jimdosite.com", "webnode.page",
  "myshopify.com", "appspot.com", "azurewebsites.net", "godaddysites.com", "amplifyapp.com", "hashnode.dev", "streamlit.app", "hf.space", "mintlify.app", "on-fleek.app", "koyeb.app", "pythonanywhere.com", "srht.site", "cargo.site", "zeabur.app", // (from #853)
  // IPFS / Arweave / ENS gateways: the gateway's age, not the project's (from #758)
  "ipfs.io", "dweb.link", "cf-ipfs.com", "cloudflare-ipfs.com", "nftstorage.link", "w3s.link", "mypinata.cloud", "pinata.cloud", "arweave.net", "eth.link", "eth.limo", "infura.io", "filebase.io"]);

const TWO_PART_SUFFIX = /^(co|com|org|net|gov|edu|ac|ne|or)\.(uk|jp|au|nz|br|in|za|kr|tr|il|id|th|sg|my|mx|ar|cn|hk|tw)$/;

/** When a domain was registered, in days ago. Only ever asks rdap.org about the name: the site itself isn't touched. */
export async function domainAgeDays(host: string, now = Date.now()): Promise<number | null> {
  const parts = host.split(".");
  // a two-part public suffix (brandnew.co.uk): the registered name is three labels, not the suffix itself (#317)
  const name = parts.slice(TWO_PART_SUFFIX.test(parts.slice(-2).join(".")) ? -3 : -2).join(".");
  if (!/^[a-z0-9-]+(\.[a-z0-9-]+){1,2}$/.test(name) || TWO_PART_SUFFIX.test(name)) return null;
  // Blogger's country domains (x.blogspot.co.uk, .in, .com.au) reduce to blogspot.<cc> (from #467)
  if (SHARED_HOST.has(name) || name.startsWith("blogspot.")) return null;
  const d = await json(`https://rdap.org/domain/${name}`);
  const at = Date.parse((d.events ?? []).find((e: { eventAction?: string }) => e.eventAction === "registration")?.eventDate ?? "");
  return Number.isFinite(at) ? Math.max(0, (now - at) / DAY) : null;
}

export type Code = { url: string; pushedDays: number | null; stars: number; repos: number };

/** A GitHub link's activity: a repo's last push, or the newest push across an account's public repos. */
export async function codeOf(url: string, now = Date.now()): Promise<Code | null> {
  const m = /github\.com\/([A-Za-z0-9_.-]+)(?:\/([A-Za-z0-9_.-]+))?/i.exec(url);
  if (!m) return null;
  const [owner, repo] = [m[1]!, m[2]?.replace(/\.git$/, "")];
  const rows: any[] = repo ? [await json(`https://api.github.com/repos/${owner}/${repo}`)]
    : await json(`https://api.github.com/users/${owner}/repos?sort=pushed&per_page=30`);
  if (!rows.length) return null;
  const pushed = Math.max(...rows.map((r) => Date.parse(r.pushed_at ?? "") || 0));
  return { url: `github.com/${owner}${repo ? `/${repo}` : ""}`, pushedDays: pushed ? (now - pushed) / DAY : null, stars: rows.reduce((s, r) => s + Number(r.stargazers_count ?? 0), 0), repos: rows.length };
}

export type Coin = { ath: number | null; athChange: number | null; athDate: string | null; categories: string[]; notice: string | null; repo: string | null };

export async function coinOf(id: string): Promise<Coin> {
  const d = await json(`https://api.coingecko.com/api/v3/coins/${encodeURIComponent(id)}?localization=false&tickers=false&market_data=true&community_data=false&developer_data=false&sparkline=false`);
  return { ath: num(d.market_data?.ath?.usd), athChange: num(d.market_data?.ath_change_percentage?.usd), athDate: d.market_data?.ath_date?.usd ?? null,
    categories: (d.categories ?? []).slice(0, 4), notice: d.public_notice ? String(d.public_notice).replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim().slice(0, 200) : null, repo: d.links?.repos_url?.github?.[0] ?? null };
}

// ---------------------------------------------------------------- what our own flies did with it

export type Ours = { deskHolds: boolean; deskBuys: number; deskSells: number; walletBuys: number; walletSells: number; walletPnl: number | null; refused: string | null; topTraders: { buyers: number; sellers: number; buyUsd: number; sellUsd: number } | null; found: boolean };

const CHAIN_OF: Record<string, string> = { "": "robinhood", base: "base", bsc: "bsc", arbitrum: "arbitrum" };
const tickerOf = (sym: string) => sym.slice(sym.indexOf(":") + 1).split(".")[0]!.toUpperCase();

/** The desk's and the top wallets' dealings in one token, from their public logs: a matching ticker counts only if its contract is this one. */
export async function oursOn(chain: string, ca: string, symbol: string, wallets = 5): Promise<Ours | null> {
  const target = ca.toLowerCase(), want = symbol.toUpperCase();
  const memo = new Map<string, Promise<boolean>>();
  const same = (sym: string) => {
    if (tickerOf(sym) !== want || CHAIN_OF[sym.includes(":") ? sym.slice(0, sym.indexOf(":")) : ""] !== chain) return Promise.resolve(false);
    if (!memo.has(sym)) memo.set(sym, contractOf(sym).then((c) => c?.toLowerCase() === target));
    return memo.get(sym)!;
  };
  const out: Ours = { deskHolds: false, deskBuys: 0, deskSells: 0, walletBuys: 0, walletSells: 0, walletPnl: null, refused: null, topTraders: null, found: false };
  const d = await desk().catch(() => null);
  if (d) {
    for (const book of Object.values(d.positions ?? {})) for (const r of book.rows ?? []) if (await same(r.symbol)) out.deskHolds = true;
    for (const t of d.recent_trades ?? []) if (await same(t.symbol)) { if (t.side === "buy") out.deskBuys++; else out.deskSells++; }
    const f = d.alpha?.fomo?.tokens?.find((t) => t.token.toLowerCase() === target);
    if (f) out.topTraders = { buyers: f.buyers_6h ?? 0, sellers: f.sellers_6h ?? 0, buyUsd: f.buy_usd_6h ?? 0, sellUsd: f.sell_usd_6h ?? 0 };
    out.found = !!d.alpha?.found?.some((x) => x.token.toLowerCase() === target);
  }
  const top = (await board().catch(() => null))?.d7?.flatMap((w) => w.flies).slice(0, wallets) ?? [];
  const logs = await Promise.all(top.map((fly) => flyLog(fly).catch(() => null)));
  const pnls: number[] = [];
  for (const log of logs) {
    for (const r of log?.rows ?? []) {
      if (r.type !== "trade") continue;
      const t = r as LogTrade;
      if (!(await same(t.symbol))) continue;
      if (t.status === "filled") {
        if (t.side === "buy") out.walletBuys++; else out.walletSells++;
        if (t.pnl_pct != null) pnls.push(t.pnl_pct);
      } else if (t.side === "buy" && t.why && !out.refused) out.refused = t.why.replace(/\s+/g, " ").slice(0, 120);
    }
  }
  if (pnls.length) out.walletPnl = pnls.reduce((s, x) => s + x, 0) / pnls.length;
  return out;
}
