/**
 * fly.ai for AI agents (2026-12-10, the user: "build it"): a remote MCP server at POST /mcp, so the AI agents people run
 * on their own trading accounts (Robinhood's Agentic Trading connects Claude Code, Codex and others to a Robinhood
 * account) can ask what fly.ai's Trader Flies - 1,000 simulated fruit-fly brains, each trading its own wallet on
 * Robinhood Chain - are actually doing. Read-only, free, no sign-in: every answer is the flies' real, public record
 * (the same data as /api/vaults/leaderboard, /api/vaults/feed and /api/vaults/fly/<n>), never a forecast.
 *
 *   claude mcp add --transport http flyai https://flyai-mine.fly.dev/mcp
 *
 * Streamable HTTP, stateless, JSON responses only (no SSE stream): initialize, ping, tools/list, tools/call.
 * Robinhood stock tokens on Robinhood Chain carry the same tickers as the stocks in the Robinhood app (NVDA, SPY...),
 * which is what makes the flies' stock trades readable for an agent trading those stocks.
 */
import type { IncomingMessage, ServerResponse } from "node:http";

export const SITE = "https://www.flyaiworld.com";
/** Glama's ownership check for the listing "fly.ai Trader Flies" (2026-12-10): GET /mcp/.well-known/glama.json must
 *  keep returning this. The claim token is bound to the user's Glama account and holds no personal data. */
export const GLAMA_CLAIM = { $schema: "https://glama.ai/mcp/schemas/connector.json", claim: "glama_claim_8rpfZlj1m7UhuonC7tcQpQX6_49TYtaE" };
const PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"];
const NOTE = "Real trades from fly.ai's Trader Flies (simulated fruit-fly brains trading their own wallets on Robinhood Chain). A record, not advice: past results don't predict future ones.";

type Row = Record<string, any>;
export type McpDeps = {
  board: () => Promise<{ all?: Row[]; d7?: Row[]; h24?: Row[] } | null>;
  feed: () => Promise<{ flies?: Record<string, Row> } | null>;
  flyView: (fly: number) => Promise<Row | null>;
  stocks: () => Promise<Set<string>>;
  now?: () => number;
};

const num = (x: unknown, d = 2) => (x == null || !Number.isFinite(Number(x)) ? null : Number(Number(x).toFixed(d)));
const ticker = (s: string) => String(s ?? "").split(".")[0];                  // "ANT.bbb6" (a desk clash suffix) -> "ANT"
const chainOf = (s: string) => (String(s ?? "").includes(":") ? String(s).split(":")[0] : "robinhood");
const bare = (s: string) => ticker(String(s ?? "").includes(":") ? String(s).split(":")[1] : String(s ?? ""));
const iso = (t: unknown) => (Number(t) > 0 ? new Date(Number(t) * (Number(t) < 1e12 ? 1000 : 1)).toISOString() : null);
const flyOf = (r: Row) => Number((r?.flies ?? [])[0] ?? r?.fly ?? 0);
const links = (fly: number) => ({ page: `${SITE}/traderflies/fly?id=${fly}`, copy: `${SITE}/traderflies/get?copy=${fly}` });

export const TOOLS = [
  {
    name: "top_flies",
    description: "The best-performing Trader Flies right now: each fly is a simulated fruit-fly brain trading its own on-chain wallet (crypto and Robinhood stock tokens on Robinhood Chain). Returns real results: profit over the period, total return, win rate, number of trades, wallet value, its trading style, and links to its page and to copy it. " + NOTE,
    inputSchema: { type: "object", properties: {
      period: { type: "string", enum: ["24h", "7d", "all"], description: "Rank by profit over the last 24 hours, the last 7 days (default) or all time." },
      limit: { type: "integer", minimum: 1, maximum: 20, description: "How many flies (default 10)." },
      min_value_usd: { type: "number", minimum: 0, description: "Only flies whose wallet holds at least this many dollars (default 20)." },
    } },
    annotations: { title: "Top Trader Flies", readOnlyHint: true, openWorldHint: false },
  },
  {
    name: "fly_portfolio",
    description: "One Trader Fly's live wallet and record: what it holds now (symbol, value, unrealized result), its last trades (time, buy/sell, symbol, dollars, result of each sale, transaction link), its total and 7-day profit, win rate, and how to copy it. " + NOTE,
    inputSchema: { type: "object", required: ["fly"], properties: {
      fly: { type: "integer", minimum: 0, maximum: 9999, description: "The fly's number, e.g. 34." },
      trades: { type: "integer", minimum: 1, maximum: 50, description: "How many recent trades (default 15)." },
    } },
    annotations: { title: "A fly's portfolio", readOnlyHint: true, openWorldHint: false },
  },
  {
    name: "who_trades",
    description: "Which Trader Flies hold or recently traded a ticker (a Robinhood stock like NVDA, SPY, TSLA, or a crypto token like ETH): how many flies hold it now and for how much, their recent buys and sells with the result of each sale, and the flies with the best record in it. Stock tickers are Robinhood's stock tokens on Robinhood Chain, the same tickers as in the Robinhood app. " + NOTE,
    inputSchema: { type: "object", required: ["symbol"], properties: {
      symbol: { type: "string", description: "A ticker, e.g. NVDA, ETH, SPY." },
      days: { type: "integer", minimum: 1, maximum: 30, description: "How far back to read trades (default 7)." },
    } },
    annotations: { title: "Flies trading a ticker", readOnlyHint: true, openWorldHint: false },
  },
  {
    name: "stock_activity",
    description: "What the Trader Flies did with Robinhood stocks recently (Robinhood's stock tokens on Robinhood Chain, same tickers as the Robinhood app): per ticker, how many flies bought and sold, dollars bought and sold, how many flies hold it now, and the average result of closed sales. Sorted by most active. " + NOTE,
    inputSchema: { type: "object", properties: {
      days: { type: "integer", minimum: 1, maximum: 30, description: "How far back (default 7)." },
      limit: { type: "integer", minimum: 1, maximum: 50, description: "How many tickers (default 15)." },
    } },
    annotations: { title: "Flies' stock trades", readOnlyHint: true, openWorldHint: false },
  },
  {
    name: "copy_fly",
    description: "How to copy a Trader Fly: copying makes your own fly mirror its trades within about a minute; it is free to start and stop, and when your fly's money leaves, the copied fly's owner gets 10% of the profit the copied trades made (20% once it has 10 funded copiers), nothing if they lost. Returns the links to buy a fly that copies it, or to switch copying on for a fly you already own. Copying happens on fly.ai with the person's own wallet: this tool moves no money.",
    inputSchema: { type: "object", required: ["fly"], properties: { fly: { type: "integer", minimum: 0, maximum: 9999, description: "The fly to copy." } } },
    annotations: { title: "Copy a fly", readOnlyHint: true, openWorldHint: false },
  },
];

class ToolError extends Error {}

export function createMcp(d: McpDeps) {
  const now = d.now ?? Date.now;

  async function topFlies(a: Row) {
    const period = ["24h", "7d", "all"].includes(a.period) ? a.period : "7d";
    const limit = Math.min(20, Math.max(1, Number(a.limit) || 10));
    const floor = Math.max(0, Number(a.min_value_usd ?? 20));
    const b = (await d.board()) ?? {};
    const rows = (period === "24h" ? b.h24 : period === "all" ? b.all : b.d7) ?? [];
    const profitOf = (r: Row) => Number(period === "24h" ? r.profit_24h : period === "7d" ? r.profit_7d : r.profit) || 0;
    const out = rows.filter((r) => flyOf(r) > 0 && Number(r.value) >= floor && !r.pot)
      .sort((x, y) => profitOf(y) - profitOf(x)).slice(0, limit)
      .map((r) => ({ fly: flyOf(r), [`profit_${period}_usd`]: num(profitOf(r)), total_return_pct: num(r.profit_pct, 1), win_rate: num(r.win_rate),
        trades: r.trades ?? null, value_usd: num(r.value), style: r.starter ?? null, ...links(flyOf(r)) }));
    return { period, flies: out, note: NOTE };
  }

  async function portfolio(a: Row) {
    const fly = Number(a.fly);
    if (!Number.isInteger(fly) || fly < 0) throw new ToolError("fly must be a fly number, e.g. 34");
    const v = await d.flyView(fly);
    const s = v?.stats;
    if (!s) throw new ToolError(`fly #${fly} has no funded wallet yet`);
    const n = Math.min(50, Math.max(1, Number(a.trades) || 15));
    const holdings = (s.wallet ?? []).filter((h: Row) => h.kind !== "gas" && Number(h.value) >= 0.5)
      .map((h: Row) => ({ symbol: bare(h.symbol), chain: chainOf(h.symbol), kind: h.kind, value_usd: num(h.value), unrealized_pct: num(h.pnl_pct, 1) }));
    const trades = (s.recent ?? []).slice(0, n).map((r: Row) => ({ at: iso(r.at), side: r.side, symbol: bare(r.symbol), chain: chainOf(r.symbol),
      usd: num(r.usd), result_pct: r.side === "buy" ? null : num(r.pnl_pct, 1), part: r.tag ?? null,
      tx: r.tx ? `https://robinhoodchain.blockscout.com/tx/${String(r.tx).split(",")[0]}` : null }));
    return { fly, value_usd: num(s.value), profit_usd: num(s.profit), total_return_pct: num(s.profit_pct, 1), profit_7d_usd: num(s.profit_7d),
      profit_24h_usd: num(s.profit_24h), win_rate: num(s.win_rate), trades_total: s.trades ?? null, style: s.starter ?? null, active: !!s.active,
      holdings, recent_trades: trades, ...links(fly), note: NOTE };
  }

  async function whoTrades(a: Row) {
    const want = String(a.symbol ?? "").trim().toUpperCase().replace(/^\$/, "");
    if (!/^[A-Z0-9]{1,12}$/.test(want)) throw new ToolError("symbol must be a ticker, e.g. NVDA");
    const days = Math.min(30, Math.max(1, Number(a.days) || 7));
    const since = now() / 1000 - days * 86400;
    const flies = (await d.feed())?.flies ?? {};
    const holders: Row[] = [], trades: Row[] = [];
    const perFly = new Map<number, { sells: number; pnl: number[] }>();
    for (const [id, f] of Object.entries(flies)) {
      const fly = Number(id);
      for (const h of f?.wallet ?? []) {
        if (bare(h.symbol).toUpperCase() === want && h.kind !== "gas" && Number(h.value) >= 0.5)
          holders.push({ fly, chain: chainOf(h.symbol), value_usd: num(h.value), unrealized_pct: num(h.pnl_pct, 1) });
      }
      for (const r of f?.recent ?? []) {
        if (bare(r.symbol).toUpperCase() !== want || Number(r.at) < since) continue;
        trades.push({ fly, at: iso(r.at), side: r.side, chain: chainOf(r.symbol), usd: num(r.usd), result_pct: r.side === "buy" ? null : num(r.pnl_pct, 1), part: r.tag ?? null });
        if (r.side !== "buy" && r.pnl_pct != null) {
          const p = perFly.get(fly) ?? { sells: 0, pnl: [] };
          p.sells++; p.pnl.push(Number(r.pnl_pct));
          perFly.set(fly, p);
        }
      }
    }
    trades.sort((x, y) => String(y.at).localeCompare(String(x.at)));
    const sells = trades.filter((t) => t.side !== "buy" && t.result_pct != null);
    const best = [...perFly.entries()].map(([fly, p]) => ({ fly, sales: p.sells, avg_result_pct: num(p.pnl.reduce((x, y) => x + y, 0) / p.pnl.length, 1), ...links(fly) }))
      .sort((x, y) => (y.avg_result_pct ?? 0) - (x.avg_result_pct ?? 0)).slice(0, 5);
    return { symbol: want, days, holding_now: { flies: holders.length, value_usd: num(holders.reduce((x, h) => x + (h.value_usd ?? 0), 0)), list: holders.slice(0, 20) },
      recent: { buys: trades.filter((t) => t.side === "buy").length, sells: trades.length - trades.filter((t) => t.side === "buy").length,
        avg_sale_result_pct: sells.length ? num(sells.reduce((x, t) => x + t.result_pct, 0) / sells.length, 1) : null, trades: trades.slice(0, 25) },
      best_flies_in_it: best, note: NOTE };
  }

  async function stockActivity(a: Row) {
    const days = Math.min(30, Math.max(1, Number(a.days) || 7));
    const limit = Math.min(50, Math.max(1, Number(a.limit) || 15));
    const since = now() / 1000 - days * 86400;
    const [flies, stocks] = await Promise.all([d.feed().then((x) => x?.flies ?? {}), d.stocks()]);
    const by = new Map<string, { buyers: Set<number>; sellers: Set<number>; bought: number; sold: number; holders: Set<number>; results: number[] }>();
    const row = (t: string) => by.get(t) ?? (by.set(t, { buyers: new Set(), sellers: new Set(), bought: 0, sold: 0, holders: new Set(), results: [] }), by.get(t)!);
    for (const [id, f] of Object.entries(flies)) {
      const fly = Number(id);
      for (const h of f?.wallet ?? []) {
        const t = bare(h.symbol).toUpperCase();
        if (chainOf(h.symbol) === "robinhood" && stocks.has(t) && Number(h.value) >= 0.5) row(t).holders.add(fly);
      }
      for (const r of f?.recent ?? []) {
        const t = bare(r.symbol).toUpperCase();
        if (chainOf(r.symbol) !== "robinhood" || !stocks.has(t) || Number(r.at) < since) continue;
        const x = row(t);
        if (r.side === "buy") { x.buyers.add(fly); x.bought += Number(r.usd) || 0; }
        else { x.sellers.add(fly); x.sold += Number(r.usd) || 0; if (r.pnl_pct != null) x.results.push(Number(r.pnl_pct)); }
      }
    }
    const out = [...by.entries()].filter(([, x]) => x.buyers.size + x.sellers.size + x.holders.size > 0)
      .map(([t, x]) => ({ ticker: t, flies_bought: x.buyers.size, flies_sold: x.sellers.size, bought_usd: num(x.bought), sold_usd: num(x.sold),
        flies_holding_now: x.holders.size, closed_sales: x.results.length, avg_sale_result_pct: x.results.length ? num(x.results.reduce((p, q) => p + q, 0) / x.results.length, 1) : null }))
      .sort((p, q) => (q.flies_bought + q.flies_sold + q.flies_holding_now) - (p.flies_bought + p.flies_sold + p.flies_holding_now)).slice(0, limit);
    return { days, tickers: out, note: NOTE };
  }

  async function copyFly(a: Row) {
    const fly = Number(a.fly);
    if (!Number.isInteger(fly) || fly < 0) throw new ToolError("fly must be a fly number, e.g. 34");
    return { fly, buy_a_fly_that_copies_it: links(fly).copy, switch_on_for_your_fly: `${links(fly).page}#fly-copy`,
      terms: { start_and_stop: "free", mirrors: "its buys and sells, within about a minute", owner_share_pct: 10, owner_share_pct_from_10_funded_copiers: 20,
        charged: "when your fly's money leaves, only on profit the copied trades made" },
      note: "Copying runs on fly.ai with your own wallet; this tool moves no money." };
  }

  const handlers: Record<string, (a: Row) => Promise<unknown>> = {
    top_flies: topFlies, fly_portfolio: portfolio, who_trades: whoTrades, stock_activity: stockActivity, copy_fly: copyFly,
  };

  async function handle(msg: Row): Promise<Row | null> {
    const id = msg?.id;
    const ok = (result: unknown) => ({ jsonrpc: "2.0", id, result });
    const fail = (code: number, message: string) => ({ jsonrpc: "2.0", id: id ?? null, error: { code, message } });
    if (!msg || msg.jsonrpc !== "2.0" || typeof msg.method !== "string") return fail(-32600, "invalid request");
    if (id === undefined) return null;                                    // a notification (e.g. notifications/initialized)
    switch (msg.method) {
      case "initialize": {
        const asked = String(msg.params?.protocolVersion ?? "");
        return ok({ protocolVersion: PROTOCOLS.includes(asked) ? asked : PROTOCOLS[0], capabilities: { tools: { listChanged: false } },
          serverInfo: { name: "flyai", title: "fly.ai Trader Flies", version: "1.0.0", websiteUrl: SITE },
          instructions: "Read-only data about fly.ai's Trader Flies: AI trading agents run by a simulated fruit-fly brain, each with its own public wallet on Robinhood Chain. Use top_flies to find flies with a good record, fly_portfolio to see what one holds and trades, who_trades or stock_activity to see what the flies do with a ticker (Robinhood stock tickers match the Robinhood app), and copy_fly for how a person can copy one. Everything is a real past record, not advice." });
      }
      case "ping": return ok({});
      case "tools/list": return ok({ tools: TOOLS });
      case "tools/call": {
        const name = String(msg.params?.name ?? "");
        const h = handlers[name];
        if (!h) return fail(-32602, `unknown tool: ${name}`);
        console.log(`mcp call ${name}`);                                  // usage: count these in the server logs
        try {
          const data = await h(msg.params?.arguments ?? {});
          return ok({ content: [{ type: "text", text: JSON.stringify(data) }], structuredContent: data });
        } catch (e) {
          return ok({ content: [{ type: "text", text: e instanceof ToolError ? e.message : "fly.ai's data isn't available right now, try again in a minute" }], isError: true });
        }
      }
      default: return fail(-32601, `method not found: ${msg.method}`);
    }
  }

  async function route(req: IncomingMessage, res: ServerResponse, readJson: (req: IncomingMessage) => Promise<any>, cors: Record<string, string>) {
    const head = { "content-type": "application/json", "cache-control": "no-store", ...cors, "access-control-allow-headers": "content-type, mcp-session-id, mcp-protocol-version, authorization",
      "access-control-allow-methods": "POST, GET, OPTIONS", "access-control-expose-headers": "mcp-session-id" };
    if (req.method === "OPTIONS") { res.writeHead(204, head); res.end(); return; }
    if (new URL(req.url ?? "/", "http://x").pathname === "/mcp/.well-known/glama.json") {
      res.writeHead(req.method === "GET" || req.method === "HEAD" ? 200 : 405, { ...head, "cache-control": "public, max-age=300" });
      res.end(req.method === "GET" ? JSON.stringify(GLAMA_CLAIM) : undefined);
      return;
    }
    if (req.method === "GET") {                                              // no server-initiated stream: plain JSON over POST
      res.writeHead(405, { ...head, allow: "POST" });
      res.end(JSON.stringify({ name: "flyai", mcp: "POST JSON-RPC here", install: "claude mcp add --transport http flyai https://flyai-mine.fly.dev/mcp", tools: TOOLS.map((t) => t.name) }));
      return;
    }
    if (req.method !== "POST") { res.writeHead(405, head); res.end(); return; }
    let body: any;
    try { body = await readJson(req); } catch { res.writeHead(400, head); res.end(JSON.stringify({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error" } })); return; }
    const many = Array.isArray(body);
    const replies = (await Promise.all((many ? body : [body]).slice(0, 20).map(handle))).filter((x) => x != null);
    if (!replies.length) { res.writeHead(202, head); res.end(); return; }   // notifications only
    res.writeHead(200, head);
    res.end(JSON.stringify(many ? replies : replies[0]));
  }

  return { route, handle };
}

/** Robinhood's active stock tickers on Robinhood Chain (its own asset list), cached for six hours. */
export function stockTickers(fetchFn: typeof fetch = fetch) {
  let cache: { at: number; set: Set<string> } = { at: 0, set: new Set() };
  return async () => {
    if (Date.now() - cache.at < 6 * 3600_000 && cache.set.size) return cache.set;
    try {
      const r = await fetchFn("https://api.robinhood.com/rhj/assets", { signal: AbortSignal.timeout(15_000), headers: { "user-agent": "fly.ai mcp" } });
      const j = (await r.json()) as { assets?: { tokenSymbol?: string; status?: string; deployments?: { chainId?: number | string }[] }[] };
      const set = new Set<string>();
      for (const a of j.assets ?? []) {
        if (a.status === "ASSET_STATUS_ACTIVE" && (a.deployments ?? []).some((x) => String(x.chainId) === "4663") && a.tokenSymbol) set.add(a.tokenSymbol.toUpperCase());
      }
      if (set.size) cache = { at: Date.now(), set };
    } catch { /* keep the last list */ }
    return cache.set;
  };
}
