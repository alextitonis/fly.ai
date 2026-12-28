// Research for partner apps (2026-12-14, the user: bring !research into Wintr's deep scan). The mine server queues a token a
// partner asked about (mine/src/research.ts); this loop claims it, runs the same steps as !research (src/commands/research.ts:
// the facts and rules, their site through Fly Scan, the X / news / web read) and posts a plain JSON report back. Left out:
// everything about fly.ai itself (what our desk and wallets did, the desk's screen, our verdict log): a partner's users
// see only the project. Off without RESEARCH_WORKER_TOKEN. Text is plain: no Discord markdown, no links from strangers' posts.
import { bundle, gather, grade, type Facts } from "./research.ts";
import { canRead, chatter, readsReady, readsSpent, type Chatter } from "./chatter.ts";
import { numbersOf, pastLines } from "./commands/research.ts";
import { siteRead } from "./commands/scan.ts";

const API = process.env.SCAN_API ?? "https://flyai-mine.fly.dev";
const POLL_MS = Number(process.env.RESEARCH_POLL_MS ?? 15_000);
// the mine server's chain names -> DexScreener's (src/research.ts findToken)
const DEX: Record<string, string> = { robinhood: "robinhood", base: "base", bsc: "bsc", arbitrum: "arbitrum", ethereum: "ethereum" };

type Job = { id: string; target: string; chain: string; attempts: number };

/** Discord markdown off: the escapes and backticks the card's lines carry. */
export const plain = (s: string) => s.replace(/\\([*_`~|>\\\[\]()#-])/g, "$1").replace(/`/g, "").replace(/\*\*/g, "");
const cap = (s: string) => { const t = plain(s); return t ? t[0]!.toUpperCase() + t.slice(1) : t; };

/** The report a partner shows: the project only, plain text. */
export function reportOf(f: Facts, g: ReturnType<typeof grade>, site: { verdict: string | null; summary: string | null; title: string | null } | null,
  read: Chatter | null, readNote: string | null) {
  const v = f.verdict, t = f.token, b = bundle(f);
  return {
    level: g.level,
    token: t ? { name: t.name, symbol: t.symbol, address: t.ca, chain: t.chain, price: t.price ?? null, image: t.image ?? null, chart: t.url,
      poolAgeHours: t.ageH != null ? Math.round(t.ageH) : null } : null,
    numbers: t ? { marketCap: v?.mcap ?? null, liquidity: v?.liq ?? null, volume24h: v?.vol24 ?? null, holders: v?.holders ?? f.deep?.info?.holders ?? null,
      top10: v?.top10 ?? null, grouped: v?.cluster ?? null, score: f.deep?.info?.score ?? null } : null,
    bundle: b ? { level: b.level, text: plain(b.line) } : null,
    pools: [...(f.deep?.pools ?? [])].sort((a, z) => z.liq - a.liq).slice(0, 3)
      .map((p) => ({ name: p.name, liquidity: p.liq, volume24h: p.vol24, buys: p.buys, sells: p.sells, ageDays: p.ageDays })),
    past: pastLines(f).map(plain),
    red: g.bad.map(cap), careful: g.careful.map(cap), notes: (g.notes ?? []).map(cap), good: g.good.map(cap),
    x: f.x ? { handle: f.x.handle, name: f.x.name, followers: f.x.followers, posts: f.x.posts, joined: f.x.joined, bio: f.x.bio.slice(0, 200) } : null,
    links: f.links ?? [],
    site: site ? { verdict: site.verdict, summary: site.summary ? site.summary.slice(0, 500) : null, title: site.title } : null,
    read: read ? {
      verdict: read.verdict, read: read.read, mood: read.mood, purpose: read.purpose, narrative: read.narrative, heat: read.heat,
      story: read.story, storyWhy: read.storyWhy, bull: read.bull, bear: read.bear, green: read.green, yellow: read.yellow, red: read.red,
      watch: read.watch, web: read.web, complaints: read.complaints, warnings: read.warnings, fud: read.fud,
      shills: [...(read.repeats >= 3 ? [`${read.repeats} of ${read.others} posts by others are near-copies of each other`] : []), ...read.shills].slice(0, 4),
      quotes: read.quotes.slice(0, 3).map((q) => ({ text: q.text, author: q.author })),
      basis: `A model's opinion from ${read.own + read.past} of their posts, ${read.replies} replies, ${read.others} posts by others, ${read.pages} web pages${read.siteRead ? ", their site" : ""} and ${read.headlines} headlines. Not facts or advice.`,
    } : null,
    readNote,
  };
}

async function api<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(`${API}${path}`, { method: "POST", signal: AbortSignal.timeout(20_000),
    headers: { "content-type": "application/json", authorization: `Bearer ${process.env.RESEARCH_WORKER_TOKEN}` }, body: JSON.stringify(body ?? {}) });
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return (await r.json()) as T;
}

export async function runJob(j: Job) {
  const f = await gather({ kind: "token", value: j.target, chain: DEX[j.chain] });
  const g = grade(f);
  if (!f.token && !f.nft) return { level: "unknown", title: null, report: reportOf(f, g, null, null, "No trading pool was found for this contract.") };
  const asked = f.token ? { name: f.token.name, also: [`$${f.token.symbol}`, f.token.ca] } : f.nft ? { name: f.nft.name, also: f.nft.contract ? [f.nft.contract] : [] } : null;
  await readsReady();
  const reading = !!asked && canRead() && !readsSpent();
  const url = f.deep?.website;
  const page = url && reading ? siteRead(url).catch(() => null) : Promise.resolve(null);
  const read = reading ? await chatter(asked!.name, asked!.also, f.x ?? null, numbersOf(f), f.xListedFailed ?? null, page).catch(() => null) : null;
  const site = await page;
  if (site?.verdict === "danger") { g.bad.push(`Its website is flagged: ${site.findings[0] ?? "see the site check"}`); g.level = "red"; }
  const readNote = read ? null : !canRead() ? null
    : readsSpent() ? "Today's reads of X, news and the web are used up, so this is the facts only." : "Couldn't read what people are saying right now.";
  const title = f.token ? `${f.token.name} ($${f.token.symbol})` : f.nft ? f.nft.name : null;
  return { level: g.level, title, report: reportOf(f, g, site, read, readNote) };
}

let busy = false;
export function startResearchJobs() {
  if (!process.env.RESEARCH_WORKER_TOKEN) return;
  const tick = async () => {
    if (busy) return;
    busy = true;
    try {
      for (;;) {
        const { job } = await api<{ job: Job | null }>("/api/research/worker/claim");
        if (!job) break;
        try {
          const out = await runJob(job);
          await api("/api/research/worker/done", { id: job.id, attempt: job.attempts, ...out });
        } catch (e) {
          console.error("research job failed", job.id, e);
          await api("/api/research/worker/done", { id: job.id, attempt: job.attempts, error: "the research couldn't finish" }).catch(() => {});
        }
      }
    } catch (e) { console.error("research jobs:", e instanceof Error ? e.message : e); }
    finally { busy = false; }
  };
  setInterval(tick, POLL_MS);
  void tick();
}
