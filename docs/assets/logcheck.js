/** docs/quantum.html "Check a log yourself" (2026-12-06, the user: "a way to pull easily the data from the signatures
 *  and verify, with a test of a wrong one to visualise"). Pulls a fly's or agent's signed day from the mine server and
 *  checks every step in this browser: the ML-DSA-65 signature, the signed text, the lines -> root, the Merkle proof to
 *  the day's root, the roots on Robinhood Chain, and the published validation and Bitcoin stamp. "Try a wrong copy"
 *  changes one thing and checks again, so the failing step shows. Same checks as the SDK's checkLog / `check`. */
import { t } from "./i18n/i18n.js";

const API = /^(localhost|127\.0\.0\.1)$/.test(location.hostname) && new URLSearchParams(location.search).get("api") || "https://flyai-mine.fly.dev";
const RPC = "https://rpc.mainnet.chain.robinhood.com";
const ANCHORS = { flies: "0xD73082220034a009f51408d902bb0De7416644E1", validated: "0x934410886BAd7F8060813b42153EAE6914539c30" };
const EXPLORER = "https://robinhoodchain.blockscout.com/address/";
if (!window.flyI18n) await new Promise((r) => { addEventListener("i18n:ready", r, { once: true }); setTimeout(r, 3000); });
const tr = (k, v) => t(`quantum.check.${k}`, v);

const $ = (id) => document.getElementById(id);
const el = (tag, attrs, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? "" : v);
  e.append(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false));
  return e;
};
let kit = null;
async function loadKit() {
  if (kit) return kit;
  // the checker the validators run, served with the compute site (same origin), or from the mine server
  try { kit = await import("/compute/mine/web/vendor/validator.js"); } catch { kit = await import(`${API}/compute/mine/web/vendor/validator.js`); }
  return kit;
}
const utf8 = (s) => new TextEncoder().encode(s);
const hex = (b) => "0x" + Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
const unhex = (h) => { const s = String(h).replace(/^0x/, ""); return Uint8Array.from(s.match(/../g) || [], (x) => parseInt(x, 16)); };

async function check(log) {
  const { ml_dsa65, keccak_256 } = await loadKit();
  const leaf = (d) => { const b = new Uint8Array(d.length + 1); b.set(d, 1); return keccak_256(b); };
  const node = (l, r) => { const b = new Uint8Array(65); b[0] = 1; b.set(l, 1); b.set(r, 33); return keccak_256(b); };
  const root = (lines) => {
    let level = lines.length ? lines.map((l) => leaf(utf8(l))) : [leaf(utf8("fly.ai empty day"))];
    while (level.length > 1) { const n = []; for (let i = 0; i < level.length; i += 2) n.push(i + 1 === level.length ? level[i] : node(level[i], level[i + 1])); level = n; }
    return hex(level[0]);
  };
  const out = [];
  const add = (id, ok, vars = {}) => out.push({ id, ok, vars });
  const isFly = log.fly != null;
  let sig = false;
  try { sig = ml_dsa65.verify(unhex(log.signature), utf8(log.message), unhex(log.public_key)); } catch { /* malformed */ }
  add("signature", sig);
  // version 2 (ERC-8547, 2026-12-08) also signs the day's wallet set: "wallets" = keccak256 of the sorted JSON array
  // version 3 (12-09) also signs resolutions of earlier days' unsigned wallets: "resolves" = keccak256 of the sorted list
  let mv = 1;
  try { mv = JSON.parse(log.message).v; } catch { /* not JSON: the message check fails below */ }
  const v2 = [2, 3, 4, 5].includes(mv), v3 = mv === 3 || mv === 5;
  // versions 4 and 5: a fly's message also signs its ERC-8004 identity (chain, registry, agent); the log names it fly_agent
  const ident = isFly && (mv === 4 || mv === 5);
  const fa = ident && Number.isInteger(log.fly_agent) ? log.fly_agent : null;
  const sw = Array.isArray(log.signed_wallets) ? log.signed_wallets : null;
  const setOk = !!sw && sw.length > 0 && sw.length <= 64 && sw.every((w) => /^0x[0-9a-f]{40}$/.test(w)) && JSON.stringify(sw) === JSON.stringify([...new Set(sw)].sort());
  // exactly the signed resolution list the validators require (mine/src/bundlecheck.ts isResolutionList): 1..64,
  // earlier days, lowercase wallets, adopt|disown, already sorted, one per (day, wallet). Normalising the list here
  // (sorting it, lowercasing wallets) would pass a published list checkBundle refuses as not the signed one.
  const rs = Array.isArray(log.resolutions) ? log.resolutions : null;
  const resOk = !v3 || (!!rs && rs.length > 0 && rs.length <= 64 && typeof log.day === "string"
    && rs.every((r) => r && Object.keys(r).sort().join() === "as,day,wallet" && /^\d{4}-\d{2}-\d{2}$/.test(r.day) && r.day < log.day
      && typeof r.wallet === "string" && /^0x[0-9a-f]{40}$/.test(r.wallet) && (r.as === "adopt" || r.as === "disown"))
    && JSON.stringify(rs.map((r) => [r.day, r.wallet])) === JSON.stringify([...rs]
      .sort((a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : a.wallet < b.wallet ? -1 : a.wallet > b.wallet ? 1 : 0)).map((r) => [r.day, r.wallet]))
    && new Set(rs.map((r) => `${r.day}:${r.wallet}`)).size === rs.length);
  const rsSigned = v3 && resOk && rs ? rs.map((r) => ({ day: r.day, wallet: r.wallet, as: r.as })) : null;   // key order as signed
  const w = v2 && setOk ? { wallets: hex(keccak_256(utf8(JSON.stringify(sw)))), ...(rsSigned ? { resolves: hex(keccak_256(utf8(JSON.stringify(rsSigned)))) } : {}) } : {};
  const ver = (v3 ? 3 : v2 ? 2 : 1) + (ident ? 2 : 0);
  const idf = fa != null ? { chain: 4663, registry: "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432", agent: fa } : {};
  const canonical = (v2 && !setOk) || !resOk || (ident && fa == null) ? null : isFly
    ? JSON.stringify({ v: ver, kind: "fly.ai trade log", fly: log.fly, ...idf, day: log.day, ...w, trades: log.trades.length, root: log.root })
    : JSON.stringify({ v: ver, kind: "erc8004 trade log", chain: 4663, registry: "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432", agent: log.agent, day: log.day, ...w, trades: log.trades.length, root: log.root });
  add("message", log.message === canonical, { who: isFly ? `Trader Fly #${log.fly}` : `ERC-8004 #${log.agent}`, day: log.day, n: String(log.trades.length) });
  const computed = root(log.trades);
  add("lines", computed === log.root, { got: computed.slice(0, 12) + "…" });
  // ERC-8547 leaf formats: pq-leaf-v1 = the message; pq-leaf-v2 (validated days from 2026-12-06) = message + signature
  const leafOf = (format) => {
    if (format !== "pq-leaf-v2") return leaf(utf8(log.message));
    const b = new Uint8Array(65); b[0] = 3; b.set(keccak_256(utf8(log.message)), 1); b.set(keccak_256(unhex(log.signature)), 33);
    return keccak_256(b);
  };
  const walk = (format, proof) => { let h = leafOf(format); for (const p of proof) h = p.left ? node(unhex(p.hash), h) : node(h, unhex(p.hash)); return hex(h); };
  const pr = log.day_root && Array.isArray(log.proof) ? walk(log.leaf_format, log.proof) : null;
  add("proof", log.day_root ? pr === log.day_root : null);
  // the validated tree (FlyLogRootsV2) has its own root and proof (a fly's top-level ones are its FlyLogRoots tree)
  const vd = log.validated;
  const vRoot = vd ? vd.root : log.day_root;
  const vProofOk = vd ? (vd.root && Array.isArray(vd.proof) ? walk(vd.leaf_format, vd.proof) === vd.root : null) : pr === log.day_root;
  const v = log.validation || {};
  add("validators", v.status === "valid" ? true : v.status === "invalid" ? false : null, { ok: String(v.said_valid ?? 0), n: String(v.verdicts ?? 0), why: v.reason || "" });
  if (log.day_root || vRoot) {
    const unix = Math.round(Date.parse(`${log.day}T00:00:00Z`) / 86_400_000);
    const data = "0x" + hex(keccak_256(utf8("rootOf(uint32)"))).slice(2, 10) + unix.toString(16).padStart(64, "0");
    for (const [name, contract] of isFly ? [["flies", ANCHORS.flies], ["validated", ANCHORS.validated]] : [["validated", ANCHORS.validated]]) {
      try {
        const r = await (await fetch(RPC, { method: "POST", headers: { "content-type": "application/json" },
          body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_call", params: [{ to: contract, data }, "latest"] }) })).json();
        const onChain = "0x" + String(r.result || "").slice(2, 66);
        const want = name === "flies" ? log.day_root : vRoot;
        // the validated anchor counts only if this log's own proof leads to the root the chain holds
        add(`chain_${name}`, !want || /^0x0*$/.test(onChain) ? null : onChain === want && (name === "flies" || vProofOk !== false), { contract });
      } catch { add(`chain_${name}`, null, { contract }); }
    }
  }
  // reported apart (ERC-8547 "Verification results"): they don't make a log fake, so they don't decide the verdict
  const cm = log.completeness;
  out.push({ id: "completeness", separate: true, ok: cm ? cm.missing === 0 : null, vars: { n: String(cm?.missing ?? 0), of: String(cm?.checked_transfers ?? 0) } });
  out.push({ id: "key", separate: true, ok: log.key_now ? String(log.key_now).toLowerCase() === String(log.public_key).toLowerCase() : null, vars: {} });
  const b = log.bitcoin;
  add("bitcoin", b && b.status === "bitcoin" ? true : null, { height: String(b?.height ?? ""), ots: b ? API + b.ots : "", file: b ? API + b.file : "" });
  return { ok: !out.some((c) => c.ok === false && !c.separate), checks: out };
}

/** A wrong copy (what changed is returned too, to highlight it). */
function tamper(log, how) {
  const c = JSON.parse(JSON.stringify(log));
  if (how === "trade" && c.trades.length) {
    const f = c.trades[0].split("|");
    f[4] = String((Number(f[4]) || 0) * 10 + 1);
    c.trades[0] = f.join("|");
    return { log: c, changed: { line: 0 } };
  }
  if (how === "signature") {
    const s = c.signature.slice(2);
    c.signature = "0x" + s.slice(0, 40) + ((parseInt(s[40], 16) ^ 1).toString(16)) + s.slice(41);
    return { log: c, changed: { signature: true } };
  }
  const fake = "0x" + "11".repeat(32);
  c.message = c.message.replace(c.root, fake); c.root = fake;
  return { log: c, changed: { root: true } };
}

let real = null;
function render(log, result, changed) {
  const box = $("pq-result");
  box.textContent = "";
  const icon = (ok) => (ok === true ? "✓" : ok === false ? "✗" : "…");
  box.append(el("div", { class: `pq-verdict ${result.ok ? "good" : "bad"}` },
    changed ? el("span", { class: "pq-tag" }, tr("wrongCopy")) : null,
    result.ok ? tr("genuine") : tr("notGenuine", { n: String(result.checks.filter((c) => c.ok === false && !c.separate).length) })));
  box.append(el("ul", { class: "pq-checks" }, result.checks.map((c) => {
    const state = c.ok === true ? "ok" : c.ok === false ? "fail" : "wait";
    const detail = tr(`d.${c.id}.${state}`, c.vars);
    const extra = c.id === "bitcoin" && c.ok ? [" ", el("a", { href: c.vars.ots }, tr("ots")), " · ", el("a", { href: c.vars.file }, tr("record"))]
      : c.id.startsWith("chain_") ? [" ", el("a", { href: EXPLORER + c.vars.contract, target: "_blank", rel: "noopener" }, tr("contract"))] : [];
    return el("li", { class: `${state}${c.separate ? " separate" : ""}` }, el("b", {}, `${icon(c.ok)} ${tr(`c.${c.id}`)}`),
      el("span", {}, detail, ...extra, c.separate ? el("em", { class: "fine" }, ` (${tr("apart")})`) : null));
  })));
  const lines = log.trades.slice(0, 12);
  box.append(el("details", { class: "pq-raw", open: changed ? true : null },
    el("summary", {}, tr("raw", { n: String(log.trades.length) })),
    el("p", { class: "fine" }, tr("signedText")),
    el("pre", { class: changed?.root ? "hl" : null }, log.message),
    el("p", { class: "fine" }, tr("lines")),
    el("pre", {}, ...lines.map((l, i) => el("span", { class: changed?.line === i ? "hl" : null }, l + "\n")), log.trades.length > 12 ? "…" : ""),
    el("p", { class: "fine" }, tr("sig")),
    el("pre", { class: changed?.signature ? "hl" : null }, log.signature.slice(0, 120) + "…"),
    el("p", { class: "fine" }, el("a", { href: `${API}/api/validate/${log.fly != null ? `fly/${log.fly}` : `agents/${log.agent}`}/days/${log.day}`, target: "_blank", rel: "noopener" }, tr("json")))));
  $("pq-tamper").hidden = false;
  $("pq-back").hidden = !changed;
}

async function run(kind, id, day) {
  const box = $("pq-result");
  box.textContent = tr("loading");
  $("pq-tamper").hidden = true;
  try {
    const r = await fetch(`${API}/api/validate/${kind === "agent" ? "agents" : "fly"}/${Number(id)}/days/${day}`);
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
    real = data;
    render(real, await check(real), null);
  } catch (e) {
    real = null;
    box.textContent = tr("error", { why: e.message });
  }
}

const form = $("pq-form");
if (form) {
  // the newest day with a confirmed Bitcoin stamp, as the default
  fetch(`${API}/api/validate/btc`).then((r) => r.json()).then((j) => {
    const d = (j.stamps || []).find((s) => s.kind === "logs" && s.status === "bitcoin") || (j.stamps || [])[0];
    if (d && !$("pq-day").value) $("pq-day").value = d.day;
  }).catch(() => {});
  if (!$("pq-day").value) $("pq-day").value = new Date(Date.now() - 2 * 86_400_000).toISOString().slice(0, 10);
  form.addEventListener("submit", (e) => { e.preventDefault(); void run($("pq-kind").value, $("pq-id").value, $("pq-day").value); });
  // ?fly=<n>&day=<YYYY-MM-DD> (or ?agent=) from a fly's proof card in the chat (2026-12-08): filled in and checked at once
  const q = new URLSearchParams(location.search), qid = q.get("fly") ?? q.get("agent"), qday = q.get("day");
  if (qid && /^\d{1,10}$/.test(qid) && qday && /^\d{4}-\d{2}-\d{2}$/.test(qday)) {
    $("pq-kind").value = q.get("fly") != null ? "fly" : "agent";
    $("pq-id").value = qid;
    $("pq-day").value = qday;
    void run($("pq-kind").value, qid, qday);
  }
  for (const how of ["trade", "signature", "root"]) $(`pq-t-${how}`).addEventListener("click", async () => {
    if (!real) return;
    const w = tamper(real, how);
    render(w.log, await check(w.log), w.changed);
  });
  $("pq-back").addEventListener("click", async () => { if (real) render(real, await check(real), null); });
}
