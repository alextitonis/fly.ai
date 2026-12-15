/**
 * The Fly Desk (desk.html): reads the desk's flies-only public snapshot (desk_public "site", publish.site_view,
 * written after every bar, readable with the anon key) and draws it. No libraries.
 * ?src=<url> reads a snapshot JSON from elsewhere (local testing).
 */
(function () {
  "use strict";
  const SUPABASE = "https://fixyinamewrjrcybjoua.supabase.co";
  const ANON = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImZpeHlpbmFtZXdyanJjeWJqb3VhIiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODkyNTUyNjMsImV4cCI6MjEwNDgzMTI2M30.-Ri3FIUheo4Tc9TFOUMAfV9OkDUp_0JK_hPvKVnagik";
  const DESK_API = "https://flytrade-desk.fly.dev";
  const REFRESH_MS = 60_000;
  const BAR_MIN = 15;
  const $ = (id) => document.getElementById(id);
  const src = new URLSearchParams(location.search).get("src");

  // ------------------------------------------------------------------ text
  let en = null;
  const pick = (obj, key) => key.split(".").reduce((o, k) => (o == null ? undefined : o[k]), obj);
  function t(key, vars) {
    if (window.flyI18n) return window.flyI18n.t("desk." + key, vars);
    let v = pick(en, key);
    if (v && typeof v === "object") v = vars && vars.count === 1 ? v.one : v.other;
    if (typeof v !== "string") return key;
    return v.replace(/\{(\w+)\}/g, (_, k) => (vars && vars[k] != null ? vars[k] : ""));
  }
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // ------------------------------------------------------------------ numbers
  const lang = () => (window.flyI18n && window.flyI18n.lang) || "en";
  const nf = (d) => new Intl.NumberFormat(lang(), { minimumFractionDigits: d, maximumFractionDigits: d });
  const usd = (x, d = 2) => (x == null || isNaN(x) ? "—" : (x < 0 ? "-$" : "$") + nf(d).format(Math.abs(x)));
  const susd = (x, d = 2) => (x == null || isNaN(x) ? "—" : (x > 0 ? "+" : x < 0 ? "-" : "") + "$" + nf(d).format(Math.abs(x)));
  const pct = (x, d = 2) => (x == null || isNaN(x) ? "—" : (x > 0 ? "+" : x < 0 ? "-" : "") + nf(d).format(Math.abs(x)) + "%");
  const cls = (x) => (x > 0 ? "up" : x < 0 ? "down" : "");
  function qty(x) {
    if (x == null) return "—";
    const a = Math.abs(x);
    const d = a >= 1000 ? 0 : a >= 1 ? 2 : a >= 0.01 ? 4 : 6;
    return new Intl.NumberFormat(lang(), { maximumFractionDigits: d, notation: a >= 1e7 ? "compact" : "standard" }).format(x);
  }
  function price(x) {
    if (x == null) return "—";
    const a = Math.abs(x);
    if (a === 0) return "$0";
    if (a < 0.0001) return "$" + x.toPrecision(3);
    const shown = new Intl.NumberFormat(lang(), { maximumFractionDigits: a >= 100 ? 2 : a >= 1 ? 3 : 6 }).format(x);
    const capped = a < 1 && Math.abs(Number(shown.replace(/,/gu, ""))) >= 1 ? "0.999999" : a >= 1 && a < 100 && Math.abs(Number(shown.replace(/,/gu, ""))) >= 100 ? "99.999" : shown;
    return "$" + (x < 0 && capped !== shown ? "-" + capped : capped);
  }
  function ago(iso) {
    if (!iso) return t("t.never");
    const s = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);
    const r = new Intl.RelativeTimeFormat(lang(), { numeric: "auto", style: "short" });
    if (s < 60) return r.format(-Math.round(s), "second");
    if (s < 3600) return r.format(-Math.round(s / 60), "minute");
    if (s < 86400) return r.format(-Math.round(s / 3600), "hour");
    return r.format(-Math.round(s / 86400), "day");
  }
  const time = (iso) => new Date(iso).toLocaleString(lang(), { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  const hhmm = (iso) => new Date(iso).toLocaleTimeString(lang(), { hour: "2-digit", minute: "2-digit" });

  // ------------------------------------------------------------------ data
  async function fetchBoard() {
    if (src) {
      const r = await fetch(src, { cache: "no-store" });
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }
    // the desk serves its own newest snapshot (flytrade/desk/pubserve.py): no database between the page and the desk
    try {
      const ctl = new AbortController();
      const timer = setTimeout(() => ctl.abort(), 8000);
      const d = await fetch(DESK_API + "/public/site.json", { cache: "no-store", signal: ctl.signal });
      clearTimeout(timer);
      if (d.ok) return d.json();
    } catch (e) { /* the desk is restarting: the stored copy below */ }
    const r = await fetch(`${SUPABASE}/rest/v1/desk_public?key=eq.site&select=value`, {
      headers: { apikey: ANON, Authorization: `Bearer ${ANON}` }, cache: "no-store" });
    if (!r.ok) throw new Error(r.status);
    const rows = await r.json();
    if (!rows.length) throw new Error("no scoreboard");
    return rows[0].value;
  }

  /** The curve as series: {times, pot, books: {fly: [...]}, variants: {name: [...]}}. */
  function series(b) {
    const c = b.curve;
    if (!c || !c.points || !c.points.length) {                 // an older snapshot: the daily pot only
      const s = b.series || [];
      return { times: s.map((d) => d.day + "T23:59:00Z"), pot: s.map((d) => d.pot_usd), books: {}, variants: {} };
    }
    const books = {}, variants = {};
    (c.books || []).forEach((n) => (books[n] = []));
    (c.variants || []).forEach((n) => (variants[n] = []));
    const out = { times: [], pot: [], books, variants };
    for (const [ts, vals, gv] of c.points) {
      let pot = 0;
      (vals || []).forEach((v, i) => { if (books[c.books[i]]) books[c.books[i]].push(v); if (v != null) pot += v; });
      (gv || []).forEach((v, i) => variants[c.variants[i]].push(v));   // live: no test books, so no variant values (2026-10-05)
      out.times.push(ts); out.pot.push(+pot.toFixed(2));
    }
    return out;
  }

  // ------------------------------------------------------------------ chart
  const NS = "http://www.w3.org/2000/svg";
  const el = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  };
  function niceTicks(lo, hi, n) {
    const span = hi - lo || 1;
    const step0 = span / n;
    const mag = Math.pow(10, Math.floor(Math.log10(step0)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n) || 10 * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    return out;
  }

  // "ret": every line as a return on its own starting capital (the books start with different money);
  // "usd": the pot alone, in dollars
  let zoom = "ret";
  function drawChart(host, s, starts) {
    host.innerHTML = "";
    if (!s) return;                                             // no curve yet (it failed to read): nothing to draw
    const W = host.clientWidth, H = host.clientHeight;
    const m = { l: 62, r: 14, t: 10, b: 26 };
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none" }, host);
    const asRet = (vals, st) => vals.map((v) => (v == null || !st ? null : +((100 * (v - st)) / st).toFixed(3)));
    const ret = zoom === "ret";
    // the whole desk thick, each fly thin (in return % only: the flies start with the same money)
    const lines = [{ key: "pot", color: "var(--s-pot)", w: 2.4, label: t("pot.seriesPot"), raw: s.pot, st: starts.pot }]
      .concat(Object.keys(s.books).map((b) => ({ key: b, color: flyColor(b), w: 1.3, label: bookLabel(b), raw: s.books[b], st: starts.books[b] })))
      .filter((l) => l.raw.length && (ret || l.key === "pot"))
      .map((l) => ({ ...l, data: ret ? asRet(l.raw, l.st) : l.raw }));
    const start = ret ? 0 : starts.pot;
    const fmt = (v, d) => (ret ? pct(v, d == null ? 1 : d) : usd(v, d == null ? 0 : d));
    const n = s.times.length;
    if (n < 2) {
      el("text", { x: W / 2, y: H / 2, "text-anchor": "middle", class: "empty" }, svg).textContent = t("pot.none");
      return;
    }
    // where the pot heads at its current pace (2026-11-17, the user: "a projections line too ... future projection
    // according to current stats"): the shown bars' average step carried a third of the span ahead. Same model as the
    // leaderboard's (flytrade/web/src/PnlChart.tsx projectOf). No band and no line while the pace is flat or down (the user:
    // "don't show like minus posibility that's not good for marketing"). Not a promise.
    const proj = (() => {
      const v = lines[0].data, ix = v.map((_, i) => i).filter((i) => v[i] != null);
      if (lines[0].key !== "pot" || ix.length < 6) return null;
      const inc = ix.slice(1).map((i, k) => (v[i] - v[ix[k]]) / (i - ix[k]));
      const drift = inc.reduce((a, b) => a + b, 0) / inc.length;
      if (!(drift > 0)) return null;
      const last = ix[ix.length - 1], steps = Math.max(1, Math.round((n - 1) / 3));
      const mid = v[last] + drift * steps;
      const dt = (Date.parse(s.times[n - 1]) - Date.parse(s.times[0])) / (n - 1);
      return { from: last, steps, mid, at: new Date(Date.parse(s.times[n - 1]) + dt * steps).toISOString() };
    })();
    const all = lines.flatMap((l) => l.data).concat([start], proj ? [proj.mid] : []).filter((v) => v != null);
    let lo = Math.min(...all), hi = Math.max(...all);
    const pad = (hi - lo) * 0.08 || (ret ? 0.5 : Math.max(1, hi * 0.01));
    lo -= pad; hi += pad;
    const nEnd = n - 1 + (proj ? proj.steps : 0);
    const x = (i) => m.l + (i / nEnd) * (W - m.l - m.r);
    const y = (v) => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
    const grid = el("g", { class: "grid" }, svg), axis = el("g", { class: "axis" }, svg);
    for (const v of niceTicks(lo, hi, H < 280 ? 4 : 5)) {
      el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }, grid);
      el("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, axis).textContent = fmt(v, ret ? (hi - lo < 4 ? 1 : 0) : hi - lo < 20 ? 2 : 0);
    }
    const nx = Math.max(2, Math.min(6, Math.floor(W / 150)));
    for (let k = 0; k < nx; k++) {
      const i = Math.round((k / (nx - 1)) * (n - 1));
      const span = Date.parse(s.times[n - 1]) - Date.parse(s.times[0]);
      el("text", { x: x(i), y: H - 6, "text-anchor": k === 0 ? "start" : k === nx - 1 ? "end" : "middle" }, axis)
        .textContent = span < 36 * 3600e3 ? hhmm(s.times[i]) : time(s.times[i]);
    }
    el("line", { x1: m.l, x2: W - m.r, y1: y(start), y2: y(start), stroke: "var(--ink-faint)", "stroke-dasharray": "4 3", "stroke-width": 1 }, svg);
    for (const l of lines.slice().reverse()) {
      let d = "";
      l.data.forEach((v, i) => { if (v != null) d += (d ? "L" : "M") + x(i).toFixed(1) + "," + y(v).toFixed(1); });
      el("path", { d, fill: "none", stroke: l.color, "stroke-width": l.w, "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke" }, svg);
    }
    if (proj) {
      const x0 = x(proj.from), y0 = y(lines[0].data[proj.from]), x1 = x(n - 1 + proj.steps);
      el("line", { x1: x(n - 1), x2: x(n - 1), y1: m.t, y2: H - m.b, stroke: "var(--line-2)", "stroke-width": 1 }, svg);
      el("path", { d: `M${x0},${y0} L${x1},${y(proj.mid)}`, fill: "none", stroke: "var(--s-pot)", "stroke-width": 2, "stroke-dasharray": "6 5", "vector-effect": "non-scaling-stroke" }, svg);
      el("text", { x: x1 - 4, y: Math.max(m.t + 10, y(proj.mid) - 8), "text-anchor": "end", class: "proj-lbl" }, svg)
        .textContent = fmt(proj.mid, ret ? 1 : 0);
    }
    // hover
    const cross = el("line", { y1: m.t, y2: H - m.b, stroke: "var(--line-2)", visibility: "hidden" }, svg);
    const dots = lines.map((l) => el("circle", { r: 3.5, fill: l.color, visibility: "hidden" }, svg));
    const tip = document.createElement("div");
    tip.className = "tip"; tip.hidden = true; host.appendChild(tip);
    const move = (ev) => {
      const r = svg.getBoundingClientRect();
      const px = ((ev.touches ? ev.touches[0].clientX : ev.clientX) - r.left) * (W / r.width);
      const fi = Math.round(((px - m.l) / (W - m.l - m.r)) * nEnd);
      if (proj && fi > n - 1 + proj.steps / 2) {
        cross.setAttribute("visibility", "hidden"); dots.forEach((d) => d.setAttribute("visibility", "hidden"));
        tip.innerHTML = `<div class="t">${esc(t("pot.projBy", { when: time(proj.at) }))}</div>` +
          `<div class="row"><span><i style="background:var(--s-pot)"></i> ${esc(t("pot.seriesTrend"))}</span><b>${esc(fmt(proj.mid, 2))}</b></div>` +
          `<div class="row"><span>${esc(t("pot.projNote"))}</span></div>`;
        tip.hidden = false;
        tip.style.left = Math.max(80, r.width - 90) + "px";
        tip.style.top = Math.max(0, (y(proj.mid) / H) * r.height - 12) + "px";
        return;
      }
      const i = Math.max(0, Math.min(n - 1, fi));
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      lines.forEach((l, k) => {
        const v = l.data[i];
        dots[k].setAttribute("visibility", v == null ? "hidden" : "visible");
        if (v != null) { dots[k].setAttribute("cx", x(i)); dots[k].setAttribute("cy", y(v)); }
      });
      tip.innerHTML = `<div class="t">${esc(time(s.times[i]))}</div>` + lines.map((l) =>
        `<div class="row"><span><i style="background:${l.color}"></i> ${esc(l.label)}</span><b>${ret ? pct(l.data[i]) + " · " : ""}${usd(l.raw[i])}</b></div>`).join("");
      tip.hidden = false;
      const left = (x(i) / W) * r.width;
      tip.style.left = Math.max(80, Math.min(r.width - 80, left)) + "px";
      tip.style.top = Math.max(0, (y(lines[0].data[i] == null ? start : lines[0].data[i]) / H) * r.height - 12) + "px";
    };
    const leave = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dots.forEach((d) => d.setAttribute("visibility", "hidden")); };
    svg.addEventListener("mousemove", move);
    svg.addEventListener("touchmove", move, { passive: true });
    svg.addEventListener("mouseleave", leave);
    svg.addEventListener("touchend", leave);
    $("legend").innerHTML = lines.map((l) => `<li><i style="background:${l.color}"></i>${esc(l.label)}</li>`).join("") +
      `<li><i class="dash"></i>${esc(t("pot.seriesStart"))} ${ret ? "" : usd(start, 0)}</li>` +
      (proj ? `<li title="${esc(t("pot.projNote"))}"><i class="dash proj"></i>${esc(t("pot.seriesTrend"))}</li>` : "");
  }

  function spark(vals, color) {
    const v = vals.filter((x) => x != null);
    if (v.length < 2) return "";
    const W = 110, H = 26, lo = Math.min(...v), hi = Math.max(...v), span = hi - lo || 1;
    let d = "";
    vals.forEach((x, i) => { if (x != null) d += (d ? "L" : "M") + ((i / (vals.length - 1)) * W).toFixed(1) + "," + (H - 2 - ((x - lo) / span) * (H - 4)).toFixed(1); });
    return `<svg class="spark" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path d="${d}" fill="none" stroke="${color}" stroke-width="1.5"/></svg>`;
  }

  // ------------------------------------------------------------------ sections
  const FLY_COLORS = ["var(--f1)", "var(--f2)", "var(--f3)", "var(--f4)", "var(--f5)", "var(--f6)"];
  const flyColor = (name) => {
    if (name === "house") return "var(--ink-dim)";                // the house's own buys, never a fly's
    const n = parseInt(String(name).replace(/\D/g, ""), 10);
    return FLY_COLORS[Number.isFinite(n) ? (n - 1) % FLY_COLORS.length : 0];
  };
  /** The test books shown on the page: the ones in profit, not the brain flies' total or the basket benchmark. */
  const winners = (G) => Object.keys(G).filter((n) => n !== "main" && n !== "basket" && G[n] && G[n].return_pct > 0);
  const bookLabel = (name) => (name === "house" ? t("chains.house")
    : String(name).startsWith("ghost:") ? t("ghosts.label", { name: String(name).slice(6) })
    : String(name).replace(/^fly:/, "Fly #"));
  /** Which chain a token is on: "base:BRETT" is Base, a bare ticker is Robinhood Chain (the desk's home). */
  const CHAIN_NAMES = { robinhood: "Robinhood", base: "Base", bsc: "BNB", solana: "Solana", arbitrum: "Arbitrum",
                        abstract: "Abstract", poly: "Polymarket", azuro: "Azuro" };
  /** readable names the desk sends for Polymarket shares ("question · outcome"), set on each render */
  let LABELS = {};
  const short = (s, n = 46) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
  // a bet with no name yet (it left the list before the desk kept names, 2026-10-15) never shows its long market id
  const nameOf = (sym) => (LABELS[sym] ? short(LABELS[sym]) : /^(azuro|poly):/.test(String(sym)) ? t("chains.sportsBet") : chainOf(sym)[1]);
  const chainOf = (sym) => {
    if (String(sym) === "BNB") return ["bsc", "BNB"];   // the kept BNB (vaults/vbnb.py) is on BNB Chain, unprefixed
    const m = /^([a-z]+):(.+)$/.exec(String(sym));
    return m && CHAIN_NAMES[m[1]] ? [m[1], m[2]] : ["robinhood", String(sym)];
  };
  const chainTag = (c) => `<span class="tag chain ${c}">${esc(CHAIN_NAMES[c])}</span>`;
  const tok = (sym) => {
    const [c] = chainOf(sym);
    return LABELS[sym] ? `<span title="${esc(LABELS[sym])}">${esc(nameOf(sym))}</span>${chainTag(c)}` : `${esc(nameOf(sym))}${chainTag(c)}`;
  };
  const VAR_COLORS = ["var(--s-v1)", "var(--s-v2)", "var(--s-v3)", "var(--s-v4)"];
  const table = (id, head, rows, empty) => {
    $(id).innerHTML = `<thead><tr>${head.map(([h, r]) => `<th${r ? ' class="r"' : ""}>${esc(h)}</th>`).join("")}</tr></thead><tbody>` +
      (rows.length ? rows.join("") : `<tr class="empty"><td colspan="${head.length}">${esc(empty || "—")}</td></tr>`) + "</tbody>";
  };

  let board = null, curve = null, posBook = null;

  /** 24h high, low and change, and the high since the curve begins (the desk's start, until the curve is a week long). */
  function renderStats(s, start) {
    const box = $("stats");
    const n = s.pot.length;
    if (n < 2 || !start) { box.innerHTML = ""; return; }
    const lastT = Date.parse(s.times[n - 1]);
    const ix = s.times.map((ts, i) => i).filter((i) => s.pot[i] != null);
    const day = ix.filter((i) => Date.parse(s.times[i]) >= lastT - 24 * 3600e3);
    const hiOf = (is) => is.reduce((a, i) => (s.pot[i] > s.pot[a] ? i : a), is[0]);
    const loOf = (is) => is.reduce((a, i) => (s.pot[i] < s.pot[a] ? i : a), is[0]);
    const vs = (v) => (100 * (v - start)) / start;
    const cell = (label, v, p, when) =>
      `<div class="st"><span class="k">${esc(label)}</span><b>${usd(v)}</b> <span class="${cls(p)}">${pct(p)}</span>` +
      (when ? `<span class="when">${esc(when)}</span>` : "") + `</div>`;
    const h = hiOf(day), l = loOf(day), ath = hiOf(ix);
    const first = day[0], chg = s.pot[n - 1] - s.pot[first];
    const since = Date.parse(s.times[ix[0]]) <= lastT - 6.9 * 86400e3 ? t("stats.week") : t("stats.sinceStart");
    box.innerHTML =
      cell(t("stats.high24"), s.pot[h], vs(s.pot[h]), hhmm(s.times[h])) +
      cell(t("stats.low24"), s.pot[l], vs(s.pot[l]), hhmm(s.times[l])) +
      `<div class="st"><span class="k">${esc(t("stats.change24"))}</span><b class="${cls(chg)}">${susd(chg)}</b> <span class="${cls(chg)}">${pct(s.pot[first] ? (100 * chg) / s.pot[first] : 0)}</span></div>` +
      athCell(s.pot[ath], s.times[ath], since) + earnCell();
  }
  /** Earn (2026-10-07, the user: "put in the flydesk website ... if something is in lend currently"): the desk's idle
   * cash lent on Robinhood Chain (publish.earn_view): lent now, interest so far, the base rate; nothing until the desk
   * has read the vault once. */
  function earnCell() {
    const e = board && board.earn;
    // Earn off (2026-10-28, the user: the lent USDG used for something more useful): no box while nothing is lent
    if (!e || !(e.lent_usd >= 0.01)) return "";
    const rate = e.rate != null && isFinite(e.rate) ? nf(2).format(100 * e.rate) : null;
    // a day-old cached desk.json has no stats.earn*: the English then, not the key
    const EN = { earn: "In Earn (lent)", earnSub: "earned {earned} so far · ~{rate}% base, variable",
      earnNone: "nothing lent right now · ~{rate}% base", earnPaused: "new lending paused for safety" };
    const say = (k, vars) => { const v = t("stats." + k, vars); return /stats\.earn/.test(v)
      ? EN[k].replace(/\{(\w+)\}/g, (_, n) => (vars && vars[n] != null ? vars[n] : "")) : v; };
    const sub = e.paused ? say("earnPaused") : e.lent_usd >= 0.01 ? say("earnSub", { earned: susd(e.earned_usd || 0), rate: rate || "–" })
      : say("earnNone", { rate: rate || "–" });
    return `<div class="st"><span class="k">${esc(say("earn"))}</span><b>${usd(e.lent_usd || 0)}</b>` +
      `<span class="when">${esc(sub)}</span></div>`;
  }
  /** The all-time high: the desk's best bar ever and what it had earned then, kept by the server (engine.all_time_high)
   * so it outlives the chart's week; before the server has one, the high of the curve on hand. */
  function athCell(curveHi, curveAt, since) {
    const a = board && board.ath, start = board && board.capital_usd;
    if (!a || !a.at || !start) return `<div class="st"><span class="k">${esc(t("stats.ath", { when: since }))}</span><b>${usd(curveHi)}</b> ` +
      `<span class="${cls(curveHi - start)}">${pct((100 * (curveHi - start)) / start)}</span><span class="when">${esc(time(curveAt))}</span></div>`;
    const p = (100 * a.earned_usd) / start;
    return `<div class="st"><span class="k">${esc(t("stats.athAll"))}</span><b class="${cls(a.earned_usd)}">${susd(a.earned_usd)}</b> ` +
      `<span class="${cls(p)}">${pct(p)}</span><span class="when">${esc(usd(a.pot_usd) + " · " + time(a.at))}</span></div>`;
  }
  const starts = () => {
    const books = {};
    board.books.forEach((x) => (books[x.book] = x.start_usd));
    return { pot: board.capital_usd || board.books.reduce((a, x) => a + x.start_usd, 0), books };
  };

  /** 02: all-time records - the history before the resets plus every trade closed since (records.py on the server). */
  function renderRecords(r) {
    const sec = $("records");
    if (!r || !r.best) { sec.hidden = true; return; }
    sec.hidden = false;
    const dur = (h) => (h < 1 ? t("rec.min", { n: Math.max(1, Math.round(h * 60)) }) : t("rec.hours", { n: nf(h < 10 ? 1 : 0).format(h) }));
    const tok = (c) => "$" + String(c.symbol).split(".")[0];
    const card = (label, big, sub) =>
      `<div class="kpi"><span class="k">${esc(label)}</span><b>${big}</b><span class="rec-sub">${esc(sub)}</span></div>`;
    const cards = [card(t("rec.best"), `<span class="up">${pct(r.best.pct)}</span>`,
      `${tok(r.best)} · ${usd(r.best.cost_usd)} → ${usd(r.best.got_usd)} · ${dur(r.best.hours)}`)];
    if (r.biggest) cards.push(card(t("rec.biggest"), `<span class="up">${susd(r.biggest.got_usd - r.biggest.cost_usd)}</span>`,
      `${tok(r.biggest)} · ${usd(r.biggest.cost_usd)} → ${usd(r.biggest.got_usd)}`));
    if (r.fastest_double) cards.push(card(t("rec.fastest"), `<span class="up">${esc(dur(r.fastest_double.hours))}</span>`,
      `${tok(r.fastest_double)} · ${pct(r.fastest_double.pct)}`));
    cards.push(card(t("rec.doubles"), esc(nf(0).format(r.doubles || 0)), t("rec.over50", { n: nf(0).format(r.over50 || 0) })));
    $("rec-cards").innerHTML = cards.join("");
    $("rec-stats").innerHTML = [[t("rec.trades"), nf(0).format(r.trades || 0)], [t("rec.flies"), nf(0).format(r.flies || 0)],
      r.since ? [t("rec.since"), r.since] : null].filter(Boolean)
      .map(([k, v]) => `<div class="st"><span class="k">${esc(k)}</span> <b>${esc(v)}</b></div>`).join("");
  }

  /** 06: the flies on other chains - the same books as above, one wallet across every chain: per chain what each fly
   * holds there and what it is worth, its fills there, and the chain's token list. */
  function renderChains(cs, ghosts) {
    // a test book's rows only while it is in profit (see winners); the flies' own rows always
    const win = new Set(winners(ghosts || {}));
    cs = Object.fromEntries(Object.entries(cs).map(([k, c]) => [k, c && {
      ...c, books: (c.books || []).filter((x) => !String(x.book).startsWith("ghost:") || win.has(String(x.book).slice(6))) }]));
    // Polymarket first: its bets are what people come to this section for (the user 2026-09-29)
    // a chain shows when a fly holds or traded something there (or has bet history); empty rows are not sent
    const keys = Object.keys(cs).filter((k) => cs[k] && ((cs[k].books || []).length || (cs[k].tape || []).length ||
        (cs[k].bets || []).length || (cs[k].settled || []).length))
      .sort((a, b) => (cs[b].bets ? 1 : 0) - (cs[a].bets ? 1 : 0));   // (Polymarket, Azuro's sports bets since 2026-10-12)
    $("chains").hidden = !keys.length;
    const home = Object.values(cs).some((c) => c && c.home_only);   // entry.home_only: the flies buy Robinhood Chain only
    $("chains-note").hidden = !home;
    const head = (cols) => `<thead><tr>${cols.map(([h, r]) => `<th${r ? ' class="r"' : ""}>${esc(h)}</th>`).join("")}</tr></thead>`;
    $("chains-body").innerHTML = keys.map((k) => {
      const c = cs[k];
      if (c.bets) return renderBets(k, c, head);
      const books = c.books.map((x) =>
        `<tr><td class="strong"><span class="swatch" style="background:${flyColor(x.book)}"></span>${esc(bookLabel(x.book))}</td>
         <td class="r strong">${usd(x.value_usd)}</td>
         <td class="r">${nf(0).format(x.trades)}</td>
         <td>${x.holdings.length ? x.holdings.slice(0, 4).map(tok).join(", ") : `<span class="dim">${esc(t("books.cash"))}</span>`}</td></tr>`).join("");
      const tape = (c.tape || []).slice(0, 12).map((r) => {
        const sell = /sell|profit|arb|exercise/.test(r.side);
        return `<tr><td>${esc(time(r.at))}</td><td><span class="swatch" style="background:${flyColor(r.book)}"></span>${esc(bookLabel(r.book))}</td>
          <td class="${sell ? "up" : ""}">${esc(sideName(r.side))}</td><td class="strong">${tok(r.symbol)}</td><td class="r">${usd(r.usd)}</td></tr>`;
      }).join("");
      const pinned = (c.pinned || []).map((p) => esc(chainOf(p)[1])).join(", ");
      const count = c.markets != null ? t("chains.markets", { n: nf(0).format(c.markets) }) : t("chains.tokens", { n: nf(0).format(c.tokens || 0) });
      return `<h3 class="chain-h">${chainTag(k)} ${esc(count)}` +
        (c.bonding ? ` <span class="dim">· ${esc(t("chains.bonding", { n: nf(0).format(c.bonding) }))}</span>` : "") +
        (pinned ? ` <span class="dim">· ${esc(t("chains.pinned", { list: pinned }))}</span>` : "") + `</h3>` +
        `<div class="scroll"><table class="tbl">${head([[t("books.thBook")], [t("chains.thHeld"), 1], [t("books.thTrades"), 1], [t("books.thHolds")]])}<tbody>${books}</tbody></table></div>` +
        `<h3 class="chain-h">${esc(t("chains.fills"))}</h3>` +
        `<div class="scroll"><table class="tbl">${head([[t("tape.thTime")], [t("tape.thBook")], [t("tape.thSide")], [t("tape.thToken")], [t("tape.thUsd"), 1]])}` +
        `<tbody>${tape || `<tr class="empty"><td colspan="5">${esc(t("tape.none"))}</td></tr>`}</tbody></table></div>`;
    }).join("");
  }

  /** Polymarket: the flies' bets on outcomes - a share bought at 44% pays $1 if that outcome happens, $0 if not,
   * and it runs to the result (no reflex sells a bet). Open bets, then the settled ones. */
  function renderBets(k, c, head) {
    const pct = (p) => (p == null ? "—" : `${Math.round(p * 100)}%`);
    const open = (c.bets || []).map((x) => `<tr><td><span class="swatch" style="background:${flyColor(x.book)}"></span>${esc(bookLabel(x.book))}</td>
      <td class="strong">${tok(x.symbol)}</td><td class="r">${usd(x.stake)}</td><td class="r">${pct(x.odds)}</td>
      <td class="r strong">${usd(x.pays)}</td><td class="r">${pct(x.now)}</td></tr>`).join("");
    const done = (c.settled || []).slice(0, 12).map((x) => {
      const won = x.payout >= 1, split = x.payout > 0 && x.payout < 1, back = !!x.refund;   // (a cancelled game: stake back)
      return `<tr><td>${esc(time(x.at))}</td><td><span class="swatch" style="background:${flyColor(x.book)}"></span>${esc(bookLabel(x.book))}</td>
        <td class="strong">${tok(x.symbol)}</td><td class="${won ? "up" : split || back ? "" : "down"}">${esc(t(won ? "chains.bets.won" : back ? "chains.bets.refund" : split ? "chains.bets.split" : "chains.bets.lost"))}</td>
        <td class="r">${usd(x.cost_usd)}</td><td class="r strong">${usd(x.usd)}</td></tr>`;
    }).join("");
    return `<h3 class="chain-h">${chainTag(k)} ${esc(t("chains.markets", { n: nf(0).format(c.markets || 0) }))}` +
      ` <span class="dim">· ${esc(t("chains.bets.note"))}</span></h3>` +
      `<h3 class="chain-h">${esc(t("chains.bets.open"))}</h3>` +
      `<div class="scroll"><table class="tbl">${head([[t("books.thBook")], [t("chains.bets.thBet")], [t("chains.bets.thStake"), 1], [t("chains.bets.thOdds"), 1], [t("chains.bets.thPays"), 1], [t("chains.bets.thNow"), 1]])}` +
      `<tbody>${open || `<tr class="empty"><td colspan="6">${esc(t("chains.bets.none"))}</td></tr>`}</tbody></table></div>` +
      `<h3 class="chain-h">${esc(t("chains.bets.settled"))}</h3>` +
      `<div class="scroll"><table class="tbl">${head([[t("tape.thTime")], [t("books.thBook")], [t("chains.bets.thBet")], [t("chains.bets.thResult")], [t("chains.bets.thStake"), 1], [t("chains.bets.thPaid"), 1]])}` +
      `<tbody>${done || `<tr class="empty"><td colspan="6">${esc(t("chains.bets.noneSettled"))}</td></tr>`}</tbody></table></div>`;
  }

  function render() {
    const b = board;
    const s = curve;
    const start = b.capital_usd;
    // masthead
    const age = (Date.now() - Date.parse(b.updated)) / 60000;
    const state = age < BAR_MIN * 2.5 ? "live" : age < BAR_MIN * 8 ? "stalled" : "offline";
    $("conn").dataset.state = state;
    $("conn-text").textContent = t("chip." + state);
    // the mode the desk runs in (2026-10-05, the terminal look): PAPER / SHADOW / LIVE, from the snapshot itself
    const mp = $("dk-mode");
    if (mp) {
      const mode = ["paper", "shadow", "live"].includes(b.mode) ? b.mode : "paper";
      mp.dataset.mode = mode;
      mp.textContent = t("mode." + mode);
    }
    const u = b.universe || {};
    const f = b.fills || {};
    $("sysline").innerHTML = [
      [t("sys.mode"), b.mode],
      s.times.length ? [t("sys.bars"), s.times.length] : null,
      [t("sys.flies"), b.books.length],
      f.trades != null ? [t("sys.trades"), nf(0).format(f.trades)] : null,
      u.tokens ? [t("sys.tokens"), nf(0).format(u.tokens)] : null,
      [t("sys.updated"), ago(b.updated)],
    ].filter(Boolean).map(([k, v]) => `<span>${esc(k)} <b>${esc(v)}</b></span>`).join("");

    // 01 the pot
    const pnl = b.pot_usd - start;
    // live (2026-10-04): the pool wallet's money is shown with what the desk trades - the total, then the split
    if (b.pool && b.total_usd != null) {
      $("k-pot").innerHTML = `${esc(usd(b.total_usd))} <span class="sub">${esc(t("pot.trading"))} ${esc(usd(b.pot_usd))} · ${esc(t("pot.inPool"))} ${esc(usd(b.pool.usd || 0))}</span>`;
    } else {
      $("k-pot").textContent = usd(b.pot_usd);
    }
    $("k-ret").innerHTML = `<span class="${cls(pnl)}">${susd(pnl)}</span> <span class="sub ${cls(pnl)}">${pct(start ? (100 * pnl) / start : 0)}</span>`;
    const best = b.books.slice().sort((a, c) => c.return_pct - a.return_pct)[0];
    $("k-best").innerHTML = best ? `${esc(bookLabel(best.book))} <span class="${cls(best.return_pct)}">${pct(best.return_pct)}</span>` : "—";
    // the median fly: half the flies did better, half worse (the middle two averaged when the count is even)
    const med = (xs) => { const v = xs.slice().sort((a, c) => a - c), m = v.length >> 1; return v.length ? (v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2) : null; };
    const mv = med(b.books.map((x) => x.value_usd)), mr = med(b.books.map((x) => x.return_pct));
    $("k-median").innerHTML = mv == null ? "—" : `${usd(mv)} <span class="sub ${cls(mr)}">${pct(mr)}</span>`;
    // one fly trades the desk (2026-10-05): "median fly" and "best fly" say nothing then - only the pot and the P&L
    const one = b.books.length <= 1;
    ["k-median", "k-best"].forEach((id) => { const k = $(id) && $(id).closest(".fd-stat"); if (k) k.hidden = one; });
    renderPaid(b);
    renderPayout(b.payout, b.nft);
    syncTabs();
    renderCalc(b);
    renderStats(s, start);
    renderRecords(b.records);
    drawChart($("chart"), s, starts());
    const flyNames = Object.keys(s.books);
    table("curve-tbl", [[t("pot.thTime")], [t("pot.seriesPot"), 1]].concat(flyNames.map((n) => [bookLabel(n), 1])),
      s.times.map((ts, i) => i).reverse().map((i) =>
        `<tr><td>${esc(time(s.times[i]))}</td><td class="r strong">${usd(s.pot[i])}</td>` +
        flyNames.map((n) => `<td class="r">${usd(s.books[n][i])}</td>`).join("") + `</tr>`),
      t("pot.none"));

    // 03 books
    const maxAbs = Math.max(1, ...b.books.map((x) => Math.abs(x.return_pct)));
    table("books-tbl", [[t("books.thBook")], [t("books.thValue"), 1], [t("books.thReturn"), 1], [t("books.thTrades"), 1], [t("books.thHolds")], [t("books.thCurve")]],
      b.books.map((x) => {
        const w = (Math.abs(x.return_pct) / maxAbs) * 50;
        const bar = `<span class="bar"><span style="${x.return_pct >= 0 ? "left:50%" : `left:${50 - w}%`};width:${w}%;background:${x.return_pct >= 0 ? "var(--up)" : "var(--down)"}"></span></span>`;
        const holds = x.holdings.length ? x.holdings.slice(0, 4).map((h) => esc(nameOf(h))).join(", ") + (x.holdings.length > 4 ? " …" : "") : `<span class="dim">${esc(t("books.cash"))}</span>`;
        return `<tr><td class="strong"><span class="swatch" style="background:${flyColor(x.book)}"></span>${esc(bookLabel(x.book))}</td>
          <td class="r strong">${usd(x.value_usd)}</td><td class="r"><span class="${cls(x.return_pct)}">${pct(x.return_pct)}</span>${bar}</td>
          <td class="r">${nf(0).format(x.trades)}</td><td>${holds}</td><td>${spark((s.books[x.book] || []), flyColor(x.book))}</td></tr>`;
      }));

    // test books (ghosts): the same flies and bars with one change each - only the ones in profit (the user
    // 2026-10-02: "show winners"); not "main" (the brain flies) or "basket" (hold-the-basket benchmark)
    const G = b.ghosts || {};
    const gnames = winners(G).sort((x, y) => G[y].return_pct - G[x].return_pct);
    $("ghosts-wrap").hidden = !gnames.length;
    const gname = (n) => n;
    table("ghosts-tbl", [[t("ghosts.thBook")], [t("books.thValue"), 1], [t("books.thReturn"), 1], [t("books.thTrades"), 1], [t("books.thHolds")]],
      gnames.map((n) => {
        const x = G[n], h = x.holdings || [];   // no holdings field (basket, or a desk before 10-02): a dash, not "cash"
        const holds = h.length ? h.slice(0, 4).map(tok).join(", ") + (h.length > 4 ? " …" : "") : `<span class="dim">${esc(x.holdings ? t("books.cash") : "—")}</span>`;
        return `<tr><td class="strong">${esc(gname(n))}</td><td class="r strong">${usd(x.value_usd)}</td>
          <td class="r"><span class="${cls(x.return_pct)}">${pct(x.return_pct)}</span></td>
          <td class="r">${nf(0).format(x.trades || 0)}</td><td>${holds}</td></tr>`;
      }));

    // 04 positions
    const pos = b.positions || {};
    const names = b.books.map((x) => x.book).filter((n) => pos[n]);
    if (!posBook || !pos[posBook]) posBook = names.find((n) => pos[n].count) || names[0];
    $("pos-tabs").innerHTML = names.map((n) =>
      `<button type="button" role="tab" aria-selected="${n === posBook}" data-book="${esc(n)}">${esc(bookLabel(n))} <span class="dim">${pos[n].count}</span></button>`).join("");
    const P = pos[posBook];
    $("pos-cash").innerHTML = P ? `${esc(t("pos.cash"))}: <b>${usd(P.cash_usd)}</b>` : "";
    table("pos-tbl", [[t("pos.thSymbol")], [t("pos.thQty"), 1], [t("pos.thPrice"), 1], [t("pos.thValue"), 1], [t("pos.thPnl"), 1]],
      ((P && P.rows) || []).map((r) =>
        `<tr><td class="strong">${tok(r.symbol)}</td><td class="r">${qty(r.qty)} <span class="dim">@ ${usd(r.cost_usd)}</span></td>
         <td class="r">${price(r.price)}</td><td class="r strong">${usd(r.value_usd)}</td>
         <td class="r"><span class="${cls(r.pnl_pct)}">${pct(r.pnl_pct)}</span></td></tr>`),
      t("pos.empty"));

    // 06 tape
    table("tape-tbl", [[t("tape.thTime")], [t("tape.thBook")], [t("tape.thSide")], [t("tape.thToken")], [t("tape.thUsd"), 1]],
      (b.recent_trades || []).map((r) => {
        const sell = /sell|profit|arb|exercise/.test(r.side);
        return `<tr><td>${esc(time(r.at))}</td><td><span class="swatch" style="background:${flyColor(r.book)}"></span>${esc(bookLabel(r.book))}</td>
          <td class="${sell ? "up" : ""}">${esc(sideName(r.side))}</td><td class="strong">${tok(r.symbol)}</td><td class="r">${usd(r.usd)}</td></tr>`;
      }), t("tape.none"));
    LABELS = b.labels || {};
    renderChains(b.chains || {}, b.ghosts);

    // launches: live = {items, next_at, gap_days} with each launch's numbers (publish.launches_view); paper = a list
    renderLaunches(b.launches);
    renderPerps(b.perps);
  }


  function renderLaunches(raw) {
    const live = raw && !Array.isArray(raw);
    const items = (live ? raw.items : raw) || [];
    // our own pin's gateway first (2026-10-11: ipfs.io answered 429 and $TIPTOE showed no image), ipfs.io if it fails
    const logo = (u) => (u && u.startsWith("ipfs://") ? "https://gateway.pinata.cloud/ipfs/" + u.slice(7) : "");
    const next = live && raw.next_at ? raw.next_at * 1000 - Date.now() : null;
    $("launch-next").textContent = next == null ? "" : next > 0
      ? t("launch.next", { d: Math.max(1, Math.round(next / 86400000)) }) : t("launch.ready");
    $("launch-list").innerHTML = items.length ? items.slice().reverse().map((l) => {
      const pct = l.graduated ? 100 : Math.round(100 * (l.progress || 0));
      const link = l.token ? `https://www.ponsfamily.com/launchpad/${l.token}` : "";
      const name = `<b>$${esc(l.symbol)}</b>${esc(l.name || "")}`;
      const when = ago(new Date(l.at * 1000).toISOString());
      if (!live) return `<li><span class="lc-logo"></span><span class="lc-name">${name}</span>` +
        `<span class="lc-sub">${esc(t("launch.simulated"))} · ${esc(when)}</span></li>`;
      // the token itself (2026-10-10, the user: "show the address & price of the launched token and link to pons"):
      // its address (click copies, ↗ the explorer), its price, a button to trade it on Pons
      const addr = l.token ? `${l.token.slice(0, 6)}…${l.token.slice(-4)}` : "";
      return `<li>` + (logo(l.logo) ? `<img class="lc-logo" src="${esc(logo(l.logo))}" alt="" loading="lazy" onerror="if(!this.dataset.f){this.dataset.f=1;this.src=this.src.replace('gateway.pinata.cloud','ipfs.io')}">` : `<span class="lc-logo"></span>`) +
        `<span class="lc-name">${link ? `<a href="${esc(link)}" target="_blank" rel="noopener">${name} ↗</a>` : name}</span>` +
        `<span class="lc-sub">${esc(when)}${l.swarm ? ` · ${esc(t("launch.voted", { n: l.swarm.wanted, of: l.swarm.of }))}` : ""}</span>` +
        (l.description ? `<span class="lc-desc">${esc(l.description)}</span>` : "") +
        `<span class="lc-bar" title="${esc(l.graduated ? t("launch.graduated") : t("launch.toGrad", { p: pct }))}"><i style="width:${pct}%"></i></span>` +
        `<span class="lc-stats"><span><b>${l.price_usd ? price(l.price_usd) : "—"}</b>${esc(t("launch.price"))}</span>` +
        `<span><b>${l.graduated ? esc(t("launch.graduated")) : pct + "%"}</b>${esc(t("launch.raised", { e: (l.real_eth || 0).toFixed(3) }))}</span>` +
        `<span><b>${usd(l.held_usd)}</b>${esc(t("launch.bag"))}</span>` +
        `<span><b>${usd(l.sold_usd || 0)}</b>${esc(t("launch.sold"))}</span></span>` +
        (l.token ? `<span class="lc-acts"><button type="button" class="lc-addr" data-copy="${esc(l.token)}" title="${esc(t("launch.copy"))}">${esc(addr)}</button>` +
          `<a class="lc-scan" href="https://robinhoodchain.blockscout.com/token/${esc(l.token)}" target="_blank" rel="noopener" title="${esc(t("launch.explorer"))}">↗</a>` +
          `<a class="lc-pons" href="${esc(link)}" target="_blank" rel="noopener">${esc(t("launch.pons"))} ↗</a></span>` : "") +
        `</li>`;
    }).join("") : `<li class="empty">${esc(t("launch.none"))}</li>`;
  }

  // a launch's address: click to copy
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest && ev.target.closest(".lc-addr");
    if (!b) return;
    const was = b.textContent;
    (navigator.clipboard ? navigator.clipboard.writeText(b.dataset.copy) : Promise.reject()).then(
      () => { b.textContent = t("launch.copied"); setTimeout(() => { b.textContent = was; }, 1200); }, () => {});
  });


  // ------------------------------------------------------------------ the fly's eye
  // A replay of one fly's bar (engine.look_of): the tokens in its field of view as cards, the fly flying over them from
  // the quietest move to the loudest, the target and threat senses locking on, then the action that won - with sparks.
  const ACTS = ["turned", "buzzed", "groomed", "backed_up", "jumped"];
  const WON = { buy: "turned", take_profit: "groomed", sell: "backed_up", panic_sell: "jumped" };
  const STEP_MS = 520, LOCK_MS = 900, FLASH_MS = 1700, REST_MS = 2800;
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const eye = { fly: null, idx: -1, t0: 0, raf: 0, auto: true, visible: true, key: "", sparks: [], sparked: "" };
  const cssv = (v) => getComputedStyle(document.body).getPropertyValue(v).trim() || "#7deaff";
  const rgba = (hex, a) => {
    const h = hex.replace("#", "");
    const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  };
  const flyOrder = (a, b) => parseInt(a.replace(/\D/g, ""), 10) - parseInt(b.replace(/\D/g, ""), 10);

  // ?clip=4:81 plays fly #4's bar 81 once and shows nothing else: a clip for marketing/clips.py to record
  const CLIP = new URLSearchParams(location.search).get("clip");
  function looksBy() {
    const by = {}, seen = {};
    (CLIP ? (board.highlights || []).concat(board.looks || []) : board.looks || []).forEach((l) => {   // a highlight
    // carries its outcome, so in a clip it wins over the plain look of the same bar
      const k = l.fly + ":" + l.bar;
      if (seen[k]) return;
      seen[k] = 1;
      (by["fly:" + l.fly] = by["fly:" + l.fly] || []).push(l);
    });
    Object.values(by).forEach((a) => a.sort((x, y) => x.bar - y.bar));
    return by;
  }

  function cardsOf(l) {
    const seen = l.seen || {};
    const must = [l.symbol, l.target && l.target.symbol, l.threat && l.threat.symbol].concat(l.held || []).filter(Boolean);
    const rest = Object.keys(seen).filter((s) => must.indexOf(s) < 0).sort((a, b) => Math.abs(seen[b]) - Math.abs(seen[a]));
    return [...new Set(must.concat(rest))].slice(0, 10).sort((a, b) => a.localeCompare(b))
      .map((s) => ({ sym: s, z: seen[s] == null ? null : seen[s] }));
  }

  function layout(cards, W, H) {
    const n = cards.length;
    const cols = W < 520 ? 2 : n <= 4 ? Math.max(1, n) : n <= 6 ? 3 : n <= 8 ? 4 : 5;
    const rows = Math.ceil(n / cols);
    const pad = Math.max(12, W * 0.03), gap = Math.max(10, W * 0.016);
    const band = Math.max(46, Math.min(22, W / 40) + 30);     // a strip at the top for the decision banner
    const cw = (W - pad * 2 - gap * (cols - 1)) / cols;
    const ch = Math.min((H - band - pad - gap * (rows - 1)) / rows, cw * 0.62);
    const top = band + (H - band - pad - (ch * rows + gap * (rows - 1))) / 2;
    cards.forEach((c, i) => {
      const r = Math.floor(i / cols), k = i % cols, inRow = Math.min(cols, n - r * cols);
      const left = (W - (cw * inRow + gap * (inRow - 1))) / 2;
      Object.assign(c, { x: left + k * (cw + gap), y: top + r * (ch + gap), w: cw, h: ch });
    });
  }

  function script(l, cards) {
    const by = {};
    cards.forEach((c) => (by[c.sym] = c));
    const scan = cards.filter((c) => c.z != null).slice().sort((a, b) => Math.abs(a.z) - Math.abs(b.z));
    const traded = !!l.symbol && l.action !== "hold" && l.action !== "skipped";
    const focus = by[l.symbol] || by[(l.target || {}).symbol] || scan[scan.length - 1] || cards[0];
    const path = scan.filter((c) => c !== focus).concat(focus ? [focus] : []);
    return { path, focus, traded };
  }

  // the cursor is a fly: body, head, two buzzing wings; it faces where it is flying
  function drawFly(ctx, x, y, ang, now, buzz, ink, accent, scale) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(ang);
    ctx.scale(scale, scale);
    const flap = reduced ? 0.5 : 0.5 + 0.5 * Math.sin(now / (buzz ? 18 : 45));
    ctx.fillStyle = rgba(accent, 0.22 + 0.25 * flap);
    ctx.strokeStyle = rgba(accent, 0.7);
    ctx.lineWidth = 1;
    [-1, 1].forEach((side) => {
      ctx.save();
      ctx.rotate(side * (0.35 + 0.55 * flap));
      ctx.beginPath(); ctx.ellipse(-5, side * 7, 9, 4.2, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.restore();
    });
    ctx.fillStyle = "#1a2029"; ctx.strokeStyle = ink; ctx.lineWidth = 1.4;
    ctx.beginPath(); ctx.ellipse(-2, 0, 8, 4.6, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.fillStyle = ink; ctx.beginPath(); ctx.arc(7.5, 0, 3.4, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#ff5b4f";
    ctx.beginPath(); ctx.arc(8.6, -2.1, 1.5, 0, Math.PI * 2); ctx.arc(8.6, 2.1, 1.5, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
  }

  function burst(x, y, color, n) {
    for (let i = 0; i < n; i++) {
      const a = Math.random() * Math.PI * 2, v = 0.06 + Math.random() * 0.22;
      eye.sparks.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 0.05, t0: performance.now(), life: 700 + Math.random() * 700, color });
    }
  }

  function drawEye(now) {
    eye.raf = 0;
    const cv = $("room");
    if (!cv || !board) return;
    const list = looksBy()[eye.fly] || [];
    const l = list[eye.idx];
    const W = cv.clientWidth, H = cv.clientHeight;
    if (!W || !H) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#050609"; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = "rgba(157,171,183,.07)";
    for (let x = 13; x < W; x += 26) for (let y = 13; y < H; y += 26) ctx.fillRect(x, y, 1, 1);
    const MONO = cssv("--mono") || "monospace";
    const accent = cssv("--accent"), amber = cssv("--amber"), down = cssv("--down"), up = cssv("--up"), fly = cssv("--s-fly");
    const ink = cssv("--ink"), dim = cssv("--ink-dim"), line2 = cssv("--line-2");
    if (!l) {
      ctx.fillStyle = cssv("--ink-faint"); ctx.font = "13px " + MONO; ctx.textAlign = "center";
      ctx.fillText(t("eye.none"), W / 2, H / 2);
      renderActs({ acts: [] }, false);
      return;
    }
    const cards = cardsOf(l);
    layout(cards, W, H);
    const sc = script(l, cards);
    const el = reduced ? 1e9 : now - eye.t0;
    const scanEnd = sc.path.length * STEP_MS, flashAt = scanEnd + LOCK_MS;
    const center = (c) => ({ x: c.x + c.w / 2, y: c.y + c.h / 2 });
    const step = Math.max(0, Math.min(sc.path.length - 1, Math.floor(el / STEP_MS)));
    let cur = sc.path.length ? center(sc.path[step]) : { x: W / 2, y: H / 2 }, ang = 0, moving = false;
    if (el < scanEnd && step > 0) {
      const k = Math.min(1, (el - step * STEP_MS) / (STEP_MS * 0.62)), e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      const a = center(sc.path[step - 1]), b = center(sc.path[step]);
      // a little arc, like a fly and not a mouse
      const mx = (a.x + b.x) / 2 - (b.y - a.y) * 0.18, my = (a.y + b.y) / 2 + (b.x - a.x) * 0.18;
      cur = { x: (1 - e) * (1 - e) * a.x + 2 * (1 - e) * e * mx + e * e * b.x, y: (1 - e) * (1 - e) * a.y + 2 * (1 - e) * e * my + e * e * b.y };
      ang = Math.atan2(b.y - a.y, b.x - a.x);
      moving = k < 1;
    } else if (!reduced) {                              // hovering: a small idle wobble
      cur = { x: cur.x + Math.sin(now / 260) * 2.2, y: cur.y + Math.cos(now / 340) * 1.6 };
      ang = Math.sin(now / 900) * 0.25 - Math.PI / 2;
    }
    const visited = new Set(sc.path.slice(0, step + 1).map((c) => c.sym));
    const lockK = reduced ? 1 : Math.max(0, Math.min(1, (el - scanEnd) / 350));
    const tSym = (l.target || {}).symbol, thSym = (l.threat || {}).symbol;
    const fs = Math.max(12, Math.min(20, cards[0] ? cards[0].w * 0.105 : 14)), small = Math.max(10, fs * 0.64);
    cards.forEach((c) => {
      const isT = lockK > 0 && c.sym === tSym && (l.target.amount || 0) > 0;
      const isTh = lockK > 0 && c.sym === thSym && (l.threat.amount || 0) > 0;
      const here = c === sc.path[step] && el < flashAt + FLASH_MS;
      ctx.fillStyle = here ? "#141a24" : visited.has(c.sym) ? "#10141b" : "#0b0e13";
      ctx.fillRect(c.x, c.y, c.w, c.h);
      if (isT || isTh) {                                // a lock-on pulse
        const col = isT ? accent : down, pulse = reduced ? 0 : (Math.sin(now / 160) + 1) / 2;
        ctx.shadowColor = rgba(col, .6); ctx.shadowBlur = 10 + 10 * pulse * lockK;
        ctx.strokeStyle = col; ctx.lineWidth = 2;
        ctx.strokeRect(c.x + .5, c.y + .5, c.w - 1, c.h - 1);
        ctx.shadowBlur = 0;
      } else {
        ctx.strokeStyle = here ? rgba(accent, .5) : line2; ctx.lineWidth = 1;
        ctx.strokeRect(c.x + .5, c.y + .5, c.w - 1, c.h - 1);
      }
      const p = Math.max(9, c.w * 0.06);
      ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
      ctx.font = "700 " + fs + "px " + MONO; ctx.fillStyle = ink;
      ctx.fillText(c.sym.length > 10 ? c.sym.slice(0, 9) + "…" : c.sym, c.x + p, c.y + p + fs * 0.85);
      if ((l.held || []).indexOf(c.sym) >= 0) {
        ctx.font = "600 " + (small - 1) + "px " + MONO;
        const word = t("eye.held").toUpperCase(), tw = ctx.measureText(word).width;
        ctx.strokeStyle = rgba(fly, .9); ctx.lineWidth = 1;
        ctx.strokeRect(c.x + c.w - p - tw - 8 + .5, c.y + p + .5, tw + 8, small + 5);
        ctx.fillStyle = ink; ctx.fillText(word, c.x + c.w - p - tw - 4, c.y + p + small + .5);
      }
      if (c.z != null && visited.has(c.sym)) {
        ctx.font = "500 " + small + "px " + MONO;
        ctx.fillStyle = c.z > 0.05 ? up : c.z < -0.05 ? down : dim;
        ctx.fillText((c.z > 0 ? "▲ +" : c.z < 0 ? "▼ " : "") + c.z.toFixed(2) + "σ", c.x + p, c.y + c.h - p);
        const bw = Math.min(1, Math.abs(c.z) / 4) * (c.w - p * 2);
        ctx.fillStyle = rgba(c.z >= 0 ? up : down, .4);
        ctx.fillRect(c.x + p, c.y + c.h - p - small - 8, bw, 3);
      }
      if (isT || isTh) {
        ctx.font = "700 " + (small - 1) + "px " + MONO; ctx.fillStyle = isT ? accent : down;
        ctx.globalAlpha = lockK;
        ctx.fillText((isT ? "◎ " + t("eye.target") : "⚠ " + t("eye.threat")).toUpperCase(), c.x + p, c.y + p + fs + small + 8);
        ctx.globalAlpha = 1;
      }
    });
    // the flight trail: a dotted path of where it has been
    ctx.setLineDash([2, 5]); ctx.strokeStyle = rgba(fly, .55); ctx.lineWidth = 1.4; ctx.beginPath();
    sc.path.slice(0, step + 1).forEach((c, i) => { const q = center(c); i ? ctx.lineTo(q.x, q.y) : ctx.moveTo(q.x, q.y); });
    if (moving) ctx.lineTo(cur.x, cur.y);
    ctx.stroke(); ctx.setLineDash([]);
    // the eye window
    const ew = cards[0] ? cards[0].w * 1.1 : 120, eh = cards[0] ? cards[0].h * 1.14 : 80;
    const ex = cur.x - ew / 2, ey = cur.y - eh / 2;
    const flashing = el >= flashAt && el < flashAt + FLASH_MS;
    ctx.strokeStyle = flashing ? rgba(amber, .95) : rgba(accent, .45); ctx.lineWidth = 1;
    ctx.strokeRect(ex + .5, ey + .5, ew, eh);
    const kk = Math.min(12, ew * .08); ctx.lineWidth = 2; ctx.beginPath();
    [[ex, ey, 1, 1], [ex + ew, ey, -1, 1], [ex, ey + eh, 1, -1], [ex + ew, ey + eh, -1, -1]].forEach((q) => {
      ctx.moveTo(q[0] + q[2] * kk, q[1]); ctx.lineTo(q[0], q[1]); ctx.lineTo(q[0], q[1] + q[3] * kk); });
    ctx.stroke();
    // the decision: rings, sparks and the word
    if (el >= flashAt) {
      const kf = Math.min(1, (el - flashAt) / FLASH_MS), e = 1 - Math.pow(1 - kf, 2);
      const col = !sc.traded ? dim : l.action === "buy" ? up : amber;
      if (sc.traded && eye.sparked !== eye.key && !reduced) { eye.sparked = eye.key; burst(cur.x, cur.y, col, 34); }
      if (!reduced && kf < 1) {
        ctx.strokeStyle = rgba(col, 1 - kf); ctx.lineWidth = 3 - 2 * kf;
        ctx.beginPath(); ctx.arc(cur.x, cur.y, 12 + 70 * e, 0, Math.PI * 2); ctx.stroke();
        if (sc.traded) { ctx.strokeStyle = rgba(ink, (1 - kf) * .7); ctx.lineWidth = 2;
          ctx.beginPath(); ctx.arc(cur.x, cur.y, 12 + 110 * e, 0, Math.PI * 2); ctx.stroke(); }
      }
      // the decision as a banner above the cards, with a thin lead to the card it is about
      const word = decisionWord(l);
      const pop = reduced ? 1 : Math.min(1, (el - flashAt) / 220);
      const size = Math.max(14, Math.min(22, W / 40)) * (0.75 + 0.25 * pop);
      ctx.font = "800 " + size + "px " + MONO;
      const tw = ctx.measureText(word).width;
      const top = Math.min(...cards.map((q) => q.y));
      const bx = W / 2 - tw / 2, by = Math.max(size + 6, (top - size) / 2 + size - 2);
      if (sc.focus) {
        ctx.strokeStyle = rgba(col, .45); ctx.lineWidth = 1; ctx.setLineDash([3, 4]); ctx.beginPath();
        ctx.moveTo(W / 2, by + 8); ctx.lineTo(cur.x, sc.focus.y); ctx.stroke(); ctx.setLineDash([]);
      }
      ctx.fillStyle = "rgba(5,6,9,.92)"; ctx.fillRect(bx - 12, by - size - 2, tw + 24, size + 12);
      ctx.strokeStyle = rgba(col, .85); ctx.lineWidth = 1.2; ctx.strokeRect(bx - 11.5, by - size - 1.5, tw + 23, size + 11);
      ctx.fillStyle = col; ctx.textAlign = "left"; ctx.fillText(word, bx, by + 2);
    }
    // sparks
    eye.sparks = eye.sparks.filter((sp) => now - sp.t0 < sp.life);
    eye.sparks.forEach((sp) => {
      const dt = now - sp.t0, k = dt / sp.life;
      ctx.fillStyle = rgba(sp.color, 1 - k);
      ctx.fillRect(sp.x + sp.vx * dt, sp.y + sp.vy * dt + 0.00012 * dt * dt, 2.4, 2.4);
    });
    drawFly(ctx, cur.x, cur.y, ang, now, moving, ink, accent, Math.max(1.3, Math.min(2.4, (cards[0] ? cards[0].w : 200) / 110)));
    cv.setAttribute("aria-label", eyeCaption(l));
    renderActs(l, el >= scanEnd);
    const done = el >= flashAt + FLASH_MS && !eye.sparks.length;
    if (CLIP && done) window.__clipDone = true;             // marketing/clips.py stops recording here
    if (eye.visible && !reduced) eye.raf = requestAnimationFrame(drawEye);   // keeps hovering and buzzing
    if (done && eye.auto && !eye.queued) {
      eye.queued = true;
      clearTimeout(eye.next);
      eye.next = setTimeout(() => { eye.queued = false; if (eye.auto) nextFly(); }, REST_MS);
    }
  }

  function sideName(sd) { const k = "tape.side." + sd; const v = t(k); return v === k || v === "desk." + k ? String(sd).replace(/_/g, " ") : v; }
  function decisionWord(l) {
    const side = (a) => sideName(a).toUpperCase();
    if (l.action === "skipped") return t("eye.passed", { what: side(l.wanted || "buy"), sym: l.symbol || "" }).toUpperCase();
    if (!l.symbol || l.action === "hold") return t("eye.hold").toUpperCase();
    return side(l.action) + " " + l.symbol + (l.usd ? " · " + usd(l.usd) : "");
  }
  function eyeCaption(l) {
    const top = (l.acts || []).slice().sort((a, b) => b.z - a.z)[0];
    const lead = bookLabel("fly:" + l.fly) + " · " + time(l.at) + " · ";
    if (!top) return lead + t("eye.capQuiet");
    const what = t("eye.capFired", { act: t("eye.act." + top.key), z: top.z.toFixed(1) });
    if (l.action === "skipped") return lead + what + " — " + t("eye.capSkipped", { why: l.why || "" });
    if (!l.symbol || l.action === "hold") return lead + what + " — " + t("eye.capHeld");
    return lead + what + " → " + sideName(l.action) + " " + l.symbol + (l.usd ? " (" + usd(l.usd) + ")" : "");
  }

  function renderActs(l, show) {
    const z = {};
    (l.acts || []).forEach((a) => (z[a.key] = a.z));
    const won = WON[l.action] || (l.action === "skipped" ? WON[l.wanted] : null);
    const k = eye.key + ":" + show;
    const box = $("acts");
    if (box.dataset.k === k) return;
    box.dataset.k = k;
    box.innerHTML = ACTS.map((key) => {
      const v = z[key];
      const w = show && v != null ? Math.min(100, (v / 8) * 100) : 0;
      return `<div class="act${v != null && show ? " fired" : ""}${show && key === won ? " won" : ""}"><div class="nm"><span>${esc(t("eye.act." + key))}</span><b>${v != null && show ? v.toFixed(1) + "σ" : ""}</b></div><div class="meter"><span style="width:${w}%"></span></div></div>`;
    }).join("");
  }

  function playEye(restart) {
    const by = looksBy();
    if (CLIP && !eye.clipped) {
      const [f, bar] = CLIP.split(":");
      eye.fly = "fly:" + f;
      eye.idx = (by[eye.fly] || []).findIndex((l) => String(l.bar) === bar);
      eye.auto = false;
      eye.clipped = true;
      restart = true;
    }
    const flies = Object.keys(by).sort(flyOrder);
    if (!eye.fly || !by[eye.fly]) eye.fly = flies[0] || null;
    const list = by[eye.fly] || [];
    if (eye.idx < 0 || eye.idx >= list.length) eye.idx = list.length - 1;
    const l = list[eye.idx];
    const key = l ? eye.fly + ":" + l.bar : "";
    $("eye-flies").innerHTML = flies.map((f) =>
      `<button type="button" role="tab" aria-selected="${f === eye.fly}" data-eyefly="${esc(f)}"><span class="swatch" style="background:${flyColor(f)}"></span>${esc(bookLabel(f))}</button>`).join("");
    $("eye-bar").textContent = l ? time(l.at) : "—";
    $("eye-prev").disabled = eye.idx <= 0;
    $("eye-next").disabled = eye.idx >= list.length - 1;
    $("eye-caption").textContent = l ? eyeCaption(l) + (l.outcome ? " · " + t("eye.soldAt", { pct: pct(l.outcome.pnl_pct, 1) }) : "") : "";
    if (restart || key !== eye.key) { eye.key = key; eye.t0 = performance.now(); eye.queued = false; }
    cancelAnimationFrame(eye.raf);
    eye.raf = requestAnimationFrame(drawEye);
  }
  function nextFly() {
    const flies = Object.keys(looksBy()).sort(flyOrder);
    if (!flies.length) return;
    eye.fly = flies[(flies.indexOf(eye.fly) + 1) % flies.length];
    eye.idx = -1;
    playEye(true);
  }
  document.addEventListener("click", (e) => {
    const f = e.target.closest("[data-eyefly]");
    const hit = f || e.target.closest("#eye-prev, #eye-next, #eye-play");
    if (!hit || !board) return;
    eye.auto = hit.id === "eye-play" ? eye.auto : false;
    clearTimeout(eye.next); eye.queued = false;
    if (f) { eye.fly = f.dataset.eyefly; eye.idx = -1; }
    else if (hit.id === "eye-prev") eye.idx = Math.max(0, eye.idx - 1);
    else if (hit.id === "eye-next") eye.idx += 1;
    playEye(true);
  });
  if ("IntersectionObserver" in window) {
    new IntersectionObserver((es) => es.forEach((en) => {
      eye.visible = en.isIntersecting;
      cancelAnimationFrame(eye.raf);
      if (eye.visible && board) eye.raf = requestAnimationFrame(drawEye);
    })).observe(document.getElementById("eye"));
  }

  // ------------------------------------------------------------------ the ticker (the latest fills, scrolling)
  function renderTicker() {
    const box = $("ticker");
    if (!box) return;
    const rows = (board.recent_trades || []).slice(0, 16);
    if (!rows.length) { box.hidden = true; return; }
    const item = (r) => {
      const buy = r.side === "buy";
      return `<span class="tk"><span class="swatch" style="background:${flyColor(r.book)}"></span>${esc(bookLabel(r.book))} <b class="${buy ? "up" : "amber"}">${esc(sideName(r.side))}</b> ${tok(r.symbol)} <span class="dim">${usd(r.usd)}</span></span>`;
    };
    const html = rows.map(item).join("");
    const k = rows.map((r) => r.at + r.symbol).join("|");
    if (box.dataset.k === k) return;
    box.dataset.k = k;
    box.hidden = false;
    box.innerHTML = `<div class="tk-track">${html}${html}</div>`;
  }

  // ------------------------------------------------------------------ the week's payout (publish.payout_preview)
  /** Every activated Trader Fly with what it would get if the week closed now: the profit above the high x the holders'
   *  share, split by rarity weight x the share of the week it was active. Settles Sunday 23:00 UTC. */
  const names = {};                                             // wallet -> nickname (the mine server's profiles)
  let askedNames = "";
  function loadNames(wallets) {
    const want = wallets.filter((w) => !(w in names)).slice(0, 200);
    const key = want.join(",");
    if (!want.length || key === askedNames) return;
    askedNames = key;
    fetch("https://flyai-mine.fly.dev/api/profiles?wallets=" + want.join(","))
      .then((r) => (r.ok ? r.json() : {})).then((got) => {
        want.forEach((w) => { names[w] = (got || {})[w] || (got || {})[w.toLowerCase()] || null; });
        if (board) renderPayout(board.payout, board.nft);
      }).catch(() => {});
  }
  const shortAddr = (a) => (a ? a.slice(0, 6) + "…" + a.slice(-4) : "—");

  function renderPayout(p, nft) {
    const box = $("payout");
    if (!box) return;
    if (!p || !p.flies) { box.hidden = true; return; }
    box.hidden = false;
    // each holder's flies and dollars (2026-10-05, the user: "each holder ... how much they are $ worth")
    const holderOf = {};
    ((nft && nft.flies) || []).forEach((f) => { if (f.holder) holderOf[String(f.id)] = String(f.holder).toLowerCase(); });
    const by = {};
    p.flies.forEach((f) => {
      const h = holderOf[String(f.fly)] || (f.holder ? String(f.holder).toLowerCase() : "?");
      const o = (by[h] = by[h] || { holder: h, flies: [], usd: 0, share: 0, boost: 1, weight: 0 });
      o.flies.push(f.fly);
      o.weight += Number(f.weight) || 0;                  // rarity x generation (a Gen 2 Uncommon is 4.95), summed
      o.usd += f.usd || 0;
      o.share += f.share_pct || 0;
      o.boost = Math.max(o.boost, f.stake_boost || 1);     // one wallet, one stake: the same on each of its flies
    });
    const holders = Object.values(by).sort((a, c) => c.usd - a.usd || c.flies.length - a.flies.length);
    loadNames(holders.map((o) => o.holder).filter((h) => h !== "?"));
    const who = (h) => (h === "?" ? "—" : `<span title="${esc(h)}">${esc(names[h] || shortAddr(h))}</span>`);
    // the stake boost (2026-10-14, the user: "show these % in the flydesk dashboard"): x1 = no stake counted this week
    const boostCell = (b) => (b > 1 ? `<b class="up">×${nf(2).format(b)}</b>` : `<span class="dim">×1</span>`);
    $("pay-holders").innerHTML = `<thead><tr><th>#</th><th>${esc(t("pay.thHolder"))}</th><th class="r">${esc(t("pay.thFlies"))}</th><th class="r">${esc(t("pay.thWeightSum"))}</th><th class="r">${esc(t("pay.thStake"))}</th><th class="r">${esc(t("pay.thShare"))}</th><th class="r">${esc(t("pay.thUsd"))}</th></tr></thead><tbody>` +
      (holders.length ? holders.map((o, i) => `<tr><td>${i + 1}</td><td>${who(o.holder)}</td>` +
        `<td class="r">${o.flies.length}</td><td class="r">×${nf(2).format(o.weight)}</td><td class="r">${boostCell(o.boost)}</td><td class="r">${nf(2).format(o.share)}%</td>` +
        `<td class="r"><b class="${o.usd > 0 ? "up" : ""}">${esc(usd(o.usd))}</b></td></tr>`).join("")
        : `<tr class="empty"><td colspan="7">${esc(t("pay.empty"))}</td></tr>`) + "</tbody>";
    const when = new Date(p.settles_at * 1000);
    const left = Math.max(0, p.settles_at * 1000 - Date.now()), d = Math.floor(left / 86_400_000), h = Math.floor(left / 3_600_000) % 24;
    $("pay-when").textContent = t("pay.when", { date: when.toLocaleString(lang(), { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }), in: d ? `${d}d ${h}h` : `${h}h` });
    $("pay-sum").innerHTML = p.profit_usd > 0
      ? t("pay.sum", { profit: `<b class="up">${esc(usd(p.profit_usd))}</b>`, share: Math.round(p.holders_share * 100), holders: `<b class="up">${esc(usd(p.holders_usd))}</b>`, n: p.active })
      : t("pay.none", { gap: `<b>${esc(usd(p.peak_usd - p.pot_usd))}</b>`, n: p.active });
    // activated Bullas / RUYUIs share it as Common flies (flytrade/desk/partnerflies.py, 2026-10-26)
    const pc = p.partners || {};
    // only the partners with activated NFTs this week are named
    const active = [["bullas", "Bullas"], ["ruyui", "RUYUI"]]   /* Enjoyoors not named here yet (the user 2026-11-10) */.filter(([k]) => pc[k] > 0)
      .map(([k, name]) => t("pay.partnerItem", { n: pc[k], name }));
    if (active.length) $("pay-sum").innerHTML += " " + esc(t("pay.partners", { list: new Intl.ListFormat(lang(), { type: "conjunction" }).format(active) }));
    const nftName = (f) => (f.partner === "ruyui" ? `RUYUI #${f.token}` : f.partner === "enjoyoors" ? `Enjoyoors #${f.token}` : f.partner === "waifus" ? `Waifus #${f.token}` : f.partner === "badbunnz" ? `Bad Bunnz #${f.token}` : f.partner === "t00ns" ? `just t00ns #${f.token}` : f.partner === "lpcg" ? `Lost Pixel City #${f.token}` : f.partner === "bullas"
      ? (f.token >= 1_000_000 ? `Booga Bullas #${f.token - 1_000_000}` : `Bullas #${f.token}`) : `Trader Fly #${f.fly}`);
    const nftHref = (f) => (f.partner === "bullas" || f.partner === "ruyui" || f.partner === "enjoyoors" || f.partner === "waifus" || f.partner === "badbunnz" || f.partner === "t00ns" || f.partner === "lpcg" ? `/traderflies/partner?p=${f.partner}` : `/traderflies/fly?id=${encodeURIComponent(f.fly)}`);
    const nftCell = (f) => (nftHref(f) ? `<a href="${nftHref(f)}">${esc(nftName(f))}</a>` : esc(nftName(f)));
    const rows = p.flies;
    $("pay-tbl").innerHTML = `<thead><tr><th>${esc(t("pay.thFly"))}</th><th>${esc(t("pay.thHolder"))}</th><th class="r">${esc(t("pay.thWeight"))}</th><th class="r">${esc(t("pay.thActive"))}</th><th class="r">${esc(t("pay.thStake"))}</th><th class="r">${esc(t("pay.thShare"))}</th><th class="r">${esc(t("pay.thUsd"))}</th></tr></thead><tbody>` +
      (rows.length ? rows.map((f) => `<tr class="${f.active_now ? "" : "off"}"><td>${nftCell(f)}</td><td>${who(holderOf[String(f.fly)] || (f.holder ? String(f.holder).toLowerCase() : "?"))}</td>` +
        `<td class="r">×${esc(f.weight)}</td><td class="r">${nf(0).format(f.active_pct)}%</td><td class="r">${boostCell(f.stake_boost || 1)}</td><td class="r">${nf(2).format(f.share_pct)}%</td>` +
        `<td class="r"><b class="${f.usd > 0 ? "up" : ""}">${esc(usd(f.usd))}</b></td></tr>`).join("")
        : `<tr class="empty"><td colspan="7">${esc(t("pay.empty"))}</td></tr>`) + "</tbody>";
  }

  // ------------------------------------------------------------------ the Partners pot (2026-11-13)
  /** The page's second view (flytrade/vaults/allpool.py; the user: "separate the partners and flydesk weekly pools",
   *  then "the whole tab should be separate, as it's different trading stuff etc and pot"): one pot for every partner
   *  collection's activated NFTs, paying only what it makes on top of what it started with. #fd-view switches the
   *  page between it and the Fly Desk; /desk#partners opens on it. Read from the mine server while it's shown. */
  const POT_API = "https://flyai-mine.fly.dev/api/partners-pool";
  const POT_EN = { tabDesk: "Fly Desk", tabPartners: "Partners",
    sum: "Started with {funded}. On track to pay {holders} to the holders of {n} activated partner NFTs ({owners} holders) at the end of this week, {date}.",
    starting: "The Partners pot is starting: its numbers show here once it's funded and has run its first bar.",
    thHolder: "Holder", thNfts: "NFTs", thHours: "Hours this week", thUsd: "On track",
    thWeek: "Week", thEnded: "Ended", thProfit: "On top", thPaid: "Paid to holders", thNftsPaid: "NFTs",
    empty: "No activated partner NFTs right now.", none: "No past weeks yet.",
    kValue: "Pot", kExcess: "On top this week", kPaid: "Paid to holders", kNext: "Next payout", kNfts: "Activated NFTs",
    started: "started with {usd}", weeks: "{n} weeks", holdersN: "{n} holders", holdersPart: "{usd} to holders now",
    chart: "The Partners pot", holdings: "What it holds", trades: "Its trades", holders: "This week's holders",
    thToken: "Token", thAmount: "Amount", thPrice: "Price", thValue: "Value", thPnl: "P&L",
    thTime: "Time", thSide: "Side", thWhy: "Why", noHoldings: "Nothing yet.", noTrades: "No trades yet.",
    seriesValue: "Pot", seriesBase: "What it started with",
    scoreTitle: "Partner scorecard", thCommunity: "Community", thLive: "Trading now", thHoldersNow: "Holders", thNew7: "New · 7 days",
    thNew30: "New · 30 days", scoreSince: "counting new ones since {date}", scoreEmpty: "No numbers yet." };
  const potSay = (k, vars) => {
    const v = t("ppot." + k, vars);
    if (!/(^|\.)ppot\./.test(v)) return v;
    return String(POT_EN[k] || k).replace(/\{(\w+)\}/g, (_, x) => (vars && vars[x] != null ? vars[x] : ""));
  };
  let potTimer = 0;
  function showView(name) {
    document.querySelectorAll("#fd-view [data-view]").forEach((b) => {
      b.classList.toggle("on", b.dataset.view === name); b.setAttribute("aria-selected", String(b.dataset.view === name)); });
    if ($("view-desk")) $("view-desk").hidden = name !== "desk";
    if ($("view-partners")) $("view-partners").hidden = name !== "partners";
    try { history.replaceState(null, "", name === "partners" ? "#partners" : location.pathname + location.search); } catch {}
    clearInterval(potTimer);
    if (name === "partners") { loadPot(); potTimer = setInterval(loadPot, 60_000); }
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("#fd-view [data-view]");
    if (b) showView(b.dataset.view);
  });
  const getJson = (u) => fetch(u).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  async function loadPot() {
    const [pot, hold, stats, log] = await Promise.all([getJson(POT_API), getJson(POT_API + "/holders"),
      getJson(POT_API + "/stats"), getJson(POT_API + "/log")]);
    renderPot(pot, hold, stats, log);
    renderScore(await getJson(SCORE_API));
  }
  // the partner scorecard (2026-11-17, mine /api/activations/scorecard): each partner (Trader Flies left out since 11-27)
  const SCORE_API = "https://flyai-mine.fly.dev/api/activations/scorecard";
  function renderScore(sc) {
    const el = $("pp-score");
    if (!el) return;
    // partners only (2026-11-27, the user: "partners desk shows trader flies"): the Trader Flies row is the Fly Desk's
    const books = ((sc && sc.books) || []).filter((b) => b.book !== "fly");
    const n = (x) => esc(nf(0).format(x || 0));
    const plus = (x) => (x > 0 ? `<b class="up">+${n(x)}</b>` : `<span class="dim">0</span>`);
    el.innerHTML = `<thead><tr><th>${esc(potSay("thCommunity"))}</th><th class="r">${esc(potSay("thLive"))}</th><th class="r">${esc(potSay("thHoldersNow"))}</th>` +
      `<th class="r">${esc(potSay("thNew7"))}</th><th class="r">${esc(potSay("thNew30"))}</th></tr></thead><tbody>` +
      (books.length ? books.map((b) => `<tr><td class="strong">${esc(b.name)}</td><td class="r">${n(b.live)}</td><td class="r">${n(b.holders)}</td>` +
        `<td class="r">${plus(b.new_7d)}</td><td class="r">${plus(b.new_30d)}</td></tr>`).join("")
        : `<tr class="empty"><td colspan="5">${esc(potSay("scoreEmpty"))}</td></tr>`) + "</tbody>";
    const since = $("pp-score-since");
    if (since) since.textContent = sc && sc.since ? potSay("scoreSince", { date: new Date(sc.since).toLocaleDateString(lang(), { day: "numeric", month: "short" }) }) : "";
  }
  const potPrice = (n) => (n == null ? "—" : n >= 1 ? usd(n) : "$" + Number(n).toPrecision(3));
  const potPct = (x) => (x > 0 ? "+" : "") + nf(2).format(x) + "%";
  function potChart(curve) {
    const pts = (curve || []).filter((p) => p && p.value > 0);
    if (pts.length < 2) return "";
    const W = 600, H = 160, xs = pts.map((p) => p.t), ys = pts.flatMap((p) => [p.value, p.baseline]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys), dy = y1 - y0 || 1;
    const X = (t_) => ((t_ - x0) / (x1 - x0 || 1)) * W, Y = (v) => H - 6 - ((v - y0) / dy) * (H - 12);
    const line = (k) => pts.map((p, i) => `${i ? "L" : "M"}${X(p.t).toFixed(1)},${Y(p[k]).toFixed(1)}`).join(" ");
    return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(potSay("chart"))}">` +
      `<path d="${line("baseline")}" fill="none" stroke="currentColor" stroke-opacity=".35" stroke-dasharray="4 4" stroke-width="1.5"/>` +
      `<path d="${line("value")}" fill="none" stroke="var(--accent)" stroke-width="2"/></svg>`;
  }
  function renderPot(p, hold, stats, log) {
    if (!$("pot-sum")) return;
    const ready = p && !p.starting && p.epoch && (p.funded || {}).usdg > 0;
    const set = (id, v) => { if ($(id)) $(id).innerHTML = v; };
    if (!ready) {
      $("pot-sum").textContent = potSay("starting");
      ["pp-value", "pp-excess", "pp-paid", "pp-next", "pp-nfts"].forEach((id) => set(id, "—"));
      ["pp-value-sub", "pp-excess-sub", "pp-paid-sub", "pp-next-sub", "pp-nfts-sub"].forEach((id) => set(id, ""));
      ["pp-chart", "pp-holdings", "pp-trades", "pot-holders", "pot-epochs"].forEach((id) => set(id, ""));
      if (p && p.wallet) set("pp-wallet", esc(shortAddr(p.wallet)));
      return;
    }
    const e = p.epoch, fund = p.funded || {};
    const funded = [fund.usdg ? usd(fund.usdg) + " USDG" : "", fund.flyai ? nf(0).format(fund.flyai) + " $FLYAI" : ""].filter(Boolean).join(" + ");
    const left = Math.max(0, e.ends * 1000 - Date.now()), d = Math.floor(left / 86_400_000), h = Math.floor(left / 3_600_000) % 24;
    const when = new Date(e.ends * 1000).toLocaleString(lang(), { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    const eps = p.epochs || [];
    const paid = eps.reduce((a, x) => a + (x.holders_usd || 0), 0);
    set("pp-value", esc(usd(p.value))); set("pp-value-sub", esc(potSay("started", { usd: usd(p.baseline) })));
    set("pp-excess", `<span class="${p.excess > 0 ? "up" : ""}">${esc(susd(Math.max(0, p.excess)))}</span>`);
    set("pp-excess-sub", esc(potSay("holdersPart", { usd: usd(e.holders_part_now || 0) })));
    set("pp-paid", eps.length ? esc(usd(paid)) : "—"); set("pp-paid-sub", eps.length ? esc(potSay("weeks", { n: eps.length })) : "");
    set("pp-next", d ? `${d}d ${h}h` : `${h}h`); set("pp-next-sub", esc(when));
    set("pp-nfts", nf(0).format(e.qualified_tokens || 0));
    // each collection's activated count (allpool.py "activated", 2026-11-13, the user: "show how many activated")
    const byCol = Object.entries(p.activated || {}).map(([k, n]) => `${(p.partners || {})[k] || k} ${nf(0).format(n)}`).join(" · ");
    set("pp-nfts-sub", esc(potSay("holdersN", { n: e.qualified_owners || 0 }) + (byCol ? " · " + byCol : "")));
    $("pot-sum").innerHTML = potSay("sum", { funded: esc(funded), holders: `<b class="up">${esc(usd(e.holders_part_now || 0))}</b>`,
      n: e.qualified_tokens || 0, owners: e.qualified_owners || 0, date: esc(when) });
    set("pp-wallet", p.wallet ? `<a href="https://robinhoodchain.blockscout.com/address/${esc(p.wallet)}" target="_blank" rel="noopener">${esc(shortAddr(p.wallet))}</a>` : "");
    set("pp-chart", potChart(p.curve));
    // what it holds (vpublish's wallet rows: symbol, qty, price, value, pnl_pct)
    const rowsH = ((stats && stats.wallet) || []).filter((r) => (r.value || 0) >= 0.01).sort((a, c) => (c.value || 0) - (a.value || 0));
    set("pp-holdings", `<thead><tr><th>${esc(potSay("thToken"))}</th><th class="r">${esc(potSay("thAmount"))}</th><th class="r">${esc(potSay("thPrice"))}</th><th class="r">${esc(potSay("thValue"))}</th><th class="r">${esc(potSay("thPnl"))}</th></tr></thead><tbody>` +
      (rowsH.length ? rowsH.map((r) => `<tr><td class="strong">${esc(r.label || nameOf(r.symbol))}${chainTag(chainOf(r.symbol)[0])}</td><td class="r mono">${esc(nf(r.qty >= 1000 ? 0 : 4).format(r.qty || 0))}</td>` +
        `<td class="r">${esc(potPrice(r.price))}</td><td class="r">${esc(usd(r.value))}</td>` +
        `<td class="r">${r.pnl_pct == null ? "—" : `<span class="${r.pnl_pct >= 0 ? "up" : "down"}">${esc(potPct(r.pnl_pct))}</span>`}</td></tr>`).join("")
        : `<tr class="empty"><td colspan="5">${esc(potSay("noHoldings"))}</td></tr>`) + "</tbody>");
    // its trades (vaults.walletLog): filled ones, newest first
    const tr = ((log && log.rows) || []).filter((r) => r.type === "trade" && r.status === "filled").slice(0, 40);
    const tm = (ms) => new Date(ms).toLocaleString(lang(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    set("pp-trades", `<thead><tr><th>${esc(potSay("thTime"))}</th><th>${esc(potSay("thSide"))}</th><th>${esc(potSay("thToken"))}</th><th class="r">${esc(potSay("thValue"))}</th><th>${esc(potSay("thWhy"))}</th></tr></thead><tbody>` +
      (tr.length ? tr.map((r) => `<tr><td>${esc(tm(r.at))}</td><td class="${r.side === "buy" ? "up" : "down"}">${esc(r.side)}</td>` +
        `<td class="strong">${esc(nameOf(r.symbol))}${chainTag(chainOf(r.symbol)[0])}</td><td class="r">${esc(usd(r.usd))}</td><td class="dim">${esc(r.why || "")}</td></tr>`).join("")
        : `<tr class="empty"><td colspan="5">${esc(potSay("noTrades"))}</td></tr>`) + "</tbody>");
    // this week's holders: everyone qualifying now (hours are added once an hour), with what they're on track for
    const rows = Object.entries((hold && hold.holders) || {}).map(([w, x]) => ({ w, n: (x.tokens || []).length, hours: x.epoch_hours || 0,
      usd: x.epoch_est_usd || 0, ok: !!x.qualifies }))
      // only holders still in (2026-11-27, the user: "shows ... the ones that got withdrawn"): no NFT counted now, not listed
      .filter((r) => r.ok && r.n > 0).sort((a, c) => c.usd - a.usd || c.hours - a.hours || c.n - a.n).slice(0, 200);
    loadNames(rows.map((r) => r.w));
    const who = (h_) => `<span title="${esc(h_)}">${esc(names[h_] || shortAddr(h_))}</span>`;
    set("pot-holders", `<thead><tr><th>#</th><th>${esc(potSay("thHolder"))}</th><th class="r">${esc(potSay("thNfts"))}</th><th class="r">${esc(potSay("thHours"))}</th><th class="r">${esc(potSay("thUsd"))}</th></tr></thead><tbody>` +
      (rows.length ? rows.map((r, i) => `<tr><td>${i + 1}</td><td>${who(r.w)}</td><td class="r">${r.n}</td><td class="r">${nf(0).format(r.hours)}</td>` +
        `<td class="r"><b class="${r.usd > 0 ? "up" : ""}">${esc(usd(r.usd))}</b></td></tr>`).join("")
        : `<tr class="empty"><td colspan="5">${esc(potSay("empty"))}</td></tr>`) + "</tbody>");
    set("pot-epochs", `<thead><tr><th>${esc(potSay("thWeek"))}</th><th>${esc(potSay("thEnded"))}</th><th class="r">${esc(potSay("thProfit"))}</th><th class="r">${esc(potSay("thPaid"))}</th><th class="r">${esc(potSay("thNftsPaid"))}</th></tr></thead><tbody>` +
      (eps.length ? eps.map((x) => `<tr><td>${x.epoch}</td><td>${esc(new Date(x.end * 1000).toLocaleDateString(lang()))}</td>` +
        `<td class="r">${esc(usd(Math.max(0, x.excess || 0)))}</td><td class="r"><b class="${x.holders_usd > 0 ? "up" : ""}">${esc(usd(x.holders_usd || 0))}</b></td><td class="r">${x.tokens || 0}</td></tr>`).join("")
        : `<tr class="empty"><td colspan="5">${esc(potSay("none"))}</td></tr>`) + "</tbody>");
  }
  if (location.hash === "#partners") showView("partners");

  // ------------------------------------------------------------------ paid so far + the next payout (2026-10-29)
  /** The header's last two numbers: every paid week's holders' dollars (publish.site_view epochs) and how long until
   *  Sunday's settlement, with what this week is on track to pay. */
  function renderPaid(b) {
    const paid = (b.epochs || []).filter((e) => e.holders_usd > 0);
    $("k-paid").textContent = paid.length ? usd(paid.reduce((a, e) => a + e.holders_usd, 0), 0) : "—";
    $("k-paid-sub").textContent = paid.length ? t("fd.weeks", { n: paid.length }) : "";
    const p = b.payout;
    if (!p || !p.settles_at) { $("k-next").textContent = "—"; $("k-next-sub").textContent = ""; return; }
    const left = Math.max(0, p.settles_at * 1000 - Date.now()), d = Math.floor(left / 86_400_000), h = Math.floor(left / 3_600_000) % 24;
    $("k-next").textContent = d ? `${d}d ${h}h` : `${h}h`;
    $("k-next-sub").innerHTML = p.holders_usd > 0
      ? esc(t("fd.onTrack", { usd: usd(p.holders_usd, 0) })) : esc(t("fd.belowHigh"));
  }

  /** The perps trial (2026-11-03, engine.house_perps_step): longs and shorts on Lighter from the house wallet, its own
   * ring-fenced money (not in the pot): what's in it, the P&L, the positions and its trades. Hidden when there's none. */
  function renderPerps(p) {
    if (!p || !$("perps-tbl")) return;
    // a cached desk.json from before 11-03 has no desk.perps strings: the English then, not the key
    const EN = { sum: "{value} in the trial · {profit} since it started with {principal}", markets: { crypto: "BTC / ETH",
      stocks: "Stocks", both: "BTC / ETH and stocks" }, regime: { on: "market mood: risk-on", off: "market mood: risk-off" },
      note: "Its own money on Lighter, not part of the pot or the payouts. 1x, longs and shorts by each market's trend.",
      home: "{usd} on its way back to the house wallet.", off: "switched off", none: "No positions right now.",
      thMarket: "Market", thSide: "Side", thSize: "Size", thEntry: "Entry", thMark: "Now", thPnl: "P&L", thFunding: "Funding",
      long: "long", short: "short", thTime: "Time", thWhy: "Why" };
    const say = (k, vars) => { const v = t("perps." + k, vars); if (!/(^|\.)perps\./.test(v)) return v;
      const e = pick(EN, k); return typeof e === "string" ? e.replace(/\{(\w+)\}/g, (_, x) => (vars && vars[x] != null ? vars[x] : "")) : k; };
    $("perps-sum").innerHTML = esc(say("sum", { value: usd(p.value), profit: susd(p.profit), principal: usd(p.principal) })) +
      ` · <b>${esc(say("markets." + p.markets))}</b>` + (p.regime ? ` · ${esc(say("regime." + (p.regime === "risk_off" ? "off" : "on")))}` : "") +
      (p.on ? "" : ` · ${esc(say("off"))}`);
    $("perps-note").textContent = p.out ? say("home", { usd: usd(p.out.usd) }) : say("note");
    table("perps-tbl", [[say("thMarket")], [say("thSide")], [say("thSize"), 1], [say("thEntry"), 1], [say("thMark"), 1], [say("thPnl"), 1], [say("thFunding"), 1]],
      (p.positions || []).map((r) => `<tr><td class="strong">${esc(r.symbol)}</td><td class="${r.side === "long" ? "up" : "down"}">${esc(say(r.side))}</td>
        <td class="r">${usd(r.size_usd)}</td><td class="r">${price(r.entry)}</td><td class="r">${price(r.mark)}</td>
        <td class="r"><span class="${cls(r.upnl)}">${susd(r.upnl)} (${pct(r.pnl_pct)})</span></td><td class="r">${susd(-(r.funding || 0))}</td></tr>`),
      say("none"));
    table("perps-tape", [[say("thTime")], [say("thSide")], [say("thMarket")], [say("thSize"), 1], [say("thPnl"), 1], [say("thWhy")]],
      (p.recent || []).slice(0, 30).map((r) => `<tr><td>${esc(time(new Date(r.at * 1000).toISOString()))}</td>
        <td class="${/^(long|close short)$/.test(r.side) ? "up" : "down"}">${esc(r.side)}</td><td class="strong">${esc(r.symbol)}</td>
        <td class="r">${usd(r.usd)}</td><td class="r">${r.pnl_pct == null ? "" : `<span class="${cls(r.pnl_pct)}">${pct(r.pnl_pct)}</span>`}</td>
        <td class="dim">${esc(r.why || "")}</td></tr>`), "—");
  }

  // the tables, one at a time (desk.html #fd-tabs): a tab shows its pane with .fd-off; the payout tab goes with the
  // payout section (renderPayout hides it when there's nothing to show)
  let pane = "positions";
  function showPane(name) {
    pane = name;
    document.querySelectorAll("#fd-tabs [data-pane]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.pane === name)));
    document.querySelectorAll("#fd-tables .fd-pane").forEach((s) => s.classList.toggle("fd-off", s.id !== name));
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("#fd-tabs [data-pane]");
    if (b) showPane(b.dataset.pane);
  });
  function syncTabs() {
    const perpTab = document.querySelector('#fd-tabs [data-pane="perps"]');
    if (perpTab) perpTab.hidden = !(board && board.perps);
    if (perpTab && perpTab.hidden && pane === "perps") showPane("positions");
    const payTab = document.querySelector('#fd-tabs [data-pane="payout"]');
    if (payTab) payTab.hidden = !!($("payout") && $("payout").hidden);
    if (payTab && payTab.hidden && pane === "payout") showPane("positions");
  }

  // ------------------------------------------------------------------ what would I earn? (2026-10-29)
  /** A fly's week from the paid weeks: what a full-week weight-1 fly earned (publish.per_weight_usd, before stake
   *  boosts) x its rarity x its stake boost, scaled back by this week's average boost the way settle.py scales the
   *  boosts back to the same total. With no paid week recorded yet: this week so far. An estimate, said so. */
  const calc = { rarity: 0, gen: 0, stake: 0 };
  const GENS = [1, 2.2, 3.3, 4.4];   // what a bred fly's generation multiplies (flytrade/desk/generations.py)
  const STAKES = [0, 2e6, 5e6, 10e6];
  function stakeMult(flyai, st) {
    const unit = Number(st.stake_unit_flyai) || 2e6, cap = Number(st.stake_cap) || 2;
    if (!(flyai > 0)) return 1;
    let m = Math.min(cap, 1 + flyai / unit);
    (st.stake_tiers || [[5e6, 3], [10e6, 4]]).forEach(([least, mult]) => { if (flyai >= least) m = Math.max(m, mult); });
    return m;
  }
  function renderCalc(b) {
    const box = $("pay-calc"), p = b.payout;
    if (!box || !p || !p.flies) { if (box) box.hidden = true; return; }
    box.hidden = false;
    const st = b.stake || {};
    const weights = ((b.nft && b.nft.terms && b.nft.terms.rarity_weights) || [1, 1.5, 2, 3]).map(Number);
    const names = ["Common", "Uncommon", "Rare", "Legendary"];
    const seg = (id, items, on) => {
      $(id).innerHTML = items.map((txt, i) => `<button type="button" data-i="${i}" class="${i === on ? "on" : ""}">${esc(txt)}</button>`).join("");
    };
    seg("calc-rarity", names.map((n, i) => `${n} ×${weights[i]}`), calc.rarity);
    seg("calc-gen", GENS.map((g, i) => `${i === 3 ? "3+" : i} (×${g})`), calc.gen);
    const compact = new Intl.NumberFormat(lang(), { notation: "compact" });
    seg("calc-stake", STAKES.map((s) => `${compact.format(s)} (×${nf(0).format(stakeMult(s, st))})`), calc.stake);
    const w = (weights[calc.rarity] || 1) * GENS[calc.gen], m = stakeMult(STAKES[calc.stake], st);
    const flies = p.flies.filter((f) => f.active_pct > 0);
    const base = flies.reduce((a, f) => a + f.weight * f.active_pct / 100, 0);
    const boosted = flies.reduce((a, f) => a + f.weight * f.active_pct / 100 * (f.stake_boost || 1), 0);
    const avg = base > 0 && boosted > 0 ? boosted / base : 1;
    const paid = (b.epochs || []).filter((e) => e.per_weight_usd > 0).slice(-4);
    let weeks, basis;
    if (paid.length) {
      weeks = paid.map((e) => e.per_weight_usd * w * m / avg);
      basis = t("pay.calc.basisWeeks", { n: paid.length, list: weeks.map((v) => usd(v)).join(", ") });
    } else if (p.holders_usd > 0 && boosted > 0) {
      weeks = [p.holders_usd / boosted * w * m];
      basis = t("pay.calc.basisNow");
    }
    $("calc-out").innerHTML = weeks
      ? `<b class="up">${esc(t("pay.calc.result", { usd: usd(weeks.reduce((a, v) => a + v, 0) / weeks.length) }))}</b> <span class="dim">${esc(basis)}</span>`
      : esc(t("pay.calc.none"));
    $("calc-note").textContent = t("pay.calc.note", { hold: qty(Number(st.hold_flyai) || 200000) });
  }
  document.addEventListener("click", (e) => {
    const r = e.target.closest("#calc-rarity [data-i]"), s = e.target.closest("#calc-stake [data-i]"), g = e.target.closest("#calc-gen [data-i]");
    if (!r && !s && !g) return;
    if (r) calc.rarity = Number(r.dataset.i);
    if (g) calc.gen = Number(g.dataset.i);
    if (s) calc.stake = Number(s.dataset.i);
    if (board) renderCalc(board);
  });

  // the clock in the top bar (local time, like /terminal's)
  const clock = $("dk-clock");
  if (clock) {
    const two = (n) => String(n).padStart(2, "0");
    const run = () => { const d = new Date(); clock.textContent = `${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}`; };
    run();
    setInterval(run, 1000);
  }

  // ------------------------------------------------------------------ loop
  async function tick() {
    try {
      board = await fetchBoard();
      curve = series(board);
      $("err").hidden = true;
      render();
      renderTicker();
      window.dispatchEvent(new CustomEvent("desk-board", { detail: board }));   // the chat's "in view" chips (deskchat.js)
      playEye(false);
    } catch (e) {
      $("err").hidden = false;
      $("conn").dataset.state = "offline";
      $("conn-text").textContent = t("chip.offline");
    }
  }

  document.addEventListener("click", (e) => {
    const z = e.target.closest("[data-zoom]");
    if (z) {
      zoom = z.dataset.zoom;
      document.querySelectorAll("[data-zoom]").forEach((b) => b.classList.toggle("on", b === z));
      if (board) drawChart($("chart"), curve, starts());
    }
    const tab = e.target.closest("#pos-tabs [data-book]");
    if (tab) { posBook = tab.dataset.book; render(); }
  });
  let rz;
  window.addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => { if (board) { drawChart($("chart"), curve, starts()); eye.sparks = []; } }, 120); });

  function clipLayout() {
    // everything but the fly's eye goes: the section, then each ancestor's other children
    // (the terminal layout keeps the eye in a hidden .dkt-off block, so each ancestor is shown again too)
    let el = $("eye");
    while (el && el.parentElement) {
      [...el.parentElement.children].forEach((c) => { if (c !== el && c.tagName !== "SCRIPT") c.style.display = "none"; });
      el.hidden = false;
      el = el.parentElement;
    }
    document.body.classList.add("clip");
  }

  async function start() {
    if (CLIP) clipLayout();
    if (!window.flyI18n) {
      try { en = await (await fetch("assets/i18n/en/desk.json")).json(); } catch { en = {}; }
    }
    // the whole market's mood over the desk (marketbar.js, 2026-10-06): a red day reads as the market's, not the flies'
    if (window.flyMarketBar) window.flyMarketBar.mount(document.getElementById("market-bar"), (k) => t("market." + k));
    await tick();
    setInterval(tick, REFRESH_MS);
  }
  if (window.flyI18n) start();
  else {
    let started = false;
    const go = () => { if (!started) { started = true; start(); } };
    window.addEventListener("i18n:ready", go, { once: true });
    setTimeout(go, 2500);
  }
})();
