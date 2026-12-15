/**
 * "Buy $FLYAI" on the token page (token.html #buy; 2026-10-05, the user: a swap on our own site, with a fee). The
 * visitor's own wallet buys $FLYAI with USDG or ETH - or sells it for them ("and vice versa") - on Robinhood Chain
 * through Relay (relay.link; it has no NVDA), which routes the
 * trade through the existing FLYAI pools - nothing of ours holds the money. Relay takes our app fee (FEE_BPS, to
 * FEE_TO) inside the same swap; the fees build up at Relay for FEE_TO to claim.
 *
 * Every transaction Relay hands back is checked before the wallet is asked to sign (the desk's relay.check_steps):
 * it runs on Robinhood Chain, goes to one of Relay's published contracts for it (GET /chains), sends no more coin
 * than the amount paid, and an approve is only of the token paid, to such a contract, for no more than the amount.
 *
 * window.flyRelay (2026-10-07): the same quote + checks for other pages, without this box. The Earn page
 * (assets/earn.js) uses it for its ETH and FLYAI tabs: swap to USDG through Relay, then lend what arrived.
 *
 * Pay from any chain (2026-10-07): ETH or USDC on Base, Arbitrum or Ethereum (or BERA / USDC on Berachain) buys $FLYAI on
 * Robinhood Chain in one step -
 * Relay takes it on that chain and delivers on Robinhood (ORIGINS). The same checks run against Relay's contracts for
 * the chain paid on; the box follows the delivery (Relay's status) after the wallet's transaction.
 *
 * Our own GIGA DEX pool (2026-10-07, the user: "the Swapping to use this one without extra fees (as we take from
 * there)"): USDG <-> FLYAI is also quoted straight from our FLYAI/USDG pool on GIGA DEX (its QuoterV2); when it gives
 * more than Relay's quote (which carries our app fee), the box swaps there through GIGA's SmartRouter with no app fee -
 * we earn the pool's LP fee instead. Its two transactions are built here, to GIGA's router only: approve exactly the
 * amount paid (when the allowance is short), then exactInputSingle to the visitor's own wallet with a 1% floor.
 */
/*
 * The buy flow (2026-10-27, the buy-flow plan):
 *  - the direct route (assets/route.js): USDG / ETH / NVDA -> NVDA -> $FLYAI through Pons' v4 pool in one Universal
 *    Router call, our 0.25% fee inside it. Best price compares it with Relay and our GIGA pool and takes whichever
 *    gives the most $FLYAI; a USDG buy that would need new Permit2 approvals takes it only when it's DIRECT_EDGE_BPS
 *    better (an extra signature costs buyers more than a hair of price). NVDA (Relay has none) only goes direct.
 *  - gas on the chain paid from: USDC from Base / Arbitrum / Ethereum with too little coin there for gas goes through
 *    Relay's gasless permit (one signature, no transaction) when Relay offers it; otherwise the box says so before
 *    the click.
 *  - every step is logged to mine /api/swaplog (quote, route, approved, sent, success / failed and why), and a buy
 *    that went through fires "flyai:bought" (assets/buyweek.js redraws the "You're in" card).
 */
/*
 * Pay from Solana (2026-10-30, flytrade/SOLANA-PLAN.md part A): SOL or USDC on Solana buys $FLYAI on Robinhood Chain through
 * Relay, our app fee included. The Solana wallet pays, so $FLYAI needs an address of the buyer's on Robinhood Chain
 * (#buy-to: their signed-in wallet, or pasted). assets/solana.js checks and simulates the order before the wallet signs,
 * and only loads when someone picks Solana.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const HERE = document.currentScript ? document.currentScript.src : location.href;

  const API = "https://api.relay.link";
  const CHAIN = 4663;
  const CHAIN_HEX = "0x1237";
  const RPC = "https://rpc.mainnet.chain.robinhood.com";
  const EXPLORER = "https://robinhoodchain.blockscout.com";
  const FLYAI = "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C";
  const FEE_TO = "0x625862521777E19Ad54Ce6C7ABeD9Ca54D6589ea";
  const FEE_BPS = 25;                                   // 0.25% (the user, 2026-10-05: 0.5 -> 0.25)
  const PREVIEW_USER = "0x000000000000000000000000000000000000dEaD";   // quotes before a wallet is connected
  const PAY = {
    USDG: { address: "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168", decimals: 6 },
    ETH: { address: "0x0000000000000000000000000000000000000000", decimals: 18 },
    // $FLYAI's main pair (Pons' FLYAI/NVDA pool): buying only, through the direct route (Relay has no NVDA)
    NVDA: { address: "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC", decimals: 18 },
  };
  const FLY = { address: FLYAI, decimals: 18 };
  const DIRECT_ONLY = ["NVDA"];
  const DIRECT_EDGE_BPS = 30n;                          // a USDG buy needing new approvals goes direct only this much better
  const MINE = (window.flyNav && window.flyNav.MINE_API) || "https://flyai-mine.fly.dev";
  // gas on the chain paid from (wei): under this a USDC payment there needs Relay's gasless permit, or coin first
  const GAS_MIN = { 8453: 3n * 10n ** 13n, 42161: 3n * 10n ** 13n, 1: 6n * 10n ** 14n, 80094: 10n ** 16n, 4326: 3n * 10n ** 13n, 56: 3n * 10n ** 14n };
  const SOLANA = 792703809;                             // Relay's id for it
  const SOL_PREVIEW = "HHTEVaETWsabcpHK7zcS7xzqqGhWKKTcfLd93boP4HjN";   // Solana quotes before a wallet is connected
  const SOL_KEEP = 10n ** 7n;                           // Max on SOL leaves 0.01 SOL for fees
  const CHAIN_NAMES = { 8453: "Base", 42161: "Arbitrum", 1: "Ethereum", 80094: "Berachain", 4326: "MegaETH", 56: "BNB Chain", [SOLANA]: "Solana" };
  // the chains a visitor can pay from: their coin and their USDC (public RPCs for the balance line)
  const ORIGINS = {
    4663: { rpc: RPC, explorer: EXPLORER, pay: PAY },
    8453: { rpc: "https://mainnet.base.org", explorer: "https://basescan.org",
            pay: { USDC: { address: "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", decimals: 6 }, ETH: PAY.ETH } },
    42161: { rpc: "https://arb1.arbitrum.io/rpc", explorer: "https://arbiscan.io",
             pay: { USDC: { address: "0xaf88d065e77c8cC2239327C5EDb3A432268e5831", decimals: 6 }, ETH: PAY.ETH } },
    1: { rpc: "https://ethereum-rpc.publicnode.com", explorer: "https://etherscan.io",
         pay: { USDC: { address: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", decimals: 6 }, ETH: PAY.ETH } },
    // 2026-10-07 (the user: buy with BERA from Berachain): its coin is BERA, not ETH; Relay quotes both into $FLYAI
    80094: { rpc: "https://rpc.berachain.com", explorer: "https://berascan.com",
             pay: { BERA: { address: "0x0000000000000000000000000000000000000000", decimals: 18 },
                    USDC: { address: "0x549943e04f40284185054145c6e4e9568c1d3241", decimals: 6 } },
             add: { chainName: "Berachain", rpcUrls: ["https://rpc.berachain.com"], blockExplorerUrls: ["https://berascan.com"],
                    nativeCurrency: { name: "BERA", symbol: "BERA", decimals: 18 } } },
    // 2026-11-10 (the user: Enjoyoors, the MegaETH partner): ETH, USDT or USDm on MegaETH; Relay quotes all three
    4326: { rpc: "https://mainnet.megaeth.com/rpc", explorer: "https://megaeth.blockscout.com",
            pay: { ETH: PAY.ETH, USDT: { address: "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb", decimals: 6 },
                   USDm: { address: "0xfafddbb3fc7688494971a79cc65dca3ef82079e7", decimals: 18 } },
            add: { chainName: "MegaETH", rpcUrls: ["https://mainnet.megaeth.com/rpc"], blockExplorerUrls: ["https://megaeth.blockscout.com"],
                   nativeCurrency: { name: "Ether", symbol: "ETH", decimals: 18 } } },
    // 2026-11-16 (the user: "deposit via bnb"): BNB, USDT or USDC on BNB Chain (its USDT/USDC have 18 decimals)
    56: { rpc: "https://bsc-rpc.publicnode.com", explorer: "https://bscscan.com",
          pay: { USDT: { address: "0x55d398326f99059fF775485246999027B3197955", decimals: 18 },
                 USDC: { address: "0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d", decimals: 18 },
                 BNB: { address: "0x0000000000000000000000000000000000000000", decimals: 18 } },
          add: { chainName: "BNB Smart Chain", rpcUrls: ["https://bsc-dataseed.binance.org"], blockExplorerUrls: ["https://bscscan.com"],
                 nativeCurrency: { name: "BNB", symbol: "BNB", decimals: 18 } } },
    [SOLANA]: { explorer: "https://solscan.io",
                pay: { SOL: { address: "11111111111111111111111111111111", decimals: 9 },
                       USDC: { address: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", decimals: 6 } } },
  };
  const NATIVE_SYMS = ["ETH", "BERA", "SOL", "BNB"];                  // a chain's own coin: no approve, its balance by eth_getBalance
  const isNative = (sym) => NATIVE_SYMS.includes(sym);
  const APPROVE = "0x095ea7b3";
  const allowedCache = {};

  // ---- our FLYAI/USDG pool on GIGA DEX (flytrade/desk/onchain.py GIGA_*; checked on a fork: fills == quotes) ----
  const GIGA = {
    router: "0x57a148316B58C6a20d748a8581Cd416ed7dBE82D", quoter: "0x78cD9561bd33e5A3Bdb6D4A92cE67CB535289655",
    fee: 10000, pool: "0x73d20f446394a477eb9257388df5f6403143af33", slipBps: 100n,
  };
  const word = (v) => (typeof v === "bigint" ? v.toString(16) : String(v).replace(/^0x/, "").toLowerCase()).padStart(64, "0");
  async function call(to, data) {
    const r = await fetch(RPC, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_call", params: [{ to, data }, "latest"] }) });
    const d = await r.json();
    if (d.error) throw new Error(d.error.message);
    return d.result;
  }
  // only USDG <-> FLYAI goes through our pool (ETH would need wrapping first: Relay keeps that)
  const gigaPair = (tin, tout) => {
    const a = [tin.toLowerCase(), tout.toLowerCase()].sort().join();
    return a === [FLYAI.toLowerCase(), PAY.USDG.address.toLowerCase()].sort().join();
  };
  async function gigaQuote(tin, tout, amount) {
    const ret = await call(GIGA.quoter, "0xc6a5026a" + word(tin) + word(tout) + word(amount) + word(BigInt(GIGA.fee)) + word(0n));
    return BigInt("0x" + ret.slice(2, 66));
  }
  async function gigaTxs(user, tin, tout, amount, out) {
    const txs = [];
    const allowance = BigInt(await call(tin, "0xdd62ed3e" + word(user) + word(GIGA.router)));
    if (allowance < amount) txs.push({ to: tin, data: APPROVE + word(GIGA.router) + word(amount), value: "0x0" });
    const minOut = out * (10000n - GIGA.slipBps) / 10000n;
    const single = "04e45aaf" + word(tin) + word(tout) + word(BigInt(GIGA.fee)) + word(user) + word(amount) + word(minOut) + word(0n);
    const deadline = BigInt(Math.floor(Date.now() / 1000) + 600);
    // multicall(uint256 deadline, bytes[] data) with one call: head, the array, its one element
    const len = single.length / 2;
    const data = "0x5ae401dc" + word(deadline) + word(64n) + word(1n) + word(32n) + word(BigInt(len))
      + single.padEnd(Math.ceil(single.length / 64) * 64, "0");
    txs.push({ to: GIGA.router, data, value: "0x0" });
    return txs;
  }

  async function allowed(chainId) {
    chainId = chainId || CHAIN;
    if (allowedCache[chainId]) return allowedCache[chainId];
    const r = await fetch(API + "/chains");
    const c = ((await r.json()).chains || []).find((x) => Number(x.id) === chainId);
    if (!c) throw new Error("Relay does not list chain " + chainId);
    const k = c.contracts || {};
    const calls = new Set([k.approvalProxy, k.erc20Router, k.relayReceiver, ...Object.values(k.v3 || {})]
      .concat(Object.values(c.protocol || {}).map((v) => v && v.depository)).filter(Boolean).map((a) => a.toLowerCase()));
    const solvers = new Set((c.solverAddresses || []).map((a) => a.toLowerCase()));
    return (allowedCache[chainId] = { calls, solvers });
  }

  // a Relay quote into Robinhood Chain, our app fee included: tin (on `origin`, Robinhood by default) -> tout, exact input
  async function relayQuote(user, tin, tout, amount, origin, usePermit, recipient) {
    const r = await fetch(API + "/quote", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        user, recipient: recipient || user, originChainId: origin || CHAIN, destinationChainId: CHAIN,
        originCurrency: tin, destinationCurrency: tout, amount: amount.toString(),
        tradeType: "EXACT_INPUT", appFees: [{ recipient: FEE_TO, fee: String(FEE_BPS) }],
        // gasless (2026-10-27): the token's own permit (EIP-3009 / 2612) signed instead of an approve + deposit
        ...(usePermit ? { usePermit: true } : {}),
      }),
    });
    const d = await r.json();
    if (!r.ok || !d.steps) throw new Error(d.message || "no quote");
    return d;
  }

  // the desk's relay.check_steps, in the browser: the quote's transactions (all on `origin`, the chain paid on), or an error
  async function relayCheck(q, tokenIn, nativeIn, amount, origin) {
    origin = origin || CHAIN;
    const { calls, solvers } = await allowed(origin);
    tokenIn = tokenIn.toLowerCase();
    const txs = [];
    for (const step of q.steps) {
      if (step.kind === "signature" && q.gasless) {        // the gasless permit: checked here, signed in buy()
        for (const it of step.items || []) {
          const sg = (it.data || {}).sign || {}, post = (it.data || {}).post || {}, v = sg.value || {};
          if (sg.signatureKind !== "eip712" || Number((sg.domain || {}).chainId) !== origin ||
              String((sg.domain || {}).verifyingContract || "").toLowerCase() !== tokenIn ||
              !calls.has(String(v.to || v.spender || "").toLowerCase()) || BigInt(v.value || 0) > amount ||
              !/^\/execute\/permits/.test(String(post.endpoint || ""))) throw new Error("an unexpected signature request");
          txs.push({ sign: sg, post });
        }
        continue;
      }
      if (step.kind !== "transaction") throw new Error("unexpected step: " + step.kind);
      for (const it of step.items || []) {
        const d = it.data || {};
        const to = String(d.to || "").toLowerCase(), data = String(d.data || "0x"), value = BigInt(d.value || 0);
        if (Number(d.chainId || origin) !== origin) throw new Error("a transaction on another chain");
        if (value > (nativeIn ? amount : 0n)) throw new Error("it would send more coin than you pay");
        if (data.slice(0, 10).toLowerCase() === APPROVE) {
          const spender = "0x" + data.slice(34, 74).toLowerCase(), allowance = BigInt("0x" + data.slice(74, 138));
          if (to !== tokenIn || !calls.has(spender) || allowance > amount) throw new Error("an unexpected approve");
        } else if (!calls.has(to) && !(solvers.has(to) && data === "0x" && nativeIn)) {
          throw new Error("a call to " + to + ", not one of Relay's contracts");
        }
        txs.push({ to: d.to, data, value: "0x" + value.toString(16) });
      }
    }
    if (!txs.length) throw new Error("no transactions");
    return txs;
  }

  window.flyRelay = { quote: relayQuote, check: relayCheck, FEE_BPS, tokens: { USDG: PAY.USDG, ETH: PAY.ETH, FLYAI: FLY } };
  if (!$("buy")) return;

  const origin = () => Number(($("buy-from") && $("buy-from").value) || CHAIN);
  const onSol = () => origin() === SOLANA;
  const away = () => origin() !== CHAIN;                            // paying on another chain: buying only
  const selling = () => !away() && $("buy-dir").value === "sell";
  const payOf = (sym) => ORIGINS[origin()].pay[sym] || PAY[sym];
  // what the wallet pays and what it gets: [token paid, token got, symbol paid, symbol got]
  const sides = (other) => selling() ? [FLY, PAY[other], "FLYAI", other] : [payOf(other), FLY, other, "FLYAI"];
  // the site's one sign-in (the nav's account menu, mine/web/account.ts): the same signed-in wallet and wallet picker
  // (browser wallets and WalletConnect) on every page; plain window.ethereum only if it can't load (a local copy)
  const ACCOUNT_JS = "/compute/mine/web/account.js";
  let acct = null;
  const loadAcct = () => (acct ? Promise.resolve(acct) : import(ACCOUNT_JS).then((m) => (acct = m)).catch(() => null));

  let en = null;
  const pick = (o, k) => k.split(".").reduce((x, p) => (x == null ? undefined : x[p]), o);
  function t(key, vars) {
    if (window.flyI18n) return window.flyI18n.t("token.buy." + key, vars);
    let v = pick(en, "buy." + key);
    if (typeof v !== "string") return key;
    return v.replace(/\{(\w+)\}/g, (_, k) => (vars && vars[k] != null ? vars[k] : ""));
  }
  const lang = () => (window.flyI18n && window.flyI18n.lang) || "en";
  const fmt = (x, d) => new Intl.NumberFormat(lang(), { maximumFractionDigits: d }).format(x);

  let wallet = null, quote = null, quoteFor = "", timer = null, busy = false;
  // the route (2026-10-07, the user: "the front-end can use our swap for USDG when selecting directly"): "best" takes
  // whichever gives more (our GIGA pool or Relay); "giga" always swaps through our own pool, no app fee
  let route = "best";
  const routable = () => !away() && $("buy-pay").value === "USDG";   // our pool is FLYAI/USDG, on Robinhood
  let bal = null, balFor = "";                         // the paid token's balance (base units) for the wallet
  const GAS_KEEP = 3n * 10n ** 14n;                     // Max on ETH leaves 0.0003 ETH for this swap's gas

  function msg(text, kind, link, help) {
    const el = $("buy-msg");
    el.textContent = text || "";
    el.dataset.kind = kind || "";
    if (link || help) {
      const a = document.createElement("a");
      a.href = link || help; a.target = "_blank"; a.rel = "noopener"; a.textContent = " " + t(link ? "viewTx" : "gasHelp");
      el.appendChild(a);
    }
  }

  // ---- where visitors give up (the buy-flow plan step 5): one row a step to mine, nothing personal but the wallet ----
  const SESSION = Math.random().toString(36).slice(2, 12) + Date.now().toString(36);
  const PAGE = (location.pathname.replace(/^\/|\.html$|\/$/g, "") || "home").replace(/[^a-z]/g, "").slice(0, 16) || "home";
  let quoted = false;
  function routeOf(q) { return !q ? null : q.via === "direct" ? "direct" : q.via === "giga" ? "giga" : q.gasless ? "gasless" : "relay"; }
  function track(step, q, pay, amount, reason) {
    if (step === "quote") { if (quoted) return; quoted = true; }   // the first quote of a visit is enough
    let usd = null;
    try {
      const sym = sides(pay)[2];
      if (amount && (sym === "USDG" || sym === "USDC")) usd = Number(decimalOf(amount, 6, 2));
    } catch (e) { /* no amount */ }
    const body = { session: SESSION, step, wallet: wallet || null, route: routeOf(q), pay: sides(pay || "USDG")[2], chain: origin(),
                   usd, reason: reason ? String(reason).slice(0, 160) : null, page: PAGE };
    try {
      fetch(MINE + "/api/swaplog", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
        keepalive: true }).catch(() => {});
    } catch (e) { /* never in the buyer's way */ }
  }

  function units(amount, decimals) {                    // "12.5" -> 12500000n (no float rounding)
    const [i, f = ""] = String(amount).trim().split(".");
    if (!/^\d*$/.test(i) || !/^\d*$/.test(f) || (i === "" && f === "")) return null;
    return BigInt(i || "0") * 10n ** BigInt(decimals) + BigInt((f + "0".repeat(decimals)).slice(0, decimals) || "0");
  }

  // the better of Relay (our 0.25% app fee in it) and our own GIGA pool (no app fee), for what the visitor gets
  /** The paying wallet's coin on the chain paid from is under what its gas needs (USDC payments only). */
  async function gasLow(user, symIn) {
    if (!away() || isNative(symIn) || !user || user === PREVIEW_USER || !GAS_MIN[origin()]) return false;
    try { return BigInt(await rpc("eth_getBalance", [user, "latest"], ORIGINS[origin()].rpc)) < GAS_MIN[origin()]; }
    catch (e) { return false; }
  }

  // does a direct buy with this token need new approvals (Permit2) from this wallet? (no wallet yet: assume it does)
  async function directSetup(user, q) {
    if (q.sym === "ETH" || !user || user === PREVIEW_USER) return q.sym !== "ETH";
    try { return (await window.flyRoute.txs(user, q.plan)).length > 1; } catch (e) { return true; }
  }

  async function getQuote(user, pay, amount) {
    const [tin, tout, symIn] = sides(pay);
    if (onSol()) return relayQuote(solAddr() || SOL_PREVIEW, tin.address, tout.address, amount, SOLANA, false, toAddr() || PREVIEW_USER);
    if (away()) {                                   // Relay brings it over; with no gas there, its gasless permit
      if (await gasLow(user, symIn)) {
        const g = await relayQuote(user, tin.address, tout.address, amount, origin(), true).catch(() => null);
        if (g && g.steps && g.steps.some((s) => s.kind === "signature")) { g.gasless = true; return g; }
        const q = await relayQuote(user, tin.address, tout.address, amount, origin());
        q.gasLow = true;
        return q;
      }
      return relayQuote(user, tin.address, tout.address, amount, origin());
    }
    if (route === "giga" && routable()) {
      const out = await gigaQuote(tin.address, tout.address, amount);
      if (!(out > 0n)) throw new Error("no quote");
      return { via: "giga", out, amount, tin: tin.address, tout: tout.address, relay: null };
    }
    const direct = !selling() && window.flyRoute ? window.flyRoute.quote(symIn, amount).catch(() => null) : Promise.resolve(null);
    if (DIRECT_ONLY.includes(symIn)) {
      const d = await direct;
      if (!d) throw new Error("no quote");
      return { via: "direct", out: d.out, amount, plan: d, impact: d.impact };
    }
    const [rq, gq, dq] = await Promise.all([
      relayQuote(user, tin.address, tout.address, amount).catch((e) => e),
      gigaPair(tin.address, tout.address) ? gigaQuote(tin.address, tout.address, amount).catch(() => 0n) : Promise.resolve(0n),
      direct,
    ]);
    const relayOut = rq instanceof Error ? 0n : BigInt(rq.details.currencyOut.amount || 0);
    // every route's amount rides along so the box can show the visitor what each gives (2026-10-13 review: "doesn't
    // clearly compare the final amount received")
    const all = { giga: gq, relay: relayOut, direct: dq ? dq.out : 0n };
    const both = [all.giga, all.relay, all.direct].filter((x) => x > 0n).length > 1 ? all : null;
    // the direct route wins on more $FLYAI; with new approvals to sign first, only by DIRECT_EDGE_BPS or more
    const edge = dq && (await directSetup(user, { sym: symIn, plan: dq })) ? DIRECT_EDGE_BPS : 0n;
    const rival = gq > relayOut ? gq : relayOut;
    if (dq && dq.out * 10000n >= rival * (10000n + edge) && dq.out > 0n) {
      return { via: "direct", out: dq.out, amount, plan: dq, impact: dq.impact, both };
    }
    if (gq > 0n && gq >= relayOut) return { via: "giga", out: gq, amount, tin: tin.address, tout: tout.address, relay: rq instanceof Error ? null : rq, both };
    if (rq instanceof Error) throw rq;
    rq.both = both;
    return rq;
  }
  const checked = async (q, pay, amount) => {
    if (q.via === "direct") return window.flyRoute.check(await window.flyRoute.txs(wallet, q.plan), q.plan)
      .map((t) => ({ to: t.to, data: t.data, value: t.value, kind: t.kind }));
    if (q.via === "giga") return gigaTxs(wallet, q.tin, q.tout, amount, q.out);
    const [tin, , symIn] = sides(pay);
    return relayCheck(q, tin.address, isNative(symIn), amount, origin());
  };

  // the fee line follows the route this quote really takes (Best price can land on either)
  const feeText = (q) => (q && q.via === "giga" ? t("noFee") : t("fee", { pct: fmt(FEE_BPS / 100, 2) }));
  function compareLine(q, pay) {
    if (!q.both) return "";
    const [, tout, , sym] = sides(pay), d = sym === "FLYAI" ? 0 : 2;
    const amt = (raw) => fmt(Number(decimalOf(raw, tout.decimals, 8)), d) + " " + (sym === "FLYAI" ? "$FLYAI" : sym);
    // each route that quoted, what it gives (the direct route and Relay with our fee in, our GIGA pool without)
    return [["direct", "cmpDirect"], ["relay", "cmpRelay"], ["giga", "cmpGiga"]]
      .filter(([k]) => q.both[k] > 0n).map(([k, s]) => t(s, { amt: amt(q.both[k]) })).join(" · ");
  }

  function show(q, pay) {
    $("buy-fee").textContent = feeText(q);
    const cmp = $("buy-compare");                    // only token.html has the Best-price comparison line
    if (cmp) cmp.textContent = compareLine(q, pay);
    if (q.via === "direct") {                        // "You get X FLYAI · price impact Y% · route: direct"
      $("buy-out").textContent = fmt(Number(decimalOf(q.out, 18, 2)), 0) + " $FLYAI";
      $("buy-detail").textContent = t("detailDirect", { impact: q.impact == null ? "-" : fmt(q.impact, 2) });
      return;
    }
    if (q.via === "giga") {
      const sym = sides(pay)[3], dec = sides(pay)[1].decimals;
      const got = Number(decimalOf(q.out, dec, 8));
      $("buy-out").textContent = fmt(got, sym === "FLYAI" ? 0 : 2) + " " + (sym === "FLYAI" ? "$FLYAI" : sym);
      const usd = sym === "FLYAI" ? Number(decimalOf(q.amount, 6, 6)) : got;
      $("buy-detail").textContent = t("direct", { usd: fmt(usd, 2) });
      return;
    }
    const out = q.details.currencyOut;
    const got = Number(out.amountFormatted), sym = sides(pay)[3];
    $("buy-out").textContent = fmt(got, sym === "FLYAI" ? 0 : isNative(sym) ? 6 : 2) + " " + (sym === "FLYAI" ? "$FLYAI" : sym);
    const fee = (q.fees && q.fees.app && Number(q.fees.app.amountUsd)) || 0;
    const imp = q.details.totalImpact && Number(q.details.totalImpact.percent);
    $("buy-detail").textContent = t("detail", {
      usd: fmt(Number(out.amountUsd || 0), 2), fee: fmt(fee, 2),
      impact: imp == null || isNaN(imp) ? "-" : fmt(Math.abs(imp), 2),
    }) + " · " + t(q.gasless ? "routeGasless" : "routeRelay");
    // no gas on the chain paid from, and no gasless way there: say so before the click
    if (q.gasLow) msg(t("gasLow", { chain: CHAIN_NAMES[origin()] || "", coin: Object.keys(ORIGINS[origin()].pay).find(isNative) || "ETH" }), "err", null, GAS_HELP);
  }
  const GAS_HELP = "https://relay.link/bridge";

  function refresh() {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const pay = $("buy-pay").value, amount = units($("buy-amount").value, sides(pay)[0].decimals);
      quote = null;
      $("buy-out").textContent = "–";
      $("buy-detail").textContent = "";
      if ($("buy-compare")) $("buy-compare").textContent = "";
      if (!amount || amount <= 0n) return;
      const key = $("buy-dir").value + ":" + pay + ":" + amount + ":" + route + ":" + origin();
      quoteFor = key;
      try {
        const q = await getQuote(wallet || PREVIEW_USER, pay, amount);
        if (quoteFor !== key) return;                  // the amount changed meanwhile
        quote = q;
        msg("");
        show(q, pay);
        track("quote", q, pay, amount);
      } catch (e) {
        if (quoteFor === key) msg(t("noQuote"), "err");
      }
    }, 400);
  }

  // ---- the paid token's balance and the 25 / 50 / 75 / Max buttons (2026-10-05, the user: "like metamask") ----
  async function rpc(method, params, url) {
    const r = await fetch(url || RPC, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) });
    const d = await r.json();
    if (d.error) throw new Error(d.error.message);
    return d.result;
  }

  function decimalOf(raw, decimals, maxFrac) {          // 1234500000n, 6 -> "1234.5" (exact, trimmed)
    const neg = raw < 0n, v = neg ? -raw : raw, one = 10n ** BigInt(decimals);
    let frac = (v % one).toString().padStart(decimals, "0").slice(0, maxFrac).replace(/0+$/, "");
    return (neg ? "-" : "") + (v / one).toString() + (frac ? "." + frac : "");
  }

  function compact(raw, decimals) {                     // what the balance line shows: 12.4M, 1,234.5, 0.0031
    const x = Number(decimalOf(raw, decimals, 8));
    if (x >= 1e6) return new Intl.NumberFormat(lang(), { notation: "compact", maximumFractionDigits: 2 }).format(x);
    return fmt(x, x >= 1000 ? 0 : x >= 1 ? 2 : 6);
  }

  async function loadBalance() {
    const pay = $("buy-pay").value, [tin, , symIn] = sides(pay), key = (onSol() ? solAddr() || "" : wallet || "") + ":" + symIn + ":" + origin();
    const url = ORIGINS[origin()].rpc;
    balFor = key;
    if (onSol()) {
      bal = null;
      const who = solAddr();
      if (who) {
        try {
          const raw = await sol.balance(who, tin.address);
          if (balFor === key) bal = raw;
        } catch (e) { /* no balance line */ }
      }
      if (balFor === key) showBalance();
      return;
    }
    if (!wallet) { bal = null; showBalance(); return; }
    try {
      const raw = isNative(symIn)
        ? await rpc("eth_getBalance", [wallet, "latest"], url)
        : await rpc("eth_call", [{ to: tin.address, data: "0x70a08231" + wallet.slice(2).toLowerCase().padStart(64, "0") }, "latest"], url);
      if (balFor !== key) return;                       // the coin or wallet changed meanwhile
      bal = BigInt(raw);
    } catch (e) {
      if (balFor === key) bal = null;
    }
    showBalance();
  }

  function showBalance() {
    const [tin, , symIn] = sides($("buy-pay").value);
    $("buy-balrow").hidden = bal == null;
    if (bal == null) return;
    const line = t("balance", { amt: compact(bal, tin.decimals) + " " + symIn });
    $("buy-bal").textContent = line;
    // FLYAI staked in FlyStaking isn't in the wallet's balance (no receipt token): say it beside it (staked.js)
    if (symIn !== "FLYAI" || !window.flyStaked) return;
    const who = wallet;
    window.flyStaked(who).then((st) => {
      const note = window.flyStakedNote(st);
      if (note && who === wallet && sides($("buy-pay").value)[2] === "FLYAI") $("buy-bal").textContent = line + " " + note;
    });
  }

  function usePct(pct) {
    // nothing to take a share of yet: say why (PostHog 12-01: rage clicks on Max on /start)
    if (bal == null) return msg(t(wallet ? "pctLoading" : "pctNoWallet"), wallet ? "" : "err");
    if (bal === 0n) return msg(t("pctEmpty", { sym: sides($("buy-pay").value)[2] }), "err");
    const [tin, , symIn] = sides($("buy-pay").value);
    let amt = bal * BigInt(pct) / 100n;
    const keep = onSol() ? SOL_KEEP : GAS_KEEP;
    if (isNative(symIn) && pct === 100) amt = amt > keep ? amt - keep : 0n;
    $("buy-amount").value = decimalOf(amt, tin.decimals, symIn === "USDG" || symIn === "USDC" ? 6 : isNative(symIn) ? 8 : 4);
    refresh();
  }

  async function ensureChain(id) {
    const eth = window.ethereum, hex = "0x" + (id || CHAIN).toString(16);
    if ((await eth.request({ method: "eth_chainId" })).toLowerCase() === hex) return;
    try {
      await eth.request({ method: "wallet_switchEthereumChain", params: [{ chainId: hex }] });
    } catch (e) {
      if (e && e.code !== 4902) throw e;
      const extra = (ORIGINS[id] || {}).add;           // Berachain may be missing from a wallet; Base/Arbitrum/Ethereum aren't
      if (hex !== CHAIN_HEX && !extra) throw e;
      await eth.request({ method: "wallet_addEthereumChain", params: [hex === CHAIN_HEX ? {
        chainId: CHAIN_HEX, chainName: "Robinhood Chain", rpcUrls: [RPC], blockExplorerUrls: [EXPLORER],
        nativeCurrency: { name: "Ether", symbol: "ETH", decimals: 18 } } : { chainId: hex, ...extra }] });
    }
  }

  const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));

  // 2026-10-05 (a real buy): "Nonce provided for the transaction is lower than the current nonce" - the wallet sent
  // the swap right after the approve, before its own node had seen the approve. The same step is asked again a few
  // times, a little later each time; anything else is a real error.
  async function sendStep(tx, id) {
    id = id || CHAIN;
    for (let attempt = 0; ; attempt++) {
      try {
        if (acct) return await acct.transact(tx.to, tx.data, () => {}, id, tx.value);
        return await window.ethereum.request({ method: "eth_sendTransaction", params: [{ from: wallet, ...tx, chainId: "0x" + id.toString(16) }] });
      } catch (e) {
        const why = String((e && (e.shortMessage || e.details || e.message)) || e);
        if (attempt >= 4 || !/nonce/i.test(why)) throw e;
        msg(t("waiting"));
        await sleep(3000 * (attempt + 1));
      }
    }
  }

  async function receipt(hash) {
    for (let i = 0; i < 120; i++) {
      const r = await window.ethereum.request({ method: "eth_getTransactionReceipt", params: [hash] });
      if (r) return r;
      await new Promise((ok) => setTimeout(ok, 2000));
    }
    throw new Error("no receipt yet");
  }

  // ---- a swap in flight survives a reload (2026-11-12): once the wallet has sent the last transaction, its hash (and
  // Relay's request id for a payment from another chain) is kept in this browser until the receipt / delivery is known.
  // The box picks it up again on load, and a wait that runs out says "still pending", never "failed" - so nobody buys
  // twice for a swap that was only slow. ----
  const PENDING_KEY = "flyai-buy-pending";
  const PENDING_MAX = 24 * 3600 * 1000;                 // older than a day: long settled one way or the other
  function pendingGet() {
    try {
      const p = JSON.parse(localStorage.getItem(PENDING_KEY) || "null");
      return p && Date.now() - p.at < PENDING_MAX ? p : null;
    } catch (e) { return null; }
  }
  function pendingSet(p) {
    if (p) warned = false;                              // a new swap in flight warns again
    try { p ? localStorage.setItem(PENDING_KEY, JSON.stringify({ at: Date.now(), ...p })) : localStorage.removeItem(PENDING_KEY); }
    catch (e) { /* private mode: only this page's own wait then */ }
  }
  // forget a swap only if it is still the one kept (a newer swap may have replaced it meanwhile)
  const clearIf = (p) => { const now = pendingGet(); if (now && now.at === p.at) pendingSet(null); };
  const relayId = (q) => (q && q.steps && q.steps[0] && q.steps[0].requestId) || null;
  async function rpcReceipt(chainId, hash) {
    const r = await fetch(ORIGINS[chainId].rpc, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_getTransactionReceipt", params: [hash] }) });
    return (await r.json()).result || null;
  }
  const say = (...a) => { if (!busy) msg(...a); };    // a resumed check never talks over a new swap

  // a swap from an earlier visit (or one whose wait ran out): follow it to the end, then forget it
  let watching = false;
  async function watchPending() {
    const p = pendingGet();
    if (!p || watching) return;
    watching = true;
    try {
      say(t("resuming"), "", p.link);
      if (p.hash && ORIGINS[p.chain]) {
        let r = null;
        for (let i = 0; i < 360 && !r; i++) {           // up to 30 min, then the next visit asks again
          r = await rpcReceipt(p.chain, p.hash).catch(() => null);
          if (!r) await sleep(5000);
        }
        if (!r) { say(t("stillPending"), "", p.link); return; }
        if (r.status !== "0x1") { clearIf(p); say(t("failed", { why: "the transaction failed" }), "err", p.link); return; }
      }
      if (p.id && p.chain !== CHAIN) {
        say(t("arriving"), "", p.link);
        const s = await delivered({ steps: [{ requestId: p.id }] });
        if (s === "pending") { say(t("arrivingSoon"), "ok", p.link); return; }
        clearIf(p);
        if (s === "failure" || s === "refund") { say(t("notDelivered"), "err", p.link); return; }
      } else {
        clearIf(p);
      }
      say(t("done"), "ok", p.link);
      if (!p.sell) window.dispatchEvent(new CustomEvent("flyai:bought", { detail: { wallet: p.wallet } }));
      loadBalance();
    } finally {
      watching = false;
    }
  }

  // Buy while an earlier swap is still unconfirmed: the first click warns, a second click buys anyway
  let warned = false;
  function pendingBlocks() {
    const p = pendingGet();
    if (!p || warned) return false;
    warned = true;
    msg(t("pendingWarn"), "err", p.link);
    return true;
  }

  // a payment from another chain: Relay delivers on Robinhood a few seconds after the wallet's transaction
  async function delivered(q) {
    const id = q.steps && q.steps[0] && q.steps[0].requestId;
    if (!id) return "unknown";
    for (let i = 0; i < 90; i++) {
      try {
        const r = await fetch(API + "/intents/status/v2?requestId=" + id);
        const s = (await r.json()).status;
        if (s === "success" || s === "failure" || s === "refund") return s;
      } catch (e) { /* the next try */ }
      await sleep(4000);
    }
    return "pending";
  }

  const label = () => {
    // no wallet yet: always "Connect wallet" - the sign-in's picker has WalletConnect, so a browser without a wallet
    // extension can still connect from a phone (2026-10-13 review: "No wallet found" was a dead end on the button)
    $("buy-go").textContent = onSol() ? (solAddr() ? t("buy") : t("connectSol")) : !wallet ? t("connect") : selling() ? t("sell") : t("buy");
  };

  // card / Apple Pay (2026-11-18, the user: "buy flyai ... with card ... for the user itself"): Meld's checkout (the one Reown
  // AppKit opens; its public key, our Reown project) sells USDG on Robinhood Chain to the buyer's own wallet, which this
  // box then swaps for $FLYAI. No wallet connected: Meld asks for the address.
  const MELD_KEY = "WXETMuFUQmqqybHuRkSgxv:25B8LJHSfpG6LVjR2ytU5Cwh7Z4Sch2ocoU", REOWN_PROJECT = "cef28742a48f04534ae188bccd21c43a";
  function cardUrl() {
    const n = Number((($("buy-amount") && $("buy-amount").value) || "").replace(",", "."));
    const usd = $("buy-pay") && $("buy-pay").value === "USDG" && n >= 20 && n <= 20000 ? Math.round(n) : 100;
    const q = new URLSearchParams({ publicKey: MELD_KEY, destinationCurrencyCode: "USDG_ROBINHOOD", sourceAmount: String(usd),
      sourceCurrencyCode: "USD", externalCustomerId: REOWN_PROJECT });
    if (wallet) q.set("walletAddress", wallet);
    return "https://meldcrypto.com/?" + q.toString();
  }
  // after a card purchase the box is set up for the swap (buy $FLYAI with USDG on Robinhood Chain) and watches the
  // wallet: when the USDG lands, it says so - one tap on Buy swaps it (2026-11-18, the user: "then swap inside")
  let cardWatch = null;
  function setVal(id, v) { const el = $(id); if (el && el.value !== v) { el.value = v; el.dispatchEvent(new Event("change")); } }
  function watchCard() {
    setVal("buy-dir", "buy"); setVal("buy-from", "4663"); setVal("buy-pay", "USDG");
    if (cardWatch || !wallet) return;
    const start = Date.now(), before = bal;
    cardWatch = setInterval(async () => {
      if (Date.now() - start > 45 * 60 * 1000) { clearInterval(cardWatch); cardWatch = null; return; }
      await loadBalance().catch(() => {});
      if (bal != null && before != null && bal > before && $("buy-pay").value === "USDG") {
        clearInterval(cardWatch); cardWatch = null;
        msg(t("cardArrived"), "ok");
      }
    }, 20000);
  }
  document.addEventListener("click", (e) => {
    const a = e.target && e.target.closest && e.target.closest("#buy-card");
    if (a) { a.href = cardUrl(); watchCard(); }
  }, true);

  async function connect() {
    const a = await loadAcct();
    if (a) {                                            // the nav's sign-in: its picker, its session
      const w = await a.requireWallet();
      if (!w) return false;
      wallet = w;
      label();
      loadBalance();
      return true;
    }
    if (!window.ethereum) { msg(t("noWallet"), "err"); return false; }
    const accs = (await window.ethereum.request({ method: "eth_requestAccounts" })) || [];
    if (!accs.length) return false;
    wallet = accs[0];
    label();
    loadBalance();
    return true;
  }

  // ---- paying from Solana (assets/solana.js): its own wallet, and an address on Robinhood Chain for the $FLYAI ----
  let sol = null, solWallet = null, solAcct = null, toAuto = true;
  const loadSol = () => (sol ? Promise.resolve(sol) : import(new URL("solana.js?v=20261215a", HERE).href).then((m) => (sol = m)));
  const solAddr = () => (solAcct ? solAcct.address : null);
  function toAddr() {
    const v = (($("buy-to") && $("buy-to").value) || "").trim();
    return /^0x[0-9a-fA-F]{40}$/.test(v) && !/^0x0{40}$/.test(v) ? v : null;
  }
  // the buyer's own address, when we can know it: the signed-in wallet, else the EVM side of a wallet like Phantom
  async function fillTo() {
    const box = $("buy-to");
    if (!box || !toAuto) return;
    let who = wallet;
    if (!who && window.phantom && window.phantom.ethereum) {
      who = await window.phantom.ethereum.request({ method: "eth_accounts" }).then((a) => a && a[0]).catch(() => null);
    }
    if (who && toAuto) { box.value = who; refresh(); }
  }
  // which wallet pays is the buyer's choice (2026-10-31, the user: it opened an installed Backpack instead of asking - the
  // first wallet the browser reports isn't the one they use): with several, they pick; the choice is remembered here
  const SOL_CHOICE = "flySolWallet";
  function solChoice(name) {
    try {
      if (name) localStorage.setItem(SOL_CHOICE, name);
      return localStorage.getItem(SOL_CHOICE);
    } catch (e) { return null; }
  }
  function drawSolWallets(list) {
    const box = $("buy-solw");
    // no wallet in this browser, on a phone: open this page in a wallet app's own browser
    const apps = !list.length && sol.isPhone() ? sol.appLinks(location.href) : [];
    box.hidden = list.length < 2 && !apps.length;
    if (apps.length) {
      box.replaceChildren(...apps.map((w) => Object.assign(document.createElement("a"), { href: w.href, textContent: w.name, rel: "noopener" })));
      return;
    }
    box.replaceChildren(...(list.length < 2 ? [] : list.map((w) => {
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("aria-pressed", String(!!solAcct && !!solWallet && w.name === solWallet.name));
      if (w.icon) {
        const img = document.createElement("img");
        img.src = w.icon;
        img.alt = "";
        b.append(img);
      }
      b.append(w.name);
      b.addEventListener("click", () => {
        solWallet = w;
        solAcct = null;
        bal = null;
        showBalance();
        label();
        connectSol().catch(() => msg(t("cancelled"), "err"));
      });
      return b;
    })));
  }
  // silent: only the wallet chosen here before, and it doesn't open it; else nothing happens until the buyer picks
  async function connectSol(silent) {
    await loadSol();
    const list = sol.wallets(), chosen = solChoice();
    const known = (name) => list.find((w) => w.name === name);
    solWallet = (solWallet && known(solWallet.name)) || known(chosen) || (list.length === 1 ? list[0] : null);
    drawSolWallets(list);
    if (!list.length) {
      if (!silent) msg(t(sol.isPhone() ? "solOpenIn" : "noSolWallet"), sol.isPhone() ? "" : "err");
      return false;
    }
    if (!solWallet) {
      if (!silent) msg(t("solPick"));
      return false;
    }
    if (silent && solWallet.name !== chosen) return false;
    solAcct = await sol.connect(solWallet, silent).catch((e) => { if (!silent) throw e; return null; });
    if (solAcct) {
      solChoice(solWallet.name);
      msg("");
    }
    drawSolWallets(list);
    label();
    loadBalance();
    fillTo();
    if (solAcct) refresh();
    return !!solAcct;
  }

  async function buySol() {
    if (busy) return;
    try {
      if (!solAddr() && !(await connectSol())) return;
    } catch (e) {
      msg(t("cancelled"), "err");
      return;
    }
    const pay = $("buy-pay").value, amount = units($("buy-amount").value, sides(pay)[0].decimals), to = toAddr();
    if (!amount || amount <= 0n) { msg(t("enterAmount"), "err"); return; }
    if (!to) { msg(t("solToNeeded"), "err"); $("buy-to").focus(); return; }
    if (pendingBlocks()) return;
    busy = true;
    $("buy-go").disabled = true;
    let q = null, inFlight = null;                       // inFlight: the link to a sent transaction not yet settled
    try {
      const [tin] = sides(pay), user = solAddr();
      msg(t("quoting"));
      const [have, gas] = await Promise.all([sol.balance(user, tin.address), sol.balance(user)]);
      if (have < amount + (isNative(pay) ? sol.MIN_GAS : 0n)) {
        track("failed", null, pay, amount, "not enough " + pay);
        msg(t("solShort", { coin: pay }), "err");
        return;
      }
      if (gas < sol.MIN_GAS) {
        track("gas_low", null, pay, amount, "no gas on Solana");
        msg(t("gasLow", { chain: "Solana", coin: "SOL" }), "err");
        return;
      }
      q = await relayQuote(user, tin.address, FLYAI, amount, SOLANA, false, to);
      msg("");
      show(q, pay);
      track("route", q, pay, amount);
      const tx = await sol.prepare(q, { user, recipient: to, tokenIn: tin.address, tokenOut: FLYAI, chainOut: CHAIN, amount });
      msg(t("confirm", { n: 1, of: 1 }));
      const sig = await sol.send(solWallet, solAcct, tx);
      inFlight = ORIGINS[SOLANA].explorer + "/tx/" + sig;
      pendingSet({ chain: SOLANA, id: relayId(q), link: inFlight, wallet: to });
      track("sent", q, pay, amount);
      msg(t("waiting"));
      await sol.landed(sig);
      msg(t("arriving"));
      const s = await delivered(q);
      if (s === "failure" || s === "refund") { inFlight = null; pendingSet(null); throw new Error(t("notDelivered")); }
      if (s === "success") pendingSet(null);           // still on its way: kept, the next visit checks it again
      inFlight = null;
      msg(s === "success" ? t("done") : t("arrivingSoon"), "ok", ORIGINS[SOLANA].explorer + "/tx/" + sig);
      track("success", q, pay, amount);
      window.dispatchEvent(new CustomEvent("flyai:bought", { detail: { wallet: to } }));
      loadBalance();
    } catch (e) {
      if (inFlight) {                                    // sent, only the wait broke: it can still land
        msg(t("stillPending"), "", inFlight);
        setTimeout(watchPending, 0);
        return;
      }
      const why = (e && e.message) || String(e);
      const cancelled = (e && e.code === 4001) || /rejected|denied|cancel/i.test(why);
      track(cancelled ? "cancelled" : "failed", q, pay, amount, why);
      msg(cancelled ? t("cancelled") : t("failed", { why }), "err");
    } finally {
      busy = false;
      $("buy-go").disabled = false;
    }
  }

  function addSolana() {
    const from = $("buy-from");
    if (!from) return;
    from.add(new Option("Solana", String(SOLANA)));
    const row = document.createElement("div");
    row.className = "buy-to";
    row.id = "buy-to-row";
    row.hidden = true;
    row.innerHTML = '<div id="buy-solw" class="buy-solw" role="group" aria-label="Solana wallet" hidden></div>'
      + '<label class="buy-in" for="buy-to"></label>'
      + '<span class="buy-field"><input id="buy-to" type="text" autocomplete="off" spellcheck="false" placeholder="0x…">'
      + '<button type="button" id="buy-to-use"></button></span><p class="buy-why"></p>';
    row.querySelector("label").textContent = t("solTo");
    row.querySelector("button").textContent = t("solToUse");
    row.querySelector("p").textContent = t("solToNote");
    $("buy-go").parentElement.before(row);
    $("buy-to").addEventListener("input", () => { toAuto = false; refresh(); });
    $("buy-to-use").addEventListener("click", async () => {
      if (!wallet && !(await connect().catch(() => false))) return;
      $("buy-to").value = wallet;
      toAuto = true;
      refresh();
    });
    from.addEventListener("change", () => {
      row.hidden = !onSol();
      const box = $("buy-amount");                       // the default $25 of USDC isn't 25 SOL
      if (onSol() && $("buy-pay").value === "SOL" && box.value === "25") { box.value = "0.25"; refresh(); }
      if (onSol()) connectSol(true).catch(() => {});
    });
    $("buy-pay").addEventListener("change", () => {
      const box = $("buy-amount");
      if (!onSol()) return;
      if ($("buy-pay").value === "SOL" && box.value === "25") box.value = "0.25";
      if ($("buy-pay").value === "USDC" && box.value === "0.25") box.value = "25";
      refresh();
    });
  }

  async function buy() {
    if (onSol()) return buySol();
    if (busy) return;
    if (!wallet && !(await connect())) return;
    const pay = $("buy-pay").value, amount = units($("buy-amount").value, sides(pay)[0].decimals);
    if (!amount || amount <= 0n) { msg(t("enterAmount"), "err"); return; }
    if (pendingBlocks()) return;
    busy = true;
    $("buy-go").disabled = true;
    let q = null, inFlight = null;                       // inFlight: the link to a sent transaction not yet settled
    try {
      const from = origin();
      if (!acct) await ensureChain(from);              // the shared wallet kit switches chains itself
      msg(t("quoting"));
      q = await getQuote(wallet, pay, amount);        // a fresh quote for this wallet
      msg("");
      show(q, pay);
      if (q.gasLow) { track("gas_low", q, pay, amount, "no gas on " + from); return; }   // the box already says what's needed
      track("route", q, pay, amount);
      const txs = await checked(q, pay, amount);
      let last = null;
      for (let i = 0; i < txs.length; i++) {
        if (i > 0) await sleep(2500);                    // let the wallet's node see the approve before the swap
        msg(t("confirm", { n: i + 1, of: txs.length }));
        if (txs[i].sign) {                               // the gasless permit: a signature, posted to Relay
          const sg = txs[i].sign;
          const typed = { domain: sg.domain, types: sg.types, primaryType: sg.primaryType, message: sg.value };
          const sig = acct ? await acct.signTyped(typed)
            : await window.ethereum.request({ method: "eth_signTypedData_v4", params: [wallet, JSON.stringify({
              ...typed, types: { EIP712Domain: [{ name: "name", type: "string" }, { name: "version", type: "string" },
                { name: "chainId", type: "uint256" }, { name: "verifyingContract", type: "address" }], ...sg.types } })] });
          const p = txs[i].post;
          const r = await fetch(API + p.endpoint + (p.endpoint.includes("?") ? "&" : "?") + "signature=" + sig, {
            method: p.method || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(p.body || {}) });
          if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).message) || "Relay refused the signature");
          if (i === txs.length - 1 && relayId(q)) {      // the permit was the payment: Relay's id is what to follow
            inFlight = ORIGINS[from].explorer;
            pendingSet({ chain: from, id: relayId(q), link: null, wallet, sell: selling() });
          }
          track("sent", q, pay, amount);
          continue;
        }
        last = await sendStep(txs[i], from);
        if (i === txs.length - 1) {                      // the swap itself is out: keep it until it settles
          inFlight = ORIGINS[from].explorer + "/tx/" + last;
          pendingSet({ chain: from, hash: last, id: from !== CHAIN ? relayId(q) : null, link: inFlight, wallet, sell: selling() });
        }
        track(i < txs.length - 1 ? "approved" : "sent", q, pay, amount);
        msg(t("waiting"));
        let ok = true;
        if (acct) {
          await acct.mined(last, from).catch((e) => {    // throws if it reverted (or the wait ran out)
            if (/revert|failed on-chain/i.test(String((e && (e.shortMessage || e.message)) || e))) ok = false;
            else throw e;
          });
        } else {
          ok = (await receipt(last)).status === "0x1";
        }
        if (!ok) {
          if (i === txs.length - 1) { inFlight = null; pendingSet(null); }
          throw new Error("the transaction failed");
        }
      }
      if (from !== CHAIN) {                            // Relay brings it over to Robinhood Chain
        msg(t("arriving"));
        const s = await delivered(q);
        if (s === "failure" || s === "refund") { inFlight = null; pendingSet(null); throw new Error(t("notDelivered")); }
        if (s === "success") pendingSet(null);         // still on its way: kept, the next visit checks it again
        inFlight = null;
        msg(s === "success" ? t("done") : t("arrivingSoon"), "ok", last ? ORIGINS[from].explorer + "/tx/" + last : null);
      } else {
        inFlight = null;
        pendingSet(null);
        msg(t("done"), "ok", EXPLORER + "/tx/" + last);
      }
      track("success", q, pay, amount);
      if (!selling()) window.dispatchEvent(new CustomEvent("flyai:bought", { detail: { wallet } }));
      loadBalance();
    } catch (e) {
      if (inFlight) {                                    // sent, only the wait broke: it can still land
        msg(t("stillPending"), "", inFlight.includes("/tx/") ? inFlight : null);
        setTimeout(watchPending, 0);
        return;
      }
      const why = acct ? acct.errorText(e) : (e && e.message) || String(e);
      const cancelled = (e && (e.code === 4001 || (e.cause && e.cause.code === 4001))) || /rejected|denied|cancel/i.test(why);
      track(cancelled ? "cancelled" : "failed", q, pay, amount, why);
      msg(cancelled ? t("cancelled") : t("failed", { why }), "err");
    } finally {
      busy = false;
      $("buy-go").disabled = false;
    }
  }

  function showRoute() {
    const box = $("buy-route");
    if (box) {
      box.hidden = !routable();
      for (const b of box.querySelectorAll("[data-route]")) b.setAttribute("aria-checked", String(b.dataset.route === route));
    }
    $("buy-fee").textContent = route === "giga" && routable() ? t("noFee") : t("fee", { pct: fmt(FEE_BPS / 100, 2) });
    // 2026-10-16 brief ("explain the fee and routing consequence beside each option, before the visitor commits"):
    // with a choice, each route card carries its own note; without one, this line says Relay routes it and its fee
    const help = $("buy-routehelp");
    // on Robinhood every quote's own line says its route (direct / Relay / GIGA, 2026-10-27): the note is for other chains
    if (help) help.hidden = !away();
  }

  function start() {
    if (!$("buy-amount")) return;   // pages that only borrow window.flyRelay (the Earn page) have no buy box
    addSolana();
    $("buy-amount").addEventListener("input", refresh);
    for (const b of document.querySelectorAll("#buy-route [data-route]")) {
      b.addEventListener("click", () => { route = b.dataset.route; showRoute(); refresh(); });
    }
    const sym = () => { $("buy-paysym").textContent = selling() ? "FLYAI" : $("buy-pay").value; };
    $("buy-pay").addEventListener("change", () => { sym(); showRoute(); refresh(); loadBalance(); });
    // the chain paid on: its own coins (USDC instead of USDG away from Robinhood), buying only
    const fillPay = () => {
      const keep = $("buy-pay").value;
      const syms = Object.keys(ORIGINS[origin()].pay);
      $("buy-pay").innerHTML = syms.map((s) => '<option value="' + s + '">' + s + "</option>").join("");
      $("buy-pay").value = syms.includes(keep) ? keep
        : keep === "USDG" || keep === "USDC" ? (syms.find((s) => s === "USDC") || syms[0]) : (syms.find(isNative) || syms[0]);
      if (away() && $("buy-dir").value === "sell") $("buy-dir").value = "buy";
      $("buy-dir").querySelector('option[value="sell"]').disabled = away();
    };
    if ($("buy-from")) $("buy-from").addEventListener("change", () => { fillPay(); sym(); showRoute(); label(); refresh(); loadBalance(); });
    for (const b of document.querySelectorAll("#buy [data-pct]")) b.addEventListener("click", () => usePct(Number(b.dataset.pct)));
    // NVDA is buying only (the direct route); selling into it isn't offered
    const directOnly = () => {
      for (const o of $("buy-pay").options) if (DIRECT_ONLY.includes(o.value)) o.disabled = selling();
      if (selling() && DIRECT_ONLY.includes($("buy-pay").value)) $("buy-pay").value = "USDG";
    };
    $("buy-dir").addEventListener("change", () => {
      directOnly();
      const sell = selling();
      $("buy-amount").value = sell ? "100000" : "25";
      $("buy-with").textContent = sell ? t("for") : t("with");
      sym();
      label();
      refresh();
      loadBalance();
    });
    sym();
    $("buy-go").addEventListener("click", buy);
    // signed in already (the nav's session): show Buy at once, then follow sign-ins and sign-outs on any page/tab
    const s = window.flyNav && window.flyNav.session && window.flyNav.session();
    if (s && s.wallet) wallet = s.wallet;
    loadAcct().then((a) => { if (a) a.onAccount((w) => { wallet = w; label(); refresh(); loadBalance(); if (onSol()) fillTo(); }); else label(); });
    label();
    loadBalance();
    showRoute();
    refresh();
    watchPending();                                     // a swap left mid-way on an earlier visit
  }

  if (window.flyI18n) start();
  else {
    let started = false;
    const go = () => { if (!started) { started = true; start(); } };
    window.addEventListener("i18n:ready", go);
    fetch("assets/i18n/en/token.json").then((r) => r.json()).then((d) => { en = d; setTimeout(go, 1500); }).catch(() => {});
  }
})();
