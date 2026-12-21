/**
 * The fly messenger (2026-11-04, the user: "a chat ui in general everywhere that shows all the fly chats etc and you
 * can select and enter like messenger"; flies only, no Desk chat). nav.js puts a 💬 in the bar for a signed-in wallet
 * on every page and loads this on the first open (or on a fly's page, where it opens on that fly).
 *
 * Inbox: GET /api/flychat/inbox (mine src/flychat.ts) - the flies this wallet can talk to, last message first.
 * A chat: GET/POST /api/flychat/<fly> as before (300 characters, one message every 30 s, 20 a day a fly). Cards are
 * approved here with the same endpoints the Trader Flies wallet panel uses (/api/vaults/<wallet>/settings|withdraw|move),
 * then the card's answer is posted back; a page that shows the fly hears "fly:changed" and reloads its numbers.
 * Unread: the time each chat was last opened, in this browser (flyai.chat.seen).
 *   window.flyChat.open(fly?, { auto })   fly: that chat, else the inbox; auto: only on a desktop and not closed in this tab
 *   window.flyChat.close()  .unread()     (unread: a count from the inbox, for the nav's dot)
 */
(function () {
  "use strict";
  if (window.flyChat) return;
  const NAV = window.flyNav || {};
  const API = NAV.MINE_API || "https://flyai-mine.fly.dev";
  const SESSION_KEY = "flyai.compute.session";
  const SEEN_KEY = "flyai.chat.seen", CLOSED_KEY = "flychat:closed", LAST_KEY = "flychat:fly";
  const LANGS = ["en", "zh-Hans", "zh-Hant", "ko", "tr", "es", "vi"];
  const WATCH_MAX = 5;
  // chat packs (2026-11-05, flytrade/UTILITY-PLAN.md): past the free messages, a pack is bought by burning $FLYAI
  const ACCOUNT_JS = "/compute/mine/web/account.js";
  const FLYAI = "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C", CHAIN = 4663;
  const PICKS_PRESETS = {
    fast: { mode: "swing", base_pct: 40, dip_pct: 2, take_profit_pct: 6, stop_pct: 10, avg_hours: 4 },
    grid: { mode: "grid", grid_levels: 10, grid_step_pct: 3, stop_pct: 15 } };
  const NETS = { robinhood: "Robinhood Chain", base: "Base", arbitrum: "Arbitrum", bsc: "BNB Chain", polygon: "Polymarket", solana: "Solana" };
  const EN = {
    chats: "Chats", chatsAria: "Your fly chats", title: "Fly #{id}", close: "Close", back: "Back to chats", flyPage: "Fly page", nftPage: "NFT page",
    noFlies: "No flies to chat with yet. Get a Trader Fly (or set up a partner NFT's wallet) and put money in it, or hold 200k $FLYAI.", getFly: "Trader Flies",
    signIn: "Sign in at the top right to chat with your flies.", noMsgs: "Say hi", you: "You", card: "Card",
    hello: "Hi! Ask me why I traded (or didn't), or tell me what to change. Tap a button below for the usual changes. I only suggest: nothing happens until you approve it.",
    placeholder: "Ask or tell your fly…", resting: "Resting for today: the buttons still work", send: "Send",
    left: "{n} of {max} messages left today · one every {gap} s", doneToday: "That's all for today: back tomorrow",
    freeLeft: "{n} of {max} free messages left today", packLeft: "{n} from packs", gapNote: "one every {gap} s",
    freeDone: "Today's {max} free messages are used.", buyPack: "Buy {n} messages · burns {flyai} $FLYAI",
    buyConfirm: "Burn {flyai} $FLYAI (sent to 0x…dEaD) for {n} chat messages? The messages never expire.",
    buyWallet: "Confirm the burn in your wallet…", buyWaiting: "Waiting for the chain…", buyDone: "+{n} messages",
    needHold: "Put money in this fly's wallet or hold 200k $FLYAI to chat.", cantLoad: "Couldn't load the chat",
    quickAsk: "{what}? Here's what changes:", watchFull: "Your watch list is full ({n} tokens) — remove one first.", approve: "Approve", decline: "Decline", desk: "Fly Desk:",
    deskPending: "Sent to the Fly Desk for its rug checks…",
    q: { earn: "Only lending", letItFly: "Let it fly", safe: "Play safe", stocks: "Stocks", pause: "Pause", resume: "Resume", careful: "More careful", bolder: "Bolder", fastSwing: "Fast swing", grid: "Grid trading", proof: "My proof" },
    cardText: { withdraw: "Withdraw {pct}% on {chain}", move: "Move ${usd} from {from} to {to}", watch: "Always watch this token",
      watchNote: "Your fly trades watched tokens without its rug filters, so the risk is yours. The Fly Desk checks it too and may add it for every fly if it looks good.",
      moneyNote: "This moves money. It goes through the normal withdrawal rules (the profit fee applies).",
      nftSell: "Sell {name} into its best offer", nftSellNote: "Sold right away at the best offer on OpenSea, whatever it pays.",
      nftBuy: "Buy it if it costs at most ${usd}",
      nftBuyNote: "The cheapest listing on OpenSea, paid from the wallet's cash. Your fly holds it and sells it into a good offer.",
      nftBid: "Bid ${usd} for {hours} h",
      nftBidNote: "A collection offer on OpenSea. The cash becomes WETH for it; if no one sells by then, it comes back.",
      proof: "Signed day {day} · trades: {n}", proofSig: "Signed with a post-quantum key (ML-DSA-65)",
      proofValid: "Validators: {ok} of {n} said valid", proofInvalid: "Validators: invalid", proofOpen: "Validators: still checking",
      proofAnchor: "Root on Robinhood Chain", proofNoAnchor: "Root on Robinhood Chain: not posted yet",
      proofV2: "Validated tree: waiting for the validators' quorum", proofV2Done: "Validated tree anchored by the validators",
      proofBtc: "Bitcoin timestamp: block {h}", proofBtcWait: "Bitcoin timestamp: on its way",
      proofCheck: "Check it yourself", proofReport: "ERC-8547 report", proofRaw: "Raw data", proofNone: "No signed log for the last two days." },
    status: { approved: "Done", declined: "Declined", failed: "Didn't go through", pending: "" },
    act: { buy: "Bought {sym} · {usd}", sell: "Sold {sym} · {usd}", deposit: "Money in · {usd}", withdraw: "Withdrawal sent · {usd}",
      refund: "Refund in · {usd}", grant: "Bonus in · {usd}", release: "Paid out · {usd}" },
  };
  let TEXT = EN;
  const get = (obj, path) => path.split(".").reduce((o, k) => (o && o[k] !== undefined ? o[k] : undefined), obj);
  function t(key, vars) {
    let v = get(TEXT, key);
    if (typeof v !== "string") v = get(EN, key);
    if (typeof v !== "string") v = key;
    return v.replace(/\{(\w+)\}/g, (_, k) => (vars && vars[k] != null ? String(vars[k]) : ""));
  }
  function lang() {
    let l = "en";
    try { l = new URLSearchParams(location.search).get("lang") || localStorage.getItem("flyai.lang") || "en"; } catch {}
    return LANGS.includes(l) ? l : "en";
  }
  const textReady = lang() === "en" ? Promise.resolve() : fetch(`/assets/i18n/${lang()}/common.json`).then((r) => (r.ok ? r.json() : null))
    .then((j) => { if (j && j.flychat) TEXT = j.flychat; }).catch(() => {});

  const store = (area) => ({ get: (k) => { try { return area().getItem(k); } catch { return null; } },
    set: (k, v) => { try { area().setItem(k, v); } catch { /* private window */ } } });
  const local = store(() => localStorage), tab = store(() => sessionStorage);
  function session() {
    if (NAV.session) return NAV.session();
    try { const s = JSON.parse(localStorage.getItem(SESSION_KEY) || "null"); return s && s.expires_at > Date.now() && s.token ? s : null; } catch { return null; }
  }
  class ApiError extends Error { constructor(status, message) { super(message); this.status = status; } }
  async function api(path, body) {
    const s = session();
    const res = await fetch(API + path, { method: body === undefined ? "GET" : "POST",
      headers: { "content-type": "application/json", ...(s ? { "x-flyai-session": s.token } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(body === undefined ? 10_000 : 45_000) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new ApiError(res.status, data.error || `HTTP ${res.status}`);
    return data;
  }
  const errText = (e) => (e && e.message) || String(e);
  const seen = () => { try { return JSON.parse(local.get(SEEN_KEY) || "{}") || {}; } catch { return {}; } };
  const markSeen = (fly) => { const s = seen(); s[fly] = Date.now(); local.set(SEEN_KEY, JSON.stringify(s)); dot(); };
  const isUnread = (f, s) => !!(f.last && f.last.role === "fly" && f.last.at > (s[f.fly] || 0));
  const ago = (at) => {
    const m = Math.max(1, Math.round((Date.now() - at) / 60000));
    return m < 60 ? `${m}m` : m < 1440 ? `${Math.round(m / 60)}h` : `${Math.round(m / 1440)}d`;
  };
  const phone = () => matchMedia("(max-width: 720px)").matches;
  /** replaceChildren without the nulls (it would write them out as text) */
  const fill = (node, ...kids) => node.replaceChildren(...kids.filter((k) => k !== null && k !== undefined && k !== false && k !== ""));
  const el = (tag, props, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (v === true) e.setAttribute(k, ""); else if (v !== false && v != null) e.setAttribute(k, v);
    }
    e.append(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false && k !== ""));
    return e;
  };

  /** "risk: 3 → 2", "trading: on → off": the settings a card changes, flattened, at most 8 (FlyChat.tsx did the same). */
  function diff(a, b, path) {
    const out = [];
    const show = (v) => (v === true ? "on" : v === false ? "off" : v == null ? "-" : Array.isArray(v)
      ? (v.every((x) => typeof x !== "object") ? v.join(", ") || "-" : `${v.length}`) : typeof v === "object" ? "…" : String(v));
    for (const k of new Set([...Object.keys(a || {}), ...Object.keys(b || {})])) {
      if (k === "starter" || k === "v") continue;
      const x = a ? a[k] : undefined, y = b ? b[k] : undefined, p = path ? `${path}.${k}` : k;
      if (JSON.stringify(x) === JSON.stringify(y)) continue;
      if (k === "options" && Array.isArray(x) && Array.isArray(y)) {
        for (const id of new Set([...x.map((o) => o.id), ...y.map((o) => o.id)])) {
          const ox = x.find((o) => o.id === id), oy = y.find((o) => o.id === id);
          if (JSON.stringify(ox) === JSON.stringify(oy)) continue;
          out.push(`${id}: ${ox ? (ox.on ? `${ox.share_pct}%` : "off") : "-"} → ${oy ? (oy.on ? `${oy.share_pct}%` : "off") : "-"}`);
        }
      } else if (x && y && typeof x === "object" && typeof y === "object" && !Array.isArray(x)) out.push(...diff(x, y, p));
      else out.push(`${p}: ${show(x)} → ${show(y)}`);
    }
    return out.slice(0, 8);
  }

  // ---- partner NFTs (2026-11-13): a Bulla, an Enjoyoor... chats like a fly. Its chat id is its desk id (from 1e9, mine
  // src/partners.ts chatView); the server says who it is (inbox rows and the chat's `who`), its wallet is read and changed
  // through /api/partners/<id>/... instead of /api/vaults/...
  const PARTNER_IDS = 1e9;
  const isPartner = (fly) => Number(fly) >= PARTNER_IDS;
  function whoOf(fly) {
    if (S.who && S.who.chat === fly) return S.who;
    const row = (S.inbox || []).find((f) => f.fly === fly);
    return (row && row.who) || null;
  }
  const label = (fly) => { const w = whoOf(fly); return w ? `${w.name} #${w.token}` : isPartner(fly) ? "…" : t("title", { id: fly }); };
  const pageOf = (fly) => { const w = whoOf(fly); return w ? w.page : isPartner(fly) ? null : `/traderflies/fly?id=${fly}`; };
  function viewPath(fly) {
    if (!isPartner(fly)) return `/api/vaults/fly/${fly}`;
    const w = whoOf(fly);
    return w ? `/api/partners/${w.partner}/token/${w.n}` : null;
  }
  const readView = (fly) => { const p = viewPath(fly); return p ? api(p) : Promise.resolve(null); };
  /** where a card's change goes: the Fly Wallets' endpoints, or the partner's for its NFTs (no chain moves there) */
  function walletPath(fly, w, what) {
    const who = isPartner(fly) ? whoOf(fly) : null;
    if (isPartner(fly) && !who) throw new Error(t("cantLoad"));
    return who ? `/api/partners/${who.partner}/wallet/${w}/${what}` : `/api/vaults/${w}/${what}`;
  }

  // ---- state ----
  const S = { open: false, fly: null, inbox: null, inboxErr: "", msgs: [], me: null, view: null, who: null, starters: [], err: "", busy: false,
    wait: 0, doing: null, draft: "", localId: -1, loadSeq: 0, act: [] };
  let root = null, timer = null, deskTimer = null, inboxAt = 0, inboxSeq = 0;

  async function loadInbox(force) {
    if (!session()) { inboxSeq++; S.inbox = null; return null; }
    if (!force && S.inbox && Date.now() - inboxAt < 60_000) return S.inbox;
    const who = String(session().wallet || "").toLowerCase();
    if (!force && !S.inbox) {                                 // a page change: the last page's read, up to 2 minutes old
      try {
        const hit = JSON.parse(tab.get("flychat:inbox") || "null");
        if (hit && hit.wallet === who && Date.now() - hit.t < 120_000) { S.inbox = hit.v; inboxAt = hit.t; dot(); return S.inbox; }
      } catch {}
    }
    const my = ++inboxSeq;
    try {
      const flies = (await api("/api/flychat/inbox")).flies || [];
      // a slow read for the previous wallet (or an older read) must not overwrite the newer inbox
      if (my !== inboxSeq || String(session()?.wallet || "").toLowerCase() !== who) return S.inbox;
      S.inbox = flies; S.inboxErr = ""; inboxAt = Date.now();
      tab.set("flychat:inbox", JSON.stringify({ wallet: who, t: inboxAt, v: S.inbox }));
    } catch (e) { if (my === inboxSeq) S.inboxErr = errText(e); }
    dot();
    return S.inbox;
  }
  function unread() { const s = seen(); return (S.inbox || []).filter((f) => isUnread(f, s)).length; }
  function dot() {
    const n = unread();
    for (const b of document.querySelectorAll(".chat-n")) { b.hidden = !n; b.textContent = n > 9 ? "9+" : String(n); }
  }

  /** What the fly did (2026-11-16, the user: the pet "should be showing as notifications/messages the buys, sells etc"):
   *  its filled trades and money moves of the last ACT_DAYS, from the public fly log (mine pet.ts), shown between the
   *  chat's messages as its own short lines. Not stored in the chat; a failed read just leaves them out. */
  const ACT_DAYS = 3, ACT_MAX = 40, ACT_MOVES = ["deposit", "withdraw", "refund", "grant", "release"];
  async function loadActivity(fly) {
    try {
      const r = await fetch(`${NAV.MINE_READ || API}/api/pet/fly/${fly}`);
      if (!r.ok) return;
      const j = await r.json(), since = Date.now() - ACT_DAYS * 86_400_000;
      const money = (n) => `$${Math.abs(Number(n) || 0).toFixed(2)}`;
      const sym = (x) => String(x || "").replace(/^[a-z0-9]+:/i, "").split(".")[0];
      const rows = (j.log || []).filter((x) => x.at >= since && ((x.type === "trade" && x.status === "filled" && !["earn", "gas", "cash"].includes(x.tag))
        || (x.type === "move" && ACT_MOVES.includes(x.kind)))).slice(0, ACT_MAX);
      if (S.fly !== fly) return;
      S.act = rows.map((x) => {
        if (x.type === "move") return { at: x.at, act: true, text: `${x.kind === "withdraw" || x.kind === "release" ? "📤" : "💰"} ${t(`act.${x.kind}`, { usd: money(x.usd) })}` };
        const pnl = x.side !== "buy" && x.pnl_pct != null ? ` · ${x.pnl_pct >= 0 ? "+" : ""}${Number(x.pnl_pct).toFixed(1)}%` : "";
        return { at: x.at, act: true, text: `${x.side === "buy" ? "🟢" : "🔴"} ${t(x.side === "buy" ? "act.buy" : "act.sell", { sym: sym(x.symbol), usd: money(x.usd) })}${pnl}` };
      });
      render();
    } catch { /* offline: the chat works without them */ }
  }
  async function loadChat(fly) {
    void loadActivity(fly);
    const my = ++S.loadSeq;
    try {
      // a partner NFT's view path needs who it is: from the inbox, else after the chat's own read
      const early = viewPath(fly);
      const [r, first] = await Promise.all([api(`/api/flychat/${fly}`), early ? api(early).catch(() => null) : null]);
      if (my !== S.loadSeq || S.fly !== fly) return;
      if (r.who) S.who = r.who;
      const view = first || (early ? null : await readView(fly).catch(() => null));
      if (my !== S.loadSeq || S.fly !== fly) return;
      S.msgs = [...r.messages, ...S.msgs.filter((m) => m.local)].sort((a, b) => a.at - b.at || a.id - b.id);
      S.me = r.me; S.wait = r.me.wait_s; S.err = "";
      if (view) S.view = view;
    } catch (e) { if (my === S.loadSeq) S.err = e instanceof ApiError ? e.message : t("cantLoad"); }
    render();
    deskWatch();
  }
  /** a chat pack: burn the pack's $FLYAI from the signed-in wallet (one transaction), then the server credits it */
  async function buyPack() {
    const me = S.me, fly = S.fly;
    if (!me || !me.pack || S.busy) return;
    const n = me.pack.messages, flyai = me.pack.flyai;
    if (!confirm(t("buyConfirm", { n, flyai: flyai.toLocaleString() }))) return;
    S.busy = true;
    let acct = null;
    try {
      acct = await import(ACCOUNT_JS);
      const word = (x) => x.toString(16).padStart(64, "0");
      // the token's own burn(amount) (2026-11-06, the user: "use the normal pons burn function"): it lowers the supply
      const data = me.pack.burn_fn === "burn" ? "0x42966c68" + word(BigInt(flyai) * 10n ** 18n)
        : "0xa9059cbb" + word(BigInt(me.pack.burn_to)) + word(BigInt(flyai) * 10n ** 18n);
      S.packMsg = t("buyWallet"); render();
      const hash = await acct.transact(FLYAI, data, () => { S.packMsg = t("buyWallet"); render(); }, CHAIN);
      S.packMsg = t("buyWaiting"); render();
      await acct.mined(hash, CHAIN);
      let r = null;
      for (let i = 0; i < 6 && !r; i++) {                // the server reads the receipt: a moment after it's mined
        try { r = await api("/api/flychat/pack", { tx: hash }); }
        catch (e) { if (!(e instanceof ApiError && e.status === 409)) throw e; await new Promise((ok) => setTimeout(ok, 2500)); }
      }
      S.packMsg = "";
      S.err = r ? "" : t("cantLoad");
      if (r && fly === S.fly) S.me = { ...S.me, credits: r.credits, left_today: (S.me.free_left || 0) + r.credits };
    } catch (e) {
      S.packMsg = "";
      S.err = acct && acct.errorText ? acct.errorText(e) : errText(e);
    } finally {
      S.busy = false;
      render();
      if (fly === S.fly) void loadChat(fly);
    }
  }
  function deskWatch() {
    clearInterval(deskTimer);
    if (S.open && S.fly && S.msgs.some((m) => m.desk && m.desk.pending)) deskTimer = setInterval(() => void loadChat(S.fly), 20_000);
  }

  /** a settings card's change over the latest settings (as flypet/src/logic.ts applySettingsCard): only the keys that
   * differ between the card's before and after move, objects merge key by key, a key the card removed stays removed */
  function applyCard(fresh, before, after) {
    const isObj = (x) => x != null && typeof x === "object" && !Array.isArray(x);
    if (!isObj(fresh) || !isObj(after)) return after;
    if (!isObj(before)) return { ...fresh, ...after };
    const out = { ...fresh };
    const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    for (const k of new Set([...Object.keys(before), ...Object.keys(after)])) {
      if (same(before[k], after[k])) continue;
      if (!(k in after)) { delete out[k]; continue; }
      out[k] = isObj(before[k]) && isObj(after[k]) && isObj(out[k]) ? applyCard(out[k], before[k], after[k]) : after[k];
    }
    return out;
  }

  function settingsNow() {
    const v = S.view;
    const s = v && v.settings;
    if (s) return s;
    const st = S.starters.find((x) => x.id === "let_it_fly");
    return st ? st.settings : null;
  }
  function quicks() {
    const s = settingsNow();
    if (!s) return [];
    const keep = (x) => ({ ...x, watch: s.watch || [], ...(s.maker ? { maker: s.maker } : {}) });
    const from = (id) => { const st = S.starters.find((x) => x.id === id); return st ? keep({ ...st.settings, starter: id }) : null; };
    return [
      [t("q.earn"), from("just_earn")], [t("q.letItFly"), from("let_it_fly")], [t("q.safe"), from("safe_majors")], [t("q.stocks"), from("stock_swing")],
      s.trading ? [t("q.pause"), { ...s, trading: false, starter: "custom" }] : [t("q.resume"), { ...s, trading: true, starter: "custom" }],
      [t("q.careful"), s.risk > 1 ? { ...s, risk: s.risk - 1, starter: "custom" } : null],
      [t("q.bolder"), s.risk < 5 ? { ...s, risk: s.risk + 1, starter: "custom" } : null],
      // the picks' presets (2026-11-17, the user: "presets for easier use"; mine flychat.ts PICKS_PRESETS), once it watches tokens
      [t("q.fastSwing"), (s.watch || []).length ? { ...s, picks: { ...(s.picks || {}), ...PICKS_PRESETS.fast } } : null],
      [t("q.grid"), (s.watch || []).length ? { ...s, picks: { ...(s.picks || {}), ...PICKS_PRESETS.grid } } : null],
    ].filter(([, x]) => x);
  }
  function quick(label, after) {
    const before = settingsNow();
    if (!before || !after) return;
    S.msgs.push({ id: S.localId--, at: Date.now(), role: "fly", text: t("quickAsk", { what: label }), local: true,
      card: { kind: "settings", summary: label, before, after }, status: "pending", desk: null });
    render(true);
  }

  // "My proof" (2026-12-08): the fly's last signed day with its proofs, read from the public day view (mine
  // validators.ts dayView), no model and no message used; the same card the chat gives for "proof" (flychat.ts proofCard)
  function proofCardOf(fly, v) {
    const btc = (b) => (b && b.status === "bitcoin" && b.height ? b.height : null), val = v.validation || {}, vd = v.validated || {};
    return { kind: "proof", fly, day: v.day, trades: (v.trades || []).length, root: v.root, validation: val.status || "open",
      verdicts: val.verdicts || 0, said_valid: val.said_valid || 0, anchor: v.anchor && v.anchor.tx ? { tx: v.anchor.tx } : null,
      validated: { in_day: !!vd.in_day, root: vd.root || null, tx: (vd.anchor && vd.anchor.tx) || null },
      bitcoin: { logs: btc(v.bitcoin), validated: btc(vd.bitcoin) },
      links: { day: `/api/validate/fly/${fly}/days/${v.day}`, report: v.report || `/api/validate/fly/${fly}/days/${v.day}/report`, ots: (v.bitcoin && v.bitcoin.ots) || null } };
  }
  async function proofQuick() {
    const fly = S.fly, day = (ms) => new Date(ms).toISOString().slice(0, 10);
    let card = null;
    for (const d of [day(Date.now() - 86_400_000), day(Date.now() - 2 * 86_400_000)]) {
      const r = await fetch(`${API}/api/validate/fly/${fly}/days/${d}`, { signal: AbortSignal.timeout(10_000) }).catch(() => null);
      if (r && r.ok) { card = proofCardOf(fly, await r.json()); break; }
    }
    if (S.fly !== fly) return;
    S.msgs.push({ id: S.localId--, at: Date.now(), role: "fly", text: card ? t("q.proof") : t("cardText.proofNone"), local: true, card, status: null, desk: null });
    render(true);
  }

  async function send(text) {
    const fly = S.fly, s = text.trim();
    if (!s || S.busy || S.wait > 0) return;
    S.busy = true; S.err = ""; S.draft = "";
    // the owner's message goes into the chat at once with the fly "typing"; the saved pair replaces it when it answers
    const id = S.localId--;
    S.msgs.push({ id, at: Date.now(), role: "user", text: s, card: null, status: null, desk: null, local: true, sending: true });
    render(true);
    try {
      const r = await api(`/api/flychat/${fly}`, { text: s, lang: lang() });
      if (S.fly === fly) {
        S.msgs = [...S.msgs.filter((m) => m.id !== id), ...r.messages];
        S.wait = (S.me && S.me.gap_s) || 30;
        // mirror the server's spend order (flychat.ts talk): a free message first, then one off the packs --
        // the reply carries no fresh counts, and free_left/credits gate the counter and the buy-a-pack button
        if (S.me) {
          if (S.me.free_left > 0) S.me.free_left -= 1;
          else if (S.me.credits > 0) S.me.credits -= 1;
          S.me.left_today = Math.max(0, S.me.left_today - 1);
        }
      }
      const row = (S.inbox || []).find((f) => f.fly === fly);
      const last = r.messages[r.messages.length - 1];
      if (row && last) row.last = { at: last.at, role: last.role, text: last.text, card: last.card ? last.card.kind : null, status: last.status };
      if (row) tab.set("flychat:inbox", JSON.stringify({ wallet: String(session().wallet || "").toLowerCase(), t: inboxAt, v: S.inbox }));
      markSeen(fly);
    } catch (e) {
      S.msgs = S.msgs.filter((m) => m.id !== id);
      if (S.fly === fly && !S.draft) S.draft = s;               // give the text back so it can be sent again
      const m = errText(e), w = /wait (\d+)s/.exec(m);
      if (w) S.wait = Number(w[1]); else S.err = m;
    } finally { S.busy = false; S.focus = true; render(true); }
  }

  async function answer(m, ok) {
    const view = S.view, fly = S.fly;
    if (!m.card || !view || !view.wallet || S.doing !== null) return;
    S.doing = m.id; S.err = ""; render();
    const mark = (status) => {
      const x = S.msgs.find((y) => y.id === m.id);
      if (x) { x.status = status; if (status === "approved" && m.card.kind === "watch") x.desk = { pending: true }; }
    };
    const tell = (status) => (m.local ? Promise.resolve() : api(`/api/flychat/${fly}/card/${m.id}`, { status }).catch(() => {}));
    try {
      if (!ok) { await tell("declined"); mark("declined"); return; }
      const c = m.card, w = view.wallet;
      if (c.kind === "settings") {
        // the latest settings with only the card's own change laid over them: saving `after` verbatim would undo
        // anything changed since the card was made (the server replaces the whole document)
        const now = (await readView(fly).catch(() => null)) || view;
        await api(walletPath(fly, w, "settings"), { settings: applyCard(now.settings, c.before, c.after), chain: "robinhood" });
      }
      else if (c.kind === "withdraw") await api(walletPath(fly, w, "withdraw"), { bps: Math.round(c.pct * 100), chain: c.chain });
      else if (c.kind === "move") {
        if (isPartner(fly)) throw new Error("Robinhood Chain only");
        await api(`/api/vaults/${w}/move`, { usd: c.usd, to_chain: c.to_chain, chain: c.chain });
      } else if (c.kind === "nft_sell") {           // one of its minted NFTs into its best offer (vmint.py)
        await api(walletPath(fly, w, "nft"), { slug: c.slug, token_id: c.token_id || "" });
      } else if (c.kind === "nft_buy") {            // a listed NFT bought, at most max_usd (vmint.ask, 2026-12-18)
        await api(walletPath(fly, w, "nft"), { action: "buy", slug: c.slug, token_id: c.token_id || "", max_usd: c.max_usd });
      } else if (c.kind === "nft_bid") {            // a collection offer, live c.hours (vmint.ask, 2026-12-18)
        await api(walletPath(fly, w, "nft"), { action: "bid", slug: c.slug, usd: c.usd, hours: c.hours });
      } else if (c.kind === "watch") {
        const now = (await readView(fly).catch(() => null)) || view;   // the latest settings: add to them, not to an old copy
        const base = now.settings || settingsNow();
        const have = (base && base.watch) || [];
        if (!have.some((x) => String(x).toLowerCase() === String(c.token).toLowerCase()) && have.length >= WATCH_MAX)
          throw new Error(t("watchFull", { n: WATCH_MAX }));   // full: say so, not a card marked approved for a watch that never happens
        const watch = [...new Set([...have, c.token])].slice(0, WATCH_MAX);
        await api(walletPath(fly, w, "settings"), { settings: { ...base, watch }, chain: "robinhood" });
        await api(`/api/flychat/${fly}/watch`, { token: c.token, card: m.id }).catch(() => {});
      }
      await tell("approved"); mark("approved");
      window.dispatchEvent(new CustomEvent("fly:changed", { detail: { fly } }));
      readView(fly).then((v) => { if (v && S.fly === fly) { S.view = v; render(); } }).catch(() => {});
    } catch (e) {
      await tell("failed"); mark("failed");
      S.err = errText(e);
    } finally { S.doing = null; render(); deskWatch(); }
  }

  // ---- open / close ----
  function open(fly, opts) {
    opts = opts || {};
    if (opts.auto && (phone() || tab.get(CLOSED_KEY) === "1")) return;
    tab.set(CLOSED_KEY, "0");
    S.open = true;
    mount();
    void loadInbox(!S.inbox);
    if (fly) enter(Number(fly)); else if (!S.fly) { const last = Number(tab.get(LAST_KEY) || 0); if (last && !opts.inbox) enter(last); else render(); } else render();
    if (!timer) timer = setInterval(() => { if (S.wait > 0) { S.wait--; tickButton(); } }, 1000);
  }
  function close() {
    S.open = false; tab.set(CLOSED_KEY, "1");
    clearInterval(timer); timer = null; clearInterval(deskTimer);
    if (root) root.hidden = true;
    document.documentElement.classList.remove("flychat-full");
  }
  function enter(fly) {
    if (S.fly !== fly) { S.msgs = []; S.act = []; S.me = null; S.view = null; S.who = null; S.err = ""; S.draft = ""; S.wait = 0; }
    S.fly = fly; S.focus = true; tab.set(LAST_KEY, String(fly));
    markSeen(fly);
    render();
    void loadChat(fly);
  }
  function leave() { S.fly = null; S.loadSeq++; tab.set(LAST_KEY, ""); clearInterval(deskTimer); void loadInbox(true).then(render); render(); }

  // ---- drawing ----
  function mount() {
    if (!root) {
      style();
      root = el("div", { class: "flychat", role: "dialog", "aria-label": t("chatsAria") });
      document.body.append(root);
      document.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.open) close(); });
      void textReady.then(() => { if (S.open) render(); });
      void api("/api/vaults/config").then((c) => { S.starters = c.starters || []; if (S.open && S.fly) render(); }).catch(() => {});
    }
    root.hidden = false;
  }
  function head(title, withBack) {
    return el("header", { class: "fcm-head" },
      withBack ? el("button", { class: "fcm-icon", type: "button", "aria-label": t("back"), title: t("back"), onclick: leave }, "←") : null,
      el("b", null, title),
      withBack && pageOf(S.fly) ? el("a", { class: "fcm-page", href: pageOf(S.fly) }, isPartner(S.fly) ? t("nftPage") : t("flyPage"), " ↗") : null,
      el("button", { class: "fcm-icon", type: "button", "aria-label": t("close"), title: t("close"), onclick: close }, "×"));
  }
  function render(scroll) {
    if (!root || !S.open) return;
    document.documentElement.classList.toggle("flychat-full", phone());
    if (!S.fly) return renderInbox();
    const list = root.querySelector(".fcm-list");
    const keepBottom = scroll || !list || list.scrollHeight - list.scrollTop - list.clientHeight < 40;
    const prevTop = list ? list.scrollTop : 0;
    const msgs = el("div", { class: "fcm-list" },
      !S.msgs.length ? el("p", { class: "fcm-hello" }, t("hello")) : null,
      [...S.msgs, ...S.act].sort((a, b) => a.at - b.at).map((m) => m.act ? el("div", { class: "fcm-msg fly fcm-act" }, el("p", null, m.text))
        : el("div", { class: `fcm-msg ${m.role}${m.sending ? " sending" : ""}` }, el("p", null, m.text), m.card ? cardView(m) : null)),
      S.msgs.some((m) => m.sending) ? el("div", { class: "fcm-msg fly fcm-typing", "aria-label": "…" }, el("p", null, el("i"), el("i"), el("i"))) : null);
    const chips = el("div", { class: "fcm-quick" }, quicks().map(([label, s]) => el("button", { type: "button", class: "fcm-chip", onclick: () => quick(label, s) }, label)),
      isPartner(S.fly) ? null : el("button", { type: "button", class: "fcm-chip", onclick: () => void proofQuick() }, t("q.proof")));
    fill(root, head(label(S.fly), true), msgs, chips,
      S.err ? el("p", { class: "fcm-err" }, S.err) : null, el("div", { class: "fcm-formbox" }));
    renderForm();
    msgs.scrollTop = keepBottom ? msgs.scrollHeight : prevTop;
  }
  function renderForm() {
    const box = root && root.querySelector(".fcm-formbox");
    if (!box) return;
    const me = S.me;
    const live = box.querySelector("input");
    if (live) S.draft = live.value;
    const hadFocus = live && document.activeElement === live;
    if (me && !me.can_chat) return box.replaceChildren(el("p", { class: "fcm-note" }, t("needHold")));
    const done = !!me && me.left_today === 0;
    const packBtn = me && me.pack && me.free_left === 0
      ? el("button", { class: "fcm-pack", type: "button", disabled: S.busy, onclick: () => { void buyPack(); } },
        S.packMsg || t("buyPack", { n: me.pack.messages, flyai: me.pack.flyai.toLocaleString() })) : null;
    const counter = !me ? null : me.free_per_day == null
      ? (done ? t("doneToday") : t("left", { n: me.left_today, max: me.per_day || 20, gap: me.gap_s || 30 }))
      : [me.free_left > 0 ? t("freeLeft", { n: me.free_left, max: me.free_per_day }) : t("freeDone", { max: me.free_per_day }),
        me.credits > 0 ? t("packLeft", { n: me.credits }) : "", t("gapNote", { gap: me.gap_s || 30 })].filter(Boolean).join(" · ");
    const input = el("input", { class: "fcm-input", maxlength: String((me && me.max_len) || 300), value: S.draft, enterkeyhint: "send",
      placeholder: me && me.resting ? t("resting") : t("placeholder"), "aria-label": t("placeholder"), disabled: done });
    input.value = S.draft;
    const btn = el("button", { class: "fcm-send", type: "submit", disabled: S.busy || S.wait > 0 || !S.draft.trim() || done },
      S.busy ? "…" : S.wait > 0 ? `${S.wait}s` : t("send"));
    input.addEventListener("input", () => { S.draft = input.value; tickButton(); });
    const form = el("form", { class: "fcm-form", onsubmit: (e) => { e.preventDefault(); void send(input.value); } }, input, btn);
    fill(box, form, me ? el("p", { class: "fcm-fine" }, counter) : null, packBtn);
    if (hadFocus || (S.focus && !phone())) { S.focus = false; input.focus(); input.setSelectionRange(input.value.length, input.value.length); }
  }
  /** the countdown: only the button changes, so typing (and the page's own focus) is left alone */
  function tickButton() {
    const btn = root && root.querySelector(".fcm-send"), input = root && root.querySelector(".fcm-input");
    if (!btn) return;
    const done = !!S.me && S.me.left_today === 0;
    btn.textContent = S.busy ? "…" : S.wait > 0 ? `${S.wait}s` : t("send");
    btn.disabled = S.busy || S.wait > 0 || !((input && input.value) || "").trim() || done;
  }
  function renderInbox() {
    let body;
    if (!session()) body = el("p", { class: "fcm-hello" }, t("signIn"));
    else if (!S.inbox) body = S.inboxErr ? el("p", { class: "fcm-err" }, S.inboxErr) : el("p", { class: "fcm-hello" }, "…");
    else if (!S.inbox.length) body = el("div", { class: "fcm-empty" }, el("p", null, t("noFlies")), el("a", { class: "fcm-chip", href: "/traderflies/" }, t("getFly")));
    else {
      const s = seen();
      body = el("ul", { class: "fcm-inbox" }, S.inbox.map((f) => {
        const last = f.last, unreadNow = isUnread(f, s);
        const preview = !last ? t("noMsgs") : `${last.role === "user" ? `${t("you")}: ` : ""}${last.text || (last.card ? t("card") : "")}`;
        return el("li", null, el("button", { type: "button", class: `fcm-row${unreadNow ? " unread" : ""}`, onclick: () => enter(f.fly) },
          el("span", { class: `fcm-av${f.funded ? " funded" : ""}`, "aria-hidden": "true" },
            f.who && f.who.image ? el("img", { src: f.who.image, alt: "", loading: "lazy" }) : "🪰"),
          el("span", { class: "fcm-row-main" },
            el("span", { class: "fcm-row-top" }, el("b", null, f.who ? `${f.who.name} #${f.who.token}` : t("title", { id: f.fly })), last ? el("small", null, ago(last.at)) : null),
            el("span", { class: "fcm-row-last" }, preview)),
          unreadNow ? el("i", { class: "fcm-dot", "aria-hidden": "true" }) : null));
      }));
    }
    root.replaceChildren(head(t("chats"), false), el("div", { class: "fcm-list" }, body));
  }
  function proofView(c) {
    const TX = "https://robinhoodchain.blockscout.com/tx/", a = (href, text) => el("a", { href, target: "_blank", rel: "noopener" }, text);
    const check = `/quantum?fly=${c.fly}&day=${c.day}#check`;
    return el("div", { class: "fcm-card proof" },
      el("b", null, t("cardText.proof", { day: c.day, n: c.trades })),
      el("small", null, t("cardText.proofSig")),
      el("span", null, c.validation === "valid" ? t("cardText.proofValid", { ok: c.said_valid, n: c.verdicts })
        : c.validation === "invalid" ? t("cardText.proofInvalid") : t("cardText.proofOpen")),
      c.anchor ? a(TX + c.anchor.tx, t("cardText.proofAnchor")) : el("span", null, t("cardText.proofNoAnchor")),
      c.validated.in_day ? (c.validated.tx ? a(TX + c.validated.tx, t("cardText.proofV2Done")) : el("span", null, t("cardText.proofV2"))) : null,
      c.bitcoin.logs ? (c.links.ots ? a(API + c.links.ots, t("cardText.proofBtc", { h: c.bitcoin.logs })) : el("span", null, t("cardText.proofBtc", { h: c.bitcoin.logs })))
        : el("span", null, t("cardText.proofBtcWait")),
      el("span", { class: "fcm-token" }, c.root),
      el("div", { class: "fcm-actions" }, el("a", { class: "fcm-yes", href: check }, t("cardText.proofCheck")),
        a(API + c.links.report, t("cardText.proofReport")), a(API + c.links.day, t("cardText.proofRaw"))));
  }
  function cardView(m) {
    if (m.card.kind === "proof") return proofView(m.card);
    const c = m.card, money = c.kind === "withdraw" || c.kind === "move" || c.kind === "nft_buy" || c.kind === "nft_bid",
      busy = S.doing === m.id;
    const net = (x) => NETS[x] || x;
    return el("div", { class: `fcm-card${money ? " money" : ""}` },
      c.kind === "settings" ? [el("b", null, c.summary), el("ul", null, diff(c.before, c.after).map((l) => el("li", null, l)))] : null,
      c.kind === "withdraw" ? el("b", null, t("cardText.withdraw", { pct: c.pct, chain: net(c.chain) })) : null,
      c.kind === "move" ? el("b", null, t("cardText.move", { usd: c.usd, from: net(c.chain), to: net(c.to_chain) })) : null,
      c.kind === "watch" ? [el("b", null, t("cardText.watch")), el("span", { class: "fcm-token" }, c.token), el("small", null, t("cardText.watchNote"))] : null,
      c.kind === "nft_sell" ? [el("b", null, t("cardText.nftSell", { name: c.name || c.slug })), el("span", { class: "fcm-token" }, c.token_id ? `${c.slug} #${c.token_id}` : c.slug), el("small", null, t("cardText.nftSellNote"))] : null,
      c.kind === "nft_buy" ? [el("b", null, t("cardText.nftBuy", { usd: c.max_usd })), el("span", { class: "fcm-token" }, c.token_id ? `${c.slug} #${c.token_id}` : c.slug), el("small", null, t("cardText.nftBuyNote"))] : null,
      c.kind === "nft_bid" ? [el("b", null, t("cardText.nftBid", { usd: c.usd, hours: c.hours })), el("span", { class: "fcm-token" }, c.slug), el("small", null, t("cardText.nftBidNote"))] : null,
      money && c.kind !== "nft_buy" && c.kind !== "nft_bid" ? el("small", null, t("cardText.moneyNote")) : null,
      m.status === "pending"
        ? el("div", { class: "fcm-actions" },
            el("button", { type: "button", class: "fcm-yes", disabled: busy || !S.view, onclick: () => void answer(m, true) }, busy ? "…" : t("approve")),
            el("button", { type: "button", class: "fcm-no", disabled: busy || !S.view, onclick: () => void answer(m, false) }, t("decline")))
        : el("span", { class: `fcm-status ${m.status || ""}` }, t(`status.${m.status}`)),
      m.desk ? el("small", { class: `fcm-desk ${m.desk.verdict || ""}` }, m.desk.pending ? t("deskPending") : `${t("desk")} ${m.desk.text}`) : null);
  }

  function style() {
    const css = document.createElement("style");
    css.textContent = `
.flychat { position: fixed; right: 16px; bottom: 16px; z-index: 1000; margin: 0; padding: 0; width: min(370px, calc(100vw - 24px)); height: min(560px, calc(100vh - 90px));
  display: flex; flex-direction: column; background: var(--panel, #0a0b0b); color: var(--text, #f4f7f6); border: 1px solid var(--line-2, #2a2f2d);
  border-radius: 16px; box-shadow: 0 18px 50px rgba(0,0,0,.6); overflow: hidden; font: 14px/1.4 var(--sans, "Outfit", "Inter", system-ui, sans-serif); }
.flychat[hidden] { display: none; }
.flychat * { box-sizing: border-box; }
html.flychat-full .flychat { inset: 0; width: auto; height: auto; border-radius: 0; border: 0; }
html.flychat-full body { overflow: hidden; }
.fcm-head { display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-bottom: 1px solid var(--line, #1a1d1c); }
.fcm-head b { flex: 1; font-size: 15px; }
.fcm-icon { background: none; border: 0; color: inherit; font-size: 20px; line-height: 1; padding: 4px 6px; cursor: pointer; border-radius: 8px; }
.fcm-icon:hover { background: rgba(255,255,255,.06); }
.fcm-page { color: var(--mint, #5ef2cc); font-size: 12px; text-decoration: none; }
.fcm-list { flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px; }
.fcm-hello, .fcm-note, .fcm-fine { color: var(--muted, #9ba5a1); font-size: 13px; margin: 0; }
.fcm-fine { font-size: 11px; padding: 0 12px 10px; }
.fcm-pack { margin: 0 12px 12px; width: calc(100% - 24px); padding: 9px 12px; border-radius: 999px; border: 1px solid var(--mint, #5ef2cc);
  background: transparent; color: var(--mint, #5ef2cc); font: 600 13px/1.2 inherit; cursor: pointer; }
.fcm-pack:hover { background: rgba(94,242,204,.08); } .fcm-pack[disabled] { opacity: .6; cursor: wait; }
.fcm-note { padding: 10px 12px; }
.fcm-err { color: var(--red, #ff5c6c); font-size: 12px; margin: 0; padding: 4px 12px; }
.fcm-empty { display: grid; gap: 10px; justify-items: start; color: var(--muted, #9ba5a1); }
.fcm-empty p { margin: 0; }
.fcm-inbox { list-style: none; margin: -12px; padding: 4px 0; }
.fcm-row { width: 100%; display: flex; align-items: center; gap: 10px; padding: 10px 14px; background: none; border: 0; color: inherit; text-align: left;
  cursor: pointer; font: inherit; }
.fcm-row:hover { background: rgba(255,255,255,.05); }
.fcm-av { flex: none; width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center; font-size: 20px; background: var(--panel-2, #121514);
  border: 1px solid var(--line, #1a1d1c); }
.fcm-av.funded { border-color: var(--mint, #5ef2cc); }
.fcm-av img { width: 100%; height: 100%; border-radius: 50%; object-fit: cover; }
.fcm-row-main { flex: 1; min-width: 0; display: grid; gap: 2px; }
.fcm-row-top { display: flex; justify-content: space-between; gap: 8px; }
.fcm-row-top small { color: var(--muted, #9ba5a1); font-size: 11px; }
.fcm-row-last { color: var(--muted, #9ba5a1); font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fcm-row.unread .fcm-row-last { color: var(--text, #f4f7f6); font-weight: 600; }
.fcm-dot { flex: none; width: 9px; height: 9px; border-radius: 50%; background: var(--mint, #5ef2cc); }
.fcm-msg { max-width: 88%; }
.fcm-msg p { margin: 0; padding: 8px 11px; border-radius: 14px; white-space: pre-wrap; overflow-wrap: anywhere; }
.fcm-msg.user { align-self: flex-end; }
.fcm-msg.user p { background: var(--mint, #5ef2cc); color: #000; border-bottom-right-radius: 4px; }
.fcm-msg.fly p { background: var(--panel-2, #121514); border-bottom-left-radius: 4px; }
.fcm-msg.sending p { opacity: .7; }
.fcm-act p { background: transparent !important; border: 1px dashed var(--line, #2a2e2d); color: var(--muted, #9ba5a1); font-size: 12.5px; padding: 5px 10px; }
.fcm-typing p { display: flex; gap: 4px; padding: 11px 12px; }
.fcm-typing i { width: 6px; height: 6px; border-radius: 50%; background: var(--muted, #9ba5a1); animation: fcm-dot 1s infinite ease-in-out; }
.fcm-typing i:nth-child(2) { animation-delay: .15s; } .fcm-typing i:nth-child(3) { animation-delay: .3s; }
@keyframes fcm-dot { 0%, 80%, 100% { opacity: .3; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-3px); } }
.fcm-card { margin-top: 6px; padding: 10px; border: 1px solid var(--line-2, #2a2f2d); border-radius: 12px; display: flex; flex-direction: column; gap: 6px;
  font-size: 13px; background: var(--bg-2, #060707); }
.fcm-card.money { border-color: var(--red, #ff5c6c); }
.fcm-card.proof { border-color: var(--mint, #5ef2cc); font-size: 13px; }
.fcm-card.proof a:not(.fcm-yes) { color: var(--mint, #5ef2cc); }
.fcm-card.proof .fcm-actions { flex-wrap: wrap; align-items: center; gap: 10px; }
.fcm-card.proof a.fcm-yes { text-decoration: none; }
.fcm-card ul { margin: 0; padding-left: 16px; color: var(--muted, #9ba5a1); font: 12px/1.4 var(--mono, ui-monospace, monospace); }
.fcm-card small { color: var(--muted, #9ba5a1); font-size: 11px; }
.fcm-token { font: 11px var(--mono, ui-monospace, monospace); overflow-wrap: anywhere; }
.fcm-actions { display: flex; gap: 8px; }
.fcm-yes, .fcm-no, .fcm-send, .fcm-chip { font: 600 13px/1 var(--sans, inherit); border-radius: 999px; padding: 8px 14px; cursor: pointer; border: 1px solid var(--line-2, #2a2f2d);
  background: transparent; color: inherit; text-decoration: none; display: inline-block; }
.fcm-yes, .fcm-send { background: var(--mint, #5ef2cc); color: #000; border-color: var(--mint, #5ef2cc); }
.fcm-yes:disabled, .fcm-no:disabled, .fcm-send:disabled { opacity: .5; cursor: default; }
.fcm-status { font-size: 12px; color: var(--muted, #9ba5a1); }
.fcm-status.approved { color: var(--mint, #5ef2cc); } .fcm-status.failed { color: var(--red, #ff5c6c); }
.fcm-desk.pass { color: var(--mint, #5ef2cc); } .fcm-desk.fail { color: var(--red, #ff5c6c); }
.fcm-quick { display: flex; gap: 6px; overflow-x: auto; padding: 8px 12px 0; scrollbar-width: none; }
.fcm-quick:empty { display: none; }
.fcm-chip { flex: none; padding: 6px 11px; font-size: 12px; font-weight: 500; }
.fcm-chip:hover { border-color: var(--mint, #5ef2cc); }
.fcm-form { display: flex; gap: 8px; padding: 10px 12px 6px; }
.fcm-input { flex: 1; min-width: 0; font: inherit; font-size: 16px; padding: 8px 12px; border-radius: 999px; border: 1px solid var(--line-2, #2a2f2d);
  background: var(--bg, #000); color: inherit; }
.fcm-input:focus { outline: none; border-color: var(--mint, #5ef2cc); }
`;
    document.head.append(css);
  }

  window.flyChat = { open, close, unread, inbox: loadInbox, isOpen: () => S.open };
  window.addEventListener("flyai-session", () => { S.inbox = null; inboxAt = 0; if (S.open) { void loadInbox(true).then(render); if (S.fly) void loadChat(S.fly); } });
  matchMedia("(max-width: 720px)").addEventListener("change", () => render());
})();
