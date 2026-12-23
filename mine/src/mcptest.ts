/**
 * fly.ai's MCP server (src/mcp.ts) on fake data: the handshake, the tool list, each tool's answer, bad input and a data
 * outage as tool errors (not protocol errors), notifications get no reply.
 *   npm run test:mcp
 */
import { TOOLS, createMcp } from "./mcp.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
const NOW = 1_800_000_000_000, T = NOW / 1000;
const board = { d7: [
  { flies: [34], value: 180, profit_7d: 12.5, profit_pct: 19.2, win_rate: 0.38, trades: 276, starter: "safe_majors", holder: "0xabc" },
  { flies: [7], value: 50, profit_7d: 30, profit_pct: 40, win_rate: 0.6, trades: 20, starter: "custom" },
  { flies: [9], value: 5, profit_7d: 99, profit_pct: 300, win_rate: 1, trades: 2 },
  { flies: [1, 2], value: 900, profit_7d: 500, pot: true },
], h24: [], all: [] };
const feed = { flies: {
  "34": { wallet: [{ symbol: "NVDA", kind: "token", value: 20, pnl_pct: 5 }, { symbol: "USDG", kind: "cash", value: 10 }],
    recent: [{ at: T - 3600, side: "buy", symbol: "NVDA", usd: 10, tag: "brain" }, { at: T - 7200, side: "sell", symbol: "NVDA", usd: 12, pnl_pct: 8, tag: "brain" },
      { at: T - 40 * 86400, side: "sell", symbol: "NVDA", usd: 5, pnl_pct: -50 }] },
  "7": { wallet: [{ symbol: "NVDA.bbb6", kind: "token", value: 3 }, { symbol: "arbitrum:ARB", kind: "token", value: 9 }],
    recent: [{ at: T - 100, side: "sell", symbol: "SPY", usd: 4, pnl_pct: -2 }, { at: T - 50, side: "buy", symbol: "base:NVDA", usd: 4 }] },
} };
let down = false;
const mcp = createMcp({
  board: async () => { if (down) throw new Error("db"); return board; },
  feed: async () => feed,
  flyView: async (n) => (n === 34 ? { stats: { value: 180, profit: 43.6, profit_pct: 19.2, profit_7d: -10.8, profit_24h: -1, win_rate: 0.38, trades: 276, starter: "safe_majors", active: true,
    wallet: [{ symbol: "ETH", kind: "token", value: 11, pnl_pct: -0.7 }, { symbol: "ETH", kind: "gas", value: 1.2 }],
    recent: [{ at: T - 60, side: "sell", symbol: "ETH", usd: 11, pnl_pct: 3, tag: "brain", tx: "0xaa,0xbb" }] } } : null),
  stocks: async () => new Set(["NVDA", "SPY", "TSLA"]),
  now: () => NOW,
});
const call = async (name: string, args: unknown = {}) => (await mcp.handle({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } }))!.result;

const init = await mcp.handle({ jsonrpc: "2.0", id: 0, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "t", version: "1" } } });
check("initialize: echoes a supported version, offers tools", init?.result?.protocolVersion === "2025-06-18" && !!init.result.capabilities.tools && init.result.serverInfo.name === "flyai");
const old = await mcp.handle({ jsonrpc: "2.0", id: 0, method: "initialize", params: { protocolVersion: "1999-01-01" } });
check("initialize: an unknown version gets the newest", old?.result?.protocolVersion === "2025-06-18");
check("a notification gets no reply", (await mcp.handle({ jsonrpc: "2.0", method: "notifications/initialized" })) === null);
const list = await mcp.handle({ jsonrpc: "2.0", id: 2, method: "tools/list" });
check("tools/list: five read-only tools with schemas", list?.result?.tools.length === 5 && TOOLS.every((t) => t.inputSchema.type === "object" && t.annotations.readOnlyHint));

let r = await call("top_flies", { period: "7d", limit: 5 });
const top = r.structuredContent.flies;
check("top_flies: by 7-day profit, $20 floor, no pots, no holder addresses", top.length === 2 && top[0].fly === 7 && top[1].fly === 34 && !JSON.stringify(r).includes("0xabc")
  && top[0].copy.endsWith("get?copy=7"), JSON.stringify(top));
r = await call("fly_portfolio", { fly: 34 });
const pf = r.structuredContent;
check("fly_portfolio: holdings without gas, trades with tx link", pf.holdings.length === 1 && pf.recent_trades[0].tx.endsWith("/tx/0xaa") && pf.recent_trades[0].result_pct === 3);
r = await call("fly_portfolio", { fly: 5 });
check("fly_portfolio: an unfunded fly is a tool error", r.isError === true && /no funded wallet/.test(r.content[0].text));
r = await call("who_trades", { symbol: "$nvda", days: 7 });
const w = r.structuredContent;
check("who_trades: holders (suffix folded), trades in the window, other chains marked", w.symbol === "NVDA" && w.holding_now.flies === 2 && w.recent.buys === 2 && w.recent.sells === 1
  && w.recent.trades.some((t: any) => t.chain === "base") && w.best_flies_in_it[0].fly === 34, JSON.stringify(w));
r = await call("stock_activity", { days: 7 });
const sa = r.structuredContent.tickers;
const nvda = sa.find((x: any) => x.ticker === "NVDA"), spy = sa.find((x: any) => x.ticker === "SPY");
check("stock_activity: Robinhood stock tickers only, Robinhood Chain only", nvda?.flies_bought === 1 && nvda.flies_holding_now === 2 && spy?.avg_sale_result_pct === -2
  && !sa.some((x: any) => x.ticker === "ARB"), JSON.stringify(sa));
r = await call("copy_fly", { fly: 34 });
check("copy_fly: links and terms, moves no money", r.structuredContent.buy_a_fly_that_copies_it.endsWith("get?copy=34") && r.structuredContent.terms.owner_share_pct === 10);
r = await call("who_trades", { symbol: "<script>" });
check("bad input: a tool error", r.isError === true);
down = true;
r = await call("top_flies");
check("data down: a tool error, not a crash", r.isError === true);
const bad = await mcp.handle({ jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "nope" } });
check("unknown tool: protocol error", bad?.error?.code === -32602);

console.log(failed ? `\n${failed} FAILED` : "\nall passed");
process.exit(failed ? 1 : 0);
