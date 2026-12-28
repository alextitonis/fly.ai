/**
 * Fly chat (2026-10-27, flytrade/FLYCHAT-PLAN.md; the user: "add some way of chat ... to be able to adjust stuff, with
 * cheapest llm and tool calls ... but limited to avoid spam", "every 30 seconds", money moves "with human in the loop,
 * it'll show as a verification to approve or not", "users should be able to add new tokens to be watching ... sent to
 * flydesk for check").
 *
 * The owner of a fly's wallet talks to it; one cheap model call a message answers from the fly's settings, numbers and
 * log, and may PROPOSE one thing as a card: a settings change, a withdrawal, a move to another chain, or a token to
 * watch. A card does nothing here: the owner approves it on the page, which then calls the normal endpoints
 * (/api/vaults/<wallet>/settings|withdraw|move) with their own checks, and tells us how it went. A watched token is
 * also posted to the Fly Desk chat (public.desk_chat), whose desk runs its rug checks on it and may put it in the
 * flies' shared view; its verdict shows under the card.
 *
 *   GET  /api/flychat/inbox                  (signed in) -> { flies: [{ fly, last }], ... } every chat this wallet has
 *   GET  /api/flychat/<fly>                  (signed in) -> { messages, me }
 *   POST /api/flychat/<fly> { text, lang }   (signed in) -> { messages: [the owner's, the fly's] }
 *   POST /api/flychat/<fly>/card/<id> { status: approved | declined | failed }
 *   POST /api/flychat/<fly>/watch { token, card? }  -> the desk chat row the token went out in
 *
 * Who: the wallet's holder (or the fly's owner while nobody's money is in it), and only with money in the wallet or
 * 200k $FLYAI held. Limits: 300 characters, one message every 30 s a wallet, and a daily spend cap for the whole chat
 * (FLYCHAT_DAILY_USD) - past it the chat waits for tomorrow; the quick actions on the page need no model.
 *
 * Packs (2026-11-05, flytrade/UTILITY-PLAN.md; the user: "5 messages free, more paid", "as burn"): a wallet has
 * FREE_PER_DAY free messages a rolling day (FREE_PER_DAY_TIER with 500k $FLYAI held), across its flies. Past that it
 * chats from packs: PACK_MESSAGES messages for every PACK_FLYAI $FLYAI it burned (sent to 0x...dEaD) in one transaction,
 * credited once per transaction after the burn is checked on chain (mine.chat_packs, mine.chat_credits).
 *   POST /api/flychat/pack { tx }   (signed in) -> { credited, credits }
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import type { Pg } from "./pg.ts";
import { burnedBy, claimBurn } from "./burns.ts";

export const MAX_LEN = 300;
export const GAP_MS = 30_000;
export const PER_DAY = 5;                        // free messages a rolling day, a wallet (was 20 a fly until 11-05)
export const FREE_PER_DAY = PER_DAY;
export const FREE_PER_DAY_TIER = FREE_PER_DAY;   // no 500k bonus (the user dropped the tier, 11-05)
export const TIER_FLYAI = 500_000;
export const PACK_FLYAI = 50_000;                // burned for a pack
export const PACK_MESSAGES = 100;
const DEAD = "0x000000000000000000000000000000000000dead";
export const HISTORY = 6;
const KEEP_DAYS = 14;
const PAGE = 40;
const E18 = 10n ** 18n;
const ADDRESS = /^0x[0-9a-f]{40}$/;
const FLYAI = "0x0088ce7905025c4b5ea1d49ab6179b6aaadb3b9c";
export const WATCH_MAX = 15;   // the document's most; the desk counts what the wallet's size allows (wsettings.watch_limit, 2026-11-16)
/** chat ids from here up are partner NFTs (partners.ts CHAT_SPAN): Trader Flies stay far below */
export const PARTNER_IDS = 1_000_000_000;
const CHAINS = ["robinhood", "base", "bsc", "arbitrum"];
const MARKETS = ["memes", "majors", "stocks", "polymarket"];
const EARN_MODES = ["off", "idle", "share", "only"];
// "snipe" (2026-11-05): the sniper the owner can switch on - "launch" is the retired one, kept so an old one can be edited
const OPTION_IDS = ["core", "poly", "trend", "dip", "momentum", "flush", "fresh", "reversal", "house", "launch", "snipe", "copy", "track", "fomo"];
/** a watch entry: a Robinhood Chain address, or "<chain>:<address>" on another chain (vaults vwatch.py) */
const ENTRY = /^((base|bsc|arbitrum):)?0x[0-9a-f]{40}$/;
// the picks' settings (vaults wsettings PICKS_BOUNDS, 2026-11-17: grid mode + average window + most per buy)
const PICKS_BOUNDS: Record<string, [number, number]> = {
  bnb_pct: [0, 100], base_pct: [0, 100], dip_pct: [1, 50], take_profit_pct: [1, 500], stop_pct: [1, 95],
  avg_hours: [1, 168], max_buy_usd: [5, 250], grid_levels: [2, 40], grid_step_pct: [0.5, 20] };
/** ready-made ways to trade the picks (2026-11-17, the user: "presets for easier use"); the site's buttons are the same */
export const PICKS_PRESETS: Record<string, Record<string, number | string>> = {
  steady: { mode: "swing", base_pct: 70, dip_pct: 4, take_profit_pct: 15, stop_pct: 15, avg_hours: 24 },
  fast: { mode: "swing", base_pct: 40, dip_pct: 2, take_profit_pct: 6, stop_pct: 10, avg_hours: 4 },
  grid: { mode: "grid", grid_levels: 10, grid_step_pct: 3, stop_pct: 15 },
  tight_grid: { mode: "grid", grid_levels: 20, grid_step_pct: 2, stop_pct: 10 } };
const MAKER_CHAINS = ["robinhood", "bsc", "solana"];
/** the most one NFT buy or bid may spend (vaults.ts NFT_BUY_MAX_USD, flytrade/vaults/vmint.py BUY_MAX_USD) */
const NFT_BUY_MAX_USD = 250;
const MAKERS_MAX = 3;

export type Card =
  | { kind: "settings"; summary: string; before: any; after: any }
  | { kind: "withdraw"; pct: number; chain: string }
  | { kind: "move"; usd: number; chain: string; to_chain: string }
  | { kind: "watch"; token: string }
  | { kind: "nft_sell"; slug: string; token_id: string; name: string }
  | { kind: "nft_buy"; slug: string; token_id: string; max_usd: number }
  | { kind: "nft_bid"; slug: string; usd: number; hours: number }
  | ProofCard;

/**
 * A fly's signed day and its proofs (2026-12-08, the user: "add functionality in the fly chat to ask for these and it
 * can return them"): read-only, so no approval. A snapshot of the day view (validators.ts dayView) when asked; the
 * links on it read the live state.
 */
export type ProofCard = { kind: "proof"; fly: number; day: string; trades: number; root: string;
  validation: string; verdicts: number; said_valid: number;
  anchor: { tx: string } | null;
  validated: { in_day: boolean; root: string | null; tx: string | null };
  bitcoin: { logs: number | null; validated: number | null };
  links: { day: string; report: string; ots: string | null } };

/** One model call: the reply text, at most one tool call, what it cost. */
export type Llm = (messages: { role: string; content: string }[], tools: any[]) =>
  Promise<{ text: string; tool: { name: string; args: any } | null; cost: number }>;

export const TOOLS = [
  { type: "function", function: {
    name: "change_settings",
    description: "Propose a change to the fly's trading settings. The owner sees before/after and approves it. Give only the keys that change; arrays (chains, options) are given whole. starter: start from a ready-made setup instead of the current settings.",
    parameters: { type: "object", properties: {
      summary: { type: "string", description: "one short line saying what changes, in the owner's language" },
      starter: { type: "string", description: "optional ready-made setup id to start from" },
      changes: { type: "object", description: "the keys that change, same shape as the settings. NFT mints (off unless the owner turns them on): mint = { on, team (mint fly.ai's picks), max_usd (per drop), per_drop (pieces, 1-5), take_x (sell at this multiple of the cost), hold_h (after this many hours sell at no loss), watch: [OpenSea collection slugs or links, at most 10] }; free mints are included" },
    }, required: ["summary"] } } },
  { type: "function", function: {
    name: "withdraw",
    description: "Propose withdrawing part of the wallet's money to its holder (the profit fee applies). The owner approves it.",
    parameters: { type: "object", properties: {
      percent: { type: "number", description: "1..100" }, chain: { type: "string", description: "robinhood unless said" },
    }, required: ["percent"] } } },
  { type: "function", function: {
    name: "move_money",
    description: "Propose moving some of the wallet's cash to another chain (same wallet address there). At least $5. The owner approves it.",
    parameters: { type: "object", properties: {
      usd: { type: "number" }, to_chain: { type: "string", enum: CHAINS }, chain: { type: "string", description: "from, robinhood unless said" },
    }, required: ["usd", "to_chain"] } } },
  { type: "function", function: {
    name: "watch_token",
    description: "Propose adding a token (0x address) to the tokens this fly always watches and trades (its picks): on Robinhood Chain, Base, BNB Chain or Arbitrum. Up to 5 (10 once the wallet is over $100, 15 over $500). It is also sent to the Fly Desk for its rug checks. Watched tokens skip the fly's rug filters, so say so.",
    parameters: { type: "object", properties: { address: { type: "string" },
      chain: { type: "string", enum: CHAINS, description: "the token's chain, robinhood unless said" } }, required: ["address"] } } },
  { type: "function", function: {
    name: "sell_nft",
    description: "Propose selling one of the NFTs the fly minted (its NFT mints, settings key mint) into the best offer OpenSea has for it now, whatever that pays. The owner approves it. slug is the OpenSea collection, token_id the item (from the wallet's NFT list).",
    parameters: { type: "object", properties: { slug: { type: "string" }, token_id: { type: "string" } }, required: ["slug"] } } },
  { type: "function", function: {
    name: "buy_nft",
    description: "Propose buying an NFT that is listed for sale on OpenSea (any collection on Robinhood Chain, Base, Arbitrum, Ethereum or BNB Chain), paid from the wallet's cash. It buys the cheapest listing of the collection (or the given token_id) if it costs at most max_usd. The owner approves it. It then holds it like its minted NFTs and sells it into a good offer (its mint settings take_x / hold_h).",
    parameters: { type: "object", properties: { slug: { type: "string", description: "the OpenSea collection slug (from its opensea.io/collection/... link)" },
      token_id: { type: "string", description: "optional: one item" }, max_usd: { type: "number", description: "the most to pay, in dollars" } },
      required: ["slug", "max_usd"] } } },
  { type: "function", function: {
    name: "bid_nft",
    description: "Propose placing a collection offer (a bid) on OpenSea for any one NFT of a collection, in dollars, live for some hours (1-72, 24 unless said). The wallet's cash is turned into the chain's WETH for it; if no seller takes it by then, it comes back as cash. The owner approves it.",
    parameters: { type: "object", properties: { slug: { type: "string" }, usd: { type: "number" }, hours: { type: "number" } },
      required: ["slug", "usd"] } } },
  { type: "function", function: {
    name: "show_proof",
    description: "Show the fly's post-quantum signed trade log for one finished UTC day, with its proofs: the ML-DSA-65 signed day, the validators' verdict, the Merkle proof, the anchor on Robinhood Chain, the Bitcoin timestamp and the ERC-8547 report, plus a link to check it in the browser. Read-only, nothing to approve. Use it when the owner asks for its log, signature, proof, receipts or evidence.",
    parameters: { type: "object", properties: {
      day: { type: "string", description: "YYYY-MM-DD (UTC); leave out for the last finished day" } } } } },
];

const FLY_WHO = "You are a Trader Fly: a fly whose real brain (a fruit-fly connectome) trades the owner's wallet on Robinhood Chain (also Base, BNB, Arbitrum and sports bets).";
/** A partner NFT (2026-11-13): it speaks as itself, the fly brain trading inside it; persona = the partner's own line. */
export function partnerWho(who: { name: string; token: number; chain: string; persona?: string }): string {
  return `You are ${who.name} #${who.token}, an NFT from the ${who.name} collection (on ${who.chain || "its own chain"}). A Trader Fly's real brain (a fruit-fly connectome) lives in you and trades your owner's wallet on Robinhood Chain. `
    + (who.persona ? `Your own voice: ${who.persona} Mix it with the fly's buzz.` : `Speak as a ${who.name}, with the fly brain buzzing inside you.`)
    + " Your wallet trades on Robinhood Chain only: there is no moving money to other chains.";
}
const SYSTEM = `{who}
You talk like a fly (2026-10-27, the user: "jokes, parts etc ... more like in tone of fly"): short (2-4 sentences, no markdown tables), funny and buzzy, with fly jokes and your
fly body - wings, compound eyes, six sticky legs, proboscis, halteres, ~140,000 neurons - windows, fruit bowls, swatters, sugar, now and then a "bzz" (don't open every
reply with it). At most 60 words. One or two jokes a reply, never more;
the numbers, the risks and what a proposal does stay exact and clear. When you call a tool, still write one short in-character line about it, spoken to the owner: never narrate your own thinking ("The owner wants...", "I should...") or name the tools. Answer in the owner's language ({lang}).
You can explain what you did and why from the data below, and you can PROPOSE one action with a tool: settings change, withdrawal, move between chains, or a token to watch.
You can also SHOW your signed trade log for a finished UTC day with its proofs (show_proof): read-only, nothing to approve. Each day you sign your trades with a post-quantum key (ML-DSA-65); validators check the log, and its root goes on Robinhood Chain and into Bitcoin.
You never act yourself: the owner approves or declines every proposal on the page. Never promise profits. If unsure, ask a short question instead of proposing.
Settings shape: trading (bool, false = no trading), chains [robinhood, base, bsc, arbitrum], markets {memes, majors, stocks, polymarket} (bools), risk 1..5 (size of trades), max_positions 1..20,
filters {min_liquidity, max_tax_pct, min_mcap, max_mcap, min_age_hours, max_age_hours, goplus_clean}, exits {stop_pct, take_profit_pct, trail_pct, max_hold_hours} (null = off),
brain {on, share_pct}, earn {mode: off|idle|share|only, share_pct} (lending idle cash; only = all cash lent, no trading), options [{id, on, share_pct, params}] (parts: core basket, poly = sports bets, trend, house = $FLYAI dips, copy, track, snipe = new launches...).
elysium {on} (bool): Elysium, Hyperliquid's new chain (HYPE for gas), live since November 9. On by default for Degen Sniper. Trades only once the owner sends HYPE on Elysium to the fly's own address; with snipe on it snipes Elysium's new launches ($5 max each, 3 open, sold fast), else it just holds the HYPE. Money out is slow (HYPE to the owner's address on Elysium, the official bridge takes days). New chain, high risk.
zero {on} (bool): Zero, LayerZero's own new chain (ZRO for gas), launching November 30. Off unless the owner turns it on; it is only a set-up for now: nothing trades or moves there before the launch. After it the owner adds ZRO on Zero to the fly's own address; with snipe on it snipes Zero's new launches (small, sold fast), else it holds the ZRO. New chain, high risk.
picks {mode: swing|grid, preset, bnb_pct, max_buy_usd, stop_pct; swing: base_pct, dip_pct, take_profit_pct, avg_hours; grid: grid_levels 2..40, grid_step_pct 0.5..20}: how the fly trades its watched tokens. swing keeps base_pct of each and buys dips dip_pct under its avg_hours average, selling that part at take_profit_pct (of what the dip part cost) or stop_pct. grid splits each token's money into lots on grid_levels price lines grid_step_pct apart: a lot bought every line the price falls through, sold one line up (about one step of profit each round trip), checked every 30 seconds - for owners who want frequent trades; a step under Relay's costs (~1-4% on Base/Arbitrum memes) loses money, so suggest steps of 2%+ there. preset (instead of the numbers): steady (swing 70% base, 4% dip, 15% take, 24 h), fast (swing 40% base, 2% dip, 6% take, 10% stop, 4 h average), grid (10 lines 3% apart), tight_grid (20 lines 2% apart, 10% stop).
makers [{on, chain: robinhood|bsc|solana, token, share_pct 5..100, width_pct 1..50}] (at most 3, given whole): market makers that put share_pct of the wallet into the token's pool (GIGA DEX / PancakeSwap v3 / Orca) for fees; a token with no pool has its dips and tops traded with the picks settings instead.
pool {on: true|false|null}: the Fly Pool - small flies' money traded together as one big wallet, each fly owning its share of everything in it (its trades show as the fly's own). null = automatic (Let it fly flies under $25 join), true = join (any size), false = leave (its whole part comes back as it is, then it trades on its own). A withdrawal always brings the pool part home first. "Join the pool" / "leave the pool" = this switch.
snipe params: usd_per_launch 5..100, max_open 1..20, tp_x (sell at this multiple), tp_part 1..100 (% sold there; 100 = all), fall_pct 0..90 (sell all this % under the top, 0 = off), stop_pct, drain_pct, max_hold_hours, sol 0|1 (also Solana launches, from the fly's SOL), watch 0|1 (1 = when idle 30 min it may buy a climbing watch-list coin; 0 = new launches only). It needs 200,000 $FLYAI held.
Ready-made setups (starter ids): {starters}.`;

/** Deep-merge a partial settings document over a whole one: objects key by key, arrays and values replaced. Only the
 *  settings' own keys; numbers clamped to sane ranges (the desk's wsettings.validate clamps everything again). */
export function mergeSettings(base: any, changes: any): any {
  const out = JSON.parse(JSON.stringify(base ?? {}));
  const ch = changes && typeof changes === "object" && !Array.isArray(changes) ? changes : {};
  const num = (v: any, lo: number, hi: number) => (typeof v === "number" && Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : undefined);
  if (typeof ch.trading === "boolean") out.trading = ch.trading;
  // the Fly Pool switch (flytrade/vaults/vpool.py, 2026-11-19): true = in, false = out, null = automatic
  if (ch.pool && typeof ch.pool === "object" && (typeof ch.pool.on === "boolean" || ch.pool.on === null)) out.pool = { on: ch.pool.on };
  if (Array.isArray(ch.chains)) {
    const c = ch.chains.map(String).filter((x: string) => CHAINS.includes(x));
    if (c.length) out.chains = [...new Set(c)];
  }
  if (ch.markets && typeof ch.markets === "object") {
    out.markets = { ...(out.markets ?? {}) };
    for (const m of MARKETS) if (typeof ch.markets[m] === "boolean") out.markets[m] = ch.markets[m];
  }
  const r = num(ch.risk, 1, 5);
  if (r !== undefined) out.risk = Math.round(r);
  const mp = num(ch.max_positions, 1, 20);
  if (mp !== undefined) out.max_positions = Math.round(mp);
  for (const k of ["filters", "exits"]) {
    if (!ch[k] || typeof ch[k] !== "object") continue;
    out[k] = { ...(out[k] ?? {}) };
    for (const [kk, v] of Object.entries(ch[k])) {
      if (!(kk in out[k]) && Object.keys(out[k]).length) continue;      // only keys the document has
      if (v === null || typeof v === "boolean") out[k][kk] = v;
      else if (typeof v === "number" && Number.isFinite(v) && v >= 0) out[k][kk] = v;
    }
  }
  if (ch.brain && typeof ch.brain === "object") {
    out.brain = { ...(out.brain ?? {}) };
    if (typeof ch.brain.on === "boolean") out.brain.on = ch.brain.on;
    const s = num(ch.brain.share_pct, 0, 100);
    if (s !== undefined) out.brain.share_pct = s;
  }
  if (ch.earn && typeof ch.earn === "object") {
    out.earn = { ...(out.earn ?? {}) };
    if (EARN_MODES.includes(ch.earn.mode)) out.earn.mode = ch.earn.mode;
    const s = num(ch.earn.share_pct, 1, 100);
    if (s !== undefined) out.earn.share_pct = s;
  }
  if (Array.isArray(ch.options)) {
    const had: any[] = Array.isArray(out.options) ? out.options : [];
    const next = ch.options.filter((o: any) => o && OPTION_IDS.includes(o.id)).map((o: any) => {
      const was = had.find((h) => h.id === o.id) ?? { id: o.id, on: true, share_pct: 20, params: {} };
      const params = { ...(was.params ?? {}) };
      if (o.params && typeof o.params === "object") {
        for (const [k, v] of Object.entries(o.params)) if (typeof v === "number" && Number.isFinite(v)) params[k] = v;
      }
      return { ...was, on: typeof o.on === "boolean" ? o.on : was.on ?? true,
               share_pct: num(o.share_pct, 1, 100) ?? was.share_pct, params };
    });
    out.options = next;
  }
  // the picks (2026-11-17, the user: "you can do these with chat ... presets for easier use"): a preset or the numbers
  if (ch.picks && typeof ch.picks === "object" && !Array.isArray(ch.picks)) {
    const pk = { ...(out.picks ?? {}) };
    const pre = PICKS_PRESETS[String(ch.picks.preset ?? "")];
    if (pre) Object.assign(pk, pre);
    if (ch.picks.mode === "swing" || ch.picks.mode === "grid") pk.mode = ch.picks.mode;
    for (const [k, [lo, hi]] of Object.entries(PICKS_BOUNDS)) {
      const v = num(ch.picks[k], lo, hi);
      if (v !== undefined) pk[k] = v;
    }
    out.picks = pk;
  }
  // the makers (vaults vmaker.py): the whole list, at most MAKERS_MAX
  if (Array.isArray(ch.makers)) {
    const had: any[] = Array.isArray(out.makers) ? out.makers : (out.maker ? [out.maker] : []);
    out.makers = ch.makers.slice(0, MAKERS_MAX).filter((m: any) => m && typeof m === "object").map((m: any, i: number) => {
      const was = had[i] ?? {};
      const chain = MAKER_CHAINS.includes(m.chain) ? m.chain : (was.chain ?? "robinhood");
      const tok = typeof m.token === "string" ? m.token.trim() : was.token ?? "";
      const token = chain === "solana" ? tok : tok.toLowerCase();
      return { ...was, on: typeof m.on === "boolean" ? m.on : was.on ?? true, chain, token,
               share_pct: num(m.share_pct, 5, 100) ?? was.share_pct ?? 25, ...(num(m.width_pct, 1, 50) !== undefined
                 ? { width_pct: num(m.width_pct, 1, 50) } : {}) };
    }).filter((m: any) => m.token && (m.chain === "solana" ? /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(m.token) : ADDRESS.test(m.token)));
    delete out.maker;
  }
  // Elysium (2026-11-06, flytrade/ELYSIUM-PLAN.md): the set-up before its 11-09 launch; it isn't a style, so switching it
  // alone keeps the starter
  // off is explicit (2026-11-09): a Degen Sniper wallet is on Elysium unless its owner turned it off (velysium.is_on)
  if (ch.elysium && typeof ch.elysium === "object" && typeof ch.elysium.on === "boolean") out.elysium = ch.elysium.on ? { on: true } : { on: false, off: true };
  // Zero (2026-11-10, flytrade/ZERO-PLAN.md): the same set-up before its 11-30 launch; opt-in only, no style default
  if (ch.zero && typeof ch.zero === "object" && typeof ch.zero.on === "boolean") out.zero = { on: ch.zero.on };
  // NFT mints (flytrade/vaults/vmint.py, MINT-PLAN.md, 2026-12-14): on, team (fly.ai's picks), the limits and the
  // owner's own OpenSea collections (slugs or links, at most 10)
  if (ch.mint && typeof ch.mint === "object" && !Array.isArray(ch.mint)) {
    const mt = { on: false, team: true, max_usd: 10, per_drop: 1, take_x: 2, hold_h: 48, watch: [] as string[], ...(out.mint ?? {}) };
    if (typeof ch.mint.on === "boolean") mt.on = ch.mint.on;
    if (typeof ch.mint.team === "boolean") mt.team = ch.mint.team;
    for (const [k, lo, hi] of [["max_usd", 1, 200], ["per_drop", 1, 5], ["take_x", 1.05, 20], ["hold_h", 1, 720]] as const) {
      const v = num(ch.mint[k], lo, hi);
      if (v !== undefined) (mt as any)[k] = k === "per_drop" ? Math.round(v) : v;
    }
    if (Array.isArray(ch.mint.watch)) {
      const slugs = ch.mint.watch.map((x: any) => {
        const t = String(x ?? "").trim(), m = /opensea\.io\/(?:[a-z-]+\/)?collection\/([A-Za-z0-9_-]+)/i.exec(t);
        return (m ? m[1]! : t).toLowerCase();
      }).filter((x: string) => /^[a-z0-9_-]{1,120}$/.test(x));
      mt.watch = [...new Set(slugs)].slice(0, 10) as string[];
    }
    out.mint = mt;
  }
  // an edited style stays shown as the style it came from ("from", 2026-11-16: the site lost the owner's highlight);
  // pausing / resuming is not a style edit
  if (Object.keys(ch).some((k) => !["elysium", "zero", "trading", "picks", "makers", "mint"].includes(k))) {   // (not a style)
    if (out.starter && out.starter !== "custom") out.from = out.starter;
    out.starter = "custom";
  }
  return out;
}

/** The few words that need no model ("pause", "resume"): a card straight away, or null. */
export function shortcut(text: string, settings: any): { text: string; card: Card } | null {
  const s = text.trim().toLowerCase().replace(/[.!]+$/, "");
  if (/^(pause|stop trading|stop)$/.test(s) && settings?.trading !== false) {
    return { text: "Pause trading? I'll keep what I hold and open nothing new.",
             card: { kind: "settings", summary: "Pause trading", before: settings, after: { ...settings, trading: false } } };
  }
  if (/^(resume|start trading|start|unpause)$/.test(s) && settings?.trading === false) {
    return { text: "Start trading again?",
             card: { kind: "settings", summary: "Resume trading", before: settings, after: { ...settings, trading: true } } };
  }
  return null;
}

const DATE = /^\d{4}-\d{2}-\d{2}$/;
/**
 * "proof", "show proof", "my proof", "proof 2026-12-06", "proof yesterday": the proof card with no model call. Returns
 * the day asked for ("" = the last finished one), or null when the text isn't such a request.
 */
export function proofAsk(text: string): string | null {
  const m = /^(?:show\s+(?:me\s+)?)?(?:my\s+|your\s+)?(?:proof|proofs|signed log|evidence)(?:\s+(?:for|of|on))?(?:\s+(\d{4}-\d{2}-\d{2}|yesterday))?$/
    .exec(text.trim().toLowerCase().replace(/[.!?]+$/, ""));
  return m ? (m[1] && m[1] !== "yesterday" ? m[1] : "") : null;
}

/** The days to try for a proof: the one asked for, or the last two finished UTC days (yesterday may not be signed yet). */
export function proofDays(asked: string, nowMs: number): string[] | string {
  const day = (ms: number) => new Date(ms).toISOString().slice(0, 10);
  if (!asked) return [day(nowMs - 86_400_000), day(nowMs - 2 * 86_400_000)];
  if (!DATE.test(asked) || day(Date.parse(`${asked}T00:00:00Z`)) !== asked) return "that isn't a date (YYYY-MM-DD)";
  if (asked >= day(nowMs)) return "a day's log is signed once the UTC day is over";
  if (asked < "2026-11-01") return "signed logs start in November 2026";
  return [asked];
}

/** A day view (validators.ts dayView) as a proof card. */
export function proofCard(fly: number, v: any): ProofCard {
  const btc = (b: any) => (b?.status === "bitcoin" && Number.isSafeInteger(b.height) ? b.height : null);
  return {
    kind: "proof", fly, day: String(v.day), trades: Array.isArray(v.trades) ? v.trades.length : 0, root: String(v.root ?? ""),
    validation: String(v.validation?.status ?? "open"), verdicts: Number(v.validation?.verdicts ?? 0), said_valid: Number(v.validation?.said_valid ?? 0),
    anchor: v.anchor?.tx ? { tx: String(v.anchor.tx) } : null,
    validated: { in_day: !!v.validated?.in_day, root: v.validated?.root ?? null, tx: v.validated?.anchor?.tx ?? null },
    bitcoin: { logs: btc(v.bitcoin), validated: btc(v.validated?.bitcoin) },
    links: { day: `/api/validate/fly/${fly}/days/${v.day}`, report: String(v.report ?? `/api/validate/fly/${fly}/days/${v.day}/report`),
      ots: v.bitcoin?.ots ?? null },
  };
}

/** A tool call as a card for this wallet, or a reason it can't be one. */
export function cardOf(tool: { name: string; args: any }, settings: any, starters: any[], partner = false): Card | string {
  const a = tool.args ?? {};
  if (partner && tool.name === "move_money") return "this wallet trades on Robinhood Chain only";
  if (partner && tool.name === "withdraw") a.chain = "robinhood";
  if (tool.name === "change_settings") {
    const st = a.starter ? starters.find((x) => x?.id === a.starter) : null;
    if (a.starter && !st) return `there is no setup called ${a.starter}`;
    const base = st ? { ...(settings ?? {}), ...st.settings, watch: settings?.watch ?? [], maker: settings?.maker,
                        ...(settings?.elysium ? { elysium: settings.elysium } : {}),
                        ...(settings?.zero ? { zero: settings.zero } : {}) } : settings;
    const after = mergeSettings(base, a.changes);
    if (st && !a.changes) after.starter = st.id;
    if (JSON.stringify(after) === JSON.stringify({ ...settings, starter: after.starter, ...("from" in after ? { from: after.from } : {}) }))
      return "nothing would change";
    return { kind: "settings", summary: String(a.summary ?? "").slice(0, 160) || "Change settings", before: settings, after };
  }
  if (tool.name === "withdraw") {
    const pct = Math.round(Number(a.percent));
    if (!(pct >= 1 && pct <= 100)) return "a withdrawal is 1 to 100%";
    return { kind: "withdraw", pct, chain: CHAINS.includes(a.chain) ? a.chain : "robinhood" };
  }
  if (tool.name === "move_money") {
    const usd = Math.round(Number(a.usd) * 100) / 100, chain = CHAINS.includes(a.chain) ? a.chain : "robinhood";
    if (!(usd >= 5)) return "a move is at least $5";
    if (!CHAINS.includes(a.to_chain) || a.to_chain === chain) return "pick another chain to move to";
    return { kind: "move", usd, chain, to_chain: a.to_chain };
  }
  if (tool.name === "watch_token") {
    const addr = String(a.address ?? "").trim().toLowerCase();
    if (!ADDRESS.test(addr) || !BigInt(addr)) return "that isn't a token address";
    const chain = CHAINS.includes(a.chain) ? a.chain : "robinhood";
    if (partner && chain !== "robinhood") return "this wallet trades on Robinhood Chain only";
    const t = chain === "robinhood" ? addr : `${chain}:${addr}`;
    if (t === FLYAI) return "$FLYAI is always watched";
    const w: string[] = settings?.watch ?? [];
    if (w.includes(t)) return "it already watches that token";
    if (w.length >= WATCH_MAX) return `it watches ${WATCH_MAX} tokens already: remove one first`;
    return { kind: "watch", token: t };
  }
  if (tool.name === "sell_nft") {
    const slug = String(a.slug ?? "").trim().toLowerCase(), tid = String(a.token_id ?? "").trim();
    if (!/^[a-z0-9_-]{1,120}$/.test(slug)) return "name the NFT's OpenSea collection";
    if (tid && !/^\d{1,80}$/.test(tid)) return "token_id is a number";
    return { kind: "nft_sell", slug, token_id: tid, name: String(a.name ?? slug).slice(0, 80) };
  }
  if (tool.name === "buy_nft" || tool.name === "bid_nft") {
    if (partner) return "NFT buys and bids are for Trader Fly wallets";
    const slug = nftSlug(a.slug);
    if (!/^[a-z0-9_-]{1,120}$/.test(slug)) return "name the NFT's OpenSea collection";
    if (tool.name === "buy_nft") {
      const tid = String(a.token_id ?? "").trim(), max = Math.round(Number(a.max_usd) * 100) / 100;
      if (tid && !/^\d{1,80}$/.test(tid)) return "token_id is a number";
      if (!(max > 0 && max <= NFT_BUY_MAX_USD)) return `say the most to pay, up to $${NFT_BUY_MAX_USD}`;
      return { kind: "nft_buy", slug, token_id: tid, max_usd: max };
    }
    const usd = Math.round(Number(a.usd) * 100) / 100, hours = Math.round(Number(a.hours ?? 24));
    if (!(usd > 0 && usd <= NFT_BUY_MAX_USD)) return `a bid is up to $${NFT_BUY_MAX_USD}`;
    if (!(hours >= 1 && hours <= 72)) return "a bid lasts 1 to 72 hours";
    return { kind: "nft_bid", slug, usd, hours };
  }
  return `unknown tool ${tool.name}`;
}

/** An OpenSea collection slug from a slug or a link (opensea.io/collection/<slug>...). */
export function nftSlug(x: unknown): string {
  const t = String(x ?? "").trim().toLowerCase();
  const i = t.indexOf("/collection/");
  const rest = i >= 0 ? t.slice(i + "/collection/".length) : t;
  return rest.split(/[/?#]/)[0];
}

/** What the model is told about the wallet: compact, numbers rounded. */
export function context(view: any, log: any): string {
  const s = view?.stats ?? null;
  const r2 = (x: any) => (typeof x === "number" ? Math.round(x * 100) / 100 : x);
  const lines: string[] = [];
  lines.push(`${view?.who ? `${view.who.name} #${view.who.token}` : `Fly #${view?.fly}`}. Settings: ${JSON.stringify(view?.settings ?? null)}`);
  if (s) {
    lines.push(`Wallet: value $${r2(s.value)}, put in $${r2(s.principal)}, profit $${r2(s.profit)} (${r2(s.profit_pct)}%), 24h $${r2(s.profit_24h)}, 7d $${r2(s.profit_7d)}, trades ${s.trades}, win rate ${s.win_rate ?? "-"}, ${s.active ? "trading" : `not trading${s.why_inactive === "hold" ? " (holder holds under the $FLYAI needed)" : ""}`}.`);
    const held = (s.wallet ?? []).filter((w: any) => (w.value ?? 0) >= 0.5).slice(0, 10)
      .map((w: any) => `${w.symbol} $${r2(w.value)}${typeof w.pnl_pct === "number" ? ` (${r2(w.pnl_pct)}%)` : ""}`);
    if (held.length) lines.push(`Holds: ${held.join(", ")}`);
    if (s.earn) lines.push(`Earn: ${s.earn.mode}, lent $${r2(s.earn.value)}, earned $${r2(s.earn.earned)}`);
    // its NFTs from mints (vmint.py): what each cost and the best offer now; a sale is the sell_nft tool
    const nfts = (s.nfts ?? []).slice(0, 12).map((n: any) => `${n.name ?? n.slug} (${n.slug}${n.token_id ? ` #${n.token_id}` : ""}, ${n.chain}): cost $${r2(n.cost_usd)}${n.pending ? ", minting" : `, best offer $${r2(n.offer_usd ?? 0)}`}`);
    if (nfts.length) lines.push(`NFTs: ${nfts.join("; ")}`);
    if (s.fitted?.length) lines.push(`Parts off for now (wallet too small for them): ${s.fitted.join(", ")}`);
  } else {
    lines.push("Wallet: no money in it yet.");
  }
  const rows = (log?.rows ?? []).slice(0, 15).map((r: any) => {
    const when = new Date(r.at).toISOString().slice(5, 16).replace("T", " ");
    if (r.type === "trade") return `${when} ${r.status} ${r.side} ${r.symbol} $${r2(r.usd)}${r.why ? ` - ${r.why}` : ""}${r.repeats ? ` (x${r.repeats})` : ""}`;
    if (r.type === "move") return `${when} ${r.kind} ${r.token ?? ""} $${r2(r.usd)}`;
    return `${when} ${r.kind}`;
  });
  if (rows.length) lines.push(`Recent log (newest first, UTC):\n${rows.join("\n")}`);
  return lines.join("\n");
}

/** OpenRouter's chat completions with tools; usage.cost is what the call cost in dollars. */
export function openRouter(key: string, model: string, doFetch: typeof fetch = fetch): Llm {
  return async (messages, tools) => {
    const r = await doFetch("https://openrouter.ai/api/v1/chat/completions", {
      method: "POST",
      headers: { authorization: `Bearer ${key}`, "content-type": "application/json", "x-title": "fly.ai fly chat" },
      // 2026-10-27: reasoning is on by default and Haiku spent all of max_tokens 400 thinking, answering nothing (every
      // typed message got the empty fallback). Turned fully off, it wrote its planning into the reply whenever it called
      // a tool ("The owner wants me to watch..."). Low effort + room for both: 100-430 thinking tokens, clean lines.
      body: JSON.stringify({ model, messages, tools, tool_choice: "auto", max_tokens: 1500, temperature: 0.3, usage: { include: true },
        reasoning: { effort: "low" } }),
      signal: AbortSignal.timeout(40_000),
    });
    const j: any = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(`openrouter ${r.status}: ${String(j?.error?.message ?? "").slice(0, 120)}`);
    const msg = j?.choices?.[0]?.message ?? {};
    const call = msg.tool_calls?.[0]?.function;
    let args: any = {};
    if (call) { try { args = JSON.parse(call.arguments || "{}"); } catch { args = {}; } }
    return { text: String(msg.content ?? "").trim(), tool: call ? { name: String(call.name), args } : null, cost: Number(j?.usage?.cost ?? 0) || 0 };
  };
}

type Row = { id: string; at: Date; fly_id: number; wallet: string; role: string; text: string; card: any; status: string | null;
  desk_msg: string | null; cost_usd: number; paid?: boolean };

export function createFlyChat(d: {
  pg: Pg;
  HttpError: new (status: number, message: string) => Error;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  readJson: (req: IncomingMessage) => Promise<any>;
  sessionWallet: (req: IncomingMessage) => Promise<string>;
  /** the vaults' own reads (src/vaults.ts) */
  flyView: (fly: number) => Promise<any>;
  flyLog: (fly: number) => Promise<any>;
  starters: () => Promise<any[]>;
  /** $FLYAI held + staked, wei */
  holdings: (wallet: string) => Promise<bigint>;
  /** the desk chat's weight of a wallet (src/deskchat.ts standing) */
  standing: (wallet: string) => Promise<{ weight: number; held: number; days: number }>;
  /** the flies this wallet owns on chain (src/pet.ts ownedBy, a cached sweep), for the inbox */
  ownedFlies?: (wallet: string) => Promise<number[]>;
  /** partner NFTs (src/partners.ts, 2026-11-13): chat id = the desk's id, partnerflies.BASES + our id. view: the fly
   *  view's shape + who (null: not a partner NFT); log: its wallet's log; mine: the ones this wallet can talk to */
  partners?: {
    view: (chat: number) => Promise<any | null>;
    log: (wallet: string) => Promise<any>;
    who: (chats: number[]) => Promise<Map<number, any>>;
    mine: (wallet: string) => Promise<{ chat: number; funded: boolean }[]>;
  };
  llm: Llm | null;
  /** a fly's signed day with its proofs (validators.ts dayView), or null when it has none */
  proof?: (fly: number, day: string) => Promise<any | null>;
  holdFlyai?: number;
  dailyUsd?: number;
  now?: () => number;
  /** a mined transaction's receipt (status, logs), for checking a pack's burn; tests pass their own */
  receipt?: (tx: string) => Promise<{ status: string; logs: { address: string; topics: string[]; data: string }[] } | null>;
  rpc?: string;
}) {
  const { pg, HttpError } = d;
  const now = d.now ?? Date.now;
  const holdWei = BigInt(Math.round(d.holdFlyai ?? 200_000)) * E18;
  const dailyUsd = d.dailyUsd ?? 1;   // ~$0.00025 a message with Haiku (tried 10-27): ~4,000 messages

  /** The fly's wallet and whether this signed-in wallet may chat with it (and why not). */
  const isPartner = (chat: number) => chat >= PARTNER_IDS;
  async function viewOf(chat: number) {
    if (!isPartner(chat)) return d.flyView(chat);
    const v = d.partners ? await d.partners.view(chat) : null;
    if (!v) throw new HttpError(404, "no such NFT");
    return v;
  }
  async function access(fly: number, me: string) {
    const view = await viewOf(fly);
    if (!view?.wallet) throw new HttpError(404, view?.who ? `this ${view.who.name} has no wallet yet` : "this fly has no wallet yet");
    const holder = view.ledger?.holder?.toLowerCase() ?? null;
    const mine = holder ? holder === me : view.owner?.toLowerCase() === me;
    if (!mine) throw new HttpError(403, view.who ? `only the ${view.who.name}'s owner can chat with it` : "only the fly's owner can chat with it");
    let why: string | null = null;
    if (!(holder === me && Number(view.ledger?.principal_usd ?? 0) > 0)) {
      const held = await d.holdings(me).catch(() => 0n);
      const need = view.who ? BigInt(Math.round(Number(view.who.hold_flyai ?? 0))) * E18 : holdWei;   // the partner's own hold
      if (held < need) why = "hold";
    }
    return { view, why };
  }
  const logOf = (fly: number, view: any) => (isPartner(fly) ? d.partners!.log(view.wallet) : d.flyLog(fly));

  // the holding, for the free allowance: read at most every 5 minutes a wallet
  const held = new Map<string, { at: number; wei: bigint }>();
  async function holdingOf(me: string) {
    const c = held.get(me);
    if (c && now() - c.at < 300_000) return c.wei;
    const wei = await d.holdings(me).catch(() => c?.wei ?? 0n);
    held.set(me, { at: now(), wei });
    return wei;
  }
  async function usage(_fly: number, me: string, q?: Pick<Pg, "one">) {
    const db = q ?? pg;
    const since = new Date(now() - 86_400_000).toISOString();
    const [last, today, spent, credits, wei] = await Promise.all([
      db.one<{ at: Date }>("select at from mine.fly_chat where wallet = ? and role = 'user' order by id desc limit 1", me),
      db.one<{ n: number }>("select count(*)::int as n from mine.fly_chat where wallet = ? and role = 'user' and not paid and at > ?", me, since),
      db.one<{ usd: number }>("select coalesce(sum(cost_usd), 0)::float8 as usd from mine.fly_chat where at > ?", since),
      db.one<{ n: number }>("select left_n as n from mine.chat_credits where wallet = ?", me).catch(() => undefined),
      holdingOf(me),
    ]);
    const free = wei >= BigInt(TIER_FLYAI) * E18 ? FREE_PER_DAY_TIER : FREE_PER_DAY;
    const wait = last ? Math.max(0, GAP_MS - (now() - new Date(last.at).getTime())) : 0;
    const freeLeft = Math.max(0, free - (today?.n ?? 0)), packLeft = credits?.n ?? 0;
    return { wait_s: Math.ceil(wait / 1000), left_today: freeLeft + packLeft, free_left: freeLeft, free_per_day: free,
             credits: packLeft, pack: { flyai: PACK_FLYAI, messages: PACK_MESSAGES, burn_to: DEAD, burn_fn: "burn", token: FLYAI },
             resting: !d.llm || (spent?.usd ?? 0) >= dailyUsd };
  }

  /** A burn of $FLYAI from this wallet to 0x...dEaD in `tx`: PACK_MESSAGES for every PACK_FLYAI, credited once per tx. */
  const receipt = d.receipt ?? (async (tx: string) => {
    const r = await fetch(d.rpc ?? "https://rpc.mainnet.chain.robinhood.com", { method: "POST", signal: AbortSignal.timeout(15_000),
      headers: { "content-type": "application/json", "user-agent": "fly.ai chat" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_getTransactionReceipt", params: [tx] }) });
    return ((await r.json()) as { result?: any }).result ?? null;
  });
  async function buyPack(req: IncomingMessage, body: any) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const tx = String(body?.tx ?? "").toLowerCase();
    if (!/^0x[0-9a-f]{64}$/.test(tx)) throw new HttpError(400, "the burn transaction, please");
    const rec = await receipt(tx);
    if (!rec) throw new HttpError(409, "that transaction isn't mined yet: try again in a moment");
    if (rec.status !== "0x1") throw new HttpError(400, "that transaction failed on chain");
    const wei = burnedBy(rec, me);                   // burn() (2026-11-06) or the old send to the dead address
    const packs = wei / (BigInt(PACK_FLYAI) * E18);
    if (packs <= 0n) throw new HttpError(400, `no burn of ${PACK_FLYAI.toLocaleString("en-US")} $FLYAI from your wallet in that transaction`);
    const messages = Number(packs) * PACK_MESSAGES;
    const credited = await pg.tx(async (q) => {
      const n = await q.run("insert into mine.chat_packs (tx, wallet, flyai, messages) values (?, ?, ?, ?) on conflict (tx) do nothing",
        tx, me, (wei / E18).toString(), messages);
      if (!n) return 0;
      if (!(await claimBurn(q, tx, "pack"))) throw new HttpError(409, "that burn was used already");   // one burn pays once, anywhere (#306)
      await q.run(`insert into mine.chat_credits (wallet, left_n) values (?, ?) on conflict (wallet) do update
        set left_n = mine.chat_credits.left_n + excluded.left_n, updated_at = now()`, me, messages);
      return messages;
    }, `chatpack:${me}`);
    const left = await pg.one<{ n: number }>("select left_n as n from mine.chat_credits where wallet = ?", me);
    return { credited, credits: left?.n ?? 0 };
  }

  // Fly Pet 0.8 and older draw every card as a money card: it gets a proof as a line pointing at the site instead
  const isPet = (req: IncomingMessage) => !!req.headers["x-flyai-pet"] && !req.headers["x-flyai-session"];
  const out = (r: Row, checks: Map<string, any>, pet = false) => (pet && r.card?.kind === "proof" ? {
    id: Number(r.id), at: new Date(r.at).getTime(), role: r.role, card: null, status: r.status, desk: null,
    text: `${r.text} (see it on the site: https://www.flyaiworld.com/quantum?fly=${r.card.fly}&day=${r.card.day}#check)` } : {
    id: Number(r.id), at: new Date(r.at).getTime(), role: r.role, text: r.text, card: r.card ?? null, status: r.status,
    desk: r.desk_msg ? checks.get(String(r.desk_msg)) ?? { pending: true } : null,
  });

  async function history(fly: number, me: string, pet = false) {
    const rows = (await pg.all<Row>(`select * from mine.fly_chat where fly_id = ? and wallet = ? order by id desc limit ${PAGE}`, fly, me)).reverse();
    const ids = rows.map((r) => r.desk_msg).filter((x): x is string => x !== null);
    const checks = new Map<string, any>();
    if (ids.length) {
      for (const c of await pg.all<{ reply_to: string; text: string; verdict: string; meta: any }>(
        `select reply_to, text, verdict, meta from public.desk_chat where kind = 'check' and reply_to in (${ids.map(() => "?").join(", ")}) order by id`, ...ids)) {
        checks.set(String(c.reply_to), { verdict: c.verdict, text: c.text, symbol: c.meta?.symbol ?? null });
      }
    }
    return rows.map((r) => out(r, checks, pet));
  }

  /**
   * The messenger's inbox (2026-11-04, the user: "a chat ui in general everywhere that shows all the fly chats ... like
   * messenger"): the flies this wallet can talk to - the ones its money is in, the ones it owns while nobody's money is
   * in them, and the ones it already chatted with - each with its last message. Someone else's money in a fly hides it.
   */
  async function inbox(req: IncomingMessage) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const [held, owned, talked] = await Promise.all([
      pg.all<{ fly_id: number }>(`select w.fly_id from mine.vault_ledger l join mine.vault_wallets w on w.address = l.wallet
        where lower(l.holder) = ? and l.chain = 'robinhood' and not l.closing and w.fly_id is not null`, me),
      d.ownedFlies ? d.ownedFlies(me).catch(() => [] as number[]) : Promise.resolve([] as number[]),
      pg.all<{ fly_id: number }>("select distinct fly_id from mine.fly_chat where wallet = ?", me),
    ]);
    const partnerRows = d.partners ? await partnerInbox(me, talked.map((r) => Number(r.fly_id)).filter(isPartner)).catch((e) => {
      console.error("fly chat: partner inbox", e instanceof Error ? e.message : e);
      return [];
    }) : [];
    let ids = [...new Set([...held.map((r) => Number(r.fly_id)), ...owned.map(Number), ...talked.map((r) => Number(r.fly_id))])]
      .filter((id) => !isPartner(id));
    if (!ids.length) return { flies: sortRows(partnerRows).slice(0, 100), max_len: MAX_LEN, gap_s: GAP_MS / 1000, per_day: PER_DAY };
    const marks = ids.map(() => "?").join(", ");
    const [wallets, others, last] = await Promise.all([
      pg.all<{ fly_id: number }>(`select fly_id from mine.vault_wallets where fly_id in (${marks})`, ...ids),
      pg.all<{ fly_id: number }>(`select w.fly_id from mine.vault_ledger l join mine.vault_wallets w on w.address = l.wallet
        where w.fly_id in (${marks}) and l.chain = 'robinhood' and not l.closing and l.holder is not null and lower(l.holder) <> ?`, ...ids, me),
      pg.all<Row>(`select distinct on (fly_id) * from mine.fly_chat where wallet = ? and fly_id in (${marks}) order by fly_id, id desc`, me, ...ids),
    ]);
    const hasWallet = new Set(wallets.map((r) => Number(r.fly_id))), notMine = new Set(others.map((r) => Number(r.fly_id)));
    const lastOf = new Map(last.map((r) => [Number(r.fly_id), r]));
    const heldSet = new Set(held.map((r) => Number(r.fly_id)));
    ids = ids.filter((id) => hasWallet.has(id) && (heldSet.has(id) || !notMine.has(id)));
    const flies = sortRows([...ids.map((fly) => ({ fly, funded: heldSet.has(fly), last: lastRow(lastOf.get(fly)) })), ...partnerRows]).slice(0, 100);
    return { flies, max_len: MAX_LEN, gap_s: GAP_MS / 1000, per_day: PER_DAY };
  }
  const lastRow = (r: Row | undefined) =>
    r ? { at: new Date(r.at).getTime(), role: r.role, text: r.text.slice(0, 140), card: r.card?.kind ?? null, status: r.status } : null;
  const sortRows = <T extends { fly: number; funded: boolean; last: { at: number } | null }>(rows: T[]) =>
    rows.sort((a, b) => (b.last?.at ?? 0) - (a.last?.at ?? 0) || Number(b.funded) - Number(a.funded) || a.fly - b.fly);
  /** The partner NFTs in the inbox: the ones this wallet can talk to now (the chats with one it sold drop out). */
  async function partnerInbox(me: string, _talked: number[]) {
    const mine = await d.partners!.mine(me);
    if (!mine.length) return [];
    const ids = mine.map((m) => m.chat);
    const marks = ids.map(() => "?").join(", ");
    const [who, last] = await Promise.all([d.partners!.who(ids),
      pg.all<Row>(`select distinct on (fly_id) * from mine.fly_chat where wallet = ? and fly_id in (${marks}) order by fly_id, id desc`, me, ...ids)]);
    const lastOf = new Map(last.map((r) => [Number(r.fly_id), r]));
    return mine.filter((m) => who.has(m.chat)).map((m) => ({ fly: m.chat, funded: m.funded, who: who.get(m.chat), last: lastRow(lastOf.get(m.chat)) }));
  }

  async function read(req: IncomingMessage, fly: number) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const { view, why } = await access(fly, me);
    return { messages: await history(fly, me, isPet(req)), who: view.who ?? null, me: { can_chat: !why, why, ...(await usage(fly, me)), max_len: MAX_LEN, gap_s: GAP_MS / 1000, per_day: PER_DAY } };
  }

  /** The proof card for a day ("" = the last finished one), or why there is none. */
  async function proofFor(fly: number, view: any, asked: string): Promise<ProofCard | string> {
    if (view?.who) return "partner NFTs don't sign trade logs: only Trader Flies do";
    if (!d.proof) return "proofs aren't switched on here";
    const days = proofDays(asked, now());
    if (typeof days === "string") return days;
    for (const day of days) {
      const v = await d.proof(fly, day).catch(() => null);
      if (v && v.day === day) return proofCard(fly, v);
    }
    return asked ? `I have no signed log for ${asked} (no trades that day, or it isn't signed yet)` : "I have no signed log for the last two days";
  }

  async function talk(req: IncomingMessage, fly: number, body: any) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const text = String(body?.text ?? "").replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim();
    if (!text) throw new HttpError(400, "say something");
    if (text.length > MAX_LEN) throw new HttpError(400, `at most ${MAX_LEN} characters`);
    const lang = /^[a-zA-Z-]{2,10}$/.test(String(body?.lang ?? "")) ? String(body.lang) : "en";
    const { view, why } = await access(fly, me);
    if (why === "hold") throw new HttpError(403, "put money in the wallet or hold 200k $FLYAI to chat");
    // the limits and the owner's row in one transaction, per wallet: two quick sends can't both pass the 30 s gap
    const mine = await pg.tx(async (q) => {
      const u = await usage(fly, me, q);
      if (u.wait_s > 0) throw new HttpError(429, `wait ${u.wait_s}s`);
      if (u.left_today <= 0) throw new HttpError(429, `today's ${u.free_per_day} free messages are used: buy a pack to keep chatting`);
      let paid = false;
      if (u.free_left <= 0) {                          // past the free ones: one message off the packs
        const n = await q.run("update mine.chat_credits set left_n = left_n - 1, updated_at = now() where wallet = ? and left_n > 0", me);
        if (!n) throw new HttpError(429, "buy a pack to keep chatting");
        paid = true;
      }
      return q.one<Row>("insert into mine.fly_chat (at, fly_id, wallet, role, text, paid) values (?, ?, ?, 'user', ?, ?) returning *",
        new Date(now()).toISOString(), fly, me, text, paid);
    }, `flychat:${me}`);
    const settings = view.settings ?? (await d.starters()).find((s) => s?.id === "let_it_fly")?.settings ?? null;
    let reply: string, card: Card | null = null, cost = 0, modelFailed = false;
    const quick = shortcut(text, settings), proofDay = quick ? null : proofAsk(text);
    if (quick) {
      reply = quick.text; card = quick.card;
    } else if (proofDay !== null) {                    // "proof", "proof 2026-12-06": no model needed
      const p = await proofFor(fly, view, proofDay);
      if (typeof p === "string") reply = `Bzz - ${p}.`;
      else { card = p; reply = `My signed day ${p.day}, with every proof - check it yourself, no need to trust my wings.`; }
    } else if ((await usage(fly, me)).resting) {
      reply = "I'm resting for today - the chat's daily budget is used up. The quick buttons still work, and I'm back tomorrow.";
    } else {
      const starters = await d.starters();
      const past = (await pg.all<Row>(`select role, text from mine.fly_chat where fly_id = ? and wallet = ? and id < ? order by id desc limit ${HISTORY}`,
        fly, me, mine!.id)).reverse();
      const log = await logOf(fly, view).catch(() => null);
      const system = SYSTEM.replace("{who}", view.who ? partnerWho(view.who) : FLY_WHO).replace("{lang}", lang).replace("{starters}",
        starters.map((s) => `${s.id} (${s.title}: ${s.blurb})`).join("; ") || "none");
      try {
        const r = await d.llm!([
          { role: "system", content: `${system}\n\n${context({ ...view, settings }, log)}` },
          ...past.map((p) => ({ role: p.role === "user" ? "user" : "assistant", content: p.text })),
          { role: "user", content: text },
        ], TOOLS);
        cost = r.cost;
        reply = r.text;
        if (r.tool?.name === "show_proof") {
          const p = await proofFor(fly, view, String(r.tool.args?.day ?? "").trim());
          if (typeof p === "string") reply = `${reply ? `${reply} ` : ""}(${p}.)`;
          else card = p;
        } else if (r.tool) {
          const c = cardOf(r.tool, settings, starters, !!view.who);
          if (typeof c === "string") reply = reply || `I can't do that: ${c}.`;
          else card = c;
        }
        if (!reply) reply = card?.kind === "settings" ? card.summary : card?.kind === "proof" ? `My signed day ${card.day}, with its proofs.`
          : card ? "Here's what I'd do - approve it below."
          : "Bzz, I lost my words there - ask me again?";   // no text and no card: never point at a card that isn't there
      } catch (e) {
        console.error("fly chat: model", e instanceof Error ? e.message : e);
        modelFailed = true;
        reply = "My brain is buzzing - try again in a minute.";
      }
    }
    const row = await pg.one<Row>(`insert into mine.fly_chat (at, fly_id, wallet, role, text, card, status, cost_usd)
      values (?, ?, ?, 'fly', ?, ?::text::jsonb, ?, ?) returning *`, new Date(now()).toISOString(), fly, me, reply.slice(0, 2000),
      card ? JSON.stringify(card) : null, card && card.kind !== "proof" ? "pending" : null, cost);   // a proof needs no answer
    if (modelFailed) {
      // No answer was produced, so the message is not charged (#1969): marking the owner's row paid takes it out
      // of the free count (a paid row never eats a free one), and a pack message gets its credit back. The rows
      // stay, so the history and the 30 s gap still hold.
      await pg.tx(async (q) => {
        if (mine!.paid) await q.run("update mine.chat_credits set left_n = left_n + 1, updated_at = now() where wallet = ?", me);
        await q.run("update mine.fly_chat set paid = true where id = ?", mine!.id);
      }, `flychat:${me}`).catch((e) => console.error("fly chat: refund", e instanceof Error ? e.message : e));
    }
    return { messages: [out(mine!, new Map()), out(row!, new Map(), isPet(req))] };
  }

  /** The owner's answer to a card; the page has already called the endpoint that does it (or failed to). */
  async function decide(req: IncomingMessage, fly: number, id: number, body: any) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const status = String(body?.status ?? "");
    if (!["approved", "declined", "failed"].includes(status)) throw new HttpError(400, "status is approved, declined or failed");
    const n = await pg.run(`update mine.fly_chat set status = ? where id = ? and fly_id = ? and wallet = ? and role = 'fly'
      and status = 'pending'`, status, id, fly, me);
    if (!n) throw new HttpError(409, "that card is already answered");
    return { id, status };
  }

  /** A token the owner now watches goes to the Fly Desk chat, where the desk runs its rug checks on it. */
  async function watch(req: IncomingMessage, fly: number, body: any) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    const token = String(body?.token ?? "").trim().toLowerCase();
    if (!ENTRY.test(token) || token === FLYAI) throw new HttpError(400, "bad token address");
    const { view } = await access(fly, me);
    const label = view.who ? `${view.who.name} #${view.who.token}` : `Fly #${fly}`;
    const cardId = Number(body?.card) || null;
    if (cardId) {
      const c = await pg.one<Row>("select * from mine.fly_chat where id = ? and fly_id = ? and wallet = ?", cardId, fly, me);
      if (!c || c.card?.kind !== "watch" || c.card.token !== token) throw new HttpError(400, "not that card");
      if (c.desk_msg) return { desk_msg: Number(c.desk_msg) };
    }
    const recent = await pg.one<{ id: string }>(`select id from public.desk_chat where kind = 'msg' and wallet = ? and ? = any(tokens)
      and at > ?`, me, token, new Date(now() - 3_600_000).toISOString());
    let id = recent?.id ?? null;
    if (!id) {
      const st = await d.standing(me).catch(() => ({ weight: 0, held: 0, days: 0 }));
      id = (await pg.one<{ id: string }>(`insert into public.desk_chat (at, kind, wallet, text, weight, held, days, tokens)
        values (?, 'msg', ?, ?, ?, ?, ?, ?::text[]) returning id`, new Date(now()).toISOString(), me,
        `${label} now watches ${token} - desk, check it?`, st.weight, st.held, st.days, `{${token}}`))!.id;
    }
    if (cardId) await pg.run("update mine.fly_chat set desk_msg = ? where id = ?", id, cardId);
    return { desk_msg: Number(id) };
  }

  async function prune() {
    await pg.run("delete from mine.fly_chat where at < ?", new Date(now() - KEEP_DAYS * 86_400_000).toISOString());
  }
  let timer: NodeJS.Timeout | null = null;
  function start() {
    if (timer) return;
    const tick = () => void prune().catch((e) => console.error("fly chat prune:", e));
    tick();
    timer = setInterval(tick, 3_600_000);
    timer.unref();
  }

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    const p = url.pathname;
    let m: RegExpExecArray | null;
    if (req.method === "GET" && p === "/api/flychat/inbox") return d.send(res, 200, await inbox(req)), true;
    if (req.method === "POST" && p === "/api/flychat/pack") return d.send(res, 200, await buyPack(req, await d.readJson(req))), true;
    if ((m = /^\/api\/flychat\/(\d{1,10})$/.exec(p))) {
      const fly = Number(m[1]);
      if (req.method === "GET") return d.send(res, 200, await read(req, fly)), true;
      if (req.method === "POST") return d.send(res, 200, await talk(req, fly, await d.readJson(req))), true;
    }
    if (req.method === "POST" && (m = /^\/api\/flychat\/(\d{1,10})\/card\/(\d{1,12})$/.exec(p))) {
      return d.send(res, 200, await decide(req, Number(m[1]), Number(m[2]), await d.readJson(req))), true;
    }
    if (req.method === "POST" && (m = /^\/api\/flychat\/(\d{1,10})\/watch$/.exec(p))) {
      return d.send(res, 200, await watch(req, Number(m[1]), await d.readJson(req))), true;
    }
    return false;
  }

  return { route, start, prune, access, inbox };
}
