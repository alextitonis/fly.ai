/** docs/explorer.html (2026-12-14): every trade the Trader Flies and outside ERC-8004 agents signed into their daily
 *  logs, with the validators' verdict and the day's anchor on Robinhood Chain (mine/src/validators.ts explorer), and
 *  a Days tab with each day's tasks, root, anchor tx and validator signatures (explorerDays). Read-only. */
import { t, locale } from "./i18n/i18n.js";

const NAV = window.flyNav;
const API = /^(localhost|127\.0\.0\.1)$/.test(location.hostname) && new URLSearchParams(location.search).get("api") || NAV?.MINE_API || "https://flyai-mine.fly.dev";
const RH = "https://robinhoodchain.blockscout.com";
// where a line's transaction can be opened: by the chain its 10-field line names, else any EVM hash on Blockscan
const EXPLORERS = { 4663: RH, 8453: "https://basescan.org", 56: "https://bscscan.com", 42161: "https://arbiscan.io", 1: "https://etherscan.io" };
if (!window.flyI18n) await new Promise((r) => { addEventListener("i18n:ready", r, { once: true }); setTimeout(r, 3000); });

const $ = (id) => document.getElementById(id);
const el = (tag, attrs, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "on") for (const [ev, fn] of Object.entries(v)) e.addEventListener(ev, fn);
    else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false));
  return e;
};
const short = (h, a = 6, b = 4) => h && h.length > a + b + 3 ? `${h.slice(0, a)}…${b ? h.slice(-b) : ""}` : h || "";
const link = (href, text, cls) => el("a", { href, target: "_blank", rel: "noopener", class: cls }, text);
const num = (v, max = 2) => { const n = Number(v); return Number.isFinite(n) ? n.toLocaleString(locale(), { maximumFractionDigits: max }) : v || ""; };
const when = (iso) => { const d = new Date(iso); return isNaN(d) ? iso : d.toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" }); };

function txCell(r) {
  const h = r.tx || "";
  if (!/^0x[0-9a-fA-F]{64}$/.test(h)) return el("span", { class: "ex-muted mono", title: h }, short(h, 14, 0) || "–");
  const id = r.chain && /^eip155:(\d+)$/.exec(r.chain)?.[1];
  const base = id && EXPLORERS[id];
  return link(base ? `${base}/tx/${h}` : `https://blockscan.com/tx/${h}`, short(h, 8, 6), "mono");
}
function statusPill(r) {
  const s = r.status ?? "none";
  return el("span", { class: `ex-pill ${s}`, title: r.reason || "" }, t(`explorer.status.${s}`));
}
function anchorCell(a) {
  if (!a) return el("span", { class: "ex-muted" }, "–");
  return a.tx ? link(`${RH}/tx/${a.tx}`, `✓ ${short(a.tx, 6, 4)}`, "mono") : el("span", { class: "ex-muted" }, t("explorer.status.anchoredBy"));
}
function agentCell(r) {
  const label = t(r.kind === "fly" ? "explorer.agent.fly" : "explorer.agent.agent", { n: r.subject });
  const page = r.kind === "fly" ? el("a", { href: `/traderflies/fly?id=${r.subject}` }, label) : el("span", {}, label);
  const only = el("button", { type: "button", class: "ex-only", title: t("explorer.filterBy"), "aria-label": t("explorer.filterBy"),
    on: { click: () => { $("ex-kind").value = r.kind; $("ex-subject").value = String(r.subject); reload(); } } }, "⌕");
  return el("span", { class: "ex-agent" }, page, only);
}

// ---- transactions ----
let next = null, loading = false, reloadPending = false;
const query = () => {
  const p = new URLSearchParams();
  const kind = $("ex-kind").value, subject = $("ex-subject").value.trim(), day = $("ex-day").value, q = $("ex-q").value.trim();
  if (kind) p.set("kind", kind);
  if (/^\d{1,10}$/.test(subject)) p.set("subject", subject);
  if (/^\d{4}-\d{2}-\d{2}$/.test(day)) p.set("day", day);
  if (q) p.set("q", q);
  return p;
};
async function load(more = false) {
  // a filter change during a load must not be dropped: queue one fresh load for when this one settles
  if (loading) { if (!more) reloadPending = true; return; }
  loading = true;
  const p = query();
  if (more && next) p.set("before", next);
  try {
    const r = await fetch(`${API}/api/validate/explorer?${p}`);
    if (!r.ok) throw new Error(String(r.status));
    const d = await r.json();
    const rows = $("ex-rows");
    if (!more) rows.replaceChildren();
    for (const x of d.items) rows.append(el("tr", {},
      el("td", { class: "mono nowrap", title: x.time }, when(x.time)),
      el("td", {}, agentCell(x)),
      el("td", {}, el("span", { class: `ex-side ${x.side}` }, x.side), " ", el("b", {}, x.symbol), x.qty ? el("span", { class: "ex-muted" }, ` × ${num(x.qty, 6)}`) : null),
      el("td", { class: "r mono" }, x.usd ? `$${num(x.usd)}` : "–"),
      el("td", {}, txCell(x)),
      el("td", {}, statusPill(x)),
      el("td", {}, anchorCell(x.anchor))));
    if (!rows.children.length) rows.append(el("tr", {}, el("td", { colspan: 7, class: "ex-muted" }, t("explorer.empty"))));
    next = d.next;
    $("ex-more").hidden = !next;
    $("ex-note").textContent = p.has("day") ? "" : t("explorer.showing", { day: d.from });
  } catch {
    if (!more) $("ex-rows").replaceChildren(el("tr", {}, el("td", { colspan: 7, class: "ex-muted" }, t("explorer.error"))));
  } finally {
    loading = false;
    if (reloadPending) { reloadPending = false; load(false); }
  }
}
const reload = () => { next = null; history.replaceState(null, "", `${location.pathname}${query().toString() ? "?" + query() : ""}${location.hash}`); load(false); };

// ---- days ----
let nextDay = null, daysLoaded = false, daysLoading = false;
async function loadDays(more = false) {
  // a second tab click / Load-more while a load is in flight must not fetch and append the same page twice
  if (daysLoading) return;
  daysLoading = true;
  try {
    const r = await fetch(`${API}/api/validate/explorer/days${more && nextDay ? `?before=${nextDay}` : ""}`);
    if (!r.ok) throw new Error(String(r.status));
    const d = await r.json();
    const rows = $("ex-dayrows");
    if (!more) rows.replaceChildren();
    for (const x of d.days) {
      const v = x.validated, s = v?.signatures;
      rows.append(el("tr", {},
        el("td", { class: "mono nowrap" }, el("button", { type: "button", class: "ex-daylink",
          on: { click: () => { $("ex-day").value = x.day; show("txs"); reload(); } } }, x.day)),
        el("td", {}, t("explorer.days.logs", { valid: x.tasks.valid, invalid: x.tasks.invalid, open: x.tasks.open })),
        el("td", { class: "mono", title: v?.root || "" }, v ? short(v.root, 10, 6) : el("span", { class: "ex-muted" }, t("explorer.days.pending"))),
        el("td", {}, v?.anchor_tx ? link(`${RH}/tx/${v.anchor_tx}`, short(v.anchor_tx, 8, 6), "mono")
          : el("span", { class: "ex-muted" }, v?.note ? t("explorer.status.anchoredBy") : v ? t("explorer.days.notYet") : "–")),
        // nothing sorted yet (rows from before sent_tx; the server sorts them at its next anchor): say only what's stored
        el("td", {}, s && s.stored ? [s.in_anchor_tx + s.carried_later === 0 ? t("explorer.days.stored", { stored: s.stored }) : t("explorer.days.sigs", { inTx: s.in_anchor_tx, stored: s.stored }),
          s.carried_later ? el("span", { class: "ex-muted" }, ` · ${t("explorer.days.carried", { n: s.carried_later })}`) : null] : "–")));
    }
    if (!rows.children.length) rows.append(el("tr", {}, el("td", { colspan: 5, class: "ex-muted" }, t("explorer.empty"))));
    nextDay = d.next;
    $("ex-moredays").hidden = !nextDay;
    daysLoaded = true;
  } catch {
    if (!more) $("ex-dayrows").replaceChildren(el("tr", {}, el("td", { colspan: 5, class: "ex-muted" }, t("explorer.error"))));
  } finally {
    daysLoading = false;
  }
}

// ---- tabs, filters, deep links (?kind=&subject=&day=&q=, #days) ----
function show(tab) {
  for (const b of document.querySelectorAll(".ex-tab")) { const on = b.dataset.tab === tab; b.classList.toggle("on", on); b.setAttribute("aria-selected", String(on)); }
  $("ex-txs").hidden = tab !== "txs";
  $("ex-days").hidden = tab !== "days";
  history.replaceState(null, "", `${location.pathname}${location.search}${tab === "days" ? "#days" : ""}`);
  if (tab === "days" && !daysLoaded) loadDays();
}
for (const b of document.querySelectorAll(".ex-tab")) b.addEventListener("click", () => show(b.dataset.tab));
const sp = new URLSearchParams(location.search);
if (sp.get("kind")) $("ex-kind").value = sp.get("kind");
if (sp.get("subject")) $("ex-subject").value = sp.get("subject");
if (sp.get("day")) $("ex-day").value = sp.get("day");
if (sp.get("q")) $("ex-q").value = sp.get("q");
let typing;
$("ex-filter").addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(reload, 350); });
$("ex-filter").addEventListener("submit", (e) => { e.preventDefault(); reload(); });
$("ex-clear").addEventListener("click", () => { $("ex-filter").reset(); reload(); });
$("ex-more").addEventListener("click", () => load(true));
$("ex-moredays").addEventListener("click", () => loadDays(true));
load(false);
if (location.hash === "#days") show("days");
