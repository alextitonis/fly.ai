/**
 * The fly chat (src/flychat.ts) against a real Postgres, a fake fly and a fake model: who may chat, the 30 s gap and
 * daily limits, tool calls turned into cards (and refused ones), the shortcuts that need no model, the daily budget,
 * card answers, and a watched token going out to the Fly Desk chat with the desk's verdict coming back.
 *   npm run test:flychat
 */
import { readFileSync } from "node:fs";
import type { ServerResponse } from "node:http";
import { cardOf, context, createFlyChat, mergeSettings, openRouter, proofAsk, proofCard, proofDays, shortcut, GAP_MS, PER_DAY, type Llm } from "./flychat.ts";
import { startPg } from "./pgtest.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
class HttpError extends Error { status: number; constructor(status: number, message: string) { super(message); this.status = status; } }
const E18 = 10n ** 18n;
const addr = (n: number) => `0x${n.toString(16).padStart(40, "0")}`;
const NOW = Date.parse("2026-10-27T12:00:00Z");
const SETTINGS = { starter: "let_it_fly", trading: true, chains: ["robinhood", "base"], markets: { memes: true, majors: true, stocks: true, polymarket: true },
  filters: { min_liquidity: 25000, max_tax_pct: 3 }, brain: { on: true, share_pct: 100 }, risk: 3, max_positions: 8,
  exits: { stop_pct: null, take_profit_pct: null }, options: [{ id: "core", on: true, share_pct: 30, params: { top: 6 } }],
  cash: { eth_to_usdg: true, keep_flyai: true }, watch: [], earn: { mode: "off", share_pct: 50 } };
const STARTERS = [{ id: "let_it_fly", title: "Let it fly", blurb: "-", settings: SETTINGS },
  { id: "just_earn", title: "Just earn", blurb: "lend", settings: { ...SETTINGS, trading: false, earn: { mode: "only", share_pct: 50 } } }];

// --- pure parts ---
let m = mergeSettings(SETTINGS, { risk: 9, markets: { memes: false }, chains: ["bsc", "solana"], exits: { stop_pct: 8 } });
check("merge: risk clamped, one market off, unknown chain dropped, a stop set", m.risk === 5 && m.markets.memes === false &&
  m.markets.stocks === true && JSON.stringify(m.chains) === '["bsc"]' && m.exits.stop_pct === 8 && m.starter === "custom", JSON.stringify(m));
m = mergeSettings(SETTINGS, { options: [{ id: "core", share_pct: 50 }, { id: "nope" }, { id: "trend", on: true }] });
check("merge: options by id, params kept, unknown ids dropped", m.options.length === 2 && m.options[0].share_pct === 50 &&
  m.options[0].params.top === 6 && m.options[1].id === "trend", JSON.stringify(m.options));
{ const sn = mergeSettings(SETTINGS, { options: [{ id: "snipe", on: true, share_pct: 30, params: { fall_pct: 15, tp_part: 100, sol: 1 } }] });
  const o = sn.options.find((x: any) => x.id === "snipe");
  check("merge: the chat can switch the sniper on and set its drop, take and Solana", !!o && o.params.fall_pct === 15 && o.params.tp_part === 100 && o.params.sol === 1, JSON.stringify(o)); }
{ const p1 = mergeSettings(SETTINGS, { pool: { on: false } }), p2 = mergeSettings(SETTINGS, { pool: { on: null } }),
        p3 = mergeSettings(SETTINGS, { pool: { on: "yes" } });
  check("merge: the chat switches the Fly Pool off / back to automatic, nonsense ignored",
    p1.pool?.on === false && p2.pool?.on === null && p3.pool === SETTINGS.pool, JSON.stringify([p1.pool, p2.pool, p3.pool])); }
{ const e = mergeSettings(SETTINGS, { elysium: { on: true } });
  check("merge: the chat sets the fly up for Elysium and the style stays", e.elysium?.on === true && e.starter === "let_it_fly", JSON.stringify(e));
  const k = cardOf({ name: "change_settings", args: { summary: "Just earn", starter: "just_earn" } }, { ...SETTINGS, elysium: { on: true } }, STARTERS);
  check("card: picking a setup keeps the Elysium set-up", typeof k !== "string" && k.after.elysium?.on === true, JSON.stringify(k)); }
{ const g = mergeSettings(SETTINGS, { picks: { preset: "grid" } });   // 2026-11-17: picks presets + grid by chat
  check("merge: a picks preset sets grid mode and the style stays", g.picks?.mode === "grid" && g.picks.grid_levels === 10
    && g.picks.grid_step_pct === 3 && g.starter === "let_it_fly", JSON.stringify(g));
  const f = mergeSettings(SETTINGS, { picks: { preset: "fast", grid_step_pct: 99, avg_hours: 2 } });
  check("merge: a preset then the owner's numbers, clamped", f.picks.mode === "swing" && f.picks.avg_hours === 2
    && f.picks.grid_step_pct === 20 && f.picks.take_profit_pct === 6, JSON.stringify(f.picks));
  const m = mergeSettings(SETTINGS, { makers: [{ chain: "bsc", token: "0x" + "AB".repeat(20), share_pct: 30 },
    { chain: "solana", token: "So11111111111111111111111111111111111111112" }, { chain: "bsc", token: "nope" }, { chain: "bsc" }] });
  check("merge: makers by chat, at most 3, bad tokens dropped", m.makers.length === 2 && m.makers[0].token === "0x" + "ab".repeat(20)
    && m.makers[0].share_pct === 30 && m.makers[1].chain === "solana" && m.starter === "let_it_fly", JSON.stringify(m.makers));
  const w = cardOf({ name: "watch_token", args: { address: "0x" + "cd".repeat(20), chain: "bsc" } }, SETTINGS, []);
  check("card: a BNB Chain token to watch", typeof w !== "string" && w.kind === "watch" && w.token === "bsc:0x" + "cd".repeat(20), JSON.stringify(w));
  const pw = cardOf({ name: "watch_token", args: { address: "0x" + "cd".repeat(20), chain: "bsc" } }, SETTINGS, [], true);
  check("card: a partner wallet watches Robinhood Chain only", typeof pw === "string", JSON.stringify(pw)); }
// buying and bidding on existing NFTs (2026-12-18): cards the owner approves; a link works as the slug
{ const b = cardOf({ name: "buy_nft", args: { slug: "https://opensea.io/collection/Hooja?tab=items", max_usd: 12.345 } }, SETTINGS, []);
  check("card: buy an NFT from a pasted OpenSea link, at most $12.35", typeof b !== "string" && b.kind === "nft_buy" && b.slug === "hooja" && b.max_usd === 12.35, JSON.stringify(b));
  check("card: a buy needs a most-to-pay", typeof cardOf({ name: "buy_nft", args: { slug: "hooja" } }, SETTINGS, []) === "string");
  check("card: no buy over $250", typeof cardOf({ name: "buy_nft", args: { slug: "hooja", max_usd: 999 } }, SETTINGS, []) === "string");
  const d = cardOf({ name: "bid_nft", args: { slug: "hooja", usd: 40 } }, SETTINGS, []);
  check("card: a bid for 24 h unless said", typeof d !== "string" && d.kind === "nft_bid" && d.usd === 40 && d.hours === 24, JSON.stringify(d));
  check("card: a bid lasts at most 72 h", typeof cardOf({ name: "bid_nft", args: { slug: "hooja", usd: 4, hours: 200 } }, SETTINGS, []) === "string");
  check("card: partner wallets don't buy NFTs", typeof cardOf({ name: "buy_nft", args: { slug: "hooja", max_usd: 5 } }, SETTINGS, [], true) === "string"); }
{ const e = mergeSettings(SETTINGS, { zero: { on: true } });
  check("merge: the chat sets the fly up for Zero and the style stays", e.zero?.on === true && e.starter === "let_it_fly", JSON.stringify(e));
  const k = cardOf({ name: "change_settings", args: { summary: "Just earn", starter: "just_earn" } }, { ...SETTINGS, zero: { on: true } }, STARTERS);
  check("card: picking a setup keeps the Zero set-up", typeof k !== "string" && k.kind === "settings" && k.after.zero?.on === true, JSON.stringify(k)); }
check("merge: a key the document lacks isn't added", mergeSettings(SETTINGS, { filters: { evil: 1 } }).filters.evil === undefined);
check("shortcut: pause", shortcut("Pause!", SETTINGS)?.card.kind === "settings" && (shortcut("pause", SETTINGS)!.card as any).after.trading === false);
check("shortcut: resume only when paused", shortcut("resume", SETTINGS) === null && shortcut("resume", { ...SETTINGS, trading: false }) !== null);
check("shortcut: anything else goes to the model", shortcut("why no trades?", SETTINGS) === null);
let c = cardOf({ name: "change_settings", args: { summary: "Only lending", starter: "just_earn" } }, SETTINGS, STARTERS);
check("card: a starter", typeof c !== "string" && c.kind === "settings" && c.after.trading === false && c.after.earn.mode === "only" &&
  c.after.starter === "just_earn", JSON.stringify(c));
check("card: unknown starter refused", typeof cardOf({ name: "change_settings", args: { starter: "moon" } }, SETTINGS, STARTERS) === "string");
check("card: no change refused", typeof cardOf({ name: "change_settings", args: { changes: { risk: 3 } } }, SETTINGS, STARTERS) === "string");
c = cardOf({ name: "withdraw", args: { percent: 25.4 } }, SETTINGS, STARTERS);
check("card: withdraw 25% on Robinhood", typeof c !== "string" && c.kind === "withdraw" && c.pct === 25 && c.chain === "robinhood");
check("card: withdraw 0% refused", typeof cardOf({ name: "withdraw", args: { percent: 0 } }, SETTINGS, STARTERS) === "string");
check("card: move under $5 / to the same chain refused",
  typeof cardOf({ name: "move_money", args: { usd: 3, to_chain: "base" } }, SETTINGS, STARTERS) === "string" &&
  typeof cardOf({ name: "move_money", args: { usd: 30, to_chain: "robinhood" } }, SETTINGS, STARTERS) === "string");
const TOKEN = `0x${"ab".repeat(20)}`;
c = cardOf({ name: "watch_token", args: { address: TOKEN.toUpperCase().replace("0X", "0x") } }, SETTINGS, STARTERS);
check("card: watch a token (lower-cased)", typeof c !== "string" && c.kind === "watch" && c.token === TOKEN);
check("card: FLYAI / a 16th token refused",
  typeof cardOf({ name: "watch_token", args: { address: "0x0088ce7905025c4b5ea1d49ab6179b6aaadb3b9c" } }, SETTINGS, STARTERS) === "string" &&
  typeof cardOf({ name: "watch_token", args: { address: TOKEN } }, { ...SETTINGS, watch: Array.from({ length: 15 }, (_, i) => addr(i + 1)) }, STARTERS) === "string");
check("context: numbers and log lines", /profit \$1\.5/.test(context({ fly: 7, settings: SETTINGS, stats: { value: 11.5, principal: 10, profit: 1.5,
  profit_pct: 15, trades: 3, active: true, wallet: [] } }, { rows: [{ at: NOW, type: "trade", status: "refused", side: "buy", symbol: "PEPE", usd: 5, why: "rug screen" }] })));

// --- the server part ---
const PG = await startPg(5552);
try {
  const { pg } = PG;
  for (const f of ["20261026120000_desk_chat.sql", "20261027130000_mine_fly_chat.sql", "20261105140000_mine_chat_packs.sql", "20261215120000_mine_fly_chat_paid.sql"]) {
    const sql = readFileSync(new URL(`../../flybook/supabase/migrations/${f}`, import.meta.url), "utf8").replace(/do \$\$[\s\S]*?end \$\$;/, "");
    for (const s of sql.split("\n").filter((l) => !l.trim().startsWith("--")).join("\n").split(";").map((x) => x.trim()).filter(Boolean)) await pg.run(s);
  }
  // the inbox's reads of the vault tables (their real ones live in the vault migrations): just the columns it uses
  await pg.run("create table if not exists mine.vault_wallets (id text primary key, fly_id int unique, address text not null unique)");
  await pg.run("create table if not exists mine.vault_ledger (wallet text not null, chain text not null, holder text, closing boolean not null default false, primary key (wallet, chain))");
  const OWNER = addr(0xa1), HOLDER = addr(0xa2), POOR = addr(0xa3), RICH = addr(0xa4);
  // fly 1: OWNER's, empty; fly 2: HOLDER's money in it; fly 3: POOR's, empty, under 200k
  const views: Record<number, any> = {
    1: { fly: 1, wallet: addr(0x1001), owner: OWNER, ledger: null, settings: SETTINGS, stats: null },
    2: { fly: 2, wallet: addr(0x1002), owner: RICH, ledger: { holder: HOLDER, principal_usd: 40 }, settings: SETTINGS, stats: { value: 41, principal: 40, profit: 1, trades: 2, active: true, wallet: [] } },
    3: { fly: 3, wallet: addr(0x1003), owner: POOR, ledger: null, settings: null, stats: null },
  };
  const held = new Map([[OWNER, 300_000n * E18], [HOLDER, 0n], [POOR, 1_000n * E18], [RICH, 900_000n * E18]]);
  // the older checks send more than the 5 free messages a day: they chat from a pack (the pack rules: below)
  await pg.run("insert into mine.chat_credits (wallet, left_n) values (?, 500), (?, 500)", OWNER, HOLDER);
  const receipts = new Map<string, any>();
  let reply: Awaited<ReturnType<Llm>> = { text: "All good.", tool: null, cost: 0.001 };
  let calls = 0, lastPrompt: any[] = [];
  let llmFails = false;
  const llm: Llm = async (msgs) => { calls++; lastPrompt = msgs; if (llmFails) throw new Error("model down"); return reply; };
  const sent: { status: number; body: any }[] = [];
  const send = (_r: ServerResponse, status: number, body: unknown) => { sent.push({ status, body }); };
  let session = OWNER, body: any = null, now = NOW;
  const chat = createFlyChat({ pg, HttpError, send, readJson: async () => body, sessionWallet: async () => session,
    flyView: async (f) => views[f] ?? null, flyLog: async () => ({ rows: [] }), starters: async () => STARTERS,
    holdings: async (w) => held.get(w) ?? 0n,
    ownedFlies: async (w) => Object.values(views).filter((v) => v.owner === w).map((v) => v.fly), standing: async () => ({ weight: 0.5, held: 300_000, days: 20 }),
    llm, dailyUsd: 0.003, now: () => now, receipt: async (tx) => receipts.get(tx) ?? null });   // three answers at $0.001 use it up
  const call = async (method: string, path: string, b?: unknown) => {
    body = b ?? null;
    try { await chat.route({ method, headers: {} } as any, {} as ServerResponse, new URL(`http://x${path}`)); }
    catch (e) { sent.push({ status: (e as HttpError).status ?? 500, body: { error: (e as Error).message } }); }
    return sent[sent.length - 1];
  };

  let r = await call("GET", "/api/flychat/1");
  check("the owner of an empty wallet holding 200k can chat", r.status === 200 && r.body.me.can_chat && r.body.me.wait_s === 0, JSON.stringify(r.body));
  session = RICH;
  r = await call("GET", "/api/flychat/2");
  check("the fly's owner isn't the wallet's holder: no", r.status === 403);
  session = HOLDER;
  r = await call("GET", "/api/flychat/2");
  check("the holder with money in it can, without $FLYAI", r.status === 200 && r.body.me.can_chat);
  session = POOR;
  r = await call("POST", "/api/flychat/3", { text: "hi" });
  check("no money and under 200k: refused", r.status === 403);

  session = OWNER;
  r = await call("POST", "/api/flychat/1", { text: "  why   no trades?  ", lang: "tr" });
  check("a message: the owner's row and the fly's answer", r.status === 200 && r.body.messages.length === 2 &&
    r.body.messages[0].text === "why no trades?" && r.body.messages[1].text === "All good." && calls === 1, JSON.stringify(r.body));
  check("the model hears the owner's language and the fly's data", /\(tr\)/.test(lastPrompt[0].content) && /Fly #1/.test(lastPrompt[0].content));
  r = await call("POST", "/api/flychat/1", { text: "and now?" });
  check("one message every 30 s", r.status === 429 && /wait/.test(r.body.error));
  now += GAP_MS;
  reply = { text: "", tool: null, cost: 0 };          // 2026-10-27 live: no text, no tool (the model ran out of tokens)
  r = await call("POST", "/api/flychat/1", { text: "how are we doing?" });
  check("an empty answer never points at a card that isn't there", r.status === 200 && !r.body.messages[1].card &&
    !/approve/.test(r.body.messages[1].text), JSON.stringify(r.body.messages[1]));
  let sentBody: any = null;
  const fakeFetch = (async (_u: string, init: any) => { sentBody = JSON.parse(init.body);
    return new Response(JSON.stringify({ choices: [{ message: { content: "bzz" } }], usage: { cost: 0.0002 } })); }) as typeof fetch;
  const ans = await openRouter("k", "m", fakeFetch)([{ role: "user", content: "hi" }], []);
  check("the model call keeps reasoning low with room to answer", sentBody?.reasoning?.effort === "low" && sentBody.max_tokens >= 1000 && ans.text === "bzz");
  now += GAP_MS;
  reply = { text: "", tool: { name: "withdraw", args: { percent: 50 } }, cost: 0.001 };
  r = await call("POST", "/api/flychat/1", { text: "take half out" });
  const card = r.body.messages[1];
  check("a tool call comes back as a pending card", card.card?.kind === "withdraw" && card.card.pct === 50 && card.status === "pending" && card.text.length > 0, JSON.stringify(card));
  r = await call("POST", `/api/flychat/1/card/${card.id}`, { status: "approved" });
  check("the owner approves it", r.status === 200);
  r = await call("POST", `/api/flychat/1/card/${card.id}`, { status: "declined" });
  check("a card is answered once", r.status === 409);
  session = HOLDER;
  r = await call("POST", `/api/flychat/1/card/${card.id}`, { status: "declined" });
  check("someone else's card: no", r.status === 409);

  session = OWNER;
  now += GAP_MS;
  reply = { text: "Sure.", tool: { name: "watch_token", args: { address: TOKEN } }, cost: 0.001 };
  r = await call("POST", "/api/flychat/1", { text: `watch ${TOKEN}` });
  const w = r.body.messages[1];
  check("a token to watch is a card", w.card?.kind === "watch" && w.card.token === TOKEN);
  r = await call("POST", "/api/flychat/1/watch", { token: TOKEN, card: w.id });
  const desk = await pg.one<any>("select * from public.desk_chat where id = ?", r.body.desk_msg);
  check("it goes out to the Fly Desk chat with the owner's weight", r.status === 200 && desk?.wallet === OWNER && desk.weight === 0.5 &&
    JSON.stringify(desk.tokens) === JSON.stringify([TOKEN]) && /Fly #1/.test(desk.text), JSON.stringify(desk));
  r = await call("POST", "/api/flychat/1/watch", { token: TOKEN, card: w.id });
  check("sent once", r.body.desk_msg === Number(desk.id));
  await pg.run(`insert into public.desk_chat (kind, text, reply_to, tokens, verdict, meta) values ('check', 'ABAB: refused, pool too small', ?, ?::text[], 'fail', '{"symbol":"ABAB"}')`,
    desk.id, `{${TOKEN}}`);
  r = await call("GET", "/api/flychat/1");
  const back = r.body.messages.find((x: any) => x.id === w.id);
  check("the desk's verdict shows under the card", back?.desk?.verdict === "fail" && /pool too small/.test(back.desk.text), JSON.stringify(back));

  now += GAP_MS;
  const before = calls;
  r = await call("POST", "/api/flychat/1", { text: "pause" });
  check("'pause' needs no model", calls === before && r.body.messages[1].card?.after?.trading === false);

  now += GAP_MS;
  r = await call("POST", "/api/flychat/1", { text: "how am I doing?" });
  check("past the daily budget the fly rests (no model call)", calls === before && /resting/.test(r.body.messages[1].text), r.body.messages[1].text);
  r = await call("GET", "/api/flychat/1");
  check("me.resting says so", r.body.me.resting === true);

  // past the free ones a wallet with a pack keeps going (the pack rules have their own checks below)
  for (let i = 0; i < PER_DAY; i++) { now += GAP_MS; await call("POST", "/api/flychat/1", { text: "pause" }); }
  now += GAP_MS;
  r = await call("POST", "/api/flychat/1", { text: "pause" });
  check(`past ${PER_DAY} free a day, a pack keeps the chat going`, r.status === 200, JSON.stringify(r.body).slice(0, 200));
  check("too long refused", (await call("POST", "/api/flychat/1", { text: "x".repeat(301) })).status === 400);

  // the messenger's inbox
  for (const v of Object.values(views)) await pg.run("insert into mine.vault_wallets (id, address, fly_id, enc_key, nonce) values (?, ?, ?, 'x', 'x') on conflict do nothing", `fly:${v.fly}`, v.wallet, v.fly);
  await pg.run("insert into mine.vault_ledger (wallet, chain, holder) values (?, 'robinhood', ?) on conflict do nothing", views[2].wallet, HOLDER);
  session = OWNER;
  r = await call("GET", "/api/flychat/inbox");
  check("inbox: the owner's fly with its last message", r.status === 200 && r.body.flies.length === 1 && r.body.flies[0].fly === 1 &&
    r.body.flies[0].last?.role === "fly" && r.body.per_day === PER_DAY, JSON.stringify(r.body));
  session = RICH;
  r = await call("GET", "/api/flychat/inbox");
  check("inbox: someone else's money in an owned fly hides it", r.status === 200 && r.body.flies.length === 0, JSON.stringify(r.body));
  session = HOLDER;
  r = await call("GET", "/api/flychat/inbox");
  check("inbox: the holder sees the fly its money is in", r.body.flies.length === 1 && r.body.flies[0].fly === 2 && r.body.flies[0].funded, JSON.stringify(r.body));
  session = OWNER;

  now += 15 * 86_400_000;
  await chat.prune();
  check("rows older than 14 days are deleted", ((await pg.one<{ n: number }>("select count(*)::int as n from mine.fly_chat"))?.n ?? -1) === 0);

  // ---- packs: 5 free a day (15 with 500k held), then burned $FLYAI packs ----
  {
    const ME = addr(0xb1), WHALE = addr(0xb2);
    const pad = (a: string) => `0x${a.slice(2).padStart(64, "0")}`;
    const burn = (from: string, flyai: bigint, to = "0x000000000000000000000000000000000000dead") => ({ status: "0x1", logs: [{
      address: "0x0088ce7905025c4b5ea1d49ab6179b6aaadb3b9c", topics: ["0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef", pad(from), pad(to)],
      data: `0x${(flyai * E18).toString(16)}` }] });
    views[7] = { fly: 7, wallet: addr(0x1007), owner: ME, ledger: null, settings: SETTINGS, stats: null };
    views[8] = { fly: 8, wallet: addr(0x1008), owner: WHALE, ledger: null, settings: SETTINGS, stats: null };
    held.set(ME, 300_000n * E18); held.set(WHALE, 600_000n * E18);
    now += 2 * 86_400_000;                                              // a new day, the spend cap fresh
    reply = { text: "ok", tool: null, cost: 0 };
    session = ME;
    let g = await call("GET", "/api/flychat/7");
    check("5 free a day", g.body.me.free_per_day === 5 && g.body.me.left_today === 5 && g.body.me.credits === 0 && g.body.me.pack.flyai === 50_000, JSON.stringify(g.body.me));
    for (let i = 0; i < 5; i++) { now += 31_000; await call("POST", "/api/flychat/7", { text: `hi ${i}` }); }
    now += 31_000;
    let p = await call("POST", "/api/flychat/7", { text: "one more" });
    check("the 6th needs a pack", p.status === 429 && /pack/.test(p.body.error), JSON.stringify(p.body));
    const TX = (n: number) => `0x${n.toString(16).padStart(64, "0")}`;
    receipts.set(TX(1), burn(ME, 50_000n));
    p = await call("POST", "/api/flychat/pack", { tx: TX(1) });
    check("a 50k burn = 100 messages", p.status === 200 && p.body.credited === 100 && p.body.credits === 100, JSON.stringify(p.body));
    p = await call("POST", "/api/flychat/pack", { tx: TX(1) });
    check("the same burn is credited once", p.body.credited === 0 && p.body.credits === 100, JSON.stringify(p.body));
    receipts.set(TX(2), burn(ME, 40_000n));
    p = await call("POST", "/api/flychat/pack", { tx: TX(2) });
    check("under a pack's burn: refused", p.status === 400, JSON.stringify(p.body));
    receipts.set(TX(3), burn(WHALE, 50_000n));
    p = await call("POST", "/api/flychat/pack", { tx: TX(3) });
    check("someone else's burn: refused", p.status === 400);
    receipts.set(TX(4), burn(ME, 50_000n, addr(0xdd)));
    p = await call("POST", "/api/flychat/pack", { tx: TX(4) });
    check("sent elsewhere, not burned: refused", p.status === 400);
    p = await call("POST", "/api/flychat/pack", { tx: TX(9) });
    check("not mined yet: try again", p.status === 409);
    receipts.set(TX(5), burn(ME, 120_000n));
    p = await call("POST", "/api/flychat/pack", { tx: TX(5) });
    check("120k = 2 packs (the rest isn't credited)", p.body.credited === 200 && p.body.credits === 300, JSON.stringify(p.body));
    now += 31_000;
    p = await call("POST", "/api/flychat/7", { text: "from the pack" });
    g = await call("GET", "/api/flychat/7");
    check("past the free ones a message takes one off the pack", p.status === 200 && g.body.me.credits === 299 && g.body.me.free_left === 0, JSON.stringify(g.body.me));
    now += 86_400_000 - 60_000;                                        // the free ones age out; the pack message is still in the window
    g = await call("GET", "/api/flychat/7");
    check("a pack message doesn't eat the next day's free ones", g.body.me.free_left === 5 && g.body.me.credits === 299, JSON.stringify(g.body.me));
    p = await call("POST", "/api/flychat/7", { text: "free again" });
    g = await call("GET", "/api/flychat/7");
    check("the next message is free, not off the pack", p.status === 200 && g.body.me.credits === 299 && g.body.me.free_left === 4, JSON.stringify(g.body.me));
    llmFails = true;                                                    // #1969: a failed answer must not eat the message
    now += 31_000;
    p = await call("POST", "/api/flychat/7", { text: "are you there?" });
    g = await call("GET", "/api/flychat/7");
    check("a failed answer doesn't eat a free message", /buzzing/.test(p.body.messages[1].text) &&
      g.body.me.free_left === 4 && g.body.me.credits === 299, JSON.stringify(g.body.me));
    llmFails = false;
    for (let i = 0; i < 4; i++) { now += 31_000; await call("POST", "/api/flychat/7", { text: `hi again ${i}` }); }
    llmFails = true;
    now += 31_000;
    p = await call("POST", "/api/flychat/7", { text: "from the pack, but the model is down" });
    g = await call("GET", "/api/flychat/7");
    check("a failed answer gives the pack credit back", /buzzing/.test(p.body.messages[1].text) &&
      g.body.me.free_left === 0 && g.body.me.credits === 299, JSON.stringify(g.body.me));
    llmFails = false;
    session = WHALE;
    g = await call("GET", "/api/flychat/8");
    check("a big holder gets the same 5 free a day (no 500k bonus)", g.body.me.free_per_day === 5 && g.body.me.left_today === 5, JSON.stringify(g.body.me));
  }

  // ---- proofs (2026-12-08): "show me your proof" returns the signed day with its proofs; read-only, no answer needed ----
  {
    check("proof asks", proofAsk("proof") === "" && proofAsk("Show me your proof!") === "" && proofAsk("proof for 2026-12-06") === "2026-12-06"
      && proofAsk("evidence yesterday") === "" && proofAsk("proof that you trade well") === null && proofAsk("pause") === null);
    const P_NOW = Date.parse("2026-12-08T12:00:00Z");
    check("proof days: the last two finished, or the one asked; never today or a bad date",
      JSON.stringify(proofDays("", P_NOW)) === '["2026-12-07","2026-12-06"]' && JSON.stringify(proofDays("2026-12-05", P_NOW)) === '["2026-12-05"]'
      && typeof proofDays("2026-12-08", P_NOW) === "string" && typeof proofDays("2026-02-30", P_NOW) === "string" && typeof proofDays("1999-01-01", P_NOW) === "string");
    const VIEW = { fly: 9, day: "2026-12-06", trades: ["a", "b"], root: `0x${"11".repeat(32)}`, validation: { status: "valid", verdicts: 3, said_valid: 3 },
      anchor: { tx: `0x${"22".repeat(32)}` }, bitcoin: { status: "bitcoin", height: 979104, ots: "/api/validate/btc/logs/2026-12-06.txt.ots" },
      validated: { in_day: true, root: `0x${"33".repeat(32)}`, anchor: null, bitcoin: { status: "pending" } }, report: "/api/validate/fly/9/days/2026-12-06/report" };
    const pc = proofCard(9, VIEW);
    check("proof card: trades, verdict, V1 anchor, validated but not anchored on V2, Bitcoin only where confirmed",
      pc.trades === 2 && pc.validation === "valid" && pc.said_valid === 3 && pc.anchor?.tx === VIEW.anchor.tx && pc.validated.in_day && pc.validated.tx === null
      && pc.bitcoin.logs === 979104 && pc.bitcoin.validated === null && pc.links.day === "/api/validate/fly/9/days/2026-12-06", JSON.stringify(pc));
    const PROVER = addr(0xbeef);
    views[9] = { fly: 9, wallet: addr(0x1009), owner: PROVER, ledger: null, settings: SETTINGS, stats: null };
    held.set(PROVER, 300_000n * E18);
    const asked: string[] = [];
    let pnow = P_NOW, ptool: any = null, pcalls = 0;
    const psent: { status: number; body: any }[] = [];
    const pchat = createFlyChat({ pg, HttpError, send: (_r, status, b) => { psent.push({ status, body: b }); }, readJson: async () => body,
      sessionWallet: async () => PROVER, flyView: async (f) => views[f] ?? null, flyLog: async () => ({ rows: [] }), starters: async () => STARTERS,
      holdings: async (w) => held.get(w) ?? 0n, standing: async () => ({ weight: 0, held: 0, days: 0 }),
      llm: async () => { pcalls++; return { text: "Here it is, bzz.", tool: ptool, cost: 0.001 }; }, dailyUsd: 5, now: () => pnow,
      proof: async (f, day) => { asked.push(day); return f === 9 && day === "2026-12-06" ? VIEW : null; } });
    const pcall = async (path: string, b?: unknown, pet = false) => {
      body = b ?? null;
      try { await pchat.route({ method: b === undefined ? "GET" : "POST", headers: pet ? { "x-flyai-pet": "t" } : {} } as any, {} as ServerResponse, new URL(`http://x${path}`)); }
      catch (e) { psent.push({ status: (e as HttpError).status ?? 500, body: { error: (e as Error).message } }); }
      return psent[psent.length - 1];
    };
    let q = await pcall("/api/flychat/9", { text: "proof" });
    let fm = q.body.messages?.[1];
    check("'proof' with no model: yesterday unsigned, so the day before, as a proof card with no approve step",
      q.status === 200 && pcalls === 0 && asked.join() === "2026-12-07,2026-12-06" && fm.card?.kind === "proof" && fm.card.day === "2026-12-06" && fm.status === null,
      JSON.stringify(q.body).slice(0, 300));
    pnow += 31_000;
    q = await pcall("/api/flychat/9", { text: "proof 2026-12-05" });
    check("a day with no signed log: said, no card", q.body.messages?.[1].card === null && /no signed log for 2026-12-05/.test(q.body.messages?.[1].text), JSON.stringify(q.body.messages?.[1]));
    pnow += 31_000; ptool = { name: "show_proof", args: { day: "2026-12-06" } };
    q = await pcall("/api/flychat/9", { text: "can I see what you signed on dec 6?" });
    fm = q.body.messages?.[1];
    check("the model's show_proof tool gives the same card", pcalls === 1 && fm.card?.kind === "proof" && fm.card.day === "2026-12-06" && fm.status === null && fm.text === "Here it is, bzz.",
      JSON.stringify(fm).slice(0, 200));
    q = await pcall("/api/flychat/9", undefined, true);
    const petMsgs = q.body.messages ?? [];
    check("the Fly Pet (which can't draw it) gets the proof as a line with the site link, no card",
      petMsgs.filter((x: any) => x.role === "fly").every((x: any) => x.card === null) && petMsgs.some((x: any) => /quantum\?fly=9&day=2026-12-06#check/.test(x.text)),
      JSON.stringify(petMsgs.map((x: any) => x.text)).slice(0, 300));
    q = await pcall("/api/flychat/9");
    check("the site gets the card back in the history", (q.body.messages ?? []).filter((x: any) => x.card?.kind === "proof").length === 2);
  }
} finally {
  await PG.stop();
}
console.log(failed ? `\n${failed} FAILED` : "\nall passed");
process.exit(failed ? 1 : 0);
