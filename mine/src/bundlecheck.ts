/**
 * Fly Validators' check of one agent-day bundle (2026-12-05, flytrade/VALIDATORS-PLAN.md). Shared by the miner client
 * (mine/web/mine-core.ts, in the browser) and the server's own re-check (src/validators.ts), so both reach the same
 * verdict from the same data.
 *
 * A bundle is what /api/agents/fly/<id>/attest returns: the fly's trade lines, the message its ML-DSA-65 key signed,
 * the signature and the public key, plus `wallets` (the server's list of the agent's own addresses: a fly's wallet, an
 * outside agent's ERC-8004 owner, agentWallet and the wallets its agent file lists). The verdict:
 *   valid    the signature verifies with that key, the message is the canonical one for this fly/day/count/root, the
 *            lines hash to the root (0x00/0x01 Merkle tree), no referenced transaction FAILED on chain, and every
 *            transaction found involves one of `wallets` (sent by it, sent to it, or in one of its logs' addresses or
 *            indexed topics, so smart accounts and relayed transfers count) (2026-12-06)
 *   invalid  any of those is wrong (the reason says which). `fraud` marks the one that can't be an honest mistake: a
 *            transaction that has nothing to do with the agent (someone else's trade passed off as its own)
 * Trade lines end in the venue's id. A 0x + 64-hex hash is looked up on the EVM chains flies trade on (Robinhood,
 * Base, BNB, Arbitrum): found and successful = checked; found and reverted = invalid; not found or the RPC failed =
 * unverified (never a failure: a flaky RPC must not split validators). Perps order ids and Solana signatures are
 * unverified too (a later version can check them at their venues).
 */
import { keccak_256 } from "@noble/hashes/sha3.js";
import { ml_dsa65 } from "@noble/post-quantum/ml-dsa.js";

/** A fly's day (fly set) or an outside ERC-8004 agent's (agent set: its id in the Identity Registry on Robinhood Chain). */
export type Bundle = { fly?: number; agent?: number; day: string; public_key: string; trades: string[]; root: string; message: string; signature: string;
  /** lowercase addresses the logged transactions must involve (not signed: the server's record of the agent) */
  wallets?: string[] };
export type Verdict = { ok: boolean; reason: string; checked: number; unverified: number; fraud?: boolean };
/** A receipt: its status and every address it involves (from, to, log addresses and address-shaped indexed topics). */
export type Receipt = { status: "success" | "reverted"; parties: string[] };
/** A tx hash's receipt, or null if not found / unknown (the caller tries every chain). A bare status (an older
 *  lookup) is taken as a receipt with no parties: the wallet check is then skipped for it. */
export type ReceiptLookup = (hash: string) => Promise<Receipt | "success" | "reverted" | null>;
/** The checker's version, sent with each verdict (2: checks who a transaction involves). */
export const CHECKER_VERSION = 2;

const bytes = (h: string) => { const s = h.replace(/^0x/, ""); const out = new Uint8Array(s.length / 2); for (let i = 0; i < out.length; i++) out[i] = parseInt(s.slice(i * 2, i * 2 + 2), 16); return out; };
const hex = (b: Uint8Array) => "0x" + Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
const utf8 = (s: string) => new TextEncoder().encode(s);
const leaf = (d: Uint8Array) => { const b = new Uint8Array(d.length + 1); b.set(d, 1); return keccak_256(b); };
const node = (l: Uint8Array, r: Uint8Array) => { const b = new Uint8Array(65); b[0] = 1; b.set(l, 1); b.set(r, 33); return keccak_256(b); };

export function merkleRoot(leaves: Uint8Array[]): string {
  let level = leaves.length ? leaves : [leaf(utf8("fly.ai empty day"))];
  while (level.length > 1) {
    const next: Uint8Array[] = [];
    for (let i = 0; i < level.length; i += 2) next.push(i + 1 === level.length ? level[i] : node(level[i], level[i + 1]));
    level = next;
  }
  return hex(level[0]);
}

/** The day tree over the bundles' message leaves (ordered by fly), as FlyLogRoots anchors it. */
export const dayRoot = (messages: string[]) => merkleRoot(messages.map((m) => leaf(utf8(m))));
export const messageLeaf = (message: string) => hex(leaf(utf8(message)));

/**
 * ERC-8547 pq-leaf-v2: keccak256(0x03 || keccak256(utf8(message)) || keccak256(signature)), so a day root commits to
 * each attestation's signature too and anchoredAt(day) dates the signature, recomputably. FlyLogRootsV2 (validated
 * days) uses it from 2026-12-06 (the user, 12-07: TMerlini's review); earlier validated days and FlyLogRoots (V1)
 * stay pq-leaf-v1 (the message alone), never re-anchored.
 */
export const LEAF_V2_FROM_DAY = 20793;   // 2026-12-06
export type LeafFormat = "pq-leaf-v1" | "pq-leaf-v2";
export const leafFormatOf = (day: number): LeafFormat => (day >= LEAF_V2_FROM_DAY ? "pq-leaf-v2" : "pq-leaf-v1");
export function attestationLeaf(message: string, signature: string): string {
  const b = new Uint8Array(65);
  b[0] = 3; b.set(keccak_256(utf8(message)), 1); b.set(keccak_256(bytes(signature)), 33);
  return hex(keccak_256(b));
}
/** A validated day's leaf for one attestation, in that day's format. */
export const validatedLeaf = (day: number, message: string, signature: string) =>
  leafFormatOf(day) === "pq-leaf-v2" ? attestationLeaf(message, signature) : messageLeaf(message);
/** The validated day root (FlyLogRootsV2) over attestations in tree order. */
export const validatedRoot = (day: number, atts: { message: string; signature: string }[]) =>
  merkleRoot(atts.map((a) => bytes(validatedLeaf(day, a.message, a.signature))));

const EVM_HASH = /^0x[0-9a-f]{64}$/i;

/** ERC-8004 Identity Registry on Robinhood Chain: outside agents' ids live here. */
export const AGENT_CHAIN = 4663;
export const AGENT_REGISTRY = "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432";

/**
 * The exact text a day's key signs. Flies: {v, kind "fly.ai trade log", fly, day, trades, root}. Outside agents
 * (flyai-agent-log SDK): {v, kind "erc8004 trade log", chain, registry, agent, day, trades, root}, so a signature
 * can't be replayed for another agent, registry or chain.
 */
export function canonicalMessage(b: { fly?: number; agent?: number; day: string; trades: number; root: string }): string {
  return b.agent != null
    ? JSON.stringify({ v: 1, kind: "erc8004 trade log", chain: AGENT_CHAIN, registry: AGENT_REGISTRY, agent: b.agent, day: b.day, trades: b.trades, root: b.root })
    : JSON.stringify({ v: 1, kind: "fly.ai trade log", fly: b.fly, day: b.day, trades: b.trades, root: b.root });
}

/** time | symbol | side | qty | usd | price | tx | tag: 8 fields, none with a | or a line break (the SDK's format). */
export const lineOk = (l: string) => typeof l === "string" && l.length <= 400 && !/[\r\n]/.test(l) && l.split("|").length === 8;

export async function checkBundle(b: Bundle, lookup: ReceiptLookup | null): Promise<Verdict> {
  const bad = (reason: string): Verdict => ({ ok: false, reason, checked: 0, unverified: 0 });
  try {
    if (!ml_dsa65.verify(bytes(b.signature), utf8(b.message), bytes(b.public_key))) return bad("signature doesn't verify");
  } catch { return bad("signature or key malformed"); }
  let m: any;
  try { m = JSON.parse(b.message); } catch { return bad("message isn't JSON"); }
  if ((b.fly == null) === (b.agent == null)) return bad("a bundle is a fly's or an agent's");
  if (!Array.isArray(b.trades) || (b.agent != null && !b.trades.every(lineOk))) return bad("trade lines malformed");
  const canonical = canonicalMessage({ fly: b.fly, agent: b.agent, day: b.day, trades: b.trades.length, root: b.root });
  if (b.message !== canonical || m.root !== b.root) return bad("message isn't the canonical one for this agent, day and log");
  if (merkleRoot(b.trades.map((l) => leaf(utf8(l)))) !== b.root) return bad("trade lines don't hash to the signed root");
  let checked = 0, unverified = 0;
  const wallets = new Set((b.wallets ?? []).map((w) => String(w).toLowerCase()).filter((w) => /^0x[0-9a-f]{40}$/.test(w)));
  for (const line of b.trades) {
    const id = line.split("|")[6] ?? "";
    if (!lookup || !EVM_HASH.test(id)) { unverified++; continue; }
    const got = await lookup(id.toLowerCase()).catch(() => null);
    const r: Receipt | null = typeof got === "string" ? { status: got, parties: [] } : got;
    if (r?.status === "reverted") return { ok: false, reason: `transaction ${id} failed on chain`, checked, unverified };
    if (r?.status !== "success") { unverified++; continue; }
    if (wallets.size && r.parties.length && !r.parties.some((p) => wallets.has(p)))
      return { ok: false, reason: `transaction ${id} doesn't involve this agent's wallets`, checked, unverified, fraud: true };
    checked++;
  }
  return { ok: true, reason: "ok", checked, unverified };
}

/** Every address a receipt involves: from, to, contract created, log addresses, and indexed topics that hold an address
 *  (12 zero bytes then 20), e.g. a token Transfer's from and to. */
export function receiptOf(r: any): Receipt {
  const parties = new Set<string>();
  const add = (a: unknown) => { if (typeof a === "string" && /^0x[0-9a-fA-F]{40}$/.test(a)) parties.add(a.toLowerCase()); };
  add(r?.from); add(r?.to); add(r?.contractAddress);
  for (const l of Array.isArray(r?.logs) ? r.logs : []) {
    add(l?.address);
    for (const t of Array.isArray(l?.topics) ? l.topics.slice(1) : []) {
      if (typeof t === "string" && /^0x0{24}[0-9a-fA-F]{40}$/.test(t)) add(`0x${t.slice(26)}`);
    }
  }
  return { status: r?.status === "0x1" ? "success" : "reverted", parties: [...parties] };
}

/** A lookup over JSON-RPC endpoints (first one that knows the hash wins). Works in the browser and in Node. */
export function rpcLookup(rpcs: string[], timeoutMs = 8000): ReceiptLookup {
  return async (hash) => {
    for (const url of rpcs) {
      try {
        const r = await fetch(url, { method: "POST", headers: { "content-type": "application/json" }, signal: AbortSignal.timeout(timeoutMs),
          body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_getTransactionReceipt", params: [hash] }) });
        const j = await r.json();
        if (j?.result) return receiptOf(j.result);
      } catch { /* next chain */ }
    }
    return null;
  };
}

/** Public RPCs of the EVM chains flies trade on (desk + wallets: Robinhood, Base, BNB; a few Arbitrum relay legs). */
export const FLY_CHAIN_RPCS = [
  "https://rpc.mainnet.chain.robinhood.com",
  "https://mainnet.base.org",
  "https://bsc-dataseed.bnbchain.org",
  "https://arb1.arbitrum.io/rpc",
];

// ---- the daily anchor: EIP-712 AnchorDay, exactly as FlyLogRootsV2.anchorDigest computes it ----
const word = (v: bigint | number) => { const s = BigInt(v).toString(16).padStart(64, "0"); return bytes(s); };
const cat = (parts: Uint8Array[]) => { const o = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let a = 0; for (const p of parts) { o.set(p, a); a += p.length; } return o; };
const DOMAIN_TYPEHASH = keccak_256(utf8("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"));
const ANCHOR_TYPEHASH = keccak_256(utf8("AnchorDay(uint32 day,bytes32 root,uint32 agents)"));
export function anchorDigest(chainId: number, contract: string, day: number, root: string, agents: number): string {
  const domain = keccak_256(cat([DOMAIN_TYPEHASH, keccak_256(utf8("FlyLogRoots")), keccak_256(utf8("2")), word(chainId), word(BigInt(contract))]));
  const struct = keccak_256(cat([ANCHOR_TYPEHASH, word(day), bytes(root), word(agents)]));
  return hex(keccak_256(cat([Uint8Array.of(0x19, 0x01), domain, struct])));
}
