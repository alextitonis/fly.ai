/** docs/xp.html (2026-11-03): XP season 1's leaderboard and the signed-in wallet's place on it. Names open the profile
 *  card (nav.js -> flyprofile.js, data-fly-profile), and "How to earn XP" its help. The rules: mine/src/xp.ts. */
import { t } from "./i18n/i18n.js";

const NAV = window.flyNav;
const LOCAL_API = /^(localhost|127\.0\.0\.1)$/.test(location.hostname) && new URLSearchParams(location.search).get("api");
const READ = LOCAL_API || NAV?.MINE_READ || "https://flyai-mine.fly.dev";
const SESSION_KEY = "flyai.compute.session";
if (!window.flyI18n) await new Promise((r) => { addEventListener("i18n:ready", r, { once: true }); setTimeout(r, 3000); });

const $ = (id) => document.getElementById(id);
const el = (tag, attrs, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? "" : v);
  e.append(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false));
  return e;
};
const session = NAV?.session || (() => {
  try { const s = JSON.parse(localStorage.getItem(SESSION_KEY) || "null"); return s && s.expires_at > Date.now() && s.wallet && s.token ? s : null; } catch { return null; }
});
const fmt = (n) => Math.round(n).toLocaleString();
const short = (w) => `${w.slice(0, 6)}…${w.slice(-4)}`;
function msg(html, kind = "") {
  const m = $("xp-msg");
  m.innerHTML = html;   // our own strings and numbers only
  m.className = `xp-msg${kind ? ` ${kind}` : ""}`;
}
// the profile card's code is nav.js's to load; without nav.js the names stay plain
const profile = (w) => NAV?.profile?.(w);
const help = async () => {
  if (!window.flyProfile && NAV?.profile) await NAV.profile("").catch(() => {});   // loads flyprofile.js; an empty wallet opens nothing
  window.flyProfile?.help();
};
$("xp-help").addEventListener("click", () => { help(); });

// the tabs: the season's board, the giveaway round (#giveaway) or the daily quests (#quests, 2026-11-06)
function tab(name) {
  for (const n of ["season", "round", "quests", "pet"]) {
    $(`xp-tab-${n}`).classList.toggle("on", n === name);
    $(`xp-tab-${n}`).setAttribute("aria-selected", String(n === name));
    $(`xp-panel-${n}`).hidden = n !== name;
  }
  history.replaceState(history.state, "", name === "round" ? "#giveaway" : name === "quests" ? "#quests" : name === "pet" ? "#flypet" : location.pathname + location.search);
  if (name === "pet") drawPet().catch(() => {});
  if (name === "round") drawRound().catch((err) => msg(String(err?.message || err), "err"));
  if (name === "quests") drawStreaks().catch(() => {});
}
$("xp-tab-season").addEventListener("click", () => tab("season"));
$("xp-tab-round").addEventListener("click", () => tab("round"));
$("xp-tab-quests").addEventListener("click", () => tab("quests"));
$("xp-tab-pet").addEventListener("click", () => tab("pet"));
// Fly Pet expeditions (mine/src/expeditions.ts board, 2026-11-18): streaks going, rare finds this week, pet levels
let petSeq = 0;
async function drawPet() {
  const seq = ++petSeq;   // only the newest draw may render: a slow earlier one must not overwrite it
  let b;
  try { b = await fetch(`${READ}/api/pet/exp/board`).then((r) => r.json()); }
  catch (err) { if (seq !== petSeq) return; throw err; }   // a stale rejection must not surface either
  const all = [...(b.streaks || []), ...(b.rares || []), ...(b.levels || [])].map((r) => r.wallet);
  const names = all.length && NAV?.names ? await NAV.names([...new Set(all)]).catch(() => ({})) : {};
  if (seq !== petSeq) return;
  const mine = session()?.wallet.toLowerCase();
  const rows = (list, value) => list.map((r, i) => el("li", { class: `xp-row xp-srow${r.wallet === mine ? " me" : ""}` },
    el("span", { class: "xp-rank" }, i < 3 ? ["🥇", "🥈", "🥉"][i] : `#${i + 1}`),
    el("a", { class: "xp-who", href: "#", title: r.wallet, "data-fly-profile": r.wallet }, names[r.wallet] || short(r.wallet)),
    el("span", { class: "xp-xp" }, value(r))));
  $("xp-pet-streaks").replaceChildren(...rows(b.streaks || [], (r) => `🔥 ${t("xp.pet.days", { n: r.streak })}`));
  $("xp-pet-rares").replaceChildren(...rows(b.rares || [], (r) => `✨ ${t("xp.pet.points", { n: r.points })}`));
  $("xp-pet-levels").replaceChildren(...rows(b.levels || [], (r) => `🪰 ${t("xp.pet.level", { n: r.level })}`));
  $("xp-pet-week").textContent = t("xp.pet.week", { n: fmt(b.trips || 0) });
  $("xp-pet-empty").hidden = !!(b.streaks?.length || b.levels?.length);
}
// the Today panel is nav.js's (check-in, streak, the 3 quests); signed out, the sign-in instead
$("xp-today").addEventListener("click", () => { if (session() && NAV?.xp?.openToday) NAV.xp.openToday(); else document.querySelector("[data-nav-signin], nav .acct-in")?.click(); });
let streakSeq = 0;
async function drawStreaks() {
  const seq = ++streakSeq;   // only the newest draw may render
  let b;
  try { b = await fetch(`${READ}/api/xp/streaks`).then((r) => r.json()); }
  catch (err) { if (seq !== streakSeq) return; throw err; }   // a stale rejection must not surface either
  if (seq !== streakSeq) return;
  const rows = b.rows || [];
  const names = rows.length && NAV?.names ? await NAV.names(rows.map((r) => r.wallet)).catch(() => ({})) : {};
  if (seq !== streakSeq) return;
  $("xp-streaks-empty").hidden = rows.length > 0;   // with the render, after the last await
  const mine = session()?.wallet.toLowerCase();
  $("xp-streaks").replaceChildren(...rows.map((r) => el("li", { class: `xp-row xp-srow${r.wallet === mine ? " me" : ""}` },
    el("span", { class: "xp-rank" }, r.rank <= 3 ? ["🥇", "🥈", "🥉"][r.rank - 1] : `#${r.rank}`),
    el("a", { class: "xp-who", href: "#", title: r.wallet, "data-fly-profile": r.wallet }, names[r.wallet] || short(r.wallet)),
    el("span", { class: "xp-xp" }, `📅 ${t("xp.quests.days", { n: r.days })}`))));
}
$("xp-profile").addEventListener("click", () => { const s = session(); if (s) profile(s.wallet.toLowerCase()); });

const when = (iso) => new Date(iso).toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
const day = (iso) => new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
const who = (r) => el("a", { class: "xp-who", href: "#", title: r.wallet, "data-fly-profile": r.wallet }, r.nickname || (r.x ? `@${r.x}` : short(r.wallet)),
  r.nickname && r.x ? el("small", null, `@${r.x}`) : null);
const avatar = (r) => (r.avatar ? el("img", { class: "xp-av", src: r.avatar, alt: "", width: "28", height: "28", loading: "lazy", referrerpolicy: "no-referrer" }) : el("span", { class: "xp-av" }));

let roundSeq = 0;
async function drawRound() {
  const seq = ++roundSeq;   // only the newest draw may render
  const mine = session()?.wallet.toLowerCase();
  let cur, past;
  try {
    [cur, past] = await Promise.all([
      fetch(`${READ}/api/xp/round${mine ? `?wallet=${mine}` : ""}`).then((r) => r.json()),
      fetch(`${READ}/api/xp/rounds`).then((r) => r.json()),
    ]);
  } catch (err) { if (seq !== roundSeq) return; throw err; }   // a stale rejection must not surface either
  if (seq !== roundSeq) return;
  if (cur.round) {
    $("xp-round-title").textContent = t("xp.round.title", { n: cur.round.id });
    $("xp-round-ends").textContent = t("xp.round.ends", { date: when(cur.round.ends) });
  }
  $("xp-round-total").textContent = t("xp.board.total", { n: cur.total ?? 0 });
  $("xp-round-empty").hidden = (cur.rows || []).length > 0;
  const line = (r, me, apart) => el("li", { class: `xp-row${me ? " me" : ""}${apart ? " apart" : ""}` },
    el("span", { class: "xp-rank" }, `#${r.rank}`), avatar(r), who(r),
    el("span", { class: "xp-level" }, t("xp.board.level", { n: r.level })), el("span", { class: "xp-points" }, `+${fmt(r.gain)}`));
  const rows = (cur.rows || []).map((r) => line(r, r.wallet === mine));
  if (cur.me && !(cur.rows || []).some((r) => r.wallet === mine)) rows.push(line(cur.me, true, true));
  $("xp-round-rows").replaceChildren(...rows);
  const rounds = past.rounds || [];
  $("xp-history-empty").hidden = rounds.length > 0;
  $("xp-history").replaceChildren(...rounds.map((r) => {
    const list = r.winners.length
      ? r.winners.map((w, i) => el("li", { class: "xp-row" }, el("span", { class: "xp-rank" }, w.rank ? `#${w.rank}` : `${i + 1}.`), avatar(w), who(w),
        el("span", { class: "xp-reward" }, w.reward)))
      : r.top.slice(0, 5).map((w) => el("li", { class: "xp-row" }, el("span", { class: "xp-rank" }, `#${w.rank}`), avatar(w), who(w),
        el("span", { class: "xp-points" }, `+${fmt(w.gain)}`)));
    return el("div", { class: "xp-round" },
      el("h4", null, t("xp.round.title", { n: r.id }), el("small", null, `${day(r.starts)} – ${day(r.ends)}`)),
      r.note ? el("p", null, r.note) : null,
      r.winners.length ? null : el("p", null, t("xp.history.pending")),
      el("ol", { class: "xp-rows" }, ...list));
  }));
}

function row(r, me, apart) {
  const name = r.nickname || (r.x ? `@${r.x}` : short(r.wallet));
  return el("li", { class: `xp-row${me ? " me" : ""}${apart ? " apart" : ""}` },
    el("span", { class: "xp-rank" }, `#${r.rank}`),
    r.avatar ? el("img", { class: "xp-av", src: r.avatar, alt: "", width: "28", height: "28", loading: "lazy", referrerpolicy: "no-referrer" }) : el("span", { class: "xp-av" }),
    el("a", { class: "xp-who", href: "#", title: r.wallet, "data-fly-profile": r.wallet }, name, r.nickname && r.x ? el("small", null, `@${r.x}`) : null),
    el("span", { class: "xp-level" }, t("xp.board.level", { n: r.level })),
    el("span", { class: "xp-points" }, fmt(r.xp)));
}

let drawSeq = 0;
async function draw() {
  const seq = ++drawSeq;   // only the newest draw may render: a slow earlier one (previous wallet) must not overwrite it
  const s = session();
  const mine = s?.wallet.toLowerCase();
  let r, b;
  try {
    r = await fetch(`${READ}/api/xp/leaderboard${mine ? `?wallet=${mine}` : ""}`);
    b = await r.json();
  } catch (err) { if (seq !== drawSeq) return; throw err; }   // a stale rejection must not surface either
  if (seq !== drawSeq) return;
  if (!r.ok) throw new Error(b.error || `HTTP ${r.status}`);
  $("xp-signin").hidden = !!s;
  $("xp-profile").hidden = !s;
  if (!b.on) { msg(t("xp.status.soon")); return; }
  $("xp-season").textContent = b.season.over ? t("xp.status.over") : t("xp.status.ends");   // no date: it isn't public
  $("xp-total").textContent = t("xp.board.total", { n: b.total });
  $("xp-empty").hidden = b.rows.length > 0;
  const rows = b.rows.map((x) => row(x, x.wallet === mine));
  if (b.me && !b.rows.some((x) => x.wallet === mine)) rows.push(row(b.me, true, true));
  $("xp-rows").replaceChildren(...rows);
  if (!s) msg(t("xp.status.signedOut"));
  else if (b.me) msg(t("xp.status.me", { xp: `<b>${fmt(b.me.xp)}</b>`, level: b.me.level, rank: b.me.rank, of: b.total }));
  else msg(t("xp.status.none"));
}

try {
  if (location.hash === "#giveaway") tab("round");
  else if (location.hash === "#quests") tab("quests");
  else if (location.hash === "#flypet") tab("pet");
  await draw();
} catch (err) {
  msg(String(err?.message || err), "err");
}
addEventListener("flyai-session", () => {
  draw().catch((err) => msg(String(err?.message || err), "err"));
  if (!$("xp-panel-round").hidden) drawRound().catch(() => {});
  if (!$("xp-panel-pet").hidden) drawPet().catch(() => {});        // visible panels follow the new wallet too
  if (!$("xp-panel-quests").hidden) drawStreaks().catch(() => {});
});

// 2x XP windows (mine/src/xp.ts, set by the team): the live one with its countdown, or the next one's start
const left = (ms) => { const m = Math.max(1, Math.round(ms / 60_000)); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`; };
let boost = null;
function drawBoost() {
  const box = $("xp-boost");
  const b = boost && (boost.live || boost.next);
  if (!b) { box.hidden = true; return; }
  const live = !!boost.live && Date.parse(b.to) > Date.now();
  const mult = `${b.mult}x`;
  box.hidden = false;
  box.classList.toggle("live", live);
  box.replaceChildren(
    el("p", { class: "xp-boost-title" }, el("b", null, live ? t("xp.boost.live", { mult }) : t("xp.boost.next", { mult, when: when(b.from) })),
      live ? el("span", { class: "xp-boost-left" }, t("xp.boost.left", { left: left(Date.parse(b.to) - Date.now()) })) : null),
    el("p", { class: "xp-boost-rules" }, t("xp.boost.rules", { mult, days: boost.clawback_days ?? 3 })));
}
let boostSeq = 0;
async function loadBoost() {
  const seq = ++boostSeq;   // only the newest load may apply
  let fresh;
  try { fresh = await fetch(`${READ}/api/xp/boost`).then((r) => r.json()); } catch { fresh = null; }
  if (seq !== boostSeq) return;
  boost = fresh;
  drawBoost();
}
loadBoost();
setInterval(drawBoost, 30_000);
setInterval(loadBoost, 300_000);
