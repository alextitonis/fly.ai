/**
 * Paying for $FLYAI from Solana in the swap box (2026-10-30, flytrade/SOLANA-PLAN.md part A). Loaded by buy.js only when
 * someone picks Solana, so normal page loads stay light. No library: a Relay order is a short list of instructions plus
 * one lookup table, and everything here is checked by a simulation before the wallet is asked to sign.
 *
 * Relay's answer can't be read like an EVM transaction (relayCheck in buy.js), so a Solana order gets its own checks:
 *  - the quote says what was asked: this payer, this recipient, $FLYAI on Robinhood Chain, paid in this token, this amount
 *  - only Relay's depository (matched against GET /chains) and harmless helper programs run, and only the payer signs
 *  - a simulation on a public RPC: it succeeds, and the wallet loses no more than the amount paid (plus fees in SOL) -
 *    in the token paid with, and in no other token the transaction can debit
 *
 * Wallets are found through the Wallet Standard (Phantom, Solflare, Backpack, ...), which takes the transaction as bytes.
 */

const ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const NATIVE_MINT = "11111111111111111111111111111111";            // how Relay names SOL
const COMPUTE_BUDGET = "ComputeBudget111111111111111111111111111111";
const MEMO = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr";
const FEE_ROOM = 10_000_000n;                                      // 0.01 SOL: network fee + account rent, at the most
const MAX_TX = 1232;
const STD_CHAIN = "solana:mainnet";
export const MIN_GAS = 2_000_000n;                                 // 0.002 SOL: under this a payment can't pay its fee
// public endpoints that answer browsers, checked 10-30 (the RPC cost rules: no paid key for a page view). Solana's own
// api.mainnet-beta refuses browsers (403), publicnode has no getTokenAccountsByOwner (so tokenAccounts derives the address)
const RPCS = ["https://solana-rpc.publicnode.com", "https://public.rpc.solanavibestation.com"];
const TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
const TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";
const WSOL_MINT = "So11111111111111111111111111111111111111112";   // wrapped SOL: a SOL payment may pass through it
const SOLANA_CHAIN = 792703809;                                    // Relay's id for Solana (buy.js SOLANA)
const ATA_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL";
const ED_P = 2n ** 255n - 19n, ED_D = 37095705934669439343138083508754565189542113879843219016388785533085940283555n;

export function b58decode(s) {
  let n = 0n;
  for (const c of s) {
    const i = ALPHABET.indexOf(c);
    if (i < 0) throw new Error("not base58");
    n = n * 58n + BigInt(i);
  }
  const out = [];
  while (n > 0n) { out.unshift(Number(n & 255n)); n >>= 8n; }
  for (const c of s) { if (c !== "1") break; out.unshift(0); }
  return Uint8Array.from(out);
}

export function b58encode(bytes) {
  let n = 0n;
  for (const b of bytes) n = (n << 8n) + BigInt(b);
  let s = "";
  while (n > 0n) { s = ALPHABET[Number(n % 58n)] + s; n /= 58n; }
  for (const b of bytes) { if (b !== 0) break; s = "1" + s; }
  return s;
}

const hexBytes = (h) => Uint8Array.from((String(h).replace(/^0x/, "").match(/../g) || []).map((x) => parseInt(x, 16)));
const toB64 = (bytes) => btoa(String.fromCharCode(...bytes));
const fromB64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

export async function rpc(method, params) {
  let last = null;
  for (const url of RPCS) {
    try {
      const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) });
      const d = await r.json();
      if (d.error) throw new Error(d.error.message || "RPC error");
      return d.result;
    } catch (e) { last = e; }
  }
  throw last || new Error("no Solana RPC");
}

/** A wallet's SOL (mint null) or token balance, in base units. */
export async function balance(owner, mint) {
  if (!mint || mint === NATIVE_MINT) return BigInt((await rpc("getBalance", [owner, { commitment: "confirmed" }])).value);
  return (await tokenAccounts(owner, mint)).reduce((sum, a) => sum + a.amount, 0n);
}

function powMod(b, e, m) {
  let r = 1n;
  for (b %= m; e > 0n; e >>= 1n, b = b * b % m) if (e & 1n) r = r * b % m;
  return r;
}

/** Is this 32-byte value a point on the ed25519 curve? (A derived address must not be: no key can exist for it.) */
function onCurve(bytes) {
  let y = 0n;
  for (let i = 31; i >= 0; i--) y = (y << 8n) + BigInt(i === 31 ? bytes[i] & 0x7f : bytes[i]);
  if (y >= ED_P) return false;
  const y2 = y * y % ED_P, u = (y2 - 1n + ED_P) % ED_P, v = (ED_D * y2 + 1n) % ED_P;
  const x2 = u * powMod(v, ED_P - 2n, ED_P) % ED_P;
  return x2 === 0n || powMod(x2, (ED_P - 1n) / 2n, ED_P) === 1n;
}

/** The wallet's associated token account for a mint (the address every wallet and Relay use). */
export async function tokenAddress(owner, mint) {
  const seeds = [owner, TOKEN_PROGRAM, mint].flatMap((a) => [...b58decode(a)]);
  const tail = [...b58decode(ATA_PROGRAM), ...new TextEncoder().encode("ProgramDerivedAddress")];
  for (let bump = 255; bump >= 0; bump--) {
    const h = new Uint8Array(await crypto.subtle.digest("SHA-256", Uint8Array.from([...seeds, bump, ...tail])));
    if (!onCurve(h)) return b58encode(h);
  }
  throw new Error("no token address");
}

async function tokenAccounts(owner, mint) {
  const address = await tokenAddress(owner, mint);
  const r = await rpc("getAccountInfo", [address, { encoding: "base64", commitment: "confirmed" }]);
  return [{ address, amount: r.value ? amountOf(fromB64(r.value.data[0])) : 0n }];
}

const amountOf = (raw) => new DataView(raw.buffer, raw.byteOffset).getBigUint64(64, true);   // a token account's balance

// ---- the wallets in this browser (Wallet Standard) ----
export function wallets() {
  const found = [];
  const api = { register: (...w) => { found.push(...w); return () => {}; } };
  const hear = (e) => e.detail(api);
  window.addEventListener("wallet-standard:register-wallet", hear);
  window.dispatchEvent(new CustomEvent("wallet-standard:app-ready", { detail: api }));
  window.removeEventListener("wallet-standard:register-wallet", hear);
  const seen = new Set();
  const list = found.filter((w) => {
    if (seen.has(w.name)) return false;
    seen.add(w.name);
    return (w.chains || []).includes(STD_CHAIN) && w.features["standard:connect"] && w.features["solana:signAndSendTransaction"];
  });
  // OKX documents its own provider, not the Wallet Standard (2026-11-01, a holder couldn't find it): offered here if it didn't register;
  // Binance documents the Standard: its own object is only the fallback, if it's there and didn't register
  for (const [name, match, p] of [["OKX Wallet", /okx/i, window.okxwallet && window.okxwallet.solana],
    ["Binance Wallet", /binance/i, window.binancew3w && window.binancew3w.solana]]) {
    if (p && typeof p.connect === "function" && !list.some((w) => match.test(w.name))) list.push(injected(name, p));
  }
  return list;
}

export const isPhone = () => /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent));

/** Wallet apps that open a page in their own browser, where it finds the wallet as a desktop extension would (for phones). */
export function appLinks(url) {
  const u = encodeURIComponent(url), ref = encodeURIComponent(location.origin);
  // (@binance/w3w-utils getDeepLink: its dApp browser, by way of its download page when the app isn't there)
  const bnc = "bnc://app.binance.com/mp/app?appId=yFK5FCqYprrXDiVFbhyRx7&startPagePath=" + btoa("/pages/browser/index")
    + "&startPageQuery=" + btoa("url=" + url + "&defaultChainId=1");
  return [
    { name: "Phantom", href: `https://phantom.app/ul/browse/${u}?ref=${ref}` },
    { name: "Solflare", href: `https://solflare.com/ul/v1/browse/${u}?ref=${ref}` },
    { name: "OKX", href: "https://www.okx.com/download?deeplink=" + encodeURIComponent("okx://wallet/dapp/url?dappUrl=" + u) },
    { name: "Binance", href: "https://app.binance.com/en/download?_dp=" + btoa(bnc) },
  ];
}

function injected(name, okx) {
  const account = () => ({ address: okx.publicKey.toString(), chains: [STD_CHAIN] });
  return { name, chains: [STD_CHAIN], accounts: [], features: {
    "standard:connect": { connect: async (o) => {
      await okx.connect(o && o.silent ? { onlyIfTrusted: true } : undefined);
      return { accounts: [account()] };
    } },
    "solana:signAndSendTransaction": { signAndSendTransaction: async ({ transaction }) => {
      const r = await okx.signAndSendTransaction({ version: 0, serialize: () => transaction });
      const sig = r && r.signature ? r.signature : r;
      return [{ signature: typeof sig === "string" ? b58decode(sig) : sig }];
    } },
  } };
}

/** Connect a wallet (silent: only if this site is already allowed). Returns its account, or null. */
export async function connect(wallet, silent) {
  const r = await wallet.features["standard:connect"].connect(silent ? { silent: true } : undefined);
  return ((r && r.accounts) || wallet.accounts || []).find((a) => (a.chains || [STD_CHAIN]).includes(STD_CHAIN)) || null;
}

/** The wallet signs and sends; returns the signature (base58). */
export async function send(wallet, account, tx) {
  const [r] = await wallet.features["solana:signAndSendTransaction"].signAndSendTransaction({ account, transaction: tx, chain: STD_CHAIN });
  return b58encode(r.signature);
}

/** Waits for the transaction: throws if it failed on chain, false if it is still unseen after a minute. */
export async function landed(signature) {
  for (let i = 0; i < 30; i++) {
    const r = await rpc("getSignatureStatuses", [[signature]]).catch(() => null);
    const s = r && r.value && r.value[0];
    if (s && s.err) throw new Error("the transaction failed");
    if (s && s.confirmationStatus && s.confirmationStatus !== "processed") return true;
    await new Promise((ok) => setTimeout(ok, 2000));
  }
  return false;
}

// ---- the checks ----
let depository = null;
async function relayDepository() {
  if (depository) return depository;
  const r = await fetch("https://api.relay.link/chains");
  const c = ((await r.json()).chains || []).find((x) => x.vmType === "svm" && Number(x.id) === SOLANA_CHAIN);
  depository = c && c.protocol && c.protocol.v2 && c.protocol.v2.depository;
  if (!depository) throw new Error("Relay does not list its Solana program");
  return depository;
}

/** The quote's one Solana transaction ({instructions, addressLookupTableAddresses}), checked; or an error. */
export async function checkOrder(q, want) {
  const d = q.details || {}, inn = d.currencyIn || {}, out = d.currencyOut || {};
  if (d.sender !== want.user) throw new Error("the order pays from another wallet");
  if (String(d.recipient || "").toLowerCase() !== want.recipient.toLowerCase()) throw new Error("the order delivers to another address");
  if (String((out.currency || {}).address || "").toLowerCase() !== want.tokenOut.toLowerCase() || Number((out.currency || {}).chainId) !== want.chainOut) {
    throw new Error("the order delivers another token");
  }
  // the token paid with, bound like relayCheck binds tokenIn on EVM: without this the amount cap below compares
  // base units across tokens, so a quote paying 500 USDC (6 decimals) passes a want of 0.5 SOL (9 decimals) at the
  // same number, and the simulation (which watches the wanted token) never sees the USDC leave
  const inCur = inn.currency || {};
  // Relay names native SOL 11111111111111111111111111111111 (its Solana guide's token table, and what buy.js
  // asks with); wrapped SOL is the same lamports under the wSOL mint, so a SOL want accepts either naming --
  // the simulation already counts pre-held wSOL toward a SOL payment one for one. Any other token must match
  // exactly, base58 being case-sensitive.
  const paysIn = String(inCur.address || "");
  const bound = want.tokenIn === NATIVE_MINT ? (paysIn === NATIVE_MINT || paysIn === WSOL_MINT) : paysIn === want.tokenIn;
  if (!bound || Number(inCur.chainId) !== SOLANA_CHAIN) {
    throw new Error("the order pays in another token");
  }
  if (BigInt(inn.amount || 0) > want.amount) throw new Error("the order takes more than you pay");
  const items = (q.steps || []).flatMap((s) => {
    if (s.kind !== "transaction") throw new Error("unexpected step: " + s.kind);
    return s.items || [];
  });
  if (items.length !== 1) throw new Error("expected one Solana transaction");
  const data = items[0].data || {}, ok = new Set([await relayDepository(), COMPUTE_BUDGET, MEMO]);
  if (!(data.instructions || []).length) throw new Error("no instructions");
  for (const ix of data.instructions) {
    if (!ok.has(ix.programId)) throw new Error("a call to " + ix.programId + ", not Relay's program");
    for (const k of ix.keys || []) if (k.isSigner && k.pubkey !== want.user) throw new Error("another signer: " + k.pubkey);
  }
  return data;
}

async function lookupTable(address) {
  const r = await rpc("getAccountInfo", [address, { encoding: "base64", commitment: "confirmed" }]);
  if (!r.value) throw new Error("no lookup table " + address);
  const raw = fromB64(r.value.data[0]), keys = [];
  for (let i = 56; i + 32 <= raw.length; i += 32) keys.push(b58encode(raw.slice(i, i + 32)));   // (56: the table's header)
  return { address, keys };
}

function compactU16(n) {
  const out = [];
  for (;;) {
    const b = n & 0x7f;
    n >>= 7;
    if (!n) { out.push(b); return out; }
    out.push(b | 0x80);
  }
}

/** A version 0 transaction with an empty signature slot for the wallet to fill. */
export function compile(payer, blockhash, instructions, tables) {
  const metas = new Map([[payer, { signer: true, writable: true, invoked: false }]]);
  const meta = (a) => metas.get(a) || metas.set(a, { signer: false, writable: false, invoked: false }).get(a);
  for (const ix of instructions) {
    meta(ix.programId).invoked = true;
    for (const k of ix.keys) {
      const m = meta(k.pubkey);
      m.signer = m.signer || !!k.isSigner;
      m.writable = m.writable || !!k.isWritable;
    }
  }
  // what a table holds is named by its place there (signers and the programs called must stay in the message itself)
  const lookups = tables.map((t) => ({ table: t.address, w: [], r: [], wKeys: [], rKeys: [] }));
  for (const [a, m] of metas) {
    if (m.signer || m.invoked) continue;
    tables.some((t, ti) => {
      const i = t.keys.indexOf(a);
      if (i < 0) return false;
      const l = lookups[ti];
      if (m.writable) { l.w.push(i); l.wKeys.push(a); } else { l.r.push(i); l.rKeys.push(a); }
      m.looked = true;
      return true;
    });
  }
  const statics = [...metas].filter(([, m]) => !m.looked);
  const group = (s, w) => statics.filter(([, m]) => m.signer === s && m.writable === w).map(([a]) => a);
  const sw = group(true, true), sr = group(true, false), nw = group(false, true), nr = group(false, false);
  const keys = [...sw, ...sr, ...nw, ...nr];
  const order = [...keys, ...lookups.flatMap((l) => l.wKeys), ...lookups.flatMap((l) => l.rKeys)];
  const index = new Map(order.map((a, i) => [a, i]));
  const used = lookups.filter((l) => l.w.length || l.r.length);
  const msg = [0x80, sw.length + sr.length, sr.length, nr.length, ...compactU16(keys.length)];
  for (const a of keys) msg.push(...b58decode(a));
  msg.push(...b58decode(blockhash), ...compactU16(instructions.length));
  for (const ix of instructions) {
    const data = hexBytes(ix.data);
    msg.push(index.get(ix.programId), ...compactU16(ix.keys.length), ...ix.keys.map((k) => index.get(k.pubkey)),
      ...compactU16(data.length), ...data);
  }
  msg.push(...compactU16(used.length));
  for (const l of used) {
    msg.push(...b58decode(l.table), ...compactU16(l.w.length), ...l.w, ...compactU16(l.r.length), ...l.r);
  }
  const tx = Uint8Array.from([1, ...new Array(64).fill(0), ...msg]);
  if (tx.length > MAX_TX) throw new Error("the transaction is too big");
  return tx;
}

/**
 * The payer's token accounts this transaction can debit: the writable keys that are token accounts (either token
 * program) whose authority is the payer, as owner or as delegate. Only these can lose tokens to the payer's
 * signature, so only these need watching; the depository's own accounts (they gain) are not the payer's.
 * A token account is mint (32) | owner (32) | amount (u64 at 64) | delegate COption (tag u32 at 72, key at 76).
 */
async function watchedAccounts(instructions, user) {
  const keys = [...new Set(instructions.flatMap((ix) => (ix.keys || []).filter((k) => k.isWritable).map((k) => k.pubkey)))]
    .filter((a) => a !== user);
  if (!keys.length) return [];
  const r = await rpc("getMultipleAccountsInfo", [keys, { encoding: "base64", commitment: "confirmed" }]);
  const out = [];
  (r.value || []).forEach((v, i) => {
    if (!v || (v.owner !== TOKEN_PROGRAM && v.owner !== TOKEN_2022)) return;
    const raw = fromB64(v.data[0]);
    if (raw.length < 72) return;
    const dv = new DataView(raw.buffer, raw.byteOffset);
    const delegate = raw.length >= 108 && dv.getUint32(72, true) === 1 ? b58encode(raw.slice(76, 108)) : null;
    if (b58encode(raw.slice(32, 64)) !== user && delegate !== user) return;
    out.push({ address: keys[i], mint: b58encode(raw.slice(0, 32)), amount: amountOf(raw) });
  });
  return out;
}

/** Runs the transaction without sending it: it must succeed and take no more than the amount paid (fees aside).
 * The instructions are required, not defaulted: without them there is nothing to watch token accounts with,
 * and a simulation that watches nothing would pass a transaction that takes another token. */
export async function simulate(tx, want, instructions) {
  if (!Array.isArray(instructions)) throw new Error("simulate needs the transaction's instructions to watch its token accounts");
  const paysSol = want.tokenIn === NATIVE_MINT;
  // every token account the transaction can debit, not just the wanted token's ATA: watching only that one lets a
  // transaction take another token (a SOL payment taking USDC, a USDC payment also taking wSOL) unseen
  const watched = await watchedAccounts(instructions, want.user);
  const addresses = [want.user, ...watched.map((a) => a.address)];
  const lamports = await balance(want.user);
  const r = await rpc("simulateTransaction", [toB64(tx), { encoding: "base64", sigVerify: false, replaceRecentBlockhash: true,
    commitment: "confirmed", accounts: { encoding: "base64", addresses } }]);
  const v = r.value;
  if (v.err) throw new Error("the simulation failed: " + JSON.stringify(v.err).slice(0, 120));
  const after = v.accounts || [];
  let solLost = lamports - BigInt((after[0] || {}).lamports || 0);
  let tokenLost = 0n;
  watched.forEach((a, i) => {
    const st = after[i + 1];
    const raw = st && st.data ? fromB64(st.data[0]) : null;
    const now = raw && raw.length >= 72 ? amountOf(raw) : 0n;   // closed or gone after: nothing left in it
    const lost = a.amount - now;
    if (lost <= 0n) return;
    // wrapped SOL spent from an account the payer already held is SOL paid, one lamport for one
    if (paysSol && a.mint === WSOL_MINT) solLost += lost;
    else if (!paysSol && a.mint === want.tokenIn) tokenLost += lost;
    else throw new Error("the simulation took another token");
  });
  if (solLost > (paysSol ? want.amount : 0n) + FEE_ROOM) throw new Error("the simulation took too much SOL");
  if (tokenLost > want.amount) throw new Error("the simulation took too much");
  return v;
}

/** A plain SOL transfer into a fly's Solana address (the Fly Wallet's Deposit button), built and simulated. */
export async function depositTx(from, to, lamports) {
  const amount = BigInt(lamports), raw = new DataView(new ArrayBuffer(12));
  raw.setUint32(0, 2, true);                                       // the System program's Transfer
  raw.setBigUint64(4, amount, true);
  const data = [...new Uint8Array(raw.buffer)].map((b) => b.toString(16).padStart(2, "0")).join("");
  const ix = { programId: NATIVE_MINT, data, keys: [{ pubkey: from, isSigner: true, isWritable: true }, { pubkey: to, isSigner: false, isWritable: true }] };
  const latest = await rpc("getLatestBlockhash", [{ commitment: "confirmed" }]);
  const tx = compile(from, latest.value.blockhash, [ix], []);
  await simulate(tx, { user: from, tokenIn: NATIVE_MINT, amount }, [ix]);
  return tx;
}

/** Everything before the signature: the order checked, built on a fresh blockhash, and simulated. */
export async function prepare(q, want) {
  const data = await checkOrder(q, want);
  const [tables, latest] = await Promise.all([
    Promise.all((data.addressLookupTableAddresses || []).map(lookupTable)),
    rpc("getLatestBlockhash", [{ commitment: "confirmed" }]),
  ]);
  const tx = compile(want.user, latest.value.blockhash, data.instructions, tables);
  await simulate(tx, want, data.instructions);
  return tx;
}
