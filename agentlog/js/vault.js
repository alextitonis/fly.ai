/**
 * flyai-agent-log/vault: fly.ai's Quantum Vault on Robinhood Chain from your own code.
 *
 * The vault holds tokens behind TWO keys: your wallet (it must send the call) AND a post-quantum one-time signature
 * (Winternitz over keccak256, the scheme inside XMSS/LMS) from your 24-word quantum phrase. Someone who breaks your
 * wallet's ECDSA key still can't take anything out. Same phrase, same keys as the vault page on fly.ai, so a phrase
 * made here works there and the other way round.
 *
 *   phrase   = newPhrase()                              24 words: keep them secret, they ARE the post-quantum key
 *   tx       = setupTx(phrase, owner)                   once, sent from the owner's wallet
 *   tx       = depositTx(token, amount)                 after approveTx(token, amount); ETH: depositEthTx(amount)
 *   p        = await vault.prepareWithdraw({ phrase, owner, tokens, amounts, to })   signs with key #index
 *   send p.tx from the owner's wallet (msg.sender must be the owner)
 *
 * ONE KEY SIGNS ONE MESSAGE. Each signature burns the current key and moves the vault to the next one. If a prepared
 * call isn't mined, RESEND THE SAME ONE (keep p.tx): signing a different message with the same key leaks enough to
 * forge. The CLI keeps prepared calls in a file and refuses to sign twice for one key.
 *
 * This module builds calls ({ to, data, value }); send them with any wallet library (viem, ethers, cast, a hardware
 * wallet). It never sees your wallet's private key.
 */
import { keccak_256 } from "@noble/hashes/sha3.js";
import { sha256 } from "@noble/hashes/sha2.js";
import { generateMnemonic } from "@scure/bip39";
import { wordlist } from "@scure/bip39/wordlists/english.js";

export const CHAIN_ID = 4663;
export const RPC = "https://rpc.mainnet.chain.robinhood.com";
/** QuantumVault proxy on Robinhood Chain (upgrades go through a 30-day timelock). */
export const VAULT = "0xdCa497461a1878272ddFEB8FdB40213518DdA076";
/** ETH is token address 0. Any other ERC-20 needs 200,000 $FLYAI in the same vault first (minFlyaiForOthers). */
export const TOKENS = {
  FLYAI: "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C",
  ETH: "0x0000000000000000000000000000000000000000",
  USDG: "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168",
  NVDA: "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC",
};
export const LEN = 67;
const W1 = 15;
/** Withdraw and cancel signatures default to 30 days (the page's choice): a prepared call can wait that long. */
export const DEFAULT_DEADLINE_SECONDS = 30 * 24 * 3600;

const utf8 = (s) => new TextEncoder().encode(s);
const hex = (b) => "0x" + Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
const unhex = (h) => {
  const s = String(h).replace(/^0x/, "");
  if (!/^([0-9a-fA-F]{2})*$/.test(s)) throw new Error(`not hex: ${h}`);
  return Uint8Array.from(s.match(/../g) ?? [], (x) => parseInt(x, 16));
};
const cat = (...parts) => { const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let o = 0; for (const p of parts) { out.set(p, o); o += p.length; } return out; };
const k = (b) => keccak_256(b);

// ---- ABI words (all the vault needs: static words and arrays of them) ----
const MAX = (1n << 256n) - 1n;
function exactUint(v, bits = 256) {
  // Exact words only: BigInt("") is 0n, BigInt("0x10") is 16n and BigInt(true) is 1n,
  // so a bare BigInt(v) would silently encode a malformed amount, index or deadline.
  let n;
  if (typeof v === "bigint") n = v;
  else if (typeof v === "number" && Number.isSafeInteger(v)) n = BigInt(v);
  else if (typeof v === "string" && /^(0|[1-9][0-9]*)$/.test(v.trim())) n = BigInt(v.trim());
  else throw new Error(`not an exact uint${bits}: ${v}`);
  if (n < 0n || n > (bits === 256 ? MAX : (1n << BigInt(bits)) - 1n)) throw new Error(`out of range for uint${bits}: ${v}`);
  return n;
}
function uint(v, bits = 256) {
  const n = exactUint(v, bits);
  return unhex(n.toString(16).padStart(64, "0"));
}
function address(a) {
  if (!/^0x[0-9a-fA-F]{40}$/.test(String(a))) throw new Error(`not an address: ${a}`);
  return cat(new Uint8Array(12), unhex(a));
}
function b32(h) { const b = unhex(h); if (b.length !== 32) throw new Error(`not 32 bytes: ${h}`); return b; }
const selector = (sig) => k(utf8(sig)).slice(0, 4);
const array = (words) => cat(uint(words.length), ...words);
/** Encodes a call: `parts` are words (Uint8Array) or { dyn: Uint8Array } tails. */
function call(sig, parts) {
  const heads = [], tails = [];
  let off = 32 * parts.length;
  for (const p of parts) {
    if (p instanceof Uint8Array) heads.push(p);
    else { heads.push(uint(off)); tails.push(p.dyn); off += p.dyn.length; }
  }
  return hex(cat(selector(sig), ...heads, ...tails));
}

// ---- the quantum phrase (BIP-39 English, 24 words) ----

export const normalize = (phrase) => String(phrase).trim().toLowerCase().split(/\s+/).join(" ");
/** 24 new words (256 bits). */
export const newPhrase = () => generateMnemonic(wordlist, 256);
/** True for 24 BIP-39 English words with a correct checksum (catches a mistyped word). */
export function phraseValid(phrase) {
  const words = normalize(phrase).split(" ");
  if (words.length !== 24) return false;
  let bits = "";
  for (const w of words) {
    const i = wordlist.indexOf(w);
    if (i < 0) return false;
    bits += i.toString(2).padStart(11, "0");
  }
  const entropy = new Uint8Array(32);
  for (let i = 0; i < 32; i++) entropy[i] = parseInt(bits.slice(i * 8, i * 8 + 8), 2);
  return bits.slice(256) === sha256(entropy)[0].toString(2).padStart(8, "0");
}
/** The 32-byte secret every one-time key comes from. */
export function seedOf(phrase) {
  if (!phraseValid(phrase)) throw new Error("not a valid 24-word quantum phrase");
  return k(utf8("fly.ai QuantumVault v1|" + normalize(phrase)));
}

// ---- Winternitz one-time signatures (the browser and contracts/src/Wots.sol, byte for byte) ----

/** The 67 base-16 digits a digest is signed as (64 nibbles, high first, then the 3-digit checksum). */
export function digits(digest) {
  const b = b32(digest), d = [];
  let csum = 0;
  for (let i = 0; i < 32; i++) { d.push(b[i] >> 4, b[i] & 0xf); csum += W1 - (b[i] >> 4) + W1 - (b[i] & 0xf); }
  d.push((csum >> 8) & 0xf, (csum >> 4) & 0xf, csum & 0xf);
  return d;
}
/** QuantumVault.keyContext(owner, index): the tweak that names one key. */
export const keyContext = (owner, index, { chainId = CHAIN_ID, vault = VAULT } = {}) =>
  hex(k(cat(uint(chainId), address(vault), address(owner), uint(index, 64))));

function chainStart(seed, index, j) {
  const buf = new Uint8Array(41);
  buf.set(seed, 0);
  new DataView(buf.buffer).setBigUint64(32, BigInt(index), false);
  buf[40] = j;
  return k(buf);
}
function walk(ctx, j, x, from, to) {
  const buf = new Uint8Array(66);
  buf.set(ctx, 0); buf[32] = j;
  for (let s = from; s < to; s++) { buf[33] = s; buf.set(x, 34); x = k(buf); }
  return x;
}
/** Hash of one-time public key #index: what the vault stores. */
export function keyHash(seed, index, ctx) {
  const c = b32(ctx), ends = new Uint8Array(LEN * 32);
  for (let j = 0; j < LEN; j++) ends.set(walk(c, j, chainStart(seed, index, j), 0, W1), j * 32);
  return hex(k(ends));
}
/** Sign `digest` with key #index. A KEY SIGNS ONCE: the vault burns it on use. */
export function sign(seed, index, ctx, digest) {
  const c = b32(ctx);
  return digits(digest).map((d, j) => hex(walk(c, j, chainStart(seed, index, j), 0, d)));
}
/** What the contract computes: the public key hash a signature points to (equal to the stored key if genuine). */
export function verifyKeyHash(ctx, digest, sig) {
  if (!Array.isArray(sig) || sig.length !== LEN) throw new Error("a signature is 67 hashes");
  const c = b32(ctx), d = digits(digest), ends = new Uint8Array(LEN * 32);
  for (let j = 0; j < LEN; j++) ends.set(walk(c, j, b32(sig[j]), d[j], W1), j * 32);
  return hex(k(ends));
}
/** Key #index of `phrase` for `owner`: the hash the vault stores for it. */
export const phraseKey = (phrase, owner, index, opts) => keyHash(seedOf(phrase), index, keyContext(owner, index, opts));

// ---- what the key signs (QuantumVault.withdrawDigest / cancelDigest) ----

const WITHDRAW = k(utf8("QuantumVault.withdraw"));
const CANCEL = k(utf8("QuantumVault.cancelRecovery"));

export function withdrawDigest({ owner, index, key, tokens, amounts, to, deadline, nextKey, chainId = CHAIN_ID, vault = VAULT }) {
  return hex(k(cat(WITHDRAW, uint(chainId), address(vault), address(owner), uint(index, 64), b32(key),
    k(cat(...tokens.map(address))), k(cat(...amounts.map((a) => uint(a)))), address(to), uint(deadline, 64), b32(nextKey))));
}
export function cancelDigest({ owner, index, key, deadline, nextKey, chainId = CHAIN_ID, vault = VAULT }) {
  return hex(k(cat(CANCEL, uint(chainId), address(vault), address(owner), uint(index, 64), b32(key), uint(deadline, 64), b32(nextKey))));
}

// ---- calls to send from your wallet: { to, data, value } ----

const tx = (data, value = 0n, to = VAULT) => ({ to, data, value: BigInt(value) });
/** Register key #0 of `phrase` (once per wallet). */
export const setupTx = (phrase, owner, { vault = VAULT, chainId = CHAIN_ID } = {}) =>
  tx(call("setup(bytes32)", [b32(phraseKey(phrase, owner, 0, { vault, chainId }))]), 0n, vault);
/** Let the vault take `amount` of `token` (send to the token, before depositTx). */
export const approveTx = (token, amount, { vault = VAULT } = {}) => tx(call("approve(address,uint256)", [address(vault), uint(amount)]), 0n, token);
export const depositTx = (token, amount, { vault = VAULT } = {}) => tx(call("deposit(address,uint256)", [address(token), uint(amount)]), 0n, vault);
export const depositEthTx = (amount, { vault = VAULT } = {}) => tx(call("depositETH()", []), amount, vault);
export const withdrawTx = ({ tokens, amounts, to, deadline, sig, nextKey }, { vault = VAULT } = {}) =>
  tx(call("withdraw(address[],uint256[],address,uint64,bytes32[],bytes32)", [
    { dyn: array(tokens.map(address)) }, { dyn: array(amounts.map((a) => uint(a))) }, address(to), uint(deadline, 64),
    { dyn: array(sig.map(b32)) }, b32(nextKey)]), 0n, vault);
/** Lost the phrase: from the owner's wallet, install key #index of a NEW phrase after 30 days (any signed action cancels). */
export const startRecoveryTx = (key, { vault = VAULT } = {}) => tx(call("startRecovery(bytes32)", [b32(key)]), 0n, vault);
export const finishRecoveryTx = ({ vault = VAULT } = {}) => tx(call("finishRecovery()", []), 0n, vault);
/** Anyone may send this one (only the signature counts). */
export const cancelRecoveryTx = ({ owner, deadline, sig, nextKey }, { vault = VAULT } = {}) =>
  tx(call("cancelRecovery(address,uint64,bytes32[],bytes32)", [address(owner), uint(deadline, 64), { dyn: array(sig.map(b32)) }, b32(nextKey)]), 0n, vault);

// ---- reading the vault, and preparing signed calls ----

const words = (data) => { const b = unhex(data); const out = []; for (let i = 0; i < b.length; i += 32) out.push(b.slice(i, i + 32)); return out; };
const big = (w) => BigInt(hex(w));

export class Vault {
  constructor({ rpc = RPC, vault = VAULT, chainId = CHAIN_ID } = {}) { Object.assign(this, { rpc, vault, chainId }); }
  get #opts() { return { vault: this.vault, chainId: this.chainId }; }
  async #rpc(method, params) {
    const res = await fetch(this.rpc, { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) });
    const j = await res.json();
    if (j.error) throw new Error(`${method}: ${j.error.message ?? JSON.stringify(j.error)}`);
    return j.result;
  }
  #call(data) { return this.#rpc("eth_call", [{ to: this.vault, data }, "latest"]); }
  /** The chain's time (deadlines are checked against it, not this computer's clock). */
  async now() { return BigInt((await this.#rpc("eth_getBlockByNumber", ["latest", false])).timestamp); }
  async #deadline(deadline) { return BigInt(deadline ?? (await this.now()) + BigInt(DEFAULT_DEADLINE_SECONDS)); }
  /** { key, index, recoveryAt, recoveryKey } (key 0x00… = not set up; recoveryAt 0 = no recovery pending). */
  async account(owner) {
    const w = words(await this.#call(call("accounts(address)", [address(owner)])));
    return { key: hex(w[0]), index: big(w[1]), recoveryAt: Number(big(w[2])), recoveryKey: hex(w[3]) };
  }
  /** Amounts held for `owner`, one per token (ETH = address 0). */
  async balances(owner, tokens = Object.values(TOKENS)) {
    const w = words(await this.#call(call("balancesOf(address,address[])", [address(owner), { dyn: array(tokens.map(address)) }])));
    const n = Number(big(w[1]));
    return Object.fromEntries(tokens.map((t, i) => [t, i < n ? big(w[2 + i]) : 0n]));
  }
  async minFlyaiForOthers() { return big(words(await this.#call(call("minFlyaiForOthers()", [])))[0]); }
  /** The vault's own digest (to cross-check the local one before signing). */
  async remoteWithdrawDigest({ owner, tokens, amounts, to, deadline, nextKey }) {
    return this.#call(call("withdrawDigest(address,address[],uint256[],address,uint64,bytes32)", [
      address(owner), { dyn: array(tokens.map(address)) }, { dyn: array(amounts.map((a) => uint(a))) }, address(to), uint(deadline, 64), b32(nextKey)]));
  }
  async remoteCancelDigest({ owner, deadline, nextKey }) {
    return this.#call(call("cancelDigest(address,uint64,bytes32)", [address(owner), uint(deadline, 64), b32(nextKey)]));
  }

  /** The phrase must be the one behind the vault's CURRENT key. Returns the account and the seed. */
  async #unlock(phrase, owner) {
    const a = await this.account(owner);
    if (/^0x0{64}$/.test(a.key)) throw new Error("this wallet has no vault yet: send setupTx first");
    const seed = seedOf(phrase);
    if (keyHash(seed, a.index, keyContext(owner, a.index, this.#opts)) !== a.key)
      throw new Error(`this phrase isn't the vault's current key (key #${a.index + 1n})`);
    return { a, seed };
  }
  async #signed(a, seed, owner, digestLocal, digestRemote) {
    if (digestLocal !== digestRemote) throw new Error("the vault computes a different digest: refusing to sign");
    const ctx = keyContext(owner, a.index, this.#opts);
    const sig = sign(seed, a.index, ctx, digestLocal);
    if (verifyKeyHash(ctx, digestLocal, sig) !== a.key) throw new Error("signature check failed");
    return sig;
  }
  /**
   * Sign a withdrawal with the current key. Send the returned `tx` from `owner`'s wallet. SIGNS ONCE PER KEY: keep
   * the result and resend it if needed; never prepare a different call for the same `index`.
   */
  async prepareWithdraw({ phrase, owner, tokens, amounts, to = owner, deadline }) {
    if (!tokens?.length || tokens.length !== amounts?.length) throw new Error("tokens and amounts: same non-zero length");
    const { a, seed } = await this.#unlock(phrase, owner);
    const dl = await this.#deadline(deadline);
    const nextKey = keyHash(seed, a.index + 1n, keyContext(owner, a.index + 1n, this.#opts));
    const w = { tokens, amounts: amounts.map(BigInt), to, deadline: dl, nextKey };
    const digest = withdrawDigest({ owner, index: a.index, key: a.key, ...w, ...this.#opts });
    const sig = await this.#signed(a, seed, owner, digest, await this.remoteWithdrawDigest({ owner, ...w }));
    return { kind: "withdraw", owner, index: a.index, key: a.key, digest, deadline: dl, nextKey, tx: withdrawTx({ ...w, sig }, this.#opts) };
  }
  /** Cancel a pending recovery with the current key (anyone may send the tx). Same once-per-key rule. */
  async prepareCancelRecovery({ phrase, owner, deadline }) {
    const { a, seed } = await this.#unlock(phrase, owner);
    if (!a.recoveryAt) throw new Error("no recovery is pending");
    const dl = await this.#deadline(deadline);
    const nextKey = keyHash(seed, a.index + 1n, keyContext(owner, a.index + 1n, this.#opts));
    const digest = cancelDigest({ owner, index: a.index, key: a.key, deadline: dl, nextKey, ...this.#opts });
    const sig = await this.#signed(a, seed, owner, digest, await this.remoteCancelDigest({ owner, deadline: dl, nextKey }));
    return { kind: "cancelRecovery", owner, index: a.index, key: a.key, digest, deadline: dl, nextKey, tx: cancelRecoveryTx({ owner, deadline: dl, sig, nextKey }, this.#opts) };
  }
  /** Lost the phrase: the key of a NEW phrase at the vault's current index, and the tx to send from the owner's wallet. */
  async prepareRecovery({ newPhrase: p, owner }) {
    const a = await this.account(owner);
    if (/^0x0{64}$/.test(a.key)) throw new Error("this wallet has no vault yet");
    const key = phraseKey(p, owner, a.index, this.#opts);
    return { kind: "startRecovery", owner, index: a.index, key, tx: startRecoveryTx(key, this.#opts) };
  }
  /** Is this phrase the one behind `owner`'s vault right now? */
  async phraseMatches(phrase, owner) {
    const a = await this.account(owner);
    return !/^0x0{64}$/.test(a.key) && phraseValid(phrase) && phraseKey(phrase, owner, a.index, this.#opts) === a.key;
  }
}
