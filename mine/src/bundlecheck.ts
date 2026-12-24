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
export type Bundle = { fly?: number; agent?: number;
  /** a fly's ERC-8004 agent id, when its message signs it (version 4 or 5: chain, registry and agent in the message) */
  fly_agent?: number;
  day: string; public_key: string; trades: string[]; root: string; message: string; signature: string;
  /** lowercase addresses the logged transactions must involve (not signed: the server's record of the agent) */
  wallets?: string[];
  /** a version 2 message's wallet set, as the agent signed it (its keccak256 is in the message): lowercase, unique, sorted */
  signed_wallets?: string[];
  /** a version 3 message's resolutions of earlier days' unsigned wallets (its keccak256 is in the message) */
  resolutions?: Resolution[] };
/**
 * ERC-8547 resolution (2026-12-09, after a LinkedIn review: "disputed" must not be terminal). A later day's signed
 * message settles a wallet that an earlier day's registry record named but its signed set didn't: "adopt" (it was the
 * agent's that day: its unlogged actions count as missing) or "disown" (it never was: it leaves that day's comparison).
 */
export type Resolution = { day: string; wallet: string; as: "adopt" | "disown" };
export type Verdict = { ok: boolean; reason: string; checked: number; unverified: number; fraud?: boolean;
  /** ok is false, but steps 1 to 3 passed (signature, canonical message, root): integrity is still true (ERC-8547) */
  intact?: boolean };
/**
 * A receipt: its status and every address it involves (from, to, log addresses and address-shaped indexed topics), plus
 * (receiptOf, checker 3) its sender and recipient, the addresses that emitted its logs, and its token Transfers.
 */
export type Receipt = { status: "success" | "reverted"; parties: string[]; from?: string | null; to?: string | null;
  /** the block's timestamp, seconds (ERC-8547: it must lie in the log's day); unknown when absent */
  time?: number | null;
  emitters?: string[]; transfers?: { token: string; from: string; to: string; nonzero: boolean }[] };
/** A tx hash's receipt on the given chain (ERC-8547: the entry's eip155 field, else the registry chain), or null if not
 *  found / unknown. Without a chain id the lookup tries every chain it knows (older callers). A bare status (an older
 *  lookup) is taken as a receipt with no parties: the wallet check is then skipped for it. */
export type ReceiptLookup = (hash: string, chainId?: number) => Promise<Receipt | "success" | "reverted" | null>;
/** The checker's version, sent with each verdict (2: checks who a transaction involves; 3: no bare address topics;
 *  4: reads version 3 messages, with resolutions; 5: reads a fly's version 4/5 messages, with its ERC-8004 identity). */
export const CHECKER_VERSION = 7;   // 6 (12-17): entry and block times in the day, the receipt read on the entry's chain; 7 (12-24): entries with any number of fields
/** The first checker that reads version 3 messages: an older page rejecting one is excused, not counted wrong. */
export const CHECKER_READS_V3 = 4;
/** The first checker that reads a fly's version 4/5 messages (its ERC-8004 identity signed): older pages are excused. */
export const CHECKER_READS_V4 = 5;
/** The first checker that reads entries other than our own 8- or 10-field lines: older pages are excused on such a log. */
export const CHECKER_READS_ANY_ENTRY = 7;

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
/**
 * One look at an outside agent's classical records (ERC-8547 resolutions, 12-10, after a LinkedIn review: "first seen"
 * must be a commitment, not something a validator noticed). The validators anchor every look of a day in that day's
 * root, after the attestations, so when a wallet first appeared in an agent's registration file or registry record is
 * public and can't be rewritten. `fileHash` is keccak256 of the file as read (JSON.stringify with sorted keys).
 */
export type WalletLook = { agentId: number; at: string; owner: string; agentWallet: string | null; fileHash: string | null; wallets: string[] };
export const lookMessage = (l: WalletLook) => JSON.stringify({ v: 1, kind: "pq-agent-wallet-look", agentRegistry: `eip155:${AGENT_CHAIN}:${AGENT_REGISTRY}`,
  agentId: l.agentId, at: l.at, owner: l.owner.toLowerCase(), agentWallet: l.agentWallet ? l.agentWallet.toLowerCase() : null,
  fileHash: l.fileHash ? l.fileHash.toLowerCase() : null, wallets: [...new Set(l.wallets.map((w) => w.toLowerCase()))].sort() });
/** keccak256(0x04 || keccak256(utf8(lookMessage))): 0x04 keeps a look apart from every log leaf (0x00, 0x03). */
export function lookLeaf(l: WalletLook): string {
  const b = new Uint8Array(33);
  b[0] = 4; b.set(keccak_256(utf8(lookMessage(l))), 1);
  return hex(keccak_256(b));
}
/** Looks in tree order (ERC-8547, Anchor contract): by agent, then time, then leaf value for two looks at the same instant.
 *  One registry here, and `at` always has the form toISOString gives, so its text order is its time order. */
export const sortLooks = (ls: WalletLook[]) => [...ls].sort((a, b) => {
  if (a.agentId !== b.agentId) return a.agentId - b.agentId;
  if (a.at !== b.at) return a.at < b.at ? -1 : 1;
  const x = lookLeaf(a), y = lookLeaf(b);
  return x < y ? -1 : x > y ? 1 : 0;
});
/** The validated day root (FlyLogRootsV2) over attestations in tree order, then the day's looks (none: as before). */
export const validatedRoot = (day: number, atts: { message: string; signature: string }[], looks: WalletLook[] = []) =>
  merkleRoot([...atts.map((a) => bytes(validatedLeaf(day, a.message, a.signature))), ...sortLooks(looks).map((l) => bytes(lookLeaf(l)))]);

const EVM_HASH = /^0x[0-9a-f]{64}$/i;
/** A CAIP-2 chain id: eip155:4663, solana:... */
const CAIP2 = /^[-a-z0-9]{3,8}:[-_a-zA-Z0-9]{1,32}$/;

/** ERC-8004 Identity Registry on Robinhood Chain: outside agents' ids live here. */
export const AGENT_CHAIN = 4663;
export const AGENT_REGISTRY = "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432";

/** A wallet set as ERC-8547 version 2 signs it: lowercase, unique, sorted. */
export const walletSet = (ws: string[]) => [...new Set(ws.map((w) => String(w).toLowerCase()))].sort();
/** keccak256(utf8(W)), W = the wallet set as a JSON array with no whitespace (ERC-8547 version 2 `wallets`). */
export const walletSetHash = (ws: string[]) => hex(keccak_256(utf8(JSON.stringify(walletSet(ws)))));
const ADDR = /^0x[0-9a-f]{40}$/;
/** Resolutions as version 3 signs them: lowercase wallets, sorted by day then wallet, one per (day, wallet). */
export const resolutionList = (rs: Resolution[]) => [...rs].map((r) => ({ day: String(r.day), wallet: String(r.wallet).toLowerCase(), as: r.as }))
  .sort((a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : a.wallet < b.wallet ? -1 : a.wallet > b.wallet ? 1 : 0));
/** keccak256(utf8(R)), R = the resolutions as a JSON array of {day, wallet, as}, keys in that order, no whitespace. */
export const resolutionsHash = (rs: Resolution[]) => hex(keccak_256(utf8(JSON.stringify(resolutionList(rs)))));
/** Exactly a signed resolution list: 1..64 entries, each an earlier day, a lowercase wallet, adopt|disown; sorted; unique. */
export const isResolutionList = (rs: unknown, day: string): rs is Resolution[] => Array.isArray(rs) && rs.length > 0 && rs.length <= 64
  && rs.every((r: any) => r && Object.keys(r).sort().join() === "as,day,wallet" && /^\d{4}-\d{2}-\d{2}$/.test(r.day) && r.day < day
    && typeof r.wallet === "string" && ADDR.test(r.wallet) && (r.as === "adopt" || r.as === "disown"))
  // in signing order already (key order doesn't matter: the hash is over resolutionList, which fixes it)
  && JSON.stringify(rs.map((r: any) => [r.day, r.wallet])) === JSON.stringify(resolutionList(rs as Resolution[]).map((r) => [r.day, r.wallet]))
  && new Set((rs as Resolution[]).map((r) => `${r.day}:${r.wallet}`)).size === rs.length;
/** Is this exactly a signed wallet set: 1..64 lowercase addresses, unique, already sorted? */
export const isWalletSet = (ws: unknown): ws is string[] => Array.isArray(ws) && ws.length > 0 && ws.length <= 64
  && ws.every((w) => typeof w === "string" && ADDR.test(w)) && JSON.stringify(ws) === JSON.stringify(walletSet(ws as string[]));

/**
 * The exact text a day's key signs. Flies: {v, kind "fly.ai trade log", fly, day, trades, root}. Outside agents
 * (flyai-agent-log SDK): {v, kind "erc8004 trade log", chain, registry, agent, day, trades, root}, so a signature
 * can't be replayed for another agent, registry or chain. Version 2 (ERC-8547, 2026-12-08, after a LinkedIn review: a
 * forged classical signature could shrink the agent file's wallet list) also signs the day's wallet set: "wallets" =
 * walletSetHash(set), after "day". So changing who the agent is takes the post-quantum key. Version 3 (12-09) is version 2
 * plus "resolves" = resolutionsHash(resolutions) after "wallets": a later day settling earlier days' unsigned wallets.
 */
export function canonicalMessage(b: { fly?: number; agent?: number; flyAgent?: number | null; day: string; trades: number; root: string;
  wallets?: string[] | null; resolutions?: Resolution[] | null }): string {
  const res = b.wallets && b.resolutions?.length ? { resolves: resolutionsHash(b.resolutions) } : {};
  const w = b.wallets ? { wallets: walletSetHash(b.wallets), ...res } : {};
  const v = b.wallets ? (b.resolutions?.length ? 3 : 2) : 1;
  if (b.agent != null)
    return JSON.stringify({ v, kind: "erc8004 trade log", chain: AGENT_CHAIN, registry: AGENT_REGISTRY, agent: b.agent, day: b.day, ...w, trades: b.trades, root: b.root });
  // a fly with an ERC-8004 agent (review 12-12: bind the PQ signature to the identity): version 4 = 2 + identity,
  // 5 = 3 + identity; the wallet set is required with it
  if (b.flyAgent != null && b.wallets)
    return JSON.stringify({ v: v + 2, kind: "fly.ai trade log", fly: b.fly, chain: AGENT_CHAIN, registry: AGENT_REGISTRY, agent: b.flyAgent,
      day: b.day, ...w, trades: b.trades, root: b.root });
  return JSON.stringify({ v, kind: "fly.ai trade log", fly: b.fly, day: b.day, ...w, trades: b.trades, root: b.root });
}

/** An ERC-8547 entry's time, seconds: YYYY-MM-DDThh:mm:ss[.fraction]Z naming a real instant, else null. */
export function entryTime(s: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$/.test(s)) return null;
  const t = Date.parse(s);
  // Date.parse rolls 24:00:00 and February 30 over to another day: such a time doesn't exist
  return Number.isFinite(t) && new Date(t).toISOString().slice(0, 19) === s.slice(0, 19) ? t / 1000 : null;
}
/**
 * Is this entry well-formed (ERC-8547, 12-24)? No line break, three fields or more, a real UTC time first, a kind that
 * isn't empty. Nothing else: how many fields a kind has is for whoever defines the kind, and never changes the verdict.
 */
export const lineOk = (l: string) => {
  if (typeof l !== "string" || /[\r\n]/.test(l)) return false;
  const f = l.split("|");
  return f.length >= 3 && f[1] !== "" && entryTime(f[0]) !== null;
};
/**
 * Our own line (the SDK's and the flies'): time | symbol | side | qty | usd | price | tx | tag (8 fields), or with
 * | chain | token after them (10 fields, from 2026-12-07: the line names the token contract it moved). Any other entry
 * is in the ERC's general form, its transaction hash last. An 8- or 10-field entry whose chain comes earlier than ours
 * does is in the general form too.
 */
export const ownLine = (l: string) => {
  const f = l.split("|");
  return (f.length === 8 || f.length === 10) && !f.slice(2, 6).some((x) => CAIP2.test(x));
};
/** The transaction an entry cites: field 7 of our own line, the last field of any other entry; "" when it isn't a hash. */
export const entryTx = (l: string) => {
  const f = l.split("|"), id = (ownLine(l) ? f[6] : f[f.length - 1]) ?? "";
  return EVM_HASH.test(id) ? id.toLowerCase() : "";
};

const TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef";
/**
 * Does this transaction involve the agent's wallets (ERC-8547 Validation step 4, after Zealynx's review 12-07)? A
 * 10-field line: the wallet sent or received it, emitted one of its logs (a smart account), or the transaction holds a
 * non-zero Transfer of the token the line names, from or to the wallet. An address-typed topic alone never counts: any
 * contract can emit an event naming any address. An 8-field line (no token named) keeps the older, weaker check.
 */
/** ERC-8547 report uncitedEntries: entries that cite no transaction hash, and malformed ones, so step 4 never checks
 *  them; they rest on the agent's word alone (a refusal, an off-chain action). */
export const uncitedEntries = (trades: string[]) => trades.filter((l) => !lineOk(l) || !entryTx(l) || lineChain(l).outside).length;
/** ERC-8547 entry chain: the first field after the kind of the form eip155:<id> (else the registry chain, null here); a
 *  CAIP-2 id of another namespace (solana:…) puts the entry outside step 4. */
export function lineChain(line: string): { chainId: number | null; outside: boolean } {
  for (const f of line.split("|").slice(2)) {
    const m = /^eip155:(\d{1,12})$/.exec(f);
    if (m) return { chainId: Number(m[1]), outside: false };
    if (CAIP2.test(f) && !f.startsWith("eip155:")) return { chainId: null, outside: true };
  }
  return { chainId: null, outside: false };
}
/** ERC-8547: an entry's time (its first field) must lie in the log's UTC day. */
export const inDay = (sec: number, day: string) => { const s = Date.parse(`${day}T00:00:00Z`) / 1000; return sec >= s && sec < s + 86_400; };

export function involves(r: Receipt, wallets: Set<string>, line: string): boolean {
  const f = line.split("|");
  if ((f.length === 8 && ownLine(line)) || r.from === undefined) return r.parties.some((p) => wallets.has(p));
  if ((r.from && wallets.has(r.from)) || (r.to && wallets.has(r.to))) return true;
  if ((r.emitters ?? []).some((a) => wallets.has(a))) return true;
  const at = f.findIndex((x, i) => i >= 2 && /^eip155:\d{1,12}$/.test(x));   // the token is the field after the chain
  const token = at > 0 && /^0x[0-9a-f]{40}$/i.test(f[at + 1] ?? "") ? f[at + 1].toLowerCase() : null;
  return !!token && (r.transfers ?? []).some((t) => t.token === token && t.nonzero && (wallets.has(t.from) || wallets.has(t.to)));
}

export async function checkBundle(b: Bundle, lookup: ReceiptLookup | null): Promise<Verdict> {
  const bad = (reason: string): Verdict => ({ ok: false, reason, checked: 0, unverified: 0 });
  try {
    if (!ml_dsa65.verify(bytes(b.signature), utf8(b.message), bytes(b.public_key))) return bad("signature doesn't verify");
  } catch { return bad("signature or key malformed"); }
  let m: any;
  try { m = JSON.parse(b.message); } catch { return bad("message isn't JSON"); }
  if ((b.fly == null) === (b.agent == null)) return bad("a bundle is a fly's or an agent's");
  if (!Array.isArray(b.trades) || !b.trades.every((l) => typeof l === "string")) return bad("trade lines malformed");
  // version 2 signs the wallet set: the bundle must carry exactly that set (lowercase, unique, sorted), version 1 none.
  // Versions 4 and 5 are a fly's 2 and 3 with its ERC-8004 identity signed: the bundle names it as fly_agent.
  const ident = m?.v === 4 || m?.v === 5;
  if (ident && (b.fly == null || !Number.isInteger(b.fly_agent) || b.fly_agent! < 0)) return bad("a version 4 or 5 message is a fly's, with its fly_agent");
  if (!ident && b.fly_agent != null) return bad("fly_agent comes only with a version 4 or 5 message");
  const v2 = [2, 3, 4, 5].includes(m?.v), v3 = m?.v === 3 || m?.v === 5;
  if (v2 && !isWalletSet(b.signed_wallets)) return bad("a version 2 or 3 message needs its signed wallet set (lowercase, unique, sorted)");
  if (!v2 && b.signed_wallets != null) return bad("a signed wallet set comes only with a version 2 or 3 message");
  if (v3 && !isResolutionList(b.resolutions, b.day)) return bad("a version 3 message needs its resolutions (earlier days, sorted, unique, adopt or disown)");
  if (!v3 && b.resolutions != null) return bad("resolutions come only with a version 3 message");
  const canonical = canonicalMessage({ fly: b.fly, agent: b.agent, flyAgent: ident ? b.fly_agent : null, day: b.day, trades: b.trades.length, root: b.root, wallets: v2 ? b.signed_wallets : null,
    resolutions: v3 ? b.resolutions : null });
  if (b.message !== canonical || m.root !== b.root) return bad("message isn't the canonical one for this agent, day and log");
  if (merkleRoot(b.trades.map((l) => leaf(utf8(l)))) !== b.root) return bad("trade lines don't hash to the signed root");
  // integrity holds from here on: a malformed or misdated entry fails the log, not its signature (ERC-8547, 12-24)
  const badEntry = (reason: string): Verdict => ({ ...bad(reason), intact: true });
  if (b.agent != null && !b.trades.every(lineOk)) return badEntry("an entry is malformed");
  let checked = 0, unverified = 0;
  // the agent's wallets: the server's record plus, on a version 2 day, the set the agent signed (ERC-8547 Wallet set)
  const wallets = new Set([...(b.wallets ?? []), ...(b.signed_wallets ?? [])].map((w) => String(w).toLowerCase()).filter((w) => ADDR.test(w)));
  for (const line of b.trades) {
    const t = Date.parse(line.split("|")[0] ?? "") / 1000;
    if (!Number.isFinite(t) || !inDay(t, b.day)) return badEntry("an entry's time is outside the log's day");
  }
  for (const line of b.trades) {
    const id = entryTx(line), ch = lineChain(line);
    if (!lookup || !id || ch.outside) { unverified++; continue; }
    // an agent's entry with no eip155 field is on the registry chain (ERC-8547); a fly's log (fly.ai's own format) names
    // a BNB or Arbitrum trade only in its symbol (bsc:…, arbitrum:…), so a fly's blank chain is looked up on every chain
    const got = await lookup(id, ch.chainId ?? (b.fly != null ? undefined : AGENT_CHAIN)).catch(() => null);
    const r: Receipt | null = typeof got === "string" ? { status: got, parties: [] } : got;
    if (r?.status === "reverted") return { ok: false, reason: `transaction ${id} failed on chain`, checked, unverified, intact: true };
    if (r?.status !== "success") { unverified++; continue; }
    if (r.time != null && !inDay(r.time, b.day)) return { ok: false, reason: `transaction ${id} is in a block outside the log's day`, checked, unverified, intact: true };
    if (wallets.size && r.parties.length && !involves(r, wallets, line))
      return { ok: false, reason: `transaction ${id} doesn't involve this agent's wallets`, checked, unverified, intact: true,
        // only our own line's documented rules cost a bond; an entry in another form makes the log invalid, no more
        ...(ownLine(line) ? { fraud: true } : {}) };
    checked++;
  }
  return { ok: true, reason: "ok", checked, unverified };
}

/** Every address a receipt involves: from, to, contract created, log addresses, and indexed topics that hold an address
 *  (12 zero bytes then 20), e.g. a token Transfer's from and to. */
export function receiptOf(r: any): Receipt {
  const parties = new Set<string>(), emitters = new Set<string>();
  const transfers: NonNullable<Receipt["transfers"]> = [];
  const isAddr = (a: unknown): a is string => typeof a === "string" && /^0x[0-9a-fA-F]{40}$/.test(a);
  const add = (a: unknown) => { if (isAddr(a)) parties.add(a.toLowerCase()); };
  const topicAddr = (t: unknown) => (typeof t === "string" && /^0x0{24}[0-9a-fA-F]{40}$/.test(t) ? `0x${t.slice(26).toLowerCase()}` : null);
  add(r?.from); add(r?.to); add(r?.contractAddress);
  for (const l of Array.isArray(r?.logs) ? r.logs : []) {
    add(l?.address);
    if (isAddr(l?.address)) emitters.add(l.address.toLowerCase());
    const topics: unknown[] = Array.isArray(l?.topics) ? l.topics : [];
    for (const t of topics.slice(1)) { const a = topicAddr(t); if (a) add(a); }
    if (String(topics[0] ?? "").toLowerCase() === TRANSFER && isAddr(l?.address)) {
      const from = topicAddr(topics[1]), to = topicAddr(topics[2]);
      // ERC-20: the amount is the data; ERC-721 (4 topics): a token id moves, which counts
      const nonzero = topics.length === 4 || /[1-9a-f]/i.test(String(l?.data ?? "0x").slice(2));
      if (from && to) transfers.push({ token: l.address.toLowerCase(), from, to, nonzero });
    }
  }
  return { status: r?.status === "0x1" ? "success" : "reverted", parties: [...parties],
    from: isAddr(r?.from) ? r.from.toLowerCase() : null, to: isAddr(r?.to) ? r.to.toLowerCase() : null,
    emitters: [...emitters], transfers };
}

/** A lookup over JSON-RPC endpoints (first one that knows the hash wins). Works in the browser and in Node. */
export function rpcLookup(rpcs: string[] | Record<number, string>, timeoutMs = 8000): ReceiptLookup {
  const byId: Record<number, string> = Array.isArray(rpcs) ? {} : rpcs, all = Array.isArray(rpcs) ? rpcs : Object.values(rpcs);
  const call = async (url: string, method: string, params: unknown[]) => (await (await fetch(url, { method: "POST", headers: { "content-type": "application/json" },
    signal: AbortSignal.timeout(timeoutMs), body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) })).json())?.result;
  return async (hash, chainId) => {
    // ERC-8547: the receipt is read on the entry's chain only; a chain this lookup has no RPC for stays unknown
    const urls = chainId == null ? all : byId[chainId] ? [byId[chainId]] : Array.isArray(rpcs) ? all : [];
    for (const url of urls) {
      try {
        const rc = await call(url, "eth_getTransactionReceipt", [hash]);
        if (!rc) continue;
        const r = receiptOf(rc);
        const blk = await call(url, "eth_getBlockByNumber", [rc.blockNumber, false]).catch(() => null);
        return { ...r, time: blk?.timestamp ? Number(BigInt(blk.timestamp)) : null };
      } catch { /* next chain */ }
    }
    return null;
  };
}

/** Public RPCs of the EVM chains flies trade on (desk + wallets: Robinhood, Base, BNB; a few Arbitrum relay legs). */
export const FLY_CHAIN_RPCS: Record<number, string> = {
  4663: "https://rpc.mainnet.chain.robinhood.com",
  8453: "https://mainnet.base.org",
  56: "https://bsc-dataseed.bnbchain.org",
  42161: "https://arb1.arbitrum.io/rpc",
};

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
