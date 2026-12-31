/** The research card fits Discord's embed limits: node --disable-warning=ExperimentalWarning src/researchtest.ts */
import { card } from "./commands/research.ts";
import type { Facts, Grade } from "./research.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };
const long = (c: string, n: number) => c.repeat(n);

// Every section present and full: long stranger-controlled symbols, site link and desk line included.
const facts = {
  query: "x",
  token: { name: "Tok", symbol: "TOK", ca: `0x${"a".repeat(40)}`, chain: "robinhood", chainKey: "", url: "https://example.com", ageH: 100, price: "1" },
  verdict: { ok: false, liq: 1000, vol24: 1000, mcap: 1000, holders: 10, top10: 0.1, cluster: 0.01, why: [] },
  links: [`https://example.com/${long("l", 900)}`],
  x: { name: "X", handle: "x", followers: 1, posts: 1, joined: Date.now(), bio: long("b", 300), website: null, protected: false },
  deep: {
    pools: [{ name: long("p", 200), address: "0x1", liq: 1, vol24: 1, buys: 1, sells: 1, buyers: 1, sellers: 1, ageDays: 1, h24: 0, quoted: false }],
    history: { days: 30, peak: 2, peakDaysAgo: 1, fromPeak: -0.5, change30d: 0.1, vol7: 1, volBefore: 1 },
    flow: { trades: 1, wallets: 1, top3: 0, buyUsd: 1, sellUsd: 1 },
    info: { dev: `0x${"b".repeat(40)}`, devPct: 1, score: 50, top10: 1, holders: 1, launchpad: false, graduated: false, coin: null, website: null, twitter: null },
    launches: { creator: "0x1", count: 3, last7d: 0, dead: 0, others: ["s", "t", "u"].map((c) => ({ symbol: long(c, 400), ca: "0x1", liq: 1, vol24: 1, ageDays: 1 })) },
    promo: { profile: true, boosts: 10 }, domainDays: 400,
    code: { url: "github.com/a/b", pushedDays: 1, stars: 1, repos: 1 },
    coin: { ath: 1, athChange: -50, athDate: new Date().toISOString(), categories: [], notice: null, repo: null },
    ours: { deskHolds: true, deskBuys: 1, deskSells: 1, walletBuys: 1, walletSells: 1, walletPnl: 1, refused: long("r", 120),
      topTraders: { buyers: 1, sellers: 1, buyUsd: 1, sellUsd: 1 }, found: true },
    website: "https://example.com",
  },
} as unknown as Facts;
const grade: Grade = { level: "careful", bad: [long("B", 2000)], careful: [long("C", 2000)], notes: [long("N", 2000)], good: [long("G", 2000)] };
const site = { verdict: "ok", summary: long("S", 500), title: "t", link: `https://example.com/${long("q", 500)}`, findings: [] };
const desk = { meme: { ok: false, why: long("_w", 1000) }, scan: null };

const j = card(facts, grade, null, site as never, desk).toJSON();
const chars = (j.title?.length ?? 0) + (j.description?.length ?? 0) + (j.footer?.text.length ?? 0)
  + (j.fields ?? []).reduce((a, f) => a + f.name.length + f.value.length, 0);
console.log(`discordChars=${chars} fields=${(j.fields ?? []).map((f) => `${f.name}:${f.value.length}`).join(" ")}`);
check("a full card is within Discord's 6000-character embed limit", chars <= 6000);
check("no field exceeds Discord's 1024-character field limit", (j.fields ?? []).every((f) => f.value.length <= 1024 && f.name.length <= 256));
check("the verdict and its flags survive the trim",
  !!j.description?.includes("Be careful") && (j.fields ?? []).some((f) => f.name === "Red flags") && (j.fields ?? []).some((f) => f.name === "Worth checking"));

// An NFT collection's listed website is stranger-controlled and can be arbitrarily long.
const nftFacts = { query: "n", nft: { name: "N", slug: "n", url: "https://opensea.io/collection/n", chain: "ethereum",
  contract: `0x${"c".repeat(40)}`, supply: 1, owners: 1, floor: 1, volume: 1, sales7: 1, sales30: 1, volume30: 1,
  symbol: "ETH", created: Date.now(), verified: false, disabled: false, feePct: 0,
  website: `https://example.com/${long("z", 3000)}`, twitter: null } } as unknown as Facts;
const nj = card(nftFacts, { level: "unknown", bad: [], careful: [], good: [], notes: [] }).toJSON();
check("an NFT card's website field fits the field limit",
  (nj.fields ?? []).every((f) => f.value.length <= 1024));

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
