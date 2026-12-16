/**
 * The Quantum Vault's one-time signature check on the server (review 2026-12-05): the same Winternitz scheme as
 * flytrade/contracts/src/Wots.sol and flytrade/web/src/quantum/wots.ts, so the mine server can refuse a "waiting
 * signature" record that isn't genuinely signed by the vault's current key before storing it (src/quantum.ts).
 * Also the vault's digests, rebuilt exactly as QuantumVault.withdrawDigest / cancelDigest compute them.
 */
import { keccak_256 } from "@noble/hashes/sha3.js";

const LEN = 67, W1 = 15;
const hex = (b: Uint8Array) => `0x${Buffer.from(b).toString("hex")}`;
const bytes = (h: string) => Uint8Array.from(Buffer.from(h.replace(/^0x/, ""), "hex"));
const word = (v: bigint | number | string) => {
  const n = typeof v === "string" ? BigInt(v) : BigInt(v);
  return bytes(n.toString(16).padStart(64, "0"));
};
const cat = (parts: Uint8Array[]) => {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
};
const k = (b: Uint8Array) => keccak_256(b);
const tag = (s: string) => k(new TextEncoder().encode(s));

/** The 67 base-16 digits a digest is signed as (64 nibbles, high first, then the 3-digit checksum). */
export function digits(m: string): number[] {
  const b = bytes(m);
  if (b.length !== 32) throw new Error("digest must be 32 bytes");   // a short one used to pad with zero nibbles, a long one lose its tail
  const d: number[] = [];
  let csum = 0;
  for (let i = 0; i < 32; i++) {
    d.push(b[i] >> 4, b[i] & 0xf);
    csum += W1 - (b[i] >> 4) + W1 - (b[i] & 0xf);
  }
  d.push((csum >> 8) & 0xf, (csum >> 4) & 0xf, csum & 0xf);
  return d;
}

/** QuantumVault.keyContext(owner, index) = keccak256(abi.encode(chainid, vault, owner, uint64 index)) */
export const keyContext = (chainId: number, vault: string, owner: string, index: bigint) =>
  hex(k(cat([word(chainId), word(vault), word(owner), word(index)])));

/** The public key hash a signature points to (what Wots.publicKeyHash returns on chain). */
export function verifyKeyHash(ctx: string, digest: string, sig: string[]): string {
  if (sig.length !== LEN) throw new Error("bad signature length");
  const c = bytes(ctx), d = digits(digest);
  if (c.length !== 32) throw new Error("key context must be 32 bytes");
  const buf = new Uint8Array(66);
  buf.set(c, 0);
  const ends = new Uint8Array(LEN * 32);
  for (let j = 0; j < LEN; j++) {
    let x = bytes(sig[j]);
    if (x.length !== 32) throw new Error("bad signature element");
    buf[32] = j;
    for (let s = d[j]; s < W1; s++) { buf[33] = s; buf.set(x, 34); x = k(buf); }
    ends.set(x, j * 32);
  }
  return hex(k(ends));
}

/** QuantumVault.withdrawDigest: keccak256(abi.encode(WITHDRAW, chainid, vault, owner, index, key,
 *  keccak256(abi.encodePacked(tokens)), keccak256(abi.encodePacked(amounts)), to, deadline, nextKey)). encodePacked of
 *  an array pads each element to 32 bytes. */
export function withdrawDigest(a: { chainId: number; vault: string; owner: string; index: bigint; key: string;
  tokens: string[]; amounts: bigint[]; to: string; deadline: bigint; nextKey: string }): string {
  return hex(k(cat([tag("QuantumVault.withdraw"), word(a.chainId), word(a.vault), word(a.owner), word(a.index), bytes(a.key),
    k(cat(a.tokens.map(word))), k(cat(a.amounts.map(word))), word(a.to), word(a.deadline), bytes(a.nextKey)])));
}

/** QuantumVault.cancelDigest: keccak256(abi.encode(CANCEL, chainid, vault, owner, index, key, deadline, nextKey)) */
export function cancelDigest(a: { chainId: number; vault: string; owner: string; index: bigint; key: string;
  deadline: bigint; nextKey: string }): string {
  return hex(k(cat([tag("QuantumVault.cancelRecovery"), word(a.chainId), word(a.vault), word(a.owner), word(a.index), bytes(a.key),
    word(a.deadline), bytes(a.nextKey)])));
}

// ---- Quantum Accounts (2026-12-09, flytrade/QUANTUM-ACCOUNT-PLAN.md, contracts/src/QuantumAccount.sol) ----
// The account is both verifier and owner in its key context: keyContext(chainId, account, account, index).

const pad32 = (b: Uint8Array) => cat([b, new Uint8Array((32 - (b.length % 32)) % 32)]);
/** abi.encode of a (address to, uint256 value, bytes data)[] body: length, offsets, then each element. */
function callsBody(calls: { to: string; value: bigint; data: string }[]): Uint8Array {
  const elems = calls.map((c) => { const d = bytes(c.data || "0x"); return cat([word(c.to), word(c.value), word(96), word(d.length), pad32(d)]); });
  let off = 32 * calls.length;
  const offsets = elems.map((e) => { const o = word(off); off += e.length; return o; });
  return cat([word(calls.length), ...offsets, ...elems]);
}
/** keccak256(abi.encode(calls)), as QuantumAccount computes it. */
export const callsHash = (calls: { to: string; value: bigint; data: string }[]) => k(cat([word(32), callsBody(calls)]));

/** QuantumAccount.executeDigest: keccak256(abi.encode(EXECUTE, chainid, this, this, index, key, callsHash, deadline, nextKey)) */
export function executeDigest(a: { chainId: number; account: string; index: bigint; key: string;
  calls: { to: string; value: bigint; data: string }[]; deadline: bigint; nextKey: string }): string {
  return hex(k(cat([tag("QuantumAccount.execute"), word(a.chainId), word(a.account), word(a.account), word(a.index), bytes(a.key),
    callsHash(a.calls), word(a.deadline), bytes(a.nextKey)])));
}
/** QuantumAccount.cancelDigest: keccak256(abi.encode(CANCEL, chainid, this, this, index, key, deadline, nextKey)) */
export function accountCancelDigest(a: { chainId: number; account: string; index: bigint; key: string; deadline: bigint; nextKey: string }): string {
  return hex(k(cat([tag("QuantumAccount.cancelRecovery"), word(a.chainId), word(a.account), word(a.account), word(a.index), bytes(a.key),
    word(a.deadline), bytes(a.nextKey)])));
}
