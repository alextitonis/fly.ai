/** docs/index.html (moved out of the page 2026-10-04): "Welcome back" and the Fly Desk section's "Your flies" box. The
 * wallet is asked for there and in the swap only (2026-10-16 brief: "ask for connection only when it unlocks a
 * specific action"): signed out the box explains why and offers Connect; signed in it shows the flies' numbers. The
 * session and nicknames come from nav.js (window.flyNav) when it loaded, else read here. */
(function () {
  "use strict";

  // ---- pure core (no DOM, no network; exported for node tests) ----
  // The "since your last visit" marks are kept per wallet in one stored map
  // ({ <wallet>: { profit, at } }), so switching accounts in this browser
  // neither shows a delta computed against the other wallet's profit nor
  // overwrites that wallet's mark, and switching back still finds it. A
  // legacy single mark is migrated only when it names its wallet; one with
  // no wallet recorded (written before this) is not trusted. A future or
  // non-finite timestamp/profit is treated as no usable mark and refreshed.
  // Returns { delta, mark }: delta null = show nothing; mark null = leave
  // the stored marks as they are, otherwise the whole map to store.
  function sinceLastDelta(last, wallet, profit, now) {
    if (!wallet || typeof wallet !== "string") return { delta: null, mark: null };
    if (!Number.isFinite(profit) || !Number.isFinite(now)) return { delta: null, mark: null };
    const me = wallet.toLowerCase();
    const marks = {};
    if (last && typeof last === "object") {
      if (typeof last.wallet === "string" && Number.isFinite(last.at) && Number.isFinite(last.profit)) {
        marks[last.wallet.toLowerCase()] = { profit: last.profit, at: last.at };
      } else if (!("profit" in last) && !("at" in last)) {
        for (const [w, m] of Object.entries(last)) {
          if (m && Number.isFinite(m.profit) && Number.isFinite(m.at)) marks[w.toLowerCase()] = { profit: m.profit, at: m.at };
        }
      }
    }
    const mine = marks[me];
    const mark = { ...marks, [me]: { profit, at: now } };
    if (!mine || mine.at > now) return { delta: null, mark };
    if (now - mine.at > 30 * 60_000) return { delta: profit - mine.profit, mark };
    return { delta: null, mark: null };               // inside 30 minutes: a reload doesn't zero it
  }
  if (typeof module === "object" && module.exports) { module.exports = { sinceLastDelta }; return; }

const NAV = window.flyNav;
const KEY = "flyai.compute.session", API = NAV?.MINE_API || "https://flyai-mine.fly.dev";
const $ = (id) => document.getElementById(id);
let s = null;
if (NAV) s = NAV.session();
else try { s = JSON.parse(localStorage.getItem(KEY) || "null"); } catch {}
if (s && s.expires_at > Date.now() && s.wallet) {
  $("you-out").hidden = true;
  $("you-in").hidden = false;
  // the numbers come with the nav's one summary read (nav.js loadSummary)
  const fill = (v) => {
    if (!v || !v.wallets || !v.wallets.count) return;
    const usd = (n) => `$${Number(n).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    const sum = $("you-sum");
    sum.removeAttribute("data-i18n");   // live numbers, not the placeholder line
    const vars = { n: v.wallets.count, value: usd(v.wallets.value), profit: `${v.wallets.profit >= 0 ? "+" : "−"}${usd(Math.abs(v.wallets.profit))}` };
    sum.textContent = window.flyI18n?.t?.("index.home.desk.youSum", vars) || `${vars.n} fly wallets · ${vars.value} (${vars.profit})`;
    sinceLast(Number(v.wallets.profit) || 0, usd);
  };
  // a reason to come back (2026-12-01, PostHog: 9% of the week-of-11-23 newcomers came back another day): what the
  // flies made since this browser's last visit, with the way to them and to today's quests. The mark moves once the
  // visit is 30 minutes old, so a reload doesn't zero it.
  const sinceLast = (profit, usd) => {
    const KEY_LAST = "flyai.home.last";
    let last = null;
    try { last = JSON.parse(localStorage.getItem(KEY_LAST) || "null"); } catch {}
    const { delta: d, mark } = sinceLastDelta(last, s.wallet, profit, Date.now());
    if (d != null) {
      const delta = `${d >= 0 ? "+" : "−"}${usd(Math.abs(d))}`;
      $("hh-back-text").textContent = window.flyI18n?.t?.("index.home.sinceLast", { delta }) || `Your flies since your last visit: ${delta}`;
      $("hh-back").hidden = false;
    } else $("hh-back").hidden = true;
    if (mark) try { localStorage.setItem(KEY_LAST, JSON.stringify(mark)); } catch {}
  };
  if (window.flySummary) fill(window.flySummary); else window.addEventListener("fly:summary", (e) => fill(e.detail), { once: true });
  const w = $("welcome");
  const show = (name) => { w.textContent = (window.flyI18n?.t?.("index.start.welcome") || "Welcome back, {name}").replace("{name}", name); w.hidden = false; };
  show(NAV ? NAV.short(s.wallet) : `${s.wallet.slice(0, 6)}…${s.wallet.slice(-4)}`);
  (NAV ? NAV.names([s.wallet]) : fetch(`${API}/api/profiles?wallets=${s.wallet}`).then((r) => r.json()))
    .then((n) => { if (n[s.wallet.toLowerCase()]) show(n[s.wallet.toLowerCase()]); }).catch(() => {});
}
$("start-connect").addEventListener("click", async () => {
  try { const a = await import("/compute/mine/web/account.js"); if (await a.signIn()) location.reload(); }
  catch (e) { console.warn(e); }
});

/** The first screen's "latest real trade" (2026-11-18): the newest filled buy or sell of any fly (mine
 * /api/vaults/feed: each fly's recent trades), win or loss, with its fly linked. "Watch a fly trade"
 * opens that fly. Nothing shows if the reads fail (the box stays hidden). */
const SKIP_WHY = /^(funding|earn|fee|refund|withdraw|deposit|top.?up|rebalance)/i;
const tr = (k, vars, en) => {
  const v = window.flyI18n?.t?.(k, vars);
  return v && v !== k ? v : en.replace(/\{(\w+)\}/g, (_, x) => vars[x] ?? "");
};
const shortSym = (sym) => (sym.includes(":") ? sym.split(":")[1] : sym).split(".")[0];
const ago = (ms) => {   // "54 minutes ago" in the page's language (Intl), "{t} ago" only if Intl can't
  const m = Math.max(1, Math.round((Date.now() - ms) / 60000));
  const [n, unit] = m < 60 ? [m, "minute"] : m < 1440 ? [Math.round(m / 60), "hour"] : [Math.round(m / 1440), "day"];
  try { return new Intl.RelativeTimeFormat(document.documentElement.lang || "en", { numeric: "auto" }).format(-n, unit); }
  catch { return tr("index.home.liveAgo", { t: `${n} ${unit}s` }, "{t} ago"); }
};
const PERP = {   // a Perps trade's side -> its line (string key, English)
  long: ["liveLong", "Fly #{n} opened a long on {sym} for {usd}"],
  short: ["liveShort", "Fly #{n} opened a short on {sym} for {usd}"],
  "close long": ["liveCloseLong", "Fly #{n} closed its {sym} long at {pct}"],
  "close short": ["liveCloseShort", "Fly #{n} closed its {sym} short at {pct}"],
};
async function liveTrade() {
  // every fly's recent trades in one read (2026-11-19: the four flies with the most trades ALL-TIME were read, so it
  // kept showing #805's trade from 15 hours earlier while other flies traded minutes ago)
  const feed = await fetch(`${API}/api/vaults/feed`).then((r) => r.json());
  const all = [];
  for (const [fly, f] of Object.entries(feed.flies || {})) {
    for (const x of f.recent || []) all.push({ ...x, fly: Number(fly), at: Number(x.at) * 1000 });
    // longs and shorts (Lighter): "long" | "short" | "close long" | "close short"
    for (const x of f.perps_recent || []) if (PERP[x.side]) all.push({ ...x, perp: true, fly: Number(fly), at: Number(x.at) * 1000 });
  }
  const ok = all.filter((x) => (x.perp || x.side === "buy" || x.side === "sell") && x.tag !== "earn" && x.tag !== "manual"
    && !/^(hip4|azuro|poly):/.test(x.symbol || "") && /^[\x20-\x7e]+$/.test(shortSym(x.symbol || ""))
    && !SKIP_WHY.test(x.why || "")).sort((a, b) => b.at - a.at);
  // the wins (2026-11-28, the user: "we shouldn't be showing in the ui such losses ... focus on winnings"): a sale or
  // close in the red is never shown; the newest win of the last day first, else the newest buy or opened position
  const closes = (x) => x.side === "sell" || String(x.side).startsWith("close");
  // ... and a real win (2026-11-29, the user: "why for so little earn?" on a +0.1% close 13 h old): the newest win of
  // at least WIN_MIN_PCT in the last 12 h, else the biggest win of the last 2 days, else the newest buy
  const WIN_MIN_PCT = 3;
  const age = (x) => Date.now() - x.at;
  const wins = ok.filter((x) => closes(x) && x.pnl_pct != null && Number(x.pnl_pct) > 0);
  const won = wins.find((x) => Number(x.pnl_pct) >= WIN_MIN_PCT && age(x) < 12 * 3_600_000)
    || wins.filter((x) => Number(x.pnl_pct) >= WIN_MIN_PCT && age(x) < 48 * 3_600_000)
      .sort((a, b) => Number(b.pnl_pct) - Number(a.pnl_pct))[0];
  const t = won || ok.find((x) => !closes(x));
  if (!t) return;
  // token symbols are chosen by whoever deploys the token: escaped before they reach innerHTML
  const esc = (x) => String(x).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const sym = esc(shortSym(t.symbol)), usd = `$${Number(t.usd || 0).toFixed(2)}`;
  const pct = t.pnl_pct == null ? null : Number(t.pnl_pct);
  const pctHtml = pct == null ? usd : `<b class="${pct >= 0 ? "up" : "down"}">${pct >= 0 ? "+" : "−"}${Math.abs(pct).toFixed(1)}%</b>`;
  // the feed can answer before page.js has loaded the strings: wait for them, or the line stays English
  if (!window.flyI18n) await new Promise((r) => { addEventListener("i18n:ready", r, { once: true }); setTimeout(r, 3000); });
  const text = t.perp ? tr(`index.home.${PERP[t.side][0]}`, { n: t.fly, sym, usd, pct: pctHtml }, PERP[t.side][1])
    : t.side === "buy" || pct == null
    ? tr(t.side === "buy" ? "index.home.liveBought" : "index.home.liveSoldPlain", { n: t.fly, sym, usd },
      t.side === "buy" ? "Fly #{n} bought {sym} for {usd}" : "Fly #{n} sold {sym} for {usd}")
    : tr("index.home.liveSold", { n: t.fly, sym, pct: pctHtml },
      "Fly #{n} sold {sym} at {pct}");
  const link = `/traderflies/fly?id=${t.fly}`;
  $("hh-live-text").innerHTML = `${text}<small>${ago(t.at)}</small>`;
  $("hh-live").href = link;
  $("hh-live").hidden = false;
}
liveTrade().catch(() => {});
})();
