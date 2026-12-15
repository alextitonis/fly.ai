/**
 * OpenTimestamps (2026-12-06, the user: anchor our daily roots on Bitcoin too): a small client for the OTS proof format
 * (python-opentimestamps is the reference), so every day's root also gets a Bitcoin timestamp anyone can check with the
 * standard `ots verify` tool. Public calendar servers batch many digests into one Bitcoin transaction for free; a
 * fresh stamp is "pending" (a calendar's promise) and is upgraded to a Bitcoin attestation once that transaction is
 * mined (usually a few hours).
 *
 *   stamp(digest)        a timestamp tree from several calendars (pending)
 *   upgrade(tree)        asks each pending calendar for its Bitcoin path; true if anything changed
 *   bitcoinOf(tree)      the Bitcoin attestations in a tree, each with the message that must equal the block's merkle root
 *   verifyBitcoin(...)   checks those against block headers (mempool.space): the height and time of the earliest
 *   detached(...)/parseDetached(...)   the .ots file: magic, version, sha256 file hash, the tree
 *
 * Format: a timestamp is a tree; each node has a message, attestations (tag 0x00 + 8-byte type + varbytes payload) and
 * operations (sha256 0x08, ripemd160 0x03, sha1 0x02, keccak256 0x67, append 0xf0 / prepend 0xf1 with varbytes,
 * reverse 0xf2, hexlify 0xf3), each leading to a child node. 0xff before an item means "more follow at this node".
 */
import { createHash } from "node:crypto";
import { keccak_256 } from "@noble/hashes/sha3.js";

export const CALENDARS = [
  "https://a.pool.opentimestamps.org",
  "https://b.pool.opentimestamps.org",
  "https://a.pool.eternitywall.com",
  "https://ots.btc.catallaxy.com",
];
const MAGIC = Buffer.from("004f70656e54696d657374616d7073000050726f6f6600bf89e2e884e89294", "hex");
const PENDING = "83dfe30d2ef90c8e", BITCOIN = "0588960d73d71901";

export type Attestation = { kind: "pending"; uri: string } | { kind: "bitcoin"; height: number } | { kind: "unknown"; tag: string; payload: string };
export type Op = { tag: number; arg?: Uint8Array };
export type Node = { msg: Uint8Array; attestations: Attestation[]; ops: { op: Op; child: Node }[] };

const hex = (b: Uint8Array) => Buffer.from(b).toString("hex");
const cat = (a: Uint8Array, b: Uint8Array) => { const o = new Uint8Array(a.length + b.length); o.set(a); o.set(b, a.length); return o; };

export function applyOp(op: Op, msg: Uint8Array): Uint8Array {
  switch (op.tag) {
    case 0x08: return createHash("sha256").update(msg).digest();
    case 0x03: return createHash("ripemd160").update(msg).digest();
    case 0x02: return createHash("sha1").update(msg).digest();
    case 0x67: return keccak_256(msg);
    case 0xf0: return cat(msg, op.arg!);
    case 0xf1: return cat(op.arg!, msg);
    case 0xf2: return Uint8Array.from(msg).reverse();
    case 0xf3: return new TextEncoder().encode(hex(msg));
    default: throw new Error(`unknown op 0x${op.tag.toString(16)}`);
  }
}

class Reader {
  i = 0;
  b: Uint8Array;
  constructor(b: Uint8Array) { this.b = b; }
  byte() { if (this.i >= this.b.length) throw new Error("ots: truncated"); return this.b[this.i++]; }
  bytes(n: number) { if (this.i + n > this.b.length) throw new Error("ots: truncated"); const o = this.b.slice(this.i, this.i + n); this.i += n; return o; }
  varuint() { let v = 0, shift = 0; for (;;) { const b = this.byte(); v += (b & 0x7f) * 2 ** shift; if (!(b & 0x80)) return v; shift += 7; if (shift > 49) throw new Error("ots: varuint too long"); } }
  varbytes(max = 8192) { const n = this.varuint(); if (n > max) throw new Error("ots: field too long"); return this.bytes(n); }
  get done() { return this.i >= this.b.length; }
}
class Writer {
  parts: number[] = [];
  byte(b: number) { this.parts.push(b); }
  bytes(b: Uint8Array) { for (const x of b) this.parts.push(x); }
  varuint(v: number) { do { let b = v & 0x7f; v = Math.floor(v / 128); if (v) b |= 0x80; this.parts.push(b); } while (v); }
  varbytes(b: Uint8Array) { this.varuint(b.length); this.bytes(b); }
  out() { return Uint8Array.from(this.parts); }
}

function readAttestation(r: Reader): Attestation {
  const tag = hex(r.bytes(8)), raw = r.varbytes(), payload = new Reader(raw);
  if (tag === PENDING) return { kind: "pending", uri: new TextDecoder().decode(payload.varbytes(1000)) };
  if (tag === BITCOIN) return { kind: "bitcoin", height: payload.varuint() };
  // an attestation this client doesn't know (another chain's, say) is kept whole, so writing the
  // tree back out - detached() after an upgrade - doesn't silently drop that proof path
  return { kind: "unknown", tag, payload: hex(raw) };
}
function writeAttestation(w: Writer, a: Attestation) {
  const p = new Writer();
  if (a.kind === "pending") { w.bytes(Buffer.from(PENDING, "hex")); p.varbytes(new TextEncoder().encode(a.uri)); }
  else if (a.kind === "bitcoin") { w.bytes(Buffer.from(BITCOIN, "hex")); p.varuint(a.height); }
  else { w.bytes(Buffer.from(a.tag, "hex")); w.varbytes(Buffer.from(a.payload, "hex")); return; }
  w.varbytes(p.out());
}

/** Reads a timestamp tree for `msg` (python-opentimestamps Timestamp.deserialize). */
export function readNode(r: Reader, msg: Uint8Array, depth = 256): Node {
  if (depth <= 0) throw new Error("ots: too deep");
  const node: Node = { msg, attestations: [], ops: [] };
  const item = (tag: number) => {
    if (tag === 0x00) { node.attestations.push(readAttestation(r)); return; }
    const op: Op = { tag };
    if (tag === 0xf0 || tag === 0xf1) op.arg = r.varbytes(4096);
    else if (![0x08, 0x03, 0x02, 0x67, 0xf2, 0xf3].includes(tag)) throw new Error(`ots: unknown tag 0x${tag.toString(16)}`);
    node.ops.push({ op, child: readNode(r, applyOp(op, msg), depth - 1) });
  };
  let tag = r.byte();
  while (tag === 0xff) { item(r.byte()); tag = r.byte(); }
  item(tag);
  return node;
}
export function writeNode(w: Writer, n: Node) {
  const items: (() => void)[] = [
    ...n.attestations.map((a) => () => { w.byte(0x00); writeAttestation(w, a); }),
    ...n.ops.map(({ op, child }) => () => { w.byte(op.tag); if (op.arg) w.varbytes(op.arg); writeNode(w, child); }),
  ];
  if (!items.length) throw new Error("ots: an empty node");
  items.forEach((f, i) => { if (i < items.length - 1) w.byte(0xff); f(); });
}
export const parseNode = (bytes: Uint8Array, msg: Uint8Array) => { const r = new Reader(bytes); const n = readNode(r, msg); return n; };
export const nodeBytes = (n: Node) => { const w = new Writer(); writeNode(w, n); return w.out(); };

const sameOp = (a: Op, b: Op) => a.tag === b.tag && (!a.arg || !b.arg ? a.arg === b.arg : hex(a.arg) === hex(b.arg));
const sameAtt = (a: Attestation, b: Attestation) => JSON.stringify(a) === JSON.stringify(b);
/** Merges `src` into `dst` (same message): shared operations merge recursively, so the tree has no duplicates. */
export function merge(dst: Node, src: Node) {
  for (const a of src.attestations) if (!dst.attestations.some((x) => sameAtt(x, a))) dst.attestations.push(a);
  for (const o of src.ops) {
    const hit = dst.ops.find((x) => sameOp(x.op, o.op));
    if (hit) merge(hit.child, o.child); else dst.ops.push(o);
  }
}

/** The .ots file for a sha256 digest. */
export function detached(digest: Uint8Array, tree: Node): Uint8Array {
  const w = new Writer();
  w.bytes(MAGIC); w.varuint(1); w.byte(0x08); w.bytes(digest); writeNode(w, tree);
  return w.out();
}
export function parseDetached(file: Uint8Array): { digest: Uint8Array; tree: Node } {
  const r = new Reader(file);
  if (hex(r.bytes(MAGIC.length)) !== hex(MAGIC)) throw new Error("ots: not an OpenTimestamps proof");
  if (r.varuint() !== 1) throw new Error("ots: unknown version");
  if (r.byte() !== 0x08) throw new Error("ots: only sha256 file hashes here");
  const digest = r.bytes(32);
  return { digest, tree: readNode(r, digest) };
}

type Fetch = (url: string, init?: RequestInit) => Promise<Response>;
const timeout = (ms: number) => AbortSignal.timeout(ms);

/** Sends the digest to the calendars; the merged tree (pending attestations). At least one calendar must answer. */
export async function stamp(digest: Uint8Array, calendars = CALENDARS, f: Fetch = fetch): Promise<Node> {
  const tree: Node = { msg: digest, attestations: [], ops: [] };
  let ok = 0;
  await Promise.all(calendars.map(async (c) => {
    try {
      const res = await f(`${c}/digest`, { method: "POST", body: Buffer.from(digest), signal: timeout(15_000),
        headers: { accept: "application/vnd.opentimestamps.v1", "content-type": "application/x-www-form-urlencoded", "user-agent": "flyai-ots" } });
      if (!res.ok) return;
      merge(tree, parseNode(new Uint8Array(await res.arrayBuffer()), digest));
      ok++;
    } catch { /* that calendar is down */ }
  }));
  if (!ok) throw new Error("no OpenTimestamps calendar answered");
  return tree;
}

/** Every node holding a pending attestation, with its calendar. */
function pendingNodes(n: Node, out: { node: Node; uri: string }[] = []) {
  for (const a of n.attestations) if (a.kind === "pending") out.push({ node: n, uri: a.uri });
  for (const o of n.ops) pendingNodes(o.child, out);
  return out;
}
/** Asks each pending calendar for the Bitcoin path of its commitment; merged in, the pending note kept. */
export async function upgrade(tree: Node, f: Fetch = fetch): Promise<boolean> {
  let changed = false;
  for (const { node, uri } of pendingNodes(tree)) {
    if (!/^https:\/\/[a-z0-9.-]+(:\d+)?\/?$/i.test(uri)) continue;     // a calendar URL, nothing else
    try {
      const res = await f(`${uri.replace(/\/$/, "")}/timestamp/${hex(node.msg)}`, { signal: timeout(15_000),
        headers: { accept: "application/vnd.opentimestamps.v1", "user-agent": "flyai-ots" } });
      if (!res.ok) continue;                                            // 404: not in a Bitcoin block yet
      const before = bitcoinOf(tree).length;
      merge(node, parseNode(new Uint8Array(await res.arrayBuffer()), node.msg));
      if (bitcoinOf(tree).length > before) changed = true;
    } catch { /* try again later */ }
  }
  return changed;
}

/** Bitcoin attestations: the height, and the message that must equal that block's merkle root (internal byte order). */
export function bitcoinOf(n: Node, out: { height: number; msg: Uint8Array }[] = []) {
  for (const a of n.attestations) if (a.kind === "bitcoin") out.push({ height: a.height, msg: n.msg });
  for (const o of n.ops) bitcoinOf(o.child, out);
  return out;
}

/**
 * Checks the Bitcoin attestations against block headers (mempool.space API by default): the earliest one whose
 * message is that block's merkle root, with the block's time. Null if none checks out (yet).
 */
export async function verifyBitcoin(tree: Node, api = "https://mempool.space/api", f: Fetch = fetch): Promise<{ height: number; time: number; block: string } | null> {
  const atts = bitcoinOf(tree).sort((a, b) => a.height - b.height);
  for (const a of atts) {
    try {
      const hash = (await (await f(`${api}/block-height/${a.height}`, { signal: timeout(15_000) })).text()).trim();
      if (!/^[0-9a-f]{64}$/.test(hash)) continue;
      const b = await (await f(`${api}/block/${hash}`, { signal: timeout(15_000) })).json() as { merkle_root?: string; timestamp?: number };
      if (b.merkle_root && hex(Uint8Array.from(a.msg).reverse()) === b.merkle_root) return { height: a.height, time: b.timestamp ?? 0, block: hash };
    } catch { /* next */ }
  }
  return null;
}
