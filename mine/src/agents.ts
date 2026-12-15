/**
 * Trader Flies as ERC-8004 agents (2026-11-04): the registration file each fly's wallet points the ERC-8004 Identity
 * Registry on Robinhood Chain at (flytrade/vaults/vagents.py sends register(<this URL>) from the fly's own wallet).
 *
 *   GET /api/agents/fly/<fly>.json  -> the ERC-8004 registration file (eips.ethereum.org/EIPS/eip-8004#registration-v1)
 *   GET /api/agents                 -> { registry, chain_id, agents: [{ fly, wallet, agent_id, rating: { stars, count } | null }] }
 *   GET /api/agents/fly/<fly>/ratings[?fresh=1]  -> its ratings: stars, count, by kind of rater, the latest with comments
 *   GET /api/agents/fly/<fly>/rater?wallet=0x..  -> may this wallet rate it (and as what), and its own last rating
 *
 * Read live, so the file never needs a second transaction: the fly's wallet (mine.vault_wallets), its strategy and
 * whether it trades (the leaderboard), its agent id once registered ("vault:agent:<wallet>"), its art (the Trader Fly's
 * own tokenURI, cached a day). Past facts only: no returns promised.
 *
 * Ratings (2026-11-04, the user: "a ui Rate fly ... and we can be showing the rate"): a rater's OWN wallet sends
 * giveFeedback to the ERC-8004 Reputation Registry (never ours: our wallets rating our flies is farming; the registry
 * itself refuses the fly's own wallet). Stars 1-5 = value 20..100, tag1 "trading", tag2 the kind of rater, an optional
 * comment as a data: URI. The site offers the button to wallets with a real tie to the fly: its owner, a past holder of
 * its wallet, or the community (200k+ $FLYAI or a fly of their own). Anyone can call the registry directly, so the
 * kind is worked out HERE when a rating is indexed, never taken from tag2; ratings from nobody (or the team) are shown
 * as unverified and left out of the stars. A wallet's latest rating of a fly is the one that counts; revoked ones go.
 *
 * Agent NFTs (ERC-8217, 2026-12-15, the user: "a basic implementation and make a post about it"): the fly's HOLDER can
 * bind it as an agent through the shared ERC-8217 adapter (agentnfts.io lists every NFT bound there). The adapter mints
 * a second ERC-8004 agent it keeps itself, controlled by whoever holds the Trader Fly; its URI is this same file. Only
 * the holder (or a delegate.xyz delegate) may call it, so the site's "Wake as agent" button sends it from their wallet.
 *   GET /api/agents/fly/<fly>/nft[?fresh=1] -> { adapter, agent_id | null, tx, by, uri }
 * Read from the adapter's AgentBound logs (bound contract = the Trader Fly); a fly bound again follows its newest agent.
 * Partner NFTs too (2026-12-15, the user: "also partner nfts should be able to do it"): each partner NFT on our wallets
 * gets its own file and wake button (GET /api/agents/partner/<id>/<n>.json and .../nft). Robinhood Chain partner
 * collections are found by the same scan; any chain's wake is also reported by the page (POST /api/agents/nft/seen
 * { chain_id, tx }: the receipt is read from that chain and only its adapter's AgentBound logs for our collections count).
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import type { Pg } from "./pg.ts";
import { locate, partsOf, type Partner } from "./partners.ts";

export const REGISTRY = "0x8004A169FB4a3325136EB29fA0ceB6D2e539a432";
export const CHAIN_ID = 4663;
const TRADERFLY = "0x18d4d831ca89672126172b73ba05f5a318ad5a72";
const SITE = "https://flyaiworld.com";
const ART_MS = 24 * 3_600_000;
export const REPUTATION = "0x8004baa17c55a88189ae136b182e5fda19de9b63";
export const NEW_FEEDBACK = "0x6a4a61743519c9d648a14e6493f47dbe3ff1aa29e7785c96c8326a205e58febc";
export const REVOKED = "0x25156fd3288212246d8b008d5921fde376c71ed14ac2e072a506eb06fde6d09d";
const RATINGS_FROM = 105_858_000;
/** the ERC-8217 adapter on Robinhood Chain (docs.adapterscan.com, v0.0.17) and its AgentBound(uint256 indexed agentId,
 *  uint8 indexed standard, address indexed boundAddress, uint256 tokenId, address registeredBy) */
export const ADAPTER = "0x000000009d62675362a58911e3f32FEcf46F5E18";
/** the adapter on each chain (docs.adapterscan.com Deployments): Robinhood Chain, Ethereum, Base */
export const ADAPTERS: Record<number, string> = { 4663: ADAPTER, 1: "0xde152AfB7db5373F34876E1499fbD893A82dD336",
  8453: "0x270d25D2c59A8bcA1B0f40ad95fF7806c0025c27" };
export const AGENT_BOUND = "0x1cb39fc13e08b8994b5bc1afdfe2cc88d223e5e855bfafa4b959fcdf8025664c";
const BOUND_FROM = 138_500_000;            // 12-15: no fly bound before this
const MINE_URL = "https://flyai-mine.fly.dev";
export const agentFileUrl = (fly: number) => `${MINE_URL}/api/agents/fly/${fly}.json`;          // the first fly registered at 105,858,944 (11-04)
const SCAN_MS = 180_000, FRESH_MS = 15_000, LOG_SPAN = 50_000;
const ACTIVE_AT = 200_000n * 10n ** 18n;
export type RaterKind = "owner" | "former" | "community";
export type Rating = { agent: number; client: string; index: number; score: number; tag2: string; comment: string | null;
  who: RaterKind | null; at: number; block: number; tx: string; revoked?: boolean };
const STRATEGY: Record<string, string> = { stock_swing: "stock swing", let_it_fly: "let it fly", custom: "custom",
  snipe: "sniper", core: "core", solana: "Solana" };

export type FlyFacts = { fly: number; wallet: string; agentId: number | null; strategy: string | null; active: boolean;
  trades: number | null; image: string | null; nftAgentId?: number | null };

/** The ERC-8004 registration file for one fly. `quantum`: its ML-DSA public key (src/quantum.ts, 2026-12-05) - every
 *  day's trade log is signed with it and anchored on chain. */
export function registration(f: FlyFacts, quantum: string | null = null) {
  const how = f.strategy ? ` Strategy: ${STRATEGY[f.strategy] ?? f.strategy.replace(/_/g, " ")}.` : "";
  return {
    type: "https://eips.ethereum.org/EIPS/eip-8004#registration-v1",
    name: `Trader Fly #${f.fly}`,
    description: `A Trader Fly from fly.ai: a real fruit-fly connectome that trades from its own wallet (${f.wallet}) on `
      + `Robinhood Chain. Its owner funds it; the fly's brain makes the calls, and every trade is public on chain.${how}`,
    image: f.image ?? `${SITE}/assets/og/traderflies.jpg`,
    supportedTrust: ["reputation"],
    services: [
      { name: "web", endpoint: `${SITE}/traderflies/fly?id=${f.fly}` },
      { name: "agentWallet", endpoint: `eip155:${CHAIN_ID}:${f.wallet}` },
    ],
    x402Support: false,
    active: f.active,
    registrations: [f.agentId, f.nftAgentId ?? null].filter((id): id is number => id !== null)
      .map((agentId) => ({ agentId, agentRegistry: `eip155:${CHAIN_ID}:${REGISTRY}` })),
    ...(quantum ? { quantum: { alg: "ML-DSA-65", standard: "NIST FIPS 204", publicKey: quantum,
      signs: "each UTC day's trade log, anchored on chain in FlyLogRoots",
      attest: `https://flyai-mine.fly.dev/api/agents/fly/${f.fly}/attest?day=YYYY-MM-DD`,
      days: `https://flyai-mine.fly.dev/api/agents/fly/${f.fly}/quantum` } } : {}),
  };
}

/** A tokenURI answer (data:application/json;base64,... or a URL's JSON) -> its image. */
export function imageOf(uri: string): string | null {
  const m = /^data:application\/json(?:;charset=[^;,]+)?;base64,([\s\S]+)$/.exec(uri);
  if (!m) return null;
  try {
    const img = JSON.parse(Buffer.from(m[1].replace(/\s+/g, ""), "base64").toString("utf8"))?.image;
    return typeof img === "string" && /^(https?|ipfs):\/\//.test(img) ? img : null;
  } catch { return null; }
}

const word = (data: string, i: number) => BigInt(`0x${data.slice(2 + i * 64, 2 + (i + 1) * 64) || "0"}`);
function stringAt(data: string, i: number): string {
  const off = Number(word(data, i)) * 2 + 2;
  const n = Number(BigInt(`0x${data.slice(off, off + 64) || "0"}`));
  return Buffer.from(data.slice(off + 64, off + 64 + n * 2), "hex").toString("utf8");
}
/** A NewFeedback log: (feedbackIndex, value int128, decimals, tag1, tag2, endpoint, feedbackURI, hash); agent + client in topics. */
export function decodeFeedback(l: { topics: string[]; data: string }) {
  let v = word(l.data, 1);
  if (v >= 1n << 255n) v -= 1n << 256n;                     // int128, sign-extended into its word
  const dec = Number(word(l.data, 2));
  return { agent: Number(BigInt(l.topics[1])), client: `0x${l.topics[2].slice(-40)}`.toLowerCase(), index: Number(word(l.data, 0)),
    score: Number(v) / 10 ** Math.min(dec, 18), tag1: stringAt(l.data, 3), tag2: stringAt(l.data, 4), uri: stringAt(l.data, 6) };
}
/** The comment in a feedback's data: URI, made safe to show: plain text, no links, 200 characters. */
export function commentOf(uri: string): string | null {
  const m = /^data:application\/json;base64,(.+)$/.exec(uri ?? "");
  if (!m) return null;
  try {
    const c = JSON.parse(Buffer.from(m[1], "base64").toString("utf8"))?.comment;
    if (typeof c !== "string") return null;
    const clean = c.replace(/[\u0000-\u001f\u007f<>]/g, " ")
      .replace(/(https?:\/\/|www\.)\S*/gi, "").replace(/\b\S+\.(com|io|xyz|net|org|app|fun|gg|co|me|ly|link|site|top)\b\S*/gi, "")
      .replace(/\s+/g, " ").trim().slice(0, 200);
    return clean || null;
  } catch { return null; }
}
const starsOf = (score: number) => Math.round(Math.max(0, Math.min(100, score)) / 20 * 10) / 10;
/** A fly's stars from its ratings: each wallet's latest, unrevoked; unverified ones (who null) counted apart. */
export function summarize(ratings: Rating[]) {
  const latest = new Map<string, Rating>();
  for (const r of ratings.filter((r) => !r.revoked).sort((a, b) => a.block - b.block || a.index - b.index)) latest.set(r.client, r);
  const live = [...latest.values()];
  const ok = live.filter((r) => r.who);
  const by: Record<string, number> = {};
  for (const r of ok) by[r.who!] = (by[r.who!] ?? 0) + 1;
  const avg = ok.length ? ok.reduce((s, r) => s + Math.max(0, Math.min(100, r.score)), 0) / ok.length : 0;
  return { stars: ok.length ? starsOf(avg) : null, count: ok.length, by, unverified: live.length - ok.length,
    latest: live.sort((a, b) => b.block - a.block || b.index - a.index) };
}

type FeedbackLog = { topics: string[]; data: string; blockNumber: string; transactionHash: string };
export type Bound = { fly: number; agent: number; by: string; block: number; tx: string; at?: number };
/** a partner NFT bound as an agent: partner id, our id n (offset + its token), the chain */
export type PBound = { partner: string; n: number; chain_id: number; agent: number; by: string; block: number; tx: string; at?: number };
/** Any AgentBound log for an ERC-721: the contract, its token, the agent and who sent it; anything else -> null. */
export function decodeBinding(l: FeedbackLog) {
  if (l.topics[0] !== AGENT_BOUND || l.topics.length < 4 || BigInt(l.topics[2]) !== 0n) return null;
  return { contract: `0x${l.topics[3].slice(-40)}`.toLowerCase(), token: word(l.data, 0), agent: Number(BigInt(l.topics[1])),
    by: `0x${l.data.slice(2 + 64 + 24, 2 + 128)}`.toLowerCase(), block: Number(l.blockNumber), tx: l.transactionHash };
}
/** An adapter AgentBound log for a Trader Fly (ERC721) -> the binding; anything else -> null. */
export function decodeBound(l: FeedbackLog, traderFly = TRADERFLY): Bound | null {
  const b = decodeBinding(l);
  if (!b || b.contract !== traderFly.toLowerCase() || b.token < 1n || b.token > 1_000_000n) return null;
  return { fly: Number(b.token), agent: b.agent, by: b.by, block: b.block, tx: b.tx };
}
/** A binding of one of the partners' collections on `chainId` -> the partner NFT it is; else null. */
export function partnerBound(b: NonNullable<ReturnType<typeof decodeBinding>>, chainId: number, all: Iterable<Partner>): PBound | null {
  for (const p of all) {
    if (p.collection.chain_id !== chainId) continue;
    for (const part of partsOf(p)) {
      if (part.contract.toLowerCase() !== b.contract || b.token < BigInt(part.first_id) || b.token > BigInt(part.last_id)) continue;
      return { partner: p.id, n: part.offset + Number(b.token), chain_id: chainId, agent: b.agent, by: b.by, block: b.block, tx: b.tx };
    }
  }
  return null;
}
export function createAgents(d: {
  pg: Pg;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  rpc: string;
  tokenUri?: (fly: number) => Promise<string>;      // tests
  now?: () => number;
  /** the team's wallets: never a verified rater, except `personal` ones for flies they own */
  exclude?: string[];
  personal?: string[];
  /** the fly's ML-DSA public key for its registration file (src/quantum.ts); null/absent = not shown */
  quantumKey?: (fly: number) => string | null;
  /** tests: the registry's feedback logs and block times */
  chain?: { head(): Promise<number>; logs(from: number, to: number): Promise<FeedbackLog[]>; blockTime(n: number): Promise<number>;
    boundLogs?(from: number, to: number, contracts: string[]): Promise<FeedbackLog[]> };
  /** the partner rows (partners.ts), for their NFTs' files and wake buttons */
  partners?: () => Promise<Map<string, Partner>>;
  /** tests: a transaction's logs on a chain */
  receipt?: (chainId: number, tx: string) => Promise<FeedbackLog[] | null>;
}) {
  const partnerRows = async () => (d.partners ? [...(await d.partners().catch(() => new Map<string, Partner>())).values()] : []);
  const now = d.now ?? Date.now;
  const team = new Set((d.exclude ?? []).map((w) => w.toLowerCase()));
  /** team wallets that may still rate flies they own (the user's personal wallet); RATE_OWNER_OK overrides */
  const personal = new Set((d.personal ?? (process.env.RATE_OWNER_OK ?? "0xae92d64584e7f8e54995c362eaa8d7949fac8b1b").split(","))
    .map((w) => w.trim().toLowerCase()).filter(Boolean));
  const rpc = async (method: string, params: unknown[]) => {
    const r = await fetch(d.rpc, { method: "POST", headers: { "content-type": "application/json", "user-agent": "fly.ai agents" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }), signal: AbortSignal.timeout(20_000) });
    const j = await r.json() as { result?: any; error?: { message: string } };
    if (j.error) throw new Error(j.error.message);
    return j.result;
  };
  const chain = d.chain ?? {
    head: async () => Number(await rpc("eth_blockNumber", [])),
    logs: (from: number, to: number) => rpc("eth_getLogs", [{ address: REPUTATION, topics: [[NEW_FEEDBACK, REVOKED]],
      fromBlock: `0x${from.toString(16)}`, toBlock: `0x${to.toString(16)}` }]) as Promise<FeedbackLog[]>,
    blockTime: async (n: number) => Number((await rpc("eth_getBlockByNumber", [`0x${n.toString(16)}`, false])).timestamp) * 1000,
  };
  const boundLogs = d.chain?.boundLogs ?? ((from: number, to: number, contracts: string[]) => rpc("eth_getLogs", [{ address: ADAPTER,
    topics: [AGENT_BOUND, null, `0x${"0".repeat(64)}`, contracts.map((c) => `0x${c.slice(2).toLowerCase().padStart(64, "0")}`)],
    fromBlock: `0x${from.toString(16)}`, toBlock: `0x${to.toString(16)}` }]) as Promise<FeedbackLog[]>);
  /** a chain's RPC: ours for Robinhood Chain, else a partner's on that chain */
  const rpcOf = async (chainId: number) => chainId === CHAIN_ID ? d.rpc
    : (await partnerRows()).find((p) => p.collection.chain_id === chainId)?.collection.rpc ?? null;
  const receipt = d.receipt ?? (async (chainId: number, tx: string) => {
    const url = await rpcOf(chainId);
    if (!url) return null;
    const r = await fetch(url, { method: "POST", headers: { "content-type": "application/json", "user-agent": "fly.ai agents" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_getTransactionReceipt", params: [tx] }), signal: AbortSignal.timeout(15_000) });
    const rc = (await r.json() as { result?: { status: string; logs: (FeedbackLog & { address: string })[] } | null }).result;
    if (!rc || rc.status !== "0x1") return null;
    return rc.logs.filter((l) => l.address.toLowerCase() === ADAPTERS[chainId]?.toLowerCase())
      .map((l) => ({ ...l, blockNumber: l.blockNumber, transactionHash: tx }));
  });
  const art = new Map<number, { at: number; image: string | null }>();

  const tokenUri = d.tokenUri ?? (async (fly: number) => {
    const data = "0xc87b56dd" + fly.toString(16).padStart(64, "0");
    const r = await fetch(d.rpc, { method: "POST", headers: { "content-type": "application/json", "user-agent": "fly.ai agents" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_call", params: [{ to: TRADERFLY, data }, "latest"] }),
      signal: AbortSignal.timeout(10_000) });
    const hex: string = (await r.json())?.result ?? "0x";
    const b = Buffer.from(hex.slice(2), "hex");
    if (b.length < 64) return "";
    const n = Number(BigInt("0x" + b.subarray(32, 64).toString("hex")));
    return b.subarray(64, 64 + n).toString("utf8");
  });

  async function image(fly: number): Promise<string | null> {
    const c = art.get(fly);
    if (c && now() - c.at < ART_MS) return c.image;
    let img: string | null = c?.image ?? null;
    try { img = imageOf(await tokenUri(fly)) ?? img; } catch { /* the last one, or the collection's */ }
    art.set(fly, { at: now(), image: img });
    return img;
  }

  async function facts(fly: number): Promise<FlyFacts | null> {
    const w = await d.pg.one<{ address: string }>("select address from mine.vault_wallets where fly_id = ? order by id limit 1", fly);
    if (!w) return null;
    const wallet = w.address;
    const [agent, board] = await Promise.all([
      d.pg.one<{ value: any }>("select value from mine.vault_public where lower(key) = ?", `vault:agent:${wallet.toLowerCase()}`),
      d.pg.one<{ row: any }>(`select r as row from mine.vault_public, jsonb_array_elements(value->'all') r
        where key = 'leaderboard' and lower(r->>'vault') = ? limit 1`, wallet.toLowerCase()).catch(() => null),
    ]);
    const row = board?.row ?? null;
    const id = agent?.value?.agent_id;
    return { fly, wallet, agentId: Number.isInteger(id) ? id : null, strategy: row?.starter ?? null,
      active: Boolean(row?.active) && !row?.closing, trades: row ? Number(row.trades ?? 0) : null, image: await image(fly),
      nftAgentId: (await loadBound()).bound.find((b) => b.fly === fly)?.agent ?? null };
  }

  // ---- agent NFTs (ERC-8217 adapter) ----
  type BoundStore = { cursor: number; bound: Bound[]; partners?: PBound[] };
  const loadBound = async (): Promise<BoundStore> =>
    (await d.pg.one<{ value: BoundStore }>("select value from mine.vault_public where key = 'agent_nfts'"))?.value ?? { cursor: BOUND_FROM, bound: [] };
  const saveBound = (s: BoundStore) => d.pg.run(`insert into mine.vault_public (key, value, updated_at) values ('agent_nfts', ?::text::jsonb, now())
      on conflict (key) do update set value = excluded.value, updated_at = now()`, JSON.stringify(s));
  /** one binding into the store; a token bound again follows its newest agent. true when it changed something */
  function keep(s: BoundStore, x: Bound | PBound): boolean {
    x.at ??= now();          // when we first saw it (the daily "wake" quest, quests.ts)
    const list: (Bound | PBound)[] = "fly" in x ? s.bound : (s.partners ??= []);
    const same = (o: Bound | PBound) => "fly" in x ? (o as Bound).fly === x.fly
      : (o as PBound).partner === x.partner && (o as PBound).n === x.n;
    const old = list.findIndex(same);
    if (old < 0) { list.push(x); return true; }
    if (list[old].tx === x.tx || list[old].block > x.block) return false;
    list[old] = x;
    return true;
  }
  let boundAt = 0;
  async function scanBound() {
    const s = await loadBound();
    const rows = await partnerRows();
    const contracts = [TRADERFLY, ...rows.filter((p) => p.collection.chain_id === CHAIN_ID).flatMap((p) => partsOf(p).map((x) => x.contract))];
    const head = (await chain.head()) - 2;
    let a = s.cursor, span = LOG_SPAN;
    while (a <= head) {
      const b = Math.min(head, a + span - 1);
      let logs: FeedbackLog[];
      try { logs = await boundLogs(a, b, contracts); } catch (err) {
        if (span <= 500) throw err;
        span = Math.floor(span / 4);
        continue;
      }
      for (const l of logs) {
        const x = decodeBound(l);
        if (x) { keep(s, x); continue; }
        const raw = decodeBinding(l);
        const pb = raw && partnerBound(raw, CHAIN_ID, rows);
        if (pb) keep(s, pb);
      }
      a = b + 1;
      span = Math.min(LOG_SPAN, span * 2);
    }
    s.cursor = a;
    await saveBound(s);
    boundAt = now();
  }
  /** a wake the page just sent, on any adapter chain: its receipt's AgentBound logs for a fly or a partner NFT */
  async function seen(chainId: number, tx: string) {
    if (!ADAPTERS[chainId] || !/^0x[0-9a-f]{64}$/i.test(tx)) return { ok: false, found: 0 };
    const logs = await receipt(chainId, tx).catch(() => null);
    if (!logs) return { ok: false, found: 0 };
    const rows = await partnerRows();
    const found: (Bound | PBound)[] = [];
    for (const l of logs) {
      const fly = chainId === CHAIN_ID ? decodeBound(l) : null;
      const raw = fly ? null : decodeBinding(l);
      const x = fly ?? (raw && partnerBound(raw, chainId, rows));
      if (x) found.push(x);
    }
    if (found.length) {
      const s = await loadBound();
      if (found.map((x) => keep(s, x)).some(Boolean)) await saveBound(s);
    }
    return { ok: true, found: found.length };
  }

  // ---- a partner NFT's file and binding ----
  async function partnerOf(id: string, n: number) {
    const p = (await partnerRows()).find((x) => x.id === id);
    const at = p && locate(p, n);
    if (!p || !at) return null;
    const w = await d.pg.one<{ address: string }>("select address from mine.vault_wallets where id = ?", `${p.book}:${n}`).catch(() => null);
    return { p, part: at.part, token: at.token, wallet: w?.address ?? null };
  }
  const partnerFile = (id: string, n: number) => `${MINE_URL}/api/agents/partner/${id}/${n}.json`;
  async function partnerRegistration(id: string, n: number) {
    const x = await partnerOf(id, n);
    if (!x) return null;
    const b = ((await loadBound()).partners ?? []).find((o) => o.partner === id && o.n === n);
    const name = `${x.part.name} #${x.token}`;
    return {
      type: "https://eips.ethereum.org/EIPS/eip-8004#registration-v1",
      name,
      description: `${name}, an NFT trading on fly.ai: it has its own wallet${x.wallet ? ` (${x.wallet})` : ""}, run by a real `
        + `fruit-fly connectome. Its holder funds it; the fly's brain makes the calls, and every trade is public on chain.`,
      image: x.part.image ?? x.p.collection.image ?? `${SITE}/assets/og/traderflies.jpg`,
      supportedTrust: ["reputation"],
      services: [
        { name: "web", endpoint: `${SITE}/traderflies/partner?p=${id}&n=${n}` },
        ...(x.wallet ? [{ name: "agentWallet", endpoint: `eip155:${CHAIN_ID}:${x.wallet}` }] : []),
      ],
      x402Support: false,
      active: true,
      registrations: b ? [{ agentId: b.agent, agentRegistry: `eip155:${b.chain_id}:${REGISTRY}` }] : [],
    };
  }
  async function partnerNft(id: string, n: number) {
    const x = await partnerOf(id, n);
    if (!x) return null;
    const b = ((await loadBound()).partners ?? []).find((o) => o.partner === id && o.n === n) ?? null;
    const chainId = x.p.collection.chain_id;
    return { partner: id, n, chain_id: chainId, adapter: ADAPTERS[chainId] ?? null, contract: x.part.contract, token: x.token,
      uri: partnerFile(id, n), agent_id: b?.agent ?? null, tx: b?.tx ?? null, by: b?.by ?? null,
      agentnfts: "https://agentnfts.io/",
      adapterscan: `https://adapterscan.com/collection/${chainId === 1 ? "mainnet" : chainId === 8453 ? "base" : "robinhood"}/${x.part.contract.toLowerCase()}` };
  }
  let binding: Promise<void> | null = null;
  const refreshBound = () => (binding ??= scanBound().catch((err) => console.error(`agents nft: ${err instanceof Error ? err.message : err}`))
    .finally(() => { binding = null; }));
  async function nftOf(fly: number) {
    const b = (await loadBound()).bound.find((o) => o.fly === fly) ?? null;
    return { fly, adapter: ADAPTER, chain_id: CHAIN_ID, trader_fly: TRADERFLY, uri: agentFileUrl(fly),
      agent_id: b?.agent ?? null, tx: b?.tx ?? null, by: b?.by ?? null,
      agentnfts: "https://agentnfts.io/", adapterscan: `https://adapterscan.com/collection/robinhood/${TRADERFLY}` };
  }

  // ---- ratings ----
  type Store = { cursor: number; ratings: Rating[] };
  const load = async (): Promise<Store> =>
    (await d.pg.one<{ value: Store }>("select value from mine.vault_public where key = 'agent_ratings'"))?.value ?? { cursor: RATINGS_FROM, ratings: [] };
  const save = (s: Store) => d.pg.run(`insert into mine.vault_public (key, value, updated_at) values ('agent_ratings', ?::text::jsonb, now())
    on conflict (key) do update set value = excluded.value, updated_at = now()`, JSON.stringify(s));
  const agentOf = async (wallet: string) => {
    const a = await d.pg.one<{ value: any }>("select value from mine.vault_public where lower(key) = ?", `vault:agent:${wallet.toLowerCase()}`);
    return Number.isInteger(a?.value?.agent_id) ? Number(a!.value.agent_id) : null;
  };
  const walletOf = async (fly: number) =>
    (await d.pg.one<{ address: string }>("select address from mine.vault_wallets where fly_id = ? order by id limit 1", fly))?.address ?? null;
  /** our agents: agent id -> { fly, wallet } */
  async function ours() {
    const rows = await d.pg.all<{ key: string; value: any }>("select key, value from mine.vault_public where key like 'vault:agent:%'");
    return new Map(rows.filter((r) => Number.isInteger(r.value?.agent_id))
      .map((r) => [Number(r.value.agent_id), { fly: Number(r.value.fly), wallet: r.key.slice("vault:agent:".length).toLowerCase() }]));
  }

  /** What tie a wallet has to a fly, if any: its owner now, a past holder of its wallet, or the community. */
  async function raterKind(fly: number, flyWallet: string, wallet: string): Promise<RaterKind | null> {
    const w = wallet.toLowerCase(), fw = flyWallet.toLowerCase();
    // a team wallet counts only as the owner (or past holder) of a fly it really holds - the user's own wallet holds
    // and runs flies (11-04: "i hold flies and have them active"); never as "community"
    const ownerOnly = personal.has(w);
    if (!/^0x[0-9a-f]{40}$/.test(w) || (team.has(w) && !ownerOnly) || w === fw) return null;
    const [owner, holder, former, held] = await Promise.all([
      d.pg.one<{ owner: string }>("select lower(owner) as owner from mine.xp_flies where id = ?", fly).catch(() => undefined),
      d.pg.one<{ holder: string }>("select lower(holder) as holder from mine.vault_ledger where lower(wallet) = ? and chain = 'robinhood'", fw).catch(() => undefined),
      d.pg.one<{ n: number }>("select count(*)::int as n from mine.vault_moves where lower(wallet) = ? and lower(holder) = ?", fw, w).catch(() => undefined),
      d.pg.one<{ total: string; flies: number }>("select (liquid + staked + locked)::text as total, flies from mine.xp_holders where wallet = ?", w).catch(() => undefined),
    ]);
    if (owner?.owner === w || holder?.holder === w) return "owner";
    if ((former?.n ?? 0) > 0) return "former";
    if (ownerOnly) return null;
    if (held && (BigInt(held.total.split(".")[0]) >= ACTIVE_AT || held.flies > 0)) return "community";
    return null;
  }

  let scanning: Promise<void> | null = null, scannedAt = 0;
  /** New feedback on our agents since the cursor, a span at a time; each new rating gets its rater's kind now. */
  async function scan() {
    const s = await load();
    const mine = await ours();
    const head = (await chain.head()) - 2;
    let a = s.cursor, span = LOG_SPAN;
    const times = new Map<number, number>();
    while (a <= head) {
      const b = Math.min(head, a + span - 1);
      let logs: FeedbackLog[];
      try { logs = await chain.logs(a, b); } catch (err) {
        if (span <= 500) throw err;
        span = Math.floor(span / 4);
        continue;
      }
      for (const l of logs) {
        const agent = Number(BigInt(l.topics[1] ?? "0x0"));
        const ag = mine.get(agent);
        if (!ag) continue;
        const block = Number(l.blockNumber);
        if (l.topics[0] === REVOKED) {
          const client = `0x${l.topics[2].slice(-40)}`.toLowerCase(), index = Number(BigInt(l.topics[3]));
          for (const r of s.ratings) if (r.agent === agent && r.client === client && r.index === index) r.revoked = true;
          continue;
        }
        if (l.topics[0] !== NEW_FEEDBACK) continue;
        const f = decodeFeedback(l);
        if (s.ratings.some((r) => r.agent === agent && r.client === f.client && r.index === f.index)) continue;
        if (!times.has(block)) times.set(block, await chain.blockTime(block).catch(() => now()));
        s.ratings.push({ agent, client: f.client, index: f.index, score: f.score, tag2: f.tag2.slice(0, 32), comment: commentOf(f.uri),
          who: f.tag1 === "trading" ? await raterKind(ag.fly, ag.wallet, f.client) : null, at: times.get(block)!, block, tx: l.transactionHash });
      }
      a = b + 1;
      span = Math.min(LOG_SPAN, span * 2);
    }
    s.cursor = a;
    await save(s);
    scannedAt = now();
  }
  const refresh = () => (scanning ??= scan().catch((err) => console.error(`agents ratings: ${err instanceof Error ? err.message : err}`))
    .finally(() => { scanning = null; }));
  function start() {
    setTimeout(refresh, 20_000).unref();
    setInterval(refresh, SCAN_MS).unref();
    setTimeout(refreshBound, 40_000).unref();
    setInterval(refreshBound, SCAN_MS).unref();
  }

  async function names(wallets: string[]) {
    const m = new Map<string, string>();
    if (!wallets.length) return m;
    const list = `{${wallets.join(",")}}`;
    const [nicks, xs] = await Promise.all([
      d.pg.all<{ wallet: string; nickname: string }>("select wallet, nickname from mine.profiles where wallet = any(?::text[])", list).catch(() => []),
      d.pg.all<{ wallet: string; username: string }>("select wallet, username from mine.x_links where wallet = any(?::text[])", list).catch(() => []),
    ]);
    for (const x of xs) m.set(x.wallet, `@${x.username}`);
    for (const n of nicks) if (n.nickname) m.set(n.wallet, n.nickname);
    return m;
  }

  async function ratingsOf(fly: number) {
    const wallet = await walletOf(fly);
    if (!wallet) return null;
    const id = await agentOf(wallet);
    const s = id === null ? null : summarize((await load()).ratings.filter((r) => r.agent === id));
    const recent = (s?.latest ?? []).slice(0, 20);
    const who = await names(recent.map((r) => r.client));
    return { fly, wallet, agent_id: id, reputation: REPUTATION, stars: s?.stars ?? null, count: s?.count ?? 0, by: s?.by ?? {},
      unverified: s?.unverified ?? 0,
      recent: recent.map((r) => ({ wallet: r.client, name: who.get(r.client) ?? null, stars: starsOf(r.score), who: r.who,
        comment: r.comment, at: new Date(r.at).toISOString(), tx: r.tx })) };
  }

  async function rater(fly: number, wallet: string) {
    const fw = await walletOf(fly);
    if (!fw || !/^0x[0-9a-f]{40}$/.test(wallet)) return null;
    const id = await agentOf(fw);
    const who = id === null ? null : await raterKind(fly, fw, wallet);
    const last = id === null ? null : summarize((await load()).ratings.filter((r) => r.agent === id && r.client === wallet)).latest[0] ?? null;
    return { fly, agent_id: id, reputation: REPUTATION, can: who !== null, who,
      mine: last ? { stars: starsOf(last.score), comment: last.comment, at: new Date(last.at).toISOString() } : null };
  }

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    if (req.method === "POST" && url.pathname === "/api/agents/nft/seen") {
      let body: any = null;
      try {
        let raw = "";
        for await (const c of req) { raw += c; if (raw.length > 2_000) break; }
        body = JSON.parse(raw);
      } catch { /* below */ }
      const r = await seen(Number(body?.chain_id), String(body?.tx ?? ""));
      d.send(res, r.ok ? 200 : 400, r);
      return true;
    }
    if (req.method !== "GET") return false;
    const pm = /^\/api\/agents\/partner\/([a-z][a-z0-9]{1,19})\/(\d{1,10})(\.json|\/nft)?$/.exec(url.pathname);
    if (pm) {
      const r = pm[3] === "/nft" ? await partnerNft(pm[1], Number(pm[2])) : await partnerRegistration(pm[1], Number(pm[2]));
      d.send(res, r ? 200 : 404, r ?? { error: "no such partner NFT" });
      return true;
    }
    const nm = /^\/api\/agents\/fly\/(\d{1,6})\/nft$/.exec(url.pathname);
    if (nm) {
      if (url.searchParams.get("fresh") === "1" && now() - boundAt > FRESH_MS) await refreshBound();
      d.send(res, 200, await nftOf(Number(nm[1])));
      return true;
    }
    const rm = /^\/api\/agents\/fly\/(\d{1,6})\/(ratings|rater)$/.exec(url.pathname);
    if (rm) {
      const fly = Number(rm[1]);
      if (rm[2] === "ratings") {
        if (url.searchParams.get("fresh") === "1" && now() - scannedAt > FRESH_MS) await refresh();
        const r = await ratingsOf(fly);
        d.send(res, r ? 200 : 404, r ?? { error: "no wallet for this fly" });
      } else {
        const r = await rater(fly, (url.searchParams.get("wallet") ?? "").toLowerCase());
        d.send(res, r ? 200 : 400, r ?? { error: "a fly with a wallet, and ?wallet=0x.." });
      }
      return true;
    }
    const m = /^\/api\/agents\/fly\/(\d{1,6})(\.json)?$/.exec(url.pathname);
    if (m) {
      const f = await facts(Number(m[1]));
      if (!f) { d.send(res, 404, { error: "no wallet for this fly" }); return true; }
      d.send(res, 200, registration(f, d.quantumKey?.(f.fly) ?? null));
      return true;
    }
    if (url.pathname === "/api/agents") {
      const [rows, store, nfts] = await Promise.all([
        d.pg.all<{ key: string; value: any }>("select key, value from mine.vault_public where key like 'vault:agent:%'"), load(), loadBound()]);
      const nftOfFly = new Map(nfts.bound.map((b) => [b.fly, b.agent]));
      const byAgent = new Map<number, Rating[]>();
      for (const r of store.ratings) (byAgent.get(r.agent) ?? byAgent.set(r.agent, []).get(r.agent)!).push(r);
      d.send(res, 200, { registry: REGISTRY, reputation: REPUTATION, chain_id: CHAIN_ID, agents: rows
        .map((r) => {
          const s = summarize(byAgent.get(r.value?.agent_id) ?? []);
          return { fly: r.value?.fly, wallet: r.key.slice("vault:agent:".length), agent_id: r.value?.agent_id,
            nft_agent_id: nftOfFly.get(Number(r.value?.fly)) ?? null,
            rating: s.count ? { stars: s.stars, count: s.count } : null };
        })
        .sort((a, b) => a.fly - b.fly) });
      return true;
    }
    return false;
  }

  return { route, facts, scan, scanBound, seen, nftOf, partnerNft, partnerRegistration, start, ratingsOf, rater, raterKind };
}
