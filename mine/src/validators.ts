/**
 * Fly Validators (2026-12-05, flytrade/VALIDATORS-PLAN.md): mining becomes validating. Every signed daily trade log
 * becomes a task: the flies' (src/quantum.ts) and outside ERC-8004 agents' (sent through the flyai-agent-log SDK).
 * Miners check them in the browser (src/bundlecheck.ts, the same code the server runs) and report a verdict.
 *
 *   tasks       one per (fly or agent, day): flies' as quantum.ts signs each day, agents' as they submit
 *   assignment  each task goes to 3 DIFFERENT wallets (a miner must be linked to a wallet), picked at random among
 *               whoever asks; a wallet never checks the same task twice
 *   settling    at 3 verdicts the server runs the same check itself; verdicts that match it are CORRECT and earn
 *               credit (day_credit units, so the monthly pool, stake tiers and claims work as before); a wrong
 *               verdict counts as a rejected answer, which zeroes that miner's day (the mining rule)
 *   anti-farm   open to anyone (the user, 12-05: no stake for now): per-wallet and per-IP daily caps, random tasks, only
 *               correct work pays
 *   the day     once a day's submission window is over (outside agents may send day D until D+1 ends) and every task
 *               of it is settled, its tree is made over the messages of the VALID logs (flies by number, then agents
 *               by id; an invalid log is left out, it doesn't block the day). Registered validators
 *               (FlyLogRootsV2.register) sign that root after recomputing it from the messages; with a quorum of
 *               signatures the keeper submits FlyLogRootsV2.anchorDay. Nobody can anchor a day without them.
 *   agents      an outside agent registers by its ERC-8004 id: its owner and agent file are read from the Identity
 *               Registry on Robinhood Chain, and its ML-DSA-65 key comes from that file ("quantum" entry), so only the
 *               owner can set it. Free for 30 days from registration, then a $FLYAI fee per logged day, taken from the
 *               owner's mine balance (the same balance compute orders use) and added to the validators' pool.
 *
 *   POST /api/validate/claim   {max?, key?}   (miner token)       -> { jobs: [bundle jobs] + maybe one sign job }
 *   POST /api/validate/submit  {task, ok, reason, checked, unverified}
 *   POST /api/validate/sign    {day, key, signature}
 *   GET  /api/validate/stats                                      -> public numbers for the validator page
 *   POST /api/validate/agents               {agent_id}            -> register (or refresh the key of) an outside agent
 *   GET  /api/validate/agents/<id>                                -> its key, fee state and days
 *   POST /api/validate/agents/<id>/days     {day, trades, root, message, signature}
 *   GET  /api/validate/(fly|agents)/<id>/days/<YYYY-MM-DD>        -> the bundle, its validation, proof to the anchored root
 *   GET  /api/validate/(fly|agents)/<id>/days/<YYYY-MM-DD>/report -> ERC-8547 report: six results apart, completeness
 *                                                                    check; header x-report-keccak256 = hash of the bytes
 *   POST /api/validate/agents/<id>/evidence {day, trades, root, message, signature}   (signed in) -> proof of a 2nd log
 *                                           (kept as a conflicting message; a retired key's, sent after its cut-off, costs nothing)
 *   POST /api/validate/agents/<id>/unbond                         (the owner, signed in) -> the bond back
 *
 * Consequences for outside agents (2026-12-06, the user: "do 1-5"):
 *   1 wallets     every transaction a log cites must involve the agent's own wallets (bundlecheck), so it can't pass off
 *                 someone else's trades as its own
 *   2 marks       every invalid day is a public mark (agentView) and a 0 score in the ERC-8004 Reputation Registry,
 *                 sent by the validators' keeper, where every other app looks
 *   3 bond        the first logged day after the free month posts a $FLYAI bond from the owner's mine balance (none
 *                 during the free month). PROVEN fraud only (a cited
 *                 transaction that doesn't involve the agent, or a second signed log for a day it already sent) slashes
 *                 all of it to whoever caught it (the validators who said invalid, or the wallet that sent the evidence)
 *                 and bans the agent for 90 days. The owner can take the bond back once nothing is pending
 *   4 mix-ups     a disagreement over a transaction's status between RPCs is excused, as before, and so is a sender
 *                 mismatch that an older validator page couldn't check (client < 2)
 *   5 complete    after a valid day, its wallets' token transfers on Robinhood Chain that day are compared with the log:
 *                 left-out ones mark the day "incomplete" (public, not invalid)
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import { secp256k1 } from "@noble/curves/secp256k1.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import type { Arg, Pg } from "./pg.ts";
import { AGENT_CHAIN, AGENT_REGISTRY, anchorDigest, uncitedEntries, checkBundle, CHECKER_READS_ANY_ENTRY, CHECKER_READS_V3, CHECKER_READS_V4, entryTx, ownLine, leafFormatOf, lookLeaf, lookMessage, messageLeaf, sortLooks, validatedRoot, type WalletLook, resolutionList, validatedLeaf, walletSet, type Bundle, type ReceiptLookup, type Resolution } from "./bundlecheck.ts";
import { cutOff, daysLog, isDated, keyForDay, readPreviousKeys, type PreviousKey } from "./agentkeys.ts";
import { merkle } from "./quantum.ts";
import { selector } from "./staking.ts";
import { checksumAddress } from "./wallet.ts";

const DAY_MS = 86_400_000;
export const PER_TASK = 3;
const ML_DSA65_PUBLIC = 1952;
const hex = (b: Uint8Array) => "0x" + Buffer.from(b).toString("hex");
const bytes = (h: string) => Uint8Array.from(Buffer.from(h.replace(/^0x/, ""), "hex"));
export const dayText = (day: number) => new Date(day * DAY_MS).toISOString().slice(0, 10);
export const dayNum = (text: string): number | null => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return null;
  const t = Date.parse(`${text}T00:00:00Z`);
  return Number.isFinite(t) && dayText(t / DAY_MS) === text ? t / DAY_MS : null;
};
type Kind = "fly" | "agent";
const COMPLETENESS_SOURCE = `eip155:${AGENT_CHAIN}/transfer-from`;   // ERC-8547 source syntax <CAIP-2 chain>/<kind>
const FLY_CHECK_NOTE = "this fly's log and this check are both run by fly.ai: a check by the log's own operator, weaker than one by an outside validator";
const TX_FROM_SOURCE = `eip155:${AGENT_CHAIN}/tx-from`;
const TX_FROM_RULES = "every transaction a signed wallet executed (its nonce moved) during the day that succeeded is an action and must match an entry's tx hash (a reverted one is not an action); a wallet the server didn't watch all day, or with code, makes the evidence partial";
const COMPLETENESS_RULES = "every Transfer event with a non-zero amount whose from is one of the wallets, in a transaction one of the wallets sent, between from and to, is an action; each must match an entry's tx hash; a wallet with code makes the evidence partial";

/**
 * Which Transfer logs count as the agent's own actions (ERC-8547 transfer-from, 12-07 after Zealynx's review): a
 * non-zero amount (an ERC-721 transfer, 4 topics, always counts) in a transaction one of the wallets SENT. Anyone can
 * deploy a contract that emits Transfer(wallet, x, n), and anyone can move 0 "from" a wallet on a real token, so a
 * bare event naming the wallet would let a stranger mark any agent incomplete. Returns the counted tx hashes, or null
 * when a sender couldn't be read (completeness is then "unavailable", never a guess).
 */
export function countedTransfers(logs: { transactionHash?: string; topics?: string[]; data?: string }[],
  senders: Map<string, string | null>, wallets: string[]): string[] | null {
  const own = new Set(wallets.map((w) => w.toLowerCase()));
  const out = new Set<string>();
  for (const l of logs) {
    const h = l.transactionHash?.toLowerCase();
    if (!h) continue;
    const nft = (l.topics?.length ?? 0) === 4;
    if (!nft && !/[1-9a-f]/i.test((l.data ?? "0x").slice(2))) continue;      // a zero amount isn't an action
    if (!senders.has(h)) return null;      // the batch never returned this hash: its sender couldn't be read (#282)
    const from = senders.get(h);
    if (from == null) return null;
    if (own.has(from.toLowerCase())) out.add(h);
  }
  return [...out];
}
/** Who moved tokens to whom in these Transfer logs (non-zero amounts, or an NFT): the counterparties a disown is checked
 *  against (ERC-8547 resolutions, 12-09: a wallet that traded value with the signed set that day can't be disowned). */
export function transferFlows(logs: { transactionHash?: string; topics?: string[]; data?: string }[]): { from: string; to: string; tx: string }[] {
  const out: { from: string; to: string; tx: string }[] = [];
  for (const l of logs) {
    const t = l.topics ?? [], h = l.transactionHash?.toLowerCase();
    if (!h || t.length < 3) continue;
    if (t.length !== 4 && !/[1-9a-f]/i.test((l.data ?? "0x").slice(2))) continue;
    out.push({ from: `0x${t[1].slice(-40)}`.toLowerCase(), to: `0x${t[2].slice(-40)}`.toLowerCase(), tx: h });
  }
  return out;
}
const TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef";
const TOPIC_APPROVAL = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925";
const TOPIC_APPROVAL_ALL = "0x17307eab39ab6107e8899845ad3d59bd9653f200f220920489ca2b5937696c31";
const TOPIC_DELEGATE = "0x3134e8a2e6d97e929a7e54011ea5485d7d196dd5f0ba4d4ef95803e8e3fc257f";
/**
 * Every recorded way two addresses dealt with each other in these logs (12-10, after a LinkedIn review: moving value
 * isn't the only link). A Transfer with a non-zero amount or an NFT; an Approval or ApprovalForAll, owner to spender or
 * operator, revocations included; a DelegateChanged, delegator to its old and new delegate. A disown is refused for a
 * wallet with any such link to the signed set that day.
 */
export function interactionLinks(logs: { transactionHash?: string; topics?: string[]; data?: string }[]): { from: string; to: string; tx: string; kind: string }[] {
  const out: { from: string; to: string; tx: string; kind: string }[] = [];
  const a = (t: string) => `0x${t.slice(-40)}`.toLowerCase();
  for (const l of logs) {
    const t = (l.topics ?? []).map((x) => x.toLowerCase()), h = l.transactionHash?.toLowerCase();
    if (!h || t.length < 3) continue;
    if (t[0] === TOPIC_TRANSFER) {
      if (t.length !== 4 && !/[1-9a-f]/i.test((l.data ?? "0x").slice(2))) continue;
      out.push({ from: a(t[1]), to: a(t[2]), tx: h, kind: "transfer" });
    } else if (t[0] === TOPIC_APPROVAL || t[0] === TOPIC_APPROVAL_ALL) {
      out.push({ from: a(t[1]), to: a(t[2]), tx: h, kind: t[0] === TOPIC_APPROVAL ? "approval" : "approval-for-all" });
    } else if (t[0] === TOPIC_DELEGATE && t.length >= 4) {
      out.push({ from: a(t[1]), to: a(t[2]), tx: h, kind: "delegation" }, { from: a(t[1]), to: a(t[3]), tx: h, kind: "delegation" });
    }
  }
  return out;
}
/** completeness as stored: checked with the evidence available (older rows have no evidence field and were all available) */
const completenessChecked = (c: any) => !!c && c.evidence !== "unavailable" && typeof c.missing === "number";

type Tri = "true" | "false" | "unknown";
/**
 * RFC 8785 (JCS) for the values a report holds: object keys sorted by UTF-16 code units, no whitespace, strings and
 * finite numbers as ECMAScript JSON.stringify writes them (which is what JCS specifies).
 */
export function jcs(v: unknown): string {
  if (v === null || typeof v !== "object") {
    if (typeof v === "number" && !Number.isFinite(v)) throw new Error("JCS has no form for a non-finite number");
    return JSON.stringify(v);
  }
  if (Array.isArray(v)) return `[${v.map(jcs).join(",")}]`;
  const o = v as Record<string, unknown>;
  return `{${Object.keys(o).filter((k) => o[k] !== undefined).sort().map((k) => `${JSON.stringify(k)}:${jcs(o[k])}`).join(",")}}`;
}
const sortedUnique = (xs: string[]) => [...new Set(xs.map((x) => x.toLowerCase()))].sort();
/** ERC-8547 validator report: all six results apart, as RFC 8785 bytes so its keccak256 is the same for any validator. */
export function reportJson(r: {
  agentRegistry: string | null; agentId: number | string | null; fly: number | null; day: string; leafFormat: string; messageHash: string;
  results: { integrity: Tri; completeness: Tri; historicalAttribution: Tri; actionTimeAuthority: Tri; anchorTimeAuthority: Tri; currentAuthority: Tri };
  completeness: null | { source: string; from: string; to: string; wallets: string[]; rules: string; exclusions: string[]; evidence: string; missing: string[];
    removedWallets?: string[] | null; unsignedWallets?: string[] | null; disputed?: string[] | null;
    resolved?: { wallet: string; as: string; by: string; messageHash: string }[];
    refusedResolutions?: { wallet: string; as: string; by: string; messageHash: string; reason: string }[];
    txFrom?: { source: string; rules: string; evidence: string; executed: number | null; missing: string[]; uncoveredWallets: string[] | null } };
  unevaluated?: { what: string; value: string; reason: string }[];
  uncitedEntries?: number;
  /** messageHash of every other message the key signed for this day that this server holds */
  conflictingMessages?: string[];
}): string {
  const c = r.completeness;
  return jcs({
    v: 1, standard: "pq-agent-log-report", agentRegistry: r.agentRegistry,
    // ERC-8547 (12-20): a decimal string, since RFC 8785 numbers are doubles and ERC-8004 ids are uint256
    agentId: r.agentId == null ? null : String(r.agentId),
    ...(r.fly != null ? { fly: r.fly } : {}), day: r.day, leafFormat: r.leafFormat, messageHash: r.messageHash,
    results: { integrity: r.results.integrity, completeness: r.results.completeness, historicalAttribution: r.results.historicalAttribution,
      actionTimeAuthority: r.results.actionTimeAuthority, anchorTimeAuthority: r.results.anchorTimeAuthority, currentAuthority: r.results.currentAuthority },
    completeness: c ? { source: c.source, from: c.from, to: c.to, wallets: sortedUnique(c.wallets), rules: c.rules, exclusions: c.exclusions,
      evidence: c.evidence, missing: sortedUnique(c.missing),
      // ERC-8547: wallets in the previous attested day's signed set missing from this day's (null: a day has none)
      removedWallets: c.removedWallets ? sortedUnique(c.removedWallets) : null,
      // with a signed set: wallets only the classical records name, and their unlogged actions (null: no signed set)
      unsignedWallets: c.unsignedWallets ? sortedUnique(c.unsignedWallets) : null, disputed: c.disputed ? sortedUnique(c.disputed) : null,
      // later signed days that settled an unsigned wallet of this one (only when there are any: older reports keep their bytes)
      ...(c.resolved?.length ? { resolved: [...c.resolved].sort((a, b) => (a.wallet < b.wallet ? -1 : 1))
        .map((x) => ({ wallet: x.wallet, as: x.as, by: x.by, messageHash: x.messageHash })) } : {}),
      // disowns that weren't admitted (the wallet stays disputed), with why (only when there are any)
      ...(c.refusedResolutions?.length ? { refusedResolutions: [...c.refusedResolutions].sort((a, b) => (a.wallet < b.wallet ? -1 : a.wallet > b.wallet ? 1 : a.by < b.by ? -1 : 1))
        .map((x) => ({ wallet: x.wallet, as: x.as, by: x.by, messageHash: x.messageHash, reason: x.reason })) } : {}),
      // the tx-from source checked beside it (12-10; only on days the watcher reported: older reports keep their bytes)
      ...(c.txFrom ? { txFrom: { source: c.txFrom.source, rules: c.txFrom.rules, evidence: c.txFrom.evidence, executed: c.txFrom.executed,
        missing: sortedUnique(c.txFrom.missing), uncoveredWallets: c.txFrom.uncoveredWallets ? sortedUnique(c.txFrom.uncoveredWallets) : null } } : {}) } : null,
    // (no "validation" member: the ERC's report doesn't define one, and it made our bytes differ from another validator's
    // on the same results, 12-10, caught by TMerlini's vectors; the status stays in the day view)
    // what this verifier doesn't implement (an alg, a binding profile): a fact about the verifier, not the agent. Only
    // when non-empty, so other reports keep their bytes (ERC-8547)
    ...(r.unevaluated?.length ? { unevaluated: [...r.unevaluated].sort((a, b) => (a.what < b.what ? -1 : a.what > b.what ? 1 : 0))
      .map((x) => ({ what: x.what, value: x.value, reason: x.reason })) } : {}),
    // entries that cite no transaction hash: how much of the log rests on the agent's word (ERC-8547, 12-17). A count,
    // only when non-zero, so other reports keep their bytes; it changes no result
    ...(r.uncitedEntries ? { uncitedEntries: r.uncitedEntries } : {}),
    // other messages the same key signed for this day (ERC-8547, 12-28): only when there are any; it changes no result
    ...(r.conflictingMessages?.length ? { conflictingMessages: sortedUnique(r.conflictingMessages) } : {}),
  });
}
const KIND_ORDER = "case t.kind when 'fly' then 0 else 1 end, t.subject";

const HALF_N = 0x7fffffffffffffffffffffffffffffff5d576e7357a4501ddfe92f46681b20a0n;   // secp256k1 n / 2
/**
 * The validator key (address) that produced a 65-byte r||s||v signature over a 32-byte digest, or null. Only the form
 * OpenZeppelin's ECDSA (FlyLogRootsV2) accepts: v 27/28 and low s, so a signature counted here counts on chain.
 */
export function recoverKey(digest: string, signature: string): string | null {
  try {
    const s = bytes(signature);
    if (s.length !== 65 || (s[64] !== 27 && s[64] !== 28)) return null;
    if (BigInt(hex(s.subarray(32, 64))) > HALF_N) return null;
    const v = s[64] - 27;
    const rec = new Uint8Array(65);
    rec[0] = v; rec.set(s.subarray(0, 64), 1);
    const full = secp256k1.Signature.fromBytes(rec, "recovered").recoverPublicKey(bytes(digest)).toBytes(false);
    return hex(keccak_256(full.subarray(1)).subarray(12));
  } catch { return null; }
}

/** The signatures in an anchorDay calldata (lower-case 0x hex), in order; null if it isn't an anchorDay call. */
export function anchorDaySignatures(input: string): { day: number; root: string; signatures: string[] } | null {
  const h = (input ?? "").replace(/^0x/, "").toLowerCase();
  if (!h.startsWith(selector("anchorDay(uint32,bytes32,uint32,bytes[])").replace(/^0x/, "")) || h.length < 8 + 64 * 5) return null;
  const b = h.slice(8), w = (i: number) => Number(BigInt("0x" + b.slice(i * 64, (i + 1) * 64)));
  try {
    const base = w(3) / 32, n = w(base), out: string[] = [];
    for (let i = 0; i < n; i++) {
      const at = base + 1 + w(base + 1 + i) / 32, len = w(at);
      out.push("0x" + b.slice((at + 1) * 64, (at + 1) * 64 + len * 2));
    }
    return { day: w(0), root: "0x" + b.slice(64, 128), signatures: out };
  } catch { return null; }
}

/** FlyLogRootsV2.anchorDay(uint32 day, bytes32 root, uint32 agents, bytes[] signatures) calldata. */
export function anchorDayData(day: number, root: string, agents: number, sigs: string[]): string {
  const w = (n: number | bigint) => BigInt(n).toString(16).padStart(64, "0");
  const parts = sigs.map((s) => { const b = s.replace(/^0x/, ""); const padded = b + "0".repeat((64 - (b.length % 64)) % 64); return w(b.length / 2) + padded; });
  let off = 32 * sigs.length;
  const offsets = parts.map((p) => { const o = off; off += p.length / 2; return w(o); });
  return selector("anchorDay(uint32,bytes32,uint32,bytes[])") + w(day) + root.replace(/^0x/, "").padStart(64, "0") + w(agents) + w(128)
    + w(sigs.length) + offsets.join("") + parts.join("");
}

/** ERC-8004 ReputationRegistry.giveFeedback(uint256 agentId, int128 value, uint8 valueDecimals, string tag1, string tag2,
 *  string endpoint, string feedbackURI, bytes32 feedbackHash) calldata (value >= 0 here). */
export function feedbackData(agentId: number, value: bigint, tag1: string, tag2: string, endpoint: string, uri: string, hash: string): string {
  const w = (n: number | bigint) => BigInt(n).toString(16).padStart(64, "0");
  const str = (t: string) => { const b = Buffer.from(t, "utf8").toString("hex"); return w(b.length / 2) + b + "0".repeat((64 - (b.length % 64)) % 64); };
  const tails = [tag1, tag2, endpoint, uri].map(str);
  let off = 32 * 8;
  const offs = tails.map((t) => { const o = off; off += t.length / 2; return w(o); });
  return selector("giveFeedback(uint256,int128,uint8,string,string,string,string,bytes32)") + w(agentId) + w(value) + w(0)
    + offs.join("") + hash.replace(/^0x/, "").padStart(64, "0") + tails.join("");
}

export type AnchorChain = {
  contract: string; chainId: number;
  /** the wallet a validator key is registered to, if it currently counts (FlyLogRootsV2.isValidator + walletOf) */
  walletOfValidator(key: string): Promise<string | null>;
  quorum(): Promise<number>;
  /** FlyLogRootsV2.rootOf(day): what the chain already holds (0x00…: nothing) */
  rootOf(day: number): Promise<string>;
  /** FlyLogRootsV2.anchoredAt(day): the block time it was anchored, seconds (0: not anchored) */
  anchoredAt?(day: number): Promise<number>;
  send(to: string, data: string): Promise<string>;
  /** a transaction's input (eth_getTransactionByHash): finds which stored signatures an anchor tx carried */
  txInput?(hash: string): Promise<string | null>;
  /** FlyLogRootsV2.validatorCount(): wallets with a registered key */
  validatorCount?(): Promise<number>;
  /** FlyLogRootsV2.keyOf(wallet): the key a wallet registered (null: none) */
  keyOfWallet?(wallet: string): Promise<string | null>;
  /** a wallet's ETH on Robinhood Chain, in wei */
  ethBalance?(wallet: string): Promise<bigint>;
  /** sends plain ETH from the keeper (the free gas for registering) */
  sendValue?(to: string, wei: bigint): Promise<string>;
};

/** Reads an outside agent's record on the ERC-8004 Identity Registry and its registration file. */
export type AgentRegistry = {
  owner(agentId: number): Promise<string | null>;
  /** IdentityRegistry.getAgentWallet (null: none, or the registry has no such call) */
  agentWallet?(agentId: number): Promise<string | null>;
  uri(agentId: number): Promise<string | null>;
  file(uri: string): Promise<any>;
};

export function createValidate(d: {
  pg: Pg;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  readJson: (req: IncomingMessage) => Promise<any>;
  HttpError: new (status: number, message: string) => Error;
  miner(req: IncomingMessage): string;
  walletOf(miner: string): string | null;
  ip(req: IncomingMessage): string;
  /** credit a correct (ok) or wrong verdict into that miner's day (day_credit) */
  credit(miner: string, day: string, units: number, ok: boolean): void;
  /** a fly-day's attestation (quantum.attest) */
  flyBundle(fly: number, day: number): Promise<(Bundle & { leaf?: string; proof?: any; day_root?: string | null; anchor?: any }) | null>;
  lookup: ReceiptLookup | null;
  anchor?: AnchorChain | null;
  registry?: AgentRegistry | null;
  /** the fee per logged agent-day after the free days, in $FLYAI wei, taken from the owner's mine balance (false: too little) */
  fee?: { wei: bigint; freeDays: number; charge(owner: string, wei: bigint, ref: string, month: string): Promise<boolean> } | null;
  /** VALIDATE_ONLY: validating is the only mining job (miners load no connectome) */
  only?: boolean;
  /**
   * Flies whose days also get the outside agents' checks (12-10): looks at their ERC-8004 records anchored with the day,
   * transfer-from and tx-from completeness, and the transaction watch. fly id -> its ERC-8004 agent id. A fly's log and
   * these checks are run by the same operator (fly.ai), which the day view says.
   */
  flyChecks?: Map<number, number>;
  now?: () => number;
  caps?: { wallet: number; ip: number };
  units?: { bundle: number; sign: number };
  /** a fly's wallet (mine.vault_wallets): its logged transactions must involve it */
  flyWallet?: (fly: number) => Promise<string | null>;
  /** the agent's bond, in $FLYAI wei: posted from the owner's mine balance with its first day, returned or slashed */
  bond?: { wei: bigint; charge(owner: string, wei: bigint, ref: string, month: string): Promise<boolean> } | null;
  /** the signed-in wallet (evidence reporters get the slashed bond, the owner takes the bond back) */
  session?: (req: IncomingMessage) => Promise<string | null>;
  /** tx hashes of the wallets' own token transfers on Robinhood Chain that day, as countedTransfers decides (null: couldn't tell) */
  activity?: (wallets: string[], day: number) => Promise<string[] | { sent: string[]; contracts: string[]; flows?: { from: string; to: string; tx: string }[];
    executed?: { covered: string[]; txs: { hash: string; wallet: string; to: string | null }[] } } | null>;
  /** the ERC-8004 Reputation Registry: marks are written there as giveFeedback by the anchor keeper */
  reputation?: string | null;
  /** the public URL of this server, for the feedback's endpoint */
  publicUrl?: string;
  /**
   * Free gas for registering a validator key (2026-12-08, the user: "build both"): ETH from the keeper to a miner that
   * has checked logs right at least `minCorrect` times in 14 days, has no key registered and no gas; once per wallet,
   * at most `perDay` a day. And `xp` once for registering, checked on chain.
   */
  gasGrant?: { wei: bigint; perDay: number; minCorrect: number } | null;
  registerXp?: number;
}) {
  const now = d.now ?? Date.now;
  const caps = d.caps ?? { wallet: 60, ip: 150 };
  const units = d.units ?? { bundle: 100, sign: 300 };
  const inflight = new Map<number, Map<string, number>>();   // task -> wallet -> expires
  const ipCount = new Map<string, number>();                 // `${day}:${ip}` -> verdicts today
  const today = () => new Date(now()).toISOString().slice(0, 10);
  const bootAt = now();       // assignments live in memory: just after a restart, a verdict for an open task is taken without one
  /** tasks this wallet holds now (claimed, not yet answered) */
  const held = (wallet: string) => { let n = 0; for (const [task] of inflight) if (live(task).has(wallet)) n++; return n; };
  const capsLeft = async (wallet: string, ip: string) => {
    const done = (await d.pg.one<{ n: number }>("select count(*)::int as n from mine.validation_verdicts where wallet = ? and at > now() - interval '1 day'", wallet))?.n ?? 0;
    return { wallet: caps.wallet - done, ip: caps.ip - (ipCount.get(`${today()}:${ip}`) ?? 0) };
  };
  const todayNum = () => Math.floor(now() / DAY_MS);
  const live = (task: number) => {
    const m = inflight.get(task); if (!m) return new Map<string, number>();
    for (const [w, t] of m) if (t < now()) m.delete(w);
    return m;
  };
  const walletOfMiner = (miner: string) => {
    const w = d.walletOf(miner)?.toLowerCase();
    if (!w || !/^0x[0-9a-f]{40}$/.test(w)) throw new d.HttpError(403, "link this miner to a wallet first: validators are counted per wallet");
    return w;
  };
  // registering and submitting are open to anyone: a few per IP per hour (a real agent sends one day a day)
  const ipHits = new Map<string, number[]>();
  const limit = (ip: string, n: number) => {
    const hour = now() - 3_600_000;
    const hits = (ipHits.get(ip) ?? []).filter((t) => t > hour);
    if (hits.length >= n) throw new d.HttpError(429, "too many requests from this address, try later");
    hits.push(now()); ipHits.set(ip, hits);
    if (ipHits.size > 50_000) ipHits.clear();
  };

  async function agentBundle(agent: number, day: number): Promise<Bundle | null> {
    const r = await d.pg.one<{ trades: string[]; root: string; message: string; signature: string; public_key: string; wallets: string[]; signed: string[] | null;
      resolutions: Resolution[] | null }>(
      `select a.trades, a.root, a.message, a.signature, a.public_key, o.wallets, a.wallets as signed, a.resolutions from mine.agent_days a
        join mine.outside_agents o on o.agent_id = a.agent_id where a.agent_id = ? and a.day = ?`, agent, day);
    return r ? { agent, day: dayText(day), public_key: r.public_key, trades: r.trades, root: r.root, message: r.message, signature: r.signature,
      wallets: (r.wallets ?? []).map((w) => w.toLowerCase()), ...(r.signed ? { signed_wallets: r.signed } : {}),
      // jsonb doesn't keep key order: hand them out in signing form
      ...(r.resolutions ? { resolutions: resolutionList(r.resolutions) } : {}) } : null;
  }
  async function bundle(kind: Kind, subject: number, day: number): Promise<Bundle | null> {
    const b = kind === "fly" ? await d.flyBundle(subject, day) : await agentBundle(subject, day);
    if (!b) return null;
    if (kind === "agent") return b;
    // only what a validator needs (attest also carries the proof and anchor), and the fly's wallet
    const w = d.flyWallet ? (await d.flyWallet(subject).catch(() => null))?.toLowerCase() : null;
    return { fly: subject, day: b.day, public_key: b.public_key, trades: b.trades, root: b.root, message: b.message, signature: b.signature,
      ...(w && /^0x[0-9a-f]{40}$/.test(w) ? { wallets: [w] } : {}), ...(b.signed_wallets ? { signed_wallets: b.signed_wallets } : {}),
      ...(b.fly_agent != null ? { fly_agent: b.fly_agent } : {}) };
  }

  // a fly's bundle is made by signing (quantum.attest): the public day view reuses one for 10 minutes
  const bundleCache = new Map<string, { at: number; b: Bundle | null }>();
  async function cachedBundle(kind: Kind, subject: number, day: number) {
    const k = `${kind}:${subject}:${day}`, hit = bundleCache.get(k);
    if (hit && now() - hit.at < 10 * 60_000) return hit.b;
    const b = await bundle(kind, subject, day);
    if (bundleCache.size > 5_000) bundleCache.clear();
    bundleCache.set(k, { at: now(), b });
    return b;
  }

  /** Tasks for every signed fly-day that has none yet (agents' are made when they submit). */
  async function makeTasks(): Promise<number> {
    return d.pg.run(`insert into mine.validation_tasks (kind, subject, day) select 'fly', q.fly, q.day from mine.quantum_days q
      where not exists (select 1 from mine.validation_tasks t where t.kind = 'fly' and t.subject = q.fly and t.day = q.day) on conflict do nothing`);
  }

  async function claim(req: IncomingMessage, body: any) {
    const miner = d.miner(req), wallet = walletOfMiner(miner), ip = d.ip(req);
    const max = Math.max(1, Math.min(8, Number(body?.max ?? 4) || 4));
    const left = await capsLeft(wallet, ip);
    const room = Math.min(max, left.wallet - held(wallet), left.ip);
    const jobs: any[] = [];
    let size = 0;               // agents' days can be MBs: a claim stops at ~4 MB of bundles (always at least one)
    if (room > 0) {
      const rows = await d.pg.all<{ id: number; kind: Kind; subject: number; day: number; n: number }>(`select t.id, t.kind, t.subject, t.day,
          (select count(*)::int from mine.validation_verdicts v where v.task_id = t.id) as n
        from mine.validation_tasks t where t.status = 'open'
          and not exists (select 1 from mine.validation_verdicts v where v.task_id = t.id and v.wallet = ?)
        order by random() limit 40`, wallet);
      for (const r of rows) {
        if (jobs.length >= room) break;
        const m = live(r.id);
        if (m.has(wallet) || r.n + m.size >= PER_TASK) continue;
        const b = await bundle(r.kind, r.subject, r.day);
        if (!b) continue;
        const bytes = b.trades.reduce((a, l) => a + l.length + 3, 0) + b.signature.length + b.public_key.length;
        if (jobs.length && size + bytes > 4_000_000) break;
        size += bytes;
        m.set(wallet, now() + 15 * 60_000);
        inflight.set(r.id, m);
        jobs.push({ kind: "bundle", task: r.id, bundle: b });
      }
    }
    const sign = await signJob(wallet, String(body?.key ?? "").toLowerCase());
    if (sign) jobs.push(sign);
    return { jobs };
  }

  async function submit(req: IncomingMessage, body: any) {
    const miner = d.miner(req), wallet = walletOfMiner(miner), ip = d.ip(req);
    const task = Number(body?.task);
    if (!Number.isSafeInteger(task)) throw new d.HttpError(400, "task");
    const m = live(task);
    const row = await d.pg.one<{ status: string; n: number }>(
      "select status, (select count(*)::int from mine.validation_verdicts v where v.task_id = t.id) as n from mine.validation_tasks t where id = ?", task);
    if (!row || row.status !== "open") throw new d.HttpError(409, "this task is already settled");
    if (!m.has(wallet) && !(now() - bootAt < 20 * 60_000 && row.n + m.size < PER_TASK))
      throw new d.HttpError(409, "this task isn't assigned to your wallet (or the assignment expired)");
    const left = await capsLeft(wallet, ip);
    if (left.wallet <= 0 || left.ip <= 0) throw new d.HttpError(429, "today's validation cap for this wallet or network is reached");
    const client = Math.max(1, Math.min(99, Number(body?.v) | 0 || 1));
    await d.pg.run(`insert into mine.validation_verdicts (task_id, wallet, miner, ok, reason, checked, unverified, ip, client) values (?, ?, ?, ?, ?, ?, ?, ?, ?)
      on conflict do nothing`, task, wallet, miner, body?.ok === true, String(body?.reason ?? "").slice(0, 200),
      Math.max(0, Math.min(1e6, Number(body?.checked) | 0)), Math.max(0, Math.min(1e6, Number(body?.unverified) | 0)), ip, client);
    m.delete(wallet);
    const k = `${today()}:${ip}`;
    if (!ipCount.has(k)) for (const old of ipCount.keys()) if (!old.startsWith(`${today()}:`)) ipCount.delete(old);
    ipCount.set(k, (ipCount.get(k) ?? 0) + 1);
    const n = (await d.pg.one<{ n: number }>("select count(*)::int as n from mine.validation_verdicts where task_id = ?", task))?.n ?? 0;
    if (n >= PER_TASK) await settle(task);
    return { status: "received" };
  }

  /**
   * The server checks the bundle itself; verdicts that match it are correct and earn, the others count as wrong. A
   * disagreement over a transaction's on-chain status (one side saw it fail, the other couldn't find it: different
   * RPCs) is neither paid nor counted as wrong, so a flaky RPC never zeroes an honest validator's day.
   * `alone`: nobody finished it in 2 days; the server settles it and still pays the verdicts it got.
   */
  async function settle(task: number, alone = false) {
    const t = await d.pg.one<{ kind: Kind; subject: number; day: number; status: string }>("select kind, subject, day, status from mine.validation_tasks where id = ?", task);
    if (!t || t.status !== "open") return;
    const b = await bundle(t.kind, t.subject, t.day);
    const v = b ? await checkBundle(b, d.lookup) : { ok: false, reason: "bundle missing", checked: 0, unverified: 0 };
    const changed = await d.pg.run(`update mine.validation_tasks set status = ?, reason = ?, settled_at = now() where id = ? and status = 'open'`,
      v.ok ? "valid" : "invalid", alone ? `${v.reason} (server alone: not enough validators)` : v.reason, task);
    if (!changed) return;
    const verdicts = await d.pg.all<{ wallet: string; miner: string; ok: boolean; reason: string | null; at: Date; client: number | null }>(
      "select wallet, miner, ok, reason, at, client from mine.validation_verdicts where task_id = ?", task);
    const chain = (r: string | null) => /failed on chain/.test(r ?? "");
    const caught: string[] = [];
    for (const x of verdicts) {
      const correct = x.ok === v.ok;
      // a flaky RPC, or a sender mismatch a page older than checker v2 couldn't see: neither paid nor counted wrong
      // ... and a version 3 day (resolutions) a page older than checker 4 can't read
      const excused = !correct && (chain(v.reason) || chain(x.reason) || (!!v.fraud && (x.client ?? 1) < 3)
        || (!!b?.resolutions?.length && !x.ok && (x.client ?? 1) < CHECKER_READS_V3)
        || (b?.fly_agent != null && !x.ok && (x.client ?? 1) < CHECKER_READS_V4)
        // ... and a log with entries that aren't our own 8- or 10-field lines, which a page older than checker 7 misreads
        || ((x.client ?? 1) < CHECKER_READS_ANY_ENTRY && t.kind === "agent" && !!b?.trades.some((l) => !ownLine(l))));
      await d.pg.run("update mine.validation_verdicts set correct = ? where task_id = ? and wallet = ?", excused ? null : correct, task, x.wallet);
      if (!excused) d.credit(x.miner, new Date(x.at).toISOString().slice(0, 10), correct ? units.bundle : 0, correct);
      if (correct && !v.ok) caught.push(x.wallet);
    }
    inflight.delete(task);
    if (t.kind === "fly" && b && v.ok && d.flyChecks?.has(t.subject))
      await completeness(t.subject, t.day, b, "fly").catch((e) => console.error("validate completeness:", e instanceof Error ? e.message : e));
    if (t.kind !== "agent" || !b) return;
    if (!v.ok) {
      await mark(t.subject, t.day, v.fraud ? "fraud" : "invalid", v.reason);
      if (v.fraud) await slash(t.subject, t.day, v.reason, caught);
    } else await completeness(t.subject, t.day, b).catch((e) => console.error("validate completeness:", e instanceof Error ? e.message : e));
  }

  // ---- consequences: marks, the bond, completeness ----

  /** A credit on a wallet's mine balance (a 'payout' ledger row, as the server's balanceOf counts it), in the caller's tx. */
  const payout = (q: Pick<Pg, "run">, wallet: string, wei: bigint, ref: string, month: string) =>
    q.run("insert into mine.ledger (wallet, order_id, kind, amount_wei, month, at, ref) values (?, null, 'payout', ?, ?, ?, ?)",
      checksumAddress(wallet), wei.toString(), month, now(), ref);   // the ledger keys wallets checksummed, as balanceOf reads them

  /** A public mark (agentView), later written to the Reputation Registry by the keeper (postMarks). */
  async function mark(agent: number, day: number | null, kind: "invalid" | "fraud", reason: string) {
    await d.pg.run(`insert into mine.agent_marks (agent_id, day, kind, reason) values (?, ?, ?, ?) on conflict do nothing`,
      agent, day, kind, reason.slice(0, 300));
  }

  /** The bond back to the wallet that posted it (the agent changed owner), in one locked step. */
  async function returnBond(agent: number, why: string) {
    await d.pg.tx(async (q) => {
      const r = await q.one<{ bond_wei: string; bond_owner: string | null; owner: string; bonds_posted: number }>(
        "select bond_wei, bond_owner, owner, bonds_posted from mine.outside_agents where agent_id = ? for update", agent);
      const back = BigInt(r?.bond_wei || "0");
      if (!r || back <= 0n) return;
      await q.run("update mine.outside_agents set bond_wei = '0' where agent_id = ?", agent);
      await payout(q, r.bond_owner ?? r.owner, back, `agentbond-return:${agent}:${r.bonds_posted}:${why}`, new Date(now()).toISOString().slice(0, 7));
    });
  }

  /** Proven fraud: the whole bond to whoever caught it (split evenly, the rest to the first), and a 90-day ban. */
  async function slash(agent: number, day: number | null, reason: string, to: string[]) {
    const month = new Date(now()).toISOString().slice(0, 7);
    await d.pg.tx(async (q) => {
      const a = await q.one<{ bond_wei: string }>("select bond_wei from mine.outside_agents where agent_id = ? for update", agent);
      if (!a) return;
      const bond = BigInt(a.bond_wei || "0");
      const who = [...new Set(to.map((w) => w.toLowerCase()))].filter((w) => /^0x[0-9a-f]{40}$/.test(w));
      const paid: { wallet: string; wei: string }[] = [];
      if (bond > 0n && who.length) {
        const each = bond / BigInt(who.length);
        for (const [i, w] of who.entries()) {
          const wei = i === 0 ? bond - each * BigInt(who.length - 1) : each;
          if (wei > 0n) paid.push({ wallet: w, wei: wei.toString() });
        }
      }
      await q.run("update mine.outside_agents set bond_wei = '0', banned_until = ? where agent_id = ?",
        new Date(now() + 90 * DAY_MS).toISOString(), agent);
      await q.run(`insert into mine.agent_marks (agent_id, day, kind, reason, slashed_wei, paid) values (?, ?, 'fraud', ?, ?, ?::text::jsonb)
        on conflict (agent_id, day, kind) do update set slashed_wei = excluded.slashed_wei, paid = excluded.paid`,
        agent, day, reason.slice(0, 300), bond.toString(), JSON.stringify(paid));
      // credited after the row is locked and zeroed: a bond is paid out once
      for (const p of paid) await payout(q, p.wallet, BigInt(p.wei), `agentbond-reward:${agent}:${day ?? "x"}:${p.wallet}`, month);
    });
  }

  /**
   * Token transfers the agent's wallets sent on Robinhood Chain that day, left out of its log: "incomplete" (public).
   * What was checked is kept with the result (ERC-8547 completeness report: source, interval, wallets, rules,
   * exclusions, evidence, missing); a source that couldn't be read is kept as evidence "unavailable" (completeness unknown).
   */
  async function completeness(agent: number, day: number, b: Bundle, kind: Kind = "agent") {
    // the day's wallet set (ERC-8547): the registry's record plus the set the agent signed; a later edit never shrinks it
    const wallets = walletSet([...(b.wallets ?? []), ...(b.signed_wallets ?? [])]);
    if (!d.activity || !wallets.length) return;
    // With a signed set, the signed set is authoritative over which wallets are the agent's (ERC-8547, 12-08, after a
    // LinkedIn review): a wallet only the registry/file names is a classical record disagreeing with the post-quantum
    // one, so its unlogged actions are "disputed", reported apart, and never make completeness false on their own.
    const signed = b.signed_wallets ? walletSet(b.signed_wallets) : null;
    const unsigned = signed ? wallets.filter((w) => !signed.includes(w)) : null;
    type Got = { sent: string[]; contracts: string[]; flows?: { from: string; to: string; tx: string }[];
      executed?: { covered: string[]; txs: { hash: string; wallet: string; to: string | null }[] } };
    const read = async (ws: string[]): Promise<Got | null> => {
      if (!ws.length) return { sent: [] as string[], contracts: [] as string[], flows: [] };
      const got = await d.activity!(ws, day);
      if (!got) return null;
      return Array.isArray(got) ? { sent: got, contracts: [] as string[] } : got;
    };
    const own = await read(signed ?? wallets);
    // each unsigned wallet on its own, so a later day's resolution (adopt / disown) can settle it alone (ERC-8547)
    const perWallet: Record<string, Got | null> = {};
    for (const w of unsigned ?? []) perWallet[w] = await read([w]);
    const other = unsigned
      ? (Object.values(perWallet).some((x) => !x) ? null
        : { sent: Object.values(perWallet).flatMap((x) => x!.sent), contracts: Object.values(perWallet).flatMap((x) => x!.contracts) })
      : { sent: [] as string[], contracts: [] as string[] };
    // a wallet with code (a Safe, a 4337 account, a 7702-delegated address) acts in transactions others send, which this
    // source can't attribute yet: its evidence is "partial", so nothing missing reads "unknown", never "true" (ERC-8547)
    const sent = own && other ? [...own.sent, ...other.sent] : null;
    const contracts = own && other ? [...new Set([...own.contracts, ...other.contracts].map((w) => w.toLowerCase()))].sort() : [];
    const logged = new Set(b.trades.map(entryTx));
    const missing = own ? [...new Set(own.sent.map((h) => h.toLowerCase()))].filter((h) => !logged.has(h)) : [];
    const disputed = other && unsigned ? [...new Set(other.sent.map((h) => h.toLowerCase()))].filter((h) => !logged.has(h) && !missing.includes(h)) : [];
    const disputedBy: Record<string, string[]> = {};
    for (const [w, x] of Object.entries(perWallet))
      disputedBy[w] = x ? [...new Set(x.sent.map((h) => h.toLowerCase()))].filter((h) => disputed.includes(h)).slice(0, 1000) : [];
    // token transfers between each unsigned wallet and the signed set that day: such a wallet can't be disowned later
    // (ERC-8547 resolutions, 12-09). Known only when the source returned its transfers (null: not known)
    let linkedBy: Record<string, string[]> | null = null;
    if (unsigned && signed && own?.flows && Object.values(perWallet).every((x) => x?.flows)) {
      linkedBy = {};
      for (const w of unsigned) {
        const tx = [...(perWallet[w]!.flows!.filter((f) => f.from === w && signed.includes(f.to))),
          ...own.flows.filter((f) => f.to === w && signed.includes(f.from))].map((f) => f.tx);
        // and direct transactions, either way, where the watcher saw them (12-10)
        tx.push(...(perWallet[w]!.executed?.txs ?? []).filter((t) => t.to && signed.includes(t.to)).map((t) => t.hash),
          ...(own.executed?.txs ?? []).filter((t) => t.to === w).map((t) => t.hash));
        linkedBy[w] = [...new Set(tx)].sort().slice(0, 100);
      }
    }
    // wallets the agent signed for its previous sent day and dropped from this one: reported, never silently missed
    const prev = kind === "agent" ? await d.pg.one<{ wallets: string[] | null }>(
      "select wallets from mine.agent_days where agent_id = ? and day < ? and wallets is not null order by day desc limit 1", agent, day) : null;
    const removed = prev?.wallets && b.signed_wallets ? prev.wallets.filter((w) => !b.signed_wallets!.includes(w)) : null;
    // the tx-from source beside it (12-10): every transaction the signed wallets executed that day must be an entry.
    // "available" only when every signed wallet was watched all day with no gap and none has code
    const txFrom = await (async () => {
      const ws = signed ?? wallets, ex = own?.executed;
      if (!ex) return { source: TX_FROM_SOURCE, rules: TX_FROM_RULES, evidence: "unavailable" };
      const uncovered = ws.filter((w) => !ex.covered.includes(w));
      // ERC-8547 (12-17): only transactions that succeeded are actions. A logged one passed step 4, so it succeeded; an
      // unlogged one is read here, and a reverted one leaves the source (one whose receipt can't be read stays missing)
      const reverted = new Set<string>();
      for (const h of [...new Set(ex.txs.map((t) => t.hash))].filter((h) => !logged.has(h)).slice(0, 200)) {
        const r = d.lookup ? await d.lookup(h, AGENT_CHAIN).catch(() => null) : null;
        if (r === "reverted" || (r && typeof r === "object" && r.status === "reverted")) reverted.add(h);
      }
      const txs = [...new Set(ex.txs.map((t) => t.hash))].filter((h) => !reverted.has(h)), miss = txs.filter((h) => !logged.has(h));
      return { source: TX_FROM_SOURCE, rules: TX_FROM_RULES, evidence: !uncovered.length ? "available" : uncovered.length < ws.length ? "partial" : "unavailable",
        uncovered_wallets: uncovered, executed: txs.length, missing: miss.length, examples: miss.slice(0, 10), missing_all: miss.slice(0, 1000) };
    })();
    // per unsigned wallet, what it executed that day (a disown is refused for a wallet that executed anything, ERC-8547)
    const executedBy: Record<string, { covered: boolean; txs: string[] }> = {};
    for (const [w, x] of Object.entries(perWallet))
      if (x?.executed) executedBy[w] = { covered: x.executed.covered.includes(w), txs: x.executed.txs.map((t) => t.hash).slice(0, 100) };
    const scope = { source: COMPLETENESS_SOURCE, from: `${dayText(day)}T00:00:00Z`, to: `${dayText(day + 1)}T00:00:00Z`,
      wallets, rules: COMPLETENESS_RULES, exclusions: [] as string[], removed_wallets: removed,
      unsigned_wallets: unsigned, ...(unsigned ? { disputed: disputed.length, disputed_all: disputed.slice(0, 1000), disputed_by: disputedBy,
        linked_by: linkedBy, executed_by: executedBy } : {}), tx_from: txFrom };
    const row = sent
      ? { ...scope, evidence: contracts.length ? "partial" : "available", ...(contracts.length ? { contract_wallets: contracts } : {}), missing: missing.length, examples: missing.slice(0, 10), missing_all: missing.slice(0, 1000), checked_transfers: sent.length }
      : { ...scope, evidence: "unavailable" };
    await d.pg.run("update mine.validation_tasks set incomplete = ?::text::jsonb where kind = ? and subject = ? and day = ?",
      JSON.stringify(kind === "fly" ? { ...row, same_operator: FLY_CHECK_NOTE } : row), kind, agent, day);
  }

  /**
   * ERC-8547 resolutions: an agent's later signed days (version 3) that settle this day's unsigned wallets. The first
   * later day naming (this day, wallet) decides, and is final: "adopt" moves that wallet's disputed actions to missing,
   * "disown" drops them. The earlier day's record is never edited; the report names the resolving day by reference.
   */
  /**
   * Whether "disown (day, wallet)" can be admitted (ERC-8547, 12-09, after a LinkedIn review: adopt only adds
   * accountability, disown removes it, and the signature alone can't tell a forged addition from an agent walking away).
   * Admitted only on evidence the agent can't make up: the wallet shows in none of this server's looks at the agent's
   * classical records up to the day's end, a look during or after the day, before it first appeared, didn't list it, and it
   * moved no tokens to or from the signed wallets that day. null = admitted; else why not.
   */
  async function disownRefusal(agent: number, day: number, wallet: string, c: any): Promise<string | null> {
    const start = day * DAY_MS, end = (day + 1) * DAY_MS;
    const obs = await d.pg.all<{ at: Date; wallets: string[] }>("select at, wallets from mine.agent_wallet_obs where agent_id = ? order by at, id", agent);
    const has = (o: { wallets: string[] }) => (o.wallets ?? []).map((w) => w.toLowerCase()).includes(wallet);
    const early = obs.find((o) => new Date(o.at).getTime() <= end && has(o));
    if (early) return `it was among the agent's wallets by that day's end (seen ${new Date(early.at).toISOString()})`;
    const first = obs.find(has);
    if (!first) return "there is no record of when it was added to the agent's wallets";
    const firstAt = new Date(first.at).getTime();
    if (!obs.some((o) => { const t = new Date(o.at).getTime(); return t >= start && t < firstAt && !has(o); }))
      return "no look at the agent's wallets during or after that day shows it was added later";
    if (!c.linked_by) return "that day's check didn't record transfers with the signed wallets";
    const linked = c.linked_by[wallet] ?? [];
    if (linked.length) return `it dealt with the signed wallets that day (a transfer, approval, delegation or direct transaction: ${linked[0]})`;
    const ex = c.executed_by?.[wallet];
    if (ex?.txs?.length) return `it executed ${ex.txs.length} transaction${ex.txs.length > 1 ? "s" : ""} that day (${ex.txs[0]}): under tx-from those are actions`;
    return null;
  }

  /** Is this agent's log of that day in an anchored validated day (its leaf in the anchored tree)? */
  async function laterDayAnchored(agent: number, day: number, message: string): Promise<boolean> {
    const v = await d.pg.one<{ tx: string | null; note: string | null; leaves: { kind: Kind; subject: number; leaf: string }[] }>(
      "select tx, note, leaves from mine.validated_days where day = ?", day);
    if (!v || !(v.tx || v.note === "anchored by another submitter")) return false;
    return v.leaves.some((x) => x.kind === "agent" && x.subject === agent) && !!message;
  }

  async function resolvedCompleteness(agent: number, day: number, c: any) {
    if (!c || !Array.isArray(c.unsigned_wallets) || !c.unsigned_wallets.length) return { c, resolved: [] as any[], refused: [] as any[] };
    const later = await d.pg.all<{ day: number; message: string; resolutions: Resolution[] }>(
      "select day, message, resolutions from mine.agent_days where agent_id = ? and day > ? and resolutions is not null order by day", agent, day);
    const want = dayText(day), byWallet = new Map<string, { as: string; by: string; messageHash: string }>(), refused: any[] = [];
    // the first ADMITTED resolution of (day, wallet) decides; a refused disown is reported and doesn't block a later adopt
    for (const l of later) for (const r of l.resolutions ?? []) {
      if (r.day !== want || !c.unsigned_wallets.includes(r.wallet) || byWallet.has(r.wallet)) continue;
      const messageHash = hex(keccak_256(new TextEncoder().encode(l.message)));
      // ERC-8547 (12-17): a resolution counts only once the later day is anchored with this agent's leaf in it; until
      // then it's refused as "unanchored" and read again later (a signature alone doesn't date it)
      const why = !(await laterDayAnchored(agent, l.day, l.message)) ? "unanchored"
        : r.as === "disown" ? await disownRefusal(agent, day, r.wallet, c) : null;
      if (why) { refused.push({ wallet: r.wallet, as: r.as, by: dayText(l.day), messageHash, reason: why }); continue; }
      byWallet.set(r.wallet, { as: r.as, by: dayText(l.day), messageHash });
    }
    if (!byWallet.size) return { c, resolved: [] as any[], refused };
    // which disputed actions belong to which wallet (rows from before per-wallet counting: only a lone wallet is known)
    const by: Record<string, string[]> | null = c.disputed_by ?? (c.unsigned_wallets.length === 1 ? { [c.unsigned_wallets[0]]: c.disputed_all ?? [] } : null);
    let missing: string[] = [...(c.missing_all ?? c.examples ?? [])], disputed: string[] = [...(c.disputed_all ?? [])];
    const unsigned: string[] = [], resolved: any[] = [];
    for (const w of c.unsigned_wallets) {
      const r = byWallet.get(w);
      if (!r || !by) { unsigned.push(w); continue; }
      const mine = new Set(by[w] ?? []);
      disputed = disputed.filter((h) => !mine.has(h));
      if (r.as === "adopt") missing = [...new Set([...missing, ...mine])];
      resolved.push({ wallet: w, as: r.as, by: r.by, messageHash: r.messageHash, actions: [...mine].sort() });
    }
    return { c: { ...c, missing: missing.length, missing_all: missing, examples: missing.slice(0, 10), unsigned_wallets: unsigned.length ? unsigned : null,
      disputed: unsigned.length ? disputed.length : 0, disputed_all: unsigned.length ? disputed : [] }, resolved, refused };
  }

  /** Marks not yet on chain: giveFeedback(agentId, 0, 0, "pq-log-v1", kind, endpoint, uri, hash) from the keeper. */
  async function postMarks() {
    if (!d.anchor || !d.reputation) return;
    const rows = await d.pg.all<{ id: number; agent_id: number; day: number | null; kind: string; reason: string }>(
      "select id, agent_id, day, kind, reason from mine.agent_marks where tx is null order by id limit 5");
    for (const r of rows) {
      const url = `${d.publicUrl ?? ""}/api/validate/agents/${r.agent_id}${r.day != null ? `/days/${dayText(r.day)}` : ""}`;
      const hash = hex(keccak_256(new TextEncoder().encode(`${r.kind}|${r.agent_id}|${r.day ?? ""}|${r.reason}`)));
      const tx = await d.anchor.send(d.reputation, feedbackData(r.agent_id, 0n, "pq-log-v1", r.kind, url, url, hash));
      await d.pg.run("update mine.agent_marks set tx = ? where id = ?", tx, r.id);
    }
  }

  /** Tasks nobody finished within 2 days: the server settles them alone (the verdicts it got are still paid). */
  async function settleStale() {
    const stale = await d.pg.all<{ id: number }>("select id from mine.validation_tasks where status = 'open' and made_at < now() - interval '2 days' limit 50");
    for (const s of stale) await settle(s.id, true);
  }

  // ---- the day: a tree over its valid logs, signed by validators, anchored with a quorum ----

  /** The messages of a day's valid logs, in tree order (an agent's stored signature and key come along). */
  async function validMessages(day: number) {
    return d.pg.all<{ kind: Kind; subject: number; message: string; signature: string | null; public_key: string | null }>(`select t.kind, t.subject,
        coalesce(q.message, a.message) as message, a.signature, a.public_key
      from mine.validation_tasks t
        left join mine.quantum_days q on t.kind = 'fly' and q.fly = t.subject and q.day = t.day
        left join mine.agent_days a on t.kind = 'agent' and a.agent_id = t.subject and a.day = t.day
      where t.day = ? and t.status = 'valid' order by ${KIND_ORDER}`, day);
  }

  /**
   * A day's valid attestations in tree order, with signatures: an agent's as it sent it, a fly's re-made by its key
   * (deterministic ML-DSA, so the same bytes every time). pq-leaf-v2 days commit to them.
   */
  async function validAttestations(day: number) {
    const out: { kind: Kind; subject: number; message: string; signature: string; public_key: string }[] = [];
    for (const m of await validMessages(day)) {
      if (m.kind === "agent") { out.push({ kind: m.kind, subject: m.subject, message: m.message, signature: m.signature ?? "", public_key: m.public_key ?? "" }); continue; }
      const b = await d.flyBundle(m.subject, day);
      if (!b || b.message !== m.message) throw new Error(`fly ${m.subject} day ${day}: no attestation to match its message`);
      out.push({ kind: m.kind, subject: m.subject, message: m.message, signature: b.signature, public_key: b.public_key });
    }
    return out;
  }

  /**
   * Days past their window (outside agents send day D until D+1 ends), whose flies are signed (quantum_anchors has the
   * day) and whose tasks are all settled: their tree is made once, over the valid logs only.
   */
  async function closeDays(): Promise<number> {
    const open = await d.pg.all<{ day: number }>(`select distinct t.day from mine.validation_tasks t
      where t.day <= ? and not exists (select 1 from mine.validated_days v where v.day = t.day)
        and exists (select 1 from mine.quantum_anchors a where a.day = t.day)
        and not exists (select 1 from mine.quantum_days q where q.day = t.day
          and not exists (select 1 from mine.validation_tasks x where x.kind = 'fly' and x.subject = q.fly and x.day = q.day))
        and not exists (select 1 from mine.validation_tasks o where o.day = t.day and o.status = 'open')
      order by t.day limit 10`, todayNum() - 2);
    let made = 0;
    for (const { day } of open) {
      const msgs = await validAttestations(day).catch((e) => { console.error("validate close:", e instanceof Error ? e.message : e); return []; });
      if (!msgs.length || msgs.some((m) => !m.message || !m.signature)) continue;
      // after the attestations, every look at an agent's classical records taken that day (12-10): anchored with them
      const looks = leafFormatOf(day) === "pq-leaf-v2" ? await dayLooks(day) : [];
      const leaves = [...msgs.map((m) => ({ kind: m.kind, subject: m.subject, leaf: validatedLeaf(day, m.message, m.signature) })),
        ...looks.map((l) => ({ kind: "look" as const, subject: l.agentId, leaf: lookLeaf(l), look: l }))];
      const root = hex(merkle(leaves.map((l) => bytes(l.leaf))).root);
      if (root !== validatedRoot(day, msgs, looks)) throw new Error(`day ${day}: the tree and validatedRoot disagree`);
      made += await d.pg.run("insert into mine.validated_days (day, root, agents, leaves) values (?, ?, ?, ?::text::jsonb) on conflict do nothing",
        day, root, msgs.length, JSON.stringify(leaves));   // agents: the logs only (anchored with the root), not the looks
    }
    return made;
  }

  // A day waiting for signatures: closed, not anchored, not set aside. Each wallet is offered the oldest one IT hasn't
  // signed (2026-12-08: a fixed "3 oldest" window stalled the queue: days that never reached quorum held it, and
  // newer days were never offered to anyone).
  type Ready = { day: number; root: string; agents: number };
  const waitingDay = (day: number) => d.pg.one<Ready>(
    "select day, root, agents from mine.validated_days where day = ? and tx is null and note is null", day);
  const unsignedBy = (wallet: string) => d.pg.all<Ready>(
    `select v.day, v.root, v.agents from mine.validated_days v where v.tx is null and v.note is null
       and not exists (select 1 from mine.anchor_signatures s where s.day = v.day and s.wallet = ? and s.root = v.root)
     order by v.day limit 3`, wallet);
  /**
   * What the tick tries: days whose signatures (one per wallet, on the current root) may reach the quorum, and the 3
   * oldest and 3 newest waiting days (anchorNow first reads rootOf, so a day someone else anchored is recorded even with no signatures).
   */
  const tickDays = async (quorum: number) => [...new Set([
    ...(await d.pg.all<{ day: number }>(
      `select v.day from mine.validated_days v join mine.anchor_signatures s on s.day = v.day and s.root = v.root
       where v.tx is null and v.note is null group by v.day having count(distinct s.wallet) >= ? order by v.day limit 10`, quorum)),
    ...(await d.pg.all<{ day: number }>("select day from mine.validated_days where tx is null and note is null order by day limit 3")),
    ...(await d.pg.all<{ day: number }>("select day from mine.validated_days where tx is null and note is null order by day desc limit 3")),
  ].map((r) => r.day))].sort((a, b) => a - b);

  async function signJob(wallet: string, key: string) {
    if (!d.anchor || !/^0x[0-9a-f]{40}$/.test(key)) return null;
    if ((await d.anchor.walletOfValidator(key).catch(() => null))?.toLowerCase() !== wallet) return null;
    for (const day of await unsignedBy(wallet)) {
      // the signer recomputes the root itself; on a pq-leaf-v2 day it also checks every signature it commits to
      const atts = await validAttestations(day.day);
      const messages = atts.map((r) => r.message);
      const v2 = leafFormatOf(day.day) === "pq-leaf-v2";
      const stored = await d.pg.one<{ leaves: any[] }>("select leaves from mine.validated_days where day = ?", day.day);
      const looks = (stored?.leaves ?? []).filter((l) => l.kind === "look").map((l) => l.look as WalletLook);
      return { kind: "sign", day: day.day, date: dayText(day.day), root: day.root, agents: day.agents, messages, leaf_format: leafFormatOf(day.day),
        ...(v2 ? { signatures: atts.map((r) => r.signature), public_keys: atts.map((r) => r.public_key), looks } : {}),
        contract: d.anchor.contract, chainId: d.anchor.chainId };
    }
    return null;
  }

  async function sign(req: IncomingMessage, body: any) {
    if (!d.anchor) throw new d.HttpError(503, "anchoring isn't switched on");
    const miner = d.miner(req), wallet = walletOfMiner(miner);
    const day = Number(body?.day), key = String(body?.key ?? "").toLowerCase(), sig = String(body?.signature ?? "");
    const a = Number.isSafeInteger(day) ? await waitingDay(day) : null;
    if (!a) throw new d.HttpError(409, "that day isn't waiting for signatures");
    const digest = anchorDigest(d.anchor.chainId, d.anchor.contract, a.day, a.root, a.agents);
    if (recoverKey(digest, sig) !== key) throw new d.HttpError(400, "the signature isn't by that key over this day's root");
    if ((await d.anchor.walletOfValidator(key))?.toLowerCase() !== wallet) throw new d.HttpError(403, "that key isn't a registered validator of your wallet");
    await d.pg.run(`insert into mine.anchor_signatures (day, key, wallet, miner, root, signature) values (?, ?, ?, ?, ?, ?) on conflict do nothing`,
      a.day, key, wallet, miner, a.root, sig);
    // the signature is stored either way; a send that fails is retried by the next tick
    await tryAnchor(a.day).catch((e) => console.error("validate anchor:", e instanceof Error ? e.message : e));
    return { status: "received" };
  }

  const anchoring = new Set<number>();      // a day being sent: the tick and a signature can't both send it
  async function tryAnchor(day: number) {
    if (!d.anchor || anchoring.has(day)) return;
    anchoring.add(day);
    try { await anchorNow(day); } finally { anchoring.delete(day); }
  }
  const LATE_MAX = 20;
  /**
   * Stored signatures of other days we anchored that no tx has carried yet (sent_tx null). A day anchored before
   * sent_tx existed is first resolved from its own anchor tx's calldata: what it carried gets that tx, the rest is late.
   */
  async function lateSignatures(day: number): Promise<{ day: number; key: string; signature: string }[]> {
    if (!d.anchor?.txInput) return [];
    const open = await d.pg.all<{ day: number; key: string; signature: string; tx: string }>(
      `select s.day, s.key, s.signature, v.tx from mine.anchor_signatures s join mine.validated_days v on v.day = s.day and v.root = s.root
       where s.sent_tx is null and s.day <> ? and v.tx is not null order by s.day, s.at limit 200`, day);
    const late: { day: number; key: string; signature: string }[] = [];
    const inputs = new Map<string, string[] | null>();
    for (const s of open) {
      if (!inputs.has(s.tx)) inputs.set(s.tx, anchorDaySignatures((await d.anchor.txInput(s.tx)) ?? "")?.signatures ?? null);
      const carried = inputs.get(s.tx);
      if (!carried) continue;                                   // its anchor tx can't be read now: try again next time
      if (carried.includes(s.signature.toLowerCase()))
        await d.pg.run("update mine.anchor_signatures set sent_tx = ? where day = ? and key = ? and sent_tx is null", s.tx, s.day, s.key);
      else if (late.length < LATE_MAX && /^0x[0-9a-f]{130}$/i.test(s.signature)) late.push(s);
    }
    return late;
  }
  async function anchorNow(day: number) {
    if (!d.anchor) return;
    const a = await d.pg.one<{ root: string; agents: number; tx: string | null }>("select root, agents, tx from mine.validated_days where day = ?", day);
    if (!a || a.tx) return;
    // anyone holding a quorum of signatures may anchor a day: if the chain already has one, record it, never resend
    const onChain = (await d.anchor.rootOf(day)).toLowerCase();
    if (!/^0x0*$/.test(onChain)) {
      await d.pg.run("update mine.validated_days set note = ?, posted_at = now() where day = ?",
        onChain === a.root ? "anchored by another submitter" : `another root is on chain: ${onChain}`, day);
      if (onChain !== a.root) console.error(`validate: day ${day} has another root on chain (${onChain}); set aside`);
      return;
    }
    const q = await d.anchor.quorum();
    const sigs = await d.pg.all<{ key: string; wallet: string; miner: string; signature: string; at: Date }>(
      "select key, wallet, miner, signature, at from mine.anchor_signatures where day = ? and root = ? order by at", day, a.root);
    const counting: typeof sigs = [];
    for (const s of sigs) if ((await d.anchor.walletOfValidator(s.key).catch(() => null))?.toLowerCase() === s.wallet) counting.push(s);
    if (counting.length < q) return;
    // signatures of earlier days that never went out (a key no longer in force, or one that arrived while that day's
    // anchor was in flight) ride along: the contract recovers them under THIS day's digest, finds no validator and
    // skips them, but their bytes are in this tx, so its block bounds when they were held (12-14, from Federico)
    const late = await lateSignatures(day).catch((e) => { console.error("validate late signatures:", e instanceof Error ? e.message : e); return []; });
    const tx = await d.anchor.send(d.anchor.contract, anchorDayData(day, a.root, a.agents, [...counting.map((s) => s.signature), ...late.map((s) => s.signature)]));
    await d.pg.run("update mine.validated_days set tx = ?, posted_at = now() where day = ?", tx, day);
    for (const s of counting) await d.pg.run("update mine.anchor_signatures set sent_tx = ? where day = ? and key = ? and sent_tx is null", tx, day, s.key);
    for (const s of late) await d.pg.run("update mine.anchor_signatures set sent_tx = ? where day = ? and key = ? and sent_tx is null", tx, s.day, s.key);
    for (const s of counting) d.credit(s.miner, new Date(s.at).toISOString().slice(0, 10), units.sign, true);
  }

  // ---- outside agents ----

  const agentId = (v: unknown) => {
    const n = Number(v);
    if (!Number.isSafeInteger(n) || n < 0 || n > 2 ** 31 - 1) throw new d.HttpError(400, "agent_id is the agent's ERC-8004 id");
    return n;
  };

  /** One look at an agent's classical records (registry owner, agentWallet, the file's list), kept with its time: the
   *  history a disown is checked against (ERC-8547 resolutions, 12-09). Append-only. */
  async function keepLook(id: number, owner: string, agentWallet: string | null, listed: string[], file: unknown) {
    const lower = (w: string) => w.toLowerCase();
    const wallets = [...new Set([owner, agentWallet, ...listed].filter((w): w is string => !!w && !/^0x0{40}$/i.test(w)).map(lower))].sort();
    // the file as read, hashed (12-10): anchored with the day's root, so its content at that time is a public fact
    const fileHash = file == null ? null : hex(keccak_256(new TextEncoder().encode(jcs(file))));
    await d.pg.run("insert into mine.agent_wallet_obs (agent_id, at, wallets, sources) values (?, ?, ?::text::jsonb, ?::text::jsonb)", id,
      new Date(now()).toISOString(), JSON.stringify(wallets), JSON.stringify({ owner: lower(owner), agentWallet: agentWallet ? lower(agentWallet) : null,
        file: listed.map(lower).sort(), fileHash, binding: bindingOf(file) }));
  }
  /** postQuantum.binding as the file declares it (only its profile is kept: this server evaluates no profile yet). */
  function bindingOf(file: unknown): { profile: string } | null {
    const b = (file as any)?.postQuantum?.binding;
    return b && typeof b === "object" ? { profile: typeof b.profile === "string" ? b.profile.slice(0, 200) : "" } : null;
  }
  /**
   * What this server couldn't evaluate for an agent's day (ERC-8547, 12-10, from TMerlini on Magicians #36): an ERC-8373
   * binding the file declared, under a profile this server doesn't implement (none yet), is not "never bound". Read
   * from the last look before the day ended (else the first one).
   */
  async function unevaluatedFor(agent: number, day: number): Promise<{ what: string; value: string; reason: string }[]> {
    const look = await d.pg.one<{ sources: any }>(`select sources from mine.agent_wallet_obs where agent_id = ?
      order by (at < ?) desc, case when at < ? then at end desc nulls last, at, id limit 1`, agent,
      new Date((day + 1) * DAY_MS).toISOString(), new Date((day + 1) * DAY_MS).toISOString());
    const b = look?.sources?.binding;
    return b ? [{ what: "binding", value: String(b.profile ?? ""), reason: "unknown_profile" }] : [];
  }
  /** The looks taken during a UTC day, in the form the day's root commits to. */
  async function dayLooks(day: number): Promise<WalletLook[]> {
    const rows = await d.pg.all<{ agent_id: number; at: Date; wallets: string[]; sources: any }>(
      "select agent_id, at, wallets, sources from mine.agent_wallet_obs where at >= ? and at < ? order by agent_id, at, id",
      new Date(day * DAY_MS).toISOString(), new Date((day + 1) * DAY_MS).toISOString());
    return sortLooks(rows.map((r) => ({ agentId: r.agent_id, at: new Date(r.at).toISOString(), owner: String(r.sources?.owner ?? ""),
      agentWallet: r.sources?.agentWallet ?? null, fileHash: r.sources?.fileHash ?? null, wallets: r.wallets ?? [] })));
  }
  /** A fresh look, read from the registry and the file now (best effort: a failed read records nothing). */
  async function lookAt(id: number) {
    if (!d.registry) return;
    const owner = await d.registry.owner(id).catch(() => null);
    const uri = owner ? await d.registry.uri(id).catch(() => null) : null;
    const file = uri ? await d.registry.file(uri).catch(() => null) : null;
    if (!owner || !file) return;
    const q = file?.postQuantum ?? file?.quantum;
    const listed = Array.isArray(q?.wallets) ? q.wallets.filter((w: unknown) => typeof w === "string" && /^0x[0-9a-fA-F]{40}$/.test(w)) : [];
    const aw = await d.registry.agentWallet?.(id).catch(() => null);
    await keepLook(id, owner, aw ?? null, listed, file);
  }

  /** Registers an outside agent (or refreshes its key): owner and file from the Identity Registry, key from the file. */
  async function registerAgent(req: IncomingMessage, body: any) {
    if (!d.registry) throw new d.HttpError(503, "outside agents aren't switched on");
    limit(d.ip(req), 20);
    const id = agentId(body?.agent_id);
    const known = await d.pg.one<{ refreshed_at: Date }>("select refreshed_at from mine.outside_agents where agent_id = ?", id);
    if (known && now() - new Date(known.refreshed_at).getTime() < 10 * 60_000) throw new d.HttpError(429, "this agent was refreshed in the last 10 minutes");
    const owner = await d.registry.owner(id).catch(() => null);
    if (!owner) throw new d.HttpError(404, "no such agent in the ERC-8004 Identity Registry on Robinhood Chain");
    const uri = await d.registry.uri(id).catch(() => null);
    if (!uri) throw new d.HttpError(400, "the agent has no registration file (agentURI)");
    const file = await d.registry.file(uri).catch((e) => { throw new d.HttpError(400, `the agent file couldn't be read: ${e instanceof Error ? e.message : e}`); });
    const q = file?.postQuantum ?? file?.quantum;   // ERC-8547 names it postQuantum, the first SDK wrote quantum: both read
    const pk = typeof q?.publicKey === "string" ? q.publicKey.toLowerCase() : "";
    if (q?.alg !== "ML-DSA-65" || !/^0x[0-9a-f]+$/.test(pk) || (pk.length - 2) / 2 !== ML_DSA65_PUBLIC)
      throw new d.HttpError(400, 'the agent file needs "postQuantum": {"alg": "ML-DSA-65", "publicKey": "0x..."} (1952-byte key; the SDK makes it)');
    // the wallets its transactions must involve: owner, agentWallet, and the file's own list (only the owner sets it)
    const aw = await d.registry.agentWallet?.(id).catch(() => null);
    const listed = Array.isArray(q?.wallets) ? q.wallets.filter((w: unknown) => typeof w === "string" && /^0x[0-9a-fA-F]{40}$/.test(w)) : [];
    const wallets = [...new Set([owner, aw, ...listed].filter((w): w is string => !!w && !/^0x0{40}$/i.test(w)).map((w) => w.toLowerCase()))].slice(0, 20);
    let previous: PreviousKey[];
    try { previous = readPreviousKeys(q.previousKeys, ML_DSA65_PUBLIC); }
    catch (e) { throw new d.HttpError(400, `the agent file: ${e instanceof Error ? e.message : e}`); }
    const freeUntil = new Date(now() + (d.fee?.freeDays ?? 30) * DAY_MS).toISOString();
    await d.pg.run(`insert into mine.outside_agents (agent_id, owner, public_key, uri, free_until, wallets, previous_keys) values (?, ?, ?, ?, ?, ?::text::jsonb, ?::text::jsonb)
      on conflict (agent_id) do update set owner = excluded.owner, public_key = excluded.public_key, uri = excluded.uri,
        wallets = excluded.wallets, previous_keys = excluded.previous_keys, refreshed_at = now()`,
      id, owner, pk, uri.slice(0, 2000), freeUntil, JSON.stringify(wallets), JSON.stringify(previous));
    await keepLook(id, owner, aw ?? null, listed, file);
    return agentView(id);
  }

  async function agentView(id: number) {
    const a = await d.pg.one<{ owner: string; public_key: string; uri: string; registered_at: Date; free_until: Date; wallets: string[];
      bond_wei: string; banned_until: Date | null }>(
      "select owner, public_key, uri, registered_at, free_until, wallets, bond_wei, banned_until from mine.outside_agents where agent_id = ?", id);
    if (!a) throw new d.HttpError(404, "this agent isn't registered here: POST /api/validate/agents {agent_id}");
    const marks = await d.pg.all<{ day: number | null; kind: string; reason: string; slashed_wei: string; paid: unknown; tx: string | null; made_at: Date }>(
      "select day, kind, reason, slashed_wei, paid, tx, made_at from mine.agent_marks where agent_id = ? order by made_at desc limit 100", id);
    const days = await d.pg.all<{ day: number; trades: number; fee_wei: string; status: string | null; tx: string | null; reason: string | null; incomplete: any }>(`select a.day,
        jsonb_array_length(a.trades) as trades, a.fee_wei, t.status, v.tx, t.reason, t.incomplete
      from mine.agent_days a left join mine.validation_tasks t on t.kind = 'agent' and t.subject = a.agent_id and t.day = a.day
        left join mine.validated_days v on v.day = a.day
      where a.agent_id = ? order by a.day desc limit 60`, id);
    return {
      agent_id: id, owner: a.owner, public_key: a.public_key, uri: a.uri, registered_at: a.registered_at, free_until: a.free_until,
      fee_flyai_per_day: d.fee ? Number(d.fee.wei / 10n ** 15n) / 1000 : 0,
      wallets: a.wallets, bond_wei: a.bond_wei, bond_required_wei: (d.bond?.wei ?? 0n).toString(),
      banned_until: a.banned_until && new Date(a.banned_until).getTime() > now() ? a.banned_until : null,
      record: { invalid_days: marks.filter((m) => m.kind === "invalid").length, fraud: marks.filter((m) => m.kind === "fraud").length,
        incomplete_days: days.filter((x) => (x.incomplete?.missing ?? 0) > 0).length },
      marks: marks.map((m) => ({ day: m.day != null ? dayText(m.day) : null, kind: m.kind, reason: m.reason, slashed_wei: m.slashed_wei, paid: m.paid,
        reputation_tx: m.tx, at: m.made_at })),
      days: days.map((x) => ({ day: dayText(x.day), trades: x.trades, status: x.status ?? "open", reason: x.status === "invalid" ? x.reason : null,
        incomplete: x.incomplete?.missing ? x.incomplete : null, anchored_tx: x.tx, fee_wei: x.fee_wei })),
    };
  }

  /** The key an agent's registration file (as last read) puts in effect for a day, and whether that key is retired. */
  async function keyOn(agent: number, day: number) {
    const a = await d.pg.one<{ public_key: string; previous_keys: PreviousKey[] | null }>("select public_key, previous_keys from mine.outside_agents where agent_id = ?", agent);
    if (!a) return null;
    const k = keyForDay(a.public_key, a.previous_keys ?? [], dayText(day));
    return { ...k, retired: k.until !== null && k.key !== a.public_key };
  }
  const conflicts = (agent: number, day: number) => d.pg.all<{ message_hash: string; message: string; signature: string }>(
    "select message_hash, message, signature from mine.agent_conflicts where agent_id = ? and day = ? order by message_hash", agent, day);

  /** An outside agent's signed day: checked (signature, message, lines -> root) before it is taken; the fee, then a task. */
  async function submitDay(req: IncomingMessage, id: number, body: any) {
    limit(d.ip(req), 30);
    const a = await d.pg.one<{ owner: string; public_key: string; free_until: Date; bond_wei: string; bonds_posted: number; banned_until: Date | null }>(
      "select owner, public_key, free_until, bond_wei, bonds_posted, banned_until from mine.outside_agents where agent_id = ?", id);
    if (!a) throw new d.HttpError(404, "register the agent first: POST /api/validate/agents {agent_id}");
    // the agent changed hands since it registered (an ERC-8004 identity is a token): the old owner's bond goes back to
    // whoever posted it, and the new owner registers again, with its own key, wallets and bond (the user, 12-06)
    const ownerNow = d.registry ? await d.registry.owner(id).catch(() => null) : null;
    if (ownerNow && ownerNow.toLowerCase() !== a.owner.toLowerCase()) {
      await returnBond(id, "owner-change");
      await d.pg.run("update mine.outside_agents set owner = ?, refreshed_at = ? where agent_id = ?", ownerNow, new Date(0).toISOString(), id);
      throw new d.HttpError(409, "this agent changed owner: the new owner registers it again (POST /api/validate/agents) with its own key; the previous owner's bond went back to them");
    }
    if (a.banned_until && new Date(a.banned_until).getTime() > now())
      throw new d.HttpError(403, `this agent is banned until ${new Date(a.banned_until).toISOString().slice(0, 10)} for proven fraud (see its marks)`);
    const day = dayNum(String(body?.day ?? ""));
    if (day === null) throw new d.HttpError(400, "day is YYYY-MM-DD (UTC)");
    if (day >= todayNum()) throw new d.HttpError(400, "only a finished UTC day can be sent");
    if (day < todayNum() - 1) throw new d.HttpError(400, "too late: a day can be sent until the end of the next UTC day");
    const trades = body?.trades;
    if (!Array.isArray(trades) || trades.length > 5000) throw new d.HttpError(400, "trades: up to 5000 lines");
    // the key for that day, not today's: after a rotation the old key still signs its last day (ERC-8547 previousKeys)
    const key = (await keyOn(id, day))!.key;
    if (trades.some((l) => String(l).length > 400)) throw new d.HttpError(400, "a trade line is up to 400 characters");   // this server's limit, not the ERC's
    const b: Bundle = { agent: id, day: dayText(day), public_key: key, trades: trades.map(String), root: String(body?.root ?? "").toLowerCase(),
      message: String(body?.message ?? ""), signature: String(body?.signature ?? "").toLowerCase(),
      // a version 2 message signs the agent's wallet set: the day carries it (checkBundle checks it against the message)
      ...(body?.wallets != null ? { signed_wallets: body.wallets } : {}),
      // a version 3 message also settles earlier days' unsigned wallets (ERC-8547 resolutions)
      ...(body?.resolutions != null ? { resolutions: body.resolutions } : {}) };
    if (!/^0x[0-9a-f]{64}$/.test(b.root)) throw new d.HttpError(400, "root is 0x + 64 hex");
    const v = await checkBundle(b, null);   // signature, canonical message and root here; the chain is the validators' part
    if (!v.ok) throw new d.HttpError(400, `rejected: ${v.reason}`);
    // each resolution names a day this agent sent with a signed set, and a wallet that set didn't hold
    for (const r of b.resolutions ?? []) {
      const at = dayNum(r.day);
      const was = at === null ? null : await d.pg.one<{ wallets: string[] | null }>("select wallets from mine.agent_days where agent_id = ? and day = ?", id, at);
      if (!was) throw new d.HttpError(400, `resolution for ${r.day}: this agent sent no log that day`);
      if (!was.wallets) throw new d.HttpError(400, `resolution for ${r.day}: that day signed no wallet set, so nothing on it is disputed`);
      if (was.wallets.includes(r.wallet)) throw new d.HttpError(400, `resolution for ${r.day}: ${r.wallet} was already in that day's signed set`);
    }
    if (await d.pg.one("select 1 from mine.agent_days where agent_id = ? and day = ?", id, day)) throw new d.HttpError(409, "this day was already sent (a day is sent once)");
    // the bond, from the owner's mine balance with the first day AFTER the free month (the user, 12-06: "drop the bond"
    // during the free month so trying it costs nothing), and again after it was returned or slashed
    const freeMonth = now() <= new Date(a.free_until).getTime();
    if (d.bond && d.bond.wei > 0n && !freeMonth && BigInt(a.bond_wei || "0") < d.bond.wei) {
      const need = d.bond.wei - BigInt(a.bond_wei || "0"), n = a.bonds_posted + 1;
      if (!(await d.bond.charge(a.owner, need, `agentbond:${id}:${n}`, dayText(day).slice(0, 7))))
        throw new d.HttpError(402, `post the bond first: the owner's mine balance needs ${Number(need / 10n ** 15n) / 1000} $FLYAI (returned on request, lost only on proven fraud)`);
      await d.pg.run("update mine.outside_agents set bond_wei = ?, bonds_posted = ?, bond_owner = ? where agent_id = ?", d.bond.wei.toString(), n, a.owner, id);
    }
    let fee = 0n;
    if (d.fee && d.fee.wei > 0n && now() > new Date(a.free_until).getTime()) {
      fee = d.fee.wei;
      if (!(await d.fee.charge(a.owner, fee, `agentfee:${id}:${day}`, dayText(day).slice(0, 7))))
        throw new d.HttpError(402, `the free month is over: the owner's mine balance needs ${Number(fee / 10n ** 15n) / 1000} $FLYAI per logged day`);
    }
    const leaf = messageLeaf(b.message);
    await d.pg.tx(async (q) => {
      await q.run(`insert into mine.agent_days (agent_id, day, trades, root, message, signature, public_key, leaf, fee_wei, wallets, resolutions)
        values (?, ?, ?::text::jsonb, ?, ?, ?, ?, ?, ?, ?::text::jsonb, ?::text::jsonb)`, id, day, JSON.stringify(b.trades), b.root, b.message, b.signature, key, leaf,
        fee.toString(), b.signed_wallets ? JSON.stringify(b.signed_wallets) : null, b.resolutions ? JSON.stringify(b.resolutions) : null);
      await q.run("insert into mine.validation_tasks (kind, subject, day) values ('agent', ?, ?) on conflict do nothing", id, day);
    });
    // a look at its classical records with every day it sends: when a wallet first appeared (ERC-8547 resolutions)
    await lookAt(id).catch(() => {});
    return { status: "received", day: b.day, leaf, fee_wei: fee.toString() };
  }

  /**
   * A second signed log for a day the agent already sent here, with a different root: the agent's own key signed two
   * versions of one day, which no honest agent does. Proven fraud: the bond goes to the signed-in wallet that sent it.
   * Every such message is kept and named in the day's report (ERC-8547 conflictingMessages). Two are kept without a
   * penalty: one that arrives after a retired key's cut-off (whoever found the old key could have made it), and one over
   * the same trade lines (signed again with another wallet set, say).
   */
  async function evidence(req: IncomingMessage, id: number, body: any) {
    limit(d.ip(req), 20);
    const reporter = d.session ? await d.session(req) : null;
    if (!reporter) throw new d.HttpError(401, "sign in with the wallet that should receive the bond");
    const day = dayNum(String(body?.day ?? ""));
    if (day === null) throw new d.HttpError(400, "day is YYYY-MM-DD (UTC)");
    const kept = await d.pg.one<{ root: string; public_key: string; message: string }>("select root, public_key, message from mine.agent_days where agent_id = ? and day = ?", id, day);
    if (!kept) throw new d.HttpError(404, "this agent sent no log here for that day");
    const trades = Array.isArray(body?.trades) ? body.trades.map(String).slice(0, 5000) : null;
    if (!trades) throw new d.HttpError(400, "trades: the other log's lines");
    const b: Bundle = { agent: id, day: dayText(day), public_key: kept.public_key, trades, root: String(body?.root ?? "").toLowerCase(),
      message: String(body?.message ?? ""), signature: String(body?.signature ?? "").toLowerCase(),
      // a version 2 / 3 message signs the wallet set (and resolutions): the other log carries them, as submitDay's does (from #378)
      ...(body?.wallets != null ? { signed_wallets: body.wallets } : {}),
      ...(body?.resolutions != null ? { resolutions: body.resolutions } : {}) };
    if (b.message === kept.message) throw new d.HttpError(400, "that's the same log (same message)");
    const v = await checkBundle(b, null);   // signature, and the canonical v1 / v2 / v3 message for this agent, day and root
    if (!v.ok && !v.intact) throw new d.HttpError(400, `not a second log signed by this agent's key: ${v.reason}`);
    const hash = hex(keccak_256(new TextEncoder().encode(b.message)));
    // at most 50 a day per agent: one is proof enough, and a leaked key can make any number
    const inserted = await d.pg.run(`insert into mine.agent_conflicts (agent_id, day, message_hash, message, signature) select ?, ?, ?, ?, ?
      where (select count(*) from mine.agent_conflicts where agent_id = ? and day = ?) < 50 on conflict do nothing`, id, day, hash, b.message, b.signature, id, day);
    // past the cap the insert keeps nothing: a message already kept still answers "recorded", a new one must not
    const keptConflict = inserted > 0 || !!(await d.pg.one("select 1 from mine.agent_conflicts where agent_id = ? and day = ? and message_hash = ?", id, day, hash));
    const recorded = (why: string) => {
      if (!keptConflict) throw new d.HttpError(409, "50 conflicting messages are already kept for this day, so this one wasn't kept");
      return { status: "recorded", agent_id: id, day: b.day, message_hash: hash, reason: why };
    };
    const k = await keyOn(id, day);
    if (k?.retired && k.key === kept.public_key.toLowerCase() && now() / 1000 >= cutOff(k.until!))
      return recorded("the key is retired and its cut-off has passed: whoever holds the old key could have signed this, so it proves nothing about the agent");
    if (b.root === kept.root.toLowerCase()) return recorded("the same trade lines, signed in another message");
    if (await d.pg.one("select 1 from mine.agent_marks where agent_id = ? and day = ? and kind = 'fraud'", id, day))
      throw new d.HttpError(409, "this day's fraud is already proven");
    await slash(id, day, `signed two different logs for ${b.day} (roots ${kept.root} and ${b.root})`, [reporter]);
    return { status: "proven", agent_id: id, day: b.day };
  }

  /** The owner takes the bond back: nothing of the agent's may be open, and its last day must be a week old. */
  async function unbond(req: IncomingMessage, id: number) {
    const who = d.session ? await d.session(req) : null;
    const a = await d.pg.one<{ owner: string; bond_wei: string; bonds_posted: number; bond_owner: string | null }>(
      "select owner, bond_wei, bonds_posted, bond_owner from mine.outside_agents where agent_id = ?", id);
    if (!a) throw new d.HttpError(404, "this agent isn't registered here");
    const poster = a.bond_owner ?? a.owner;            // the bond goes back to whoever posted it, even after a transfer
    if (!who || who.toLowerCase() !== poster.toLowerCase()) throw new d.HttpError(403, "sign in with the wallet that posted the bond");
    if (await d.pg.one("select 1 from mine.validation_tasks where kind = 'agent' and subject = ? and status = 'open'", id))
      throw new d.HttpError(409, "a day of this agent is still being checked");
    const last = await d.pg.one<{ day: number | null }>("select max(day) as day from mine.agent_days where agent_id = ?", id);
    if (last?.day != null && last.day > todayNum() - 8) throw new d.HttpError(409, "the bond comes back a week after the agent's last logged day");
    let back = 0n;
    await d.pg.tx(async (q) => {
      const r = await q.one<{ bond_wei: string }>("select bond_wei from mine.outside_agents where agent_id = ? for update", id);
      back = BigInt(r?.bond_wei || "0");
      if (back <= 0n) return;
      await q.run("update mine.outside_agents set bond_wei = '0' where agent_id = ?", id);
      await payout(q, poster, back, `agentbond-return:${id}:${a.bonds_posted}`, new Date(now()).toISOString().slice(0, 7));
    });
    if (back <= 0n) throw new d.HttpError(409, "there is no bond to return");
    return { status: "returned", wei: back.toString() };
  }

  /** One log's bundle, its validation and its proof into the anchored day root. */
  async function dayView(kind: Kind, id: number, day: number) {
    const b = await cachedBundle(kind, id, day);
    if (!b) throw new d.HttpError(404, "no signed log for that day");
    const t = await d.pg.one<{ id: number; status: string; reason: string | null; incomplete: any }>("select id, status, reason, incomplete from mine.validation_tasks where kind = ? and subject = ? and day = ?", kind, id, day);
    // ERC-8547 resolutions from the agent's later signed days, applied by reference (the day's own record is unchanged)
    const rc = kind === "agent" ? await resolvedCompleteness(id, day, t?.incomplete ?? null) : { c: t?.incomplete ?? null, resolved: [] as any[], refused: [] as any[] };
    // the key that signs for this agent today (a fly's key is fixed; an agent's comes from its file, as last registered)
    const keyNow = kind === "agent"
      ? (await d.pg.one<{ public_key: string }>("select public_key from mine.outside_agents where agent_id = ?", id))?.public_key ?? null
      : b.public_key;
    const verdicts = t ? (await d.pg.one<{ n: number; ok: number }>("select count(*)::int as n, count(*) filter (where ok)::int as ok from mine.validation_verdicts where task_id = ?", t.id)) : null;
    const v = await d.pg.one<{ root: string; agents: number; leaves: { kind: Kind; subject: number; leaf: string }[]; tx: string | null; posted_at: Date | null; note: string | null }>(
      "select root, agents, leaves, tx, posted_at, note from mine.validated_days where day = ?", day);
    const stamp = (k: "logs" | "validated") => d.pg.one<{ status: string; height: number | null; block_time: Date | null }>(
      "select status, height, block_time from mine.btc_stamps where kind = ? and day = ?", k, day).catch(() => undefined)
      .then((x) => (x ? { ...x, ots: `/api/validate/btc/${k}/${dayText(day)}.txt.ots`, file: `/api/validate/btc/${k}/${dayText(day)}.txt` } : null));
    // the validated tree (FlyLogRootsV2): pq-leaf-v2 from 2026-12-06, so its leaf commits to the signature too
    const format = leafFormatOf(day);
    const vLeaf = validatedLeaf(day, b.message, b.signature);
    let vProof = null;
    if (v) {
      const i = v.leaves.findIndex((l) => l.kind === kind && l.subject === id);
      if (i >= 0 && v.leaves[i].leaf === vLeaf) vProof = merkle(v.leaves.map((l) => bytes(l.leaf))).proof(i);
    }
    // each leaf_format is named with its tree: a fly's log sits in two trees, and the report's leafFormat is the validated one's
    const validated = { tree: "FlyLogRootsV2", leaf_format: format, leaf: vLeaf, root: v?.root ?? null, proof: vProof, in_day: vProof !== null, bitcoin: await stamp("validated"),
      anchor: v?.tx || v?.note === "anchored by another submitter"
        ? { contract: d.anchor?.contract ?? null, chain_id: d.anchor?.chainId ?? null, tx: v.tx, posted_at: v.posted_at, note: v.note } : null };
    // a fly's top-level leaf/proof/day_root stay its FlyLogRoots (V1, pq-leaf-v1) tree, as before; an agent's are the
    // validated tree's (it has no V1 tree)
    const v1 = kind === "fly" ? await d.flyBundle(id, day) : null;
    const top = v1
      ? { tree: "FlyLogRoots", leaf_format: "pq-leaf-v1", leaf: v1.leaf, day_root: v1.day_root ?? null, proof: v1.proof ?? null, in_day: !!v1.proof, bitcoin: await stamp("logs"),
          anchor: v1.anchor ? { contract: v1.anchor.contract ?? null, chain_id: 4663, tx: v1.anchor.tx, posted_at: v1.anchor.posted_at, note: null } : null }
      : { tree: "FlyLogRootsV2", leaf_format: format, leaf: vLeaf, day_root: validated.root, proof: vProof, in_day: vProof !== null, bitcoin: validated.bitcoin, anchor: validated.anchor };
    // ERC-8547 retired keys and conflicting messages (12-28)
    let keys: Record<string, unknown> = {};
    if (kind === "agent") {
      const k = await keyOn(id, day), inEffect = !!k && k.key === b.public_key.toLowerCase(), retired = inEffect && k!.retired;
      const others = await conflicts(id, day);
      let proven = false, at = 0, read = true;
      if (vProof && (retired || others.length)) try {
        if (!d.anchor?.anchoredAt) throw new Error("no chain");
        proven = (await d.anchor.rootOf(day)).toLowerCase() === v!.root.toLowerCase();
        if (proven) at = await d.anchor.anchoredAt(day);
      } catch { read = false; }
      // dated by the anchor only: this server doesn't read ERC-8004 validation requests, so false means "not by its anchor"
      const dated = !retired || !read ? null : proven && at > 0 && isDated(k!.until!, [at]);
      keys = {
        key: { in_effect: inEffect, retired, until: retired ? k!.until : null, cut_off: retired ? new Date(cutOff(k!.until!) * 1000).toISOString() : null, dated_by_anchor: dated },
        conflicting_messages: others.length ? others : null,
        // is this one the day's log beside them? null: no conflict, or the chain couldn't be read
        days_log: !others.length || !read ? null
          : daysLog([{ dated, provesIntoRoot: proven }, ...others.map(() => ({ dated: retired ? false : null, provesIntoRoot: false }))], retired) === 0,
      };
    }
    return {
      ...b,
      ...keys,
      validation: { status: t?.status ?? "open", reason: t?.reason ?? null, verdicts: verdicts?.n ?? 0, said_valid: verdicts?.ok ?? 0,
        incomplete: t?.incomplete?.missing ? t.incomplete : null },
      // ERC-8547 "Verification results": completeness (null: not checked, e.g. flies, whose log is their own trade record)
      // and the key in force now (current authority)
      completeness: completenessChecked(rc.c)
        ? { missing: rc.c.missing, examples: rc.c.examples ?? [], checked_transfers: rc.c.checked_transfers ?? 0,
            evidence: rc.c.evidence ?? "available", contract_wallets: rc.c.contract_wallets ?? [],
            removed_wallets: rc.c.removed_wallets ?? null, unsigned_wallets: rc.c.unsigned_wallets ?? null,
            disputed: rc.c.disputed ?? null, resolved: rc.resolved.length ? rc.resolved : null, refused_resolutions: rc.refused.length ? rc.refused : null,
            tx_from: rc.c.tx_from ?? null, ...(rc.c.same_operator ? { same_operator: rc.c.same_operator } : {}) } : null,
      key_now: keyNow,
      report: `/api/validate/${kind === "fly" ? "fly" : "agents"}/${id}/days/${dayText(day)}/report`,
      ...top,
      validated,
    };
  }

  /**
   * ERC-8547 report for one log: the six results apart (never one "verified"), the completeness check as it was run,
   * and the validation status the registry response would reflect. Integrity is recomputed here (signature, canonical
   * message, lines -> root). Attribution and action-/anchor-time authority stay "unknown": no ownership epochs yet, and
   * the key comes from a registration file its owner can rewrite (no ERC-8373 binding yet).
   */
  async function report(kind: Kind, id: number, day: number): Promise<{ body: string; hash: string }> {
    const b = await cachedBundle(kind, id, day);
    if (!b) throw new d.HttpError(404, "no signed log for that day");
    const t = await d.pg.one<{ status: string; reason: string | null; incomplete: any }>(
      "select status, reason, incomplete from mine.validation_tasks where kind = ? and subject = ? and day = ?", kind, id, day);
    const own = await checkBundle(b, null), integrity = own.ok || !!own.intact;   // steps 1 to 3 only
    const keyNow = kind === "agent"
      ? (await d.pg.one<{ public_key: string }>("select public_key from mine.outside_agents where agent_id = ?", id))?.public_key ?? null
      : b.public_key;
    const { c, resolved, refused } = kind === "agent" ? await resolvedCompleteness(id, day, t?.incomplete ?? null)
      : { c: t?.incomplete ?? null, resolved: [] as any[], refused: [] as any[] };
    const checked = completenessChecked(c);
    const unevaluated = kind === "agent" ? await unevaluatedFor(id, day) : [];
    const body = reportJson({
      agentRegistry: kind === "agent" ? `eip155:${AGENT_CHAIN}:${AGENT_REGISTRY}` : null, agentId: kind === "agent" ? id : null,
      fly: kind === "fly" ? id : null, day: dayText(day), leafFormat: leafFormatOf(day), messageHash: hex(keccak_256(new TextEncoder().encode(b.message))),
      results: {
        integrity: integrity ? "true" : "false",
        completeness: checked ? (c.missing > 0 ? "false" : c.evidence === "partial" || c.disputed > 0 ? "unknown" : "true") : "unknown",
        historicalAttribution: "unknown", actionTimeAuthority: "unknown", anchorTimeAuthority: "unknown",
        currentAuthority: keyNow ? (keyNow.toLowerCase() === b.public_key.toLowerCase() ? "true" : "false") : "unknown",
      },
      // every check this server runs is the one kind (rows from before 12-07 named it in words)
      completeness: c && c.source ? { source: COMPLETENESS_SOURCE, from: c.from, to: c.to, wallets: c.wallets ?? [], rules: c.rules, exclusions: c.exclusions ?? [],
        evidence: c.evidence ?? "available", missing: c.missing_all ?? c.examples ?? [], removedWallets: c.removed_wallets ?? null,
        unsignedWallets: c.unsigned_wallets ?? null, disputed: c.unsigned_wallets ? c.disputed_all ?? [] : null,
        ...(resolved.length ? { resolved: resolved.map((r) => ({ wallet: r.wallet, as: r.as, by: r.by, messageHash: r.messageHash })) } : {}),
        ...(refused.length ? { refusedResolutions: refused.map((r) => ({ wallet: r.wallet, as: r.as, by: r.by, messageHash: r.messageHash, reason: r.reason })) } : {}),
        // the tx-from source, checked beside it (12-10): every transaction the signed wallets executed, where watched
        ...(c.tx_from ? { txFrom: { source: c.tx_from.source, rules: c.tx_from.rules, evidence: c.tx_from.evidence, executed: c.tx_from.executed ?? null,
          missing: c.tx_from.missing_all ?? [], uncoveredWallets: c.tx_from.uncovered_wallets ?? null } } : {}) } : null,
      unevaluated,
      uncitedEntries: uncitedEntries(b.trades),
      conflictingMessages: kind === "agent" ? (await conflicts(id, day)).map((x) => x.message_hash) : [],
    });
    return { body, hash: hex(keccak_256(new TextEncoder().encode(body))) };
  }

  // ---- getting more validators to register a signing key (only registered keys count toward the quorum) ----

  /** The free gas: checks everything first, books the grant, then sends (a failed send is unbooked). */
  async function gas(req: IncomingMessage) {
    const g = d.gasGrant, a = d.anchor;
    if (!g || g.wei <= 0n || !a?.sendValue || !a.keyOfWallet || !a.ethBalance) throw new d.HttpError(503, "free gas isn't switched on");
    const miner = d.miner(req), wallet = walletOfMiner(miner);
    const done = await d.pg.one<{ tx: string | null }>("select tx from mine.validator_gas where wallet = ?", wallet);
    if (done) throw new d.HttpError(409, "this wallet already got its free gas");
    const right = await d.pg.one<{ n: number }>(
      "select count(*)::int as n from mine.validation_verdicts where wallet = ? and correct and at > now() - interval '14 days'", wallet);
    if ((right?.n ?? 0) < g.minCorrect) throw new d.HttpError(403, `check ${g.minCorrect} logs correctly first (mining with validating on): you have ${right?.n ?? 0}`);
    if (await a.keyOfWallet(wallet)) throw new d.HttpError(409, "this wallet already has a validator key registered");
    if ((await a.ethBalance(wallet)) >= g.wei) throw new d.HttpError(409, "this wallet already has enough gas to register");
    // book it first (one row per wallet, a daily cap in the same transaction), so two clicks can't both send
    const booked = await d.pg.tx(async (q) => {
      const today = await q.one<{ n: number }>("select count(*)::int as n from mine.validator_gas where at > now() - interval '1 day'");
      if ((today?.n ?? 0) >= g.perDay) return "cap";
      const n = await q.run(`insert into mine.validator_gas (wallet, miner, amount_wei) values (?, ?, ?) on conflict (wallet) do nothing`,
        wallet, miner, g.wei.toString());
      return n ? "ok" : "dup";
    }, "validator-gas");
    if (booked === "cap") throw new d.HttpError(429, "today's free gas is used up: try again tomorrow");
    if (booked === "dup") throw new d.HttpError(409, "this wallet already got its free gas");
    try {
      const tx = await a.sendValue(wallet, g.wei);
      await d.pg.run("update mine.validator_gas set tx = ? where wallet = ?", tx, wallet);
      return { status: "sent", tx, wei: g.wei.toString() };
    } catch (e) {
      // nothing left the keeper: the wallet may ask again; anything that may have been sent stays booked
      if ((e as { unsent?: boolean }).unsent) await d.pg.run("delete from mine.validator_gas where wallet = ? and tx is null", wallet);
      throw new d.HttpError(502, `sending the gas failed: ${e instanceof Error ? e.message : e}`);
    }
  }

  /** XP once for a registered key, after the chain says this miner's wallet registered it. */
  async function registered(req: IncomingMessage, body: any) {
    if (!d.anchor) throw new d.HttpError(503, "anchoring isn't switched on");
    const wallet = walletOfMiner(d.miner(req));
    const key = String(body?.key ?? "").toLowerCase();
    if (!/^0x[0-9a-f]{40}$/.test(key)) throw new d.HttpError(400, "key is the validator key's address");
    const owner = (await d.anchor.walletOfValidator(key).catch(() => null))?.toLowerCase();
    if (owner !== wallet) throw new d.HttpError(409, "that key isn't registered to your wallet on chain yet");
    const xp = d.registerXp ?? 0;
    const n = xp > 0 ? await d.pg.run(`insert into mine.xp_events (wallet, source, ref, xp, at) values (?, 'validator', ?, ?, ?) on conflict (ref) do nothing`,
      wallet, `validator:${wallet}`, xp, new Date(now()).toISOString()) : 0;
    return { status: "registered", xp: n ? xp : 0 };
  }

  // ---- explorer (12-14): every signed trade line of the flies and the outside agents, with its day's verdict and anchor ----

  const explorerCache = new Map<string, { at: number; body: unknown }>();
  const cachedView = async (key: string, make: () => Promise<unknown>) => {
    const hit = explorerCache.get(key);
    if (hit && hit.at > now() - 20_000) return hit.body;
    const body = await make();
    if (explorerCache.size > 500) explorerCache.clear();
    explorerCache.set(key, { at: now(), body });
    return body;
  };
  /** time | symbol | side | qty | usd | price | tx | tag [| chain | token] (bundlecheck ownLine); any other entry shows its kind, chain and hash */
  const lineFields = (line: string) => {
    const f = line.split("|");
    if (!ownLine(line)) {
      const at = f.findIndex((x, i) => i >= 2 && /^eip155:\d+$/.test(x));
      return { time: f[0] ?? "", symbol: f[1] ?? "", side: "", qty: "", usd: "", price: "", tx: entryTx(line), tag: "",
        chain: at > 0 ? f[at] : null, token: at > 0 && /^0x[0-9a-f]{40}$/i.test(f[at + 1] ?? "") ? f[at + 1] : null };
    }
    return { time: f[0] ?? "", symbol: f[1] ?? "", side: f[2] ?? "", qty: f[3] ?? "", usd: f[4] ?? "", price: f[5] ?? "", tx: f[6] ?? "",
      tag: f[7] ?? "", chain: f.length >= 10 ? f[8] : null, token: f.length >= 10 ? f[9] : null };
  };
  /**
   * GET /api/validate/explorer?kind=fly|agent&subject=N&day=YYYY-MM-DD&q=text&before=<time>&limit=50: trade lines,
   * newest first, each with its agent-day's verdict (open | valid | invalid, or null: no task yet) and the day's anchor.
   * Only what agents signed into their logs: a wallet's other activity shows in the day views' completeness checks.
   */
  async function explorer(u: URL) {
    const sp = u.searchParams, where: string[] = [], args: Arg[] = [];
    const kind = sp.get("kind");
    if (kind && kind !== "fly" && kind !== "agent") throw new d.HttpError(400, "kind is fly or agent");
    const subject = sp.get("subject") ? agentId(sp.get("subject")) : null;
    const dayText_ = sp.get("day"), day = dayText_ ? dayNum(dayText_) : null;
    if (dayText_ && day === null) throw new d.HttpError(400, "day is YYYY-MM-DD");
    const q = (sp.get("q") ?? "").trim().toLowerCase().slice(0, 80);
    const before = sp.get("before");
    if (before && !/^\d{4}-\d{2}-\d{2}T[\d:.]+Z$/.test(before)) throw new d.HttpError(400, "before is a line's time");
    const n = Math.min(100, Math.max(1, Number(sp.get("limit") ?? 50) || 50));
    const from = day ?? Math.floor(now() / DAY_MS) - 30;          // a day, or the last 30 days
    const part = (k: "fly" | "agent") => {
      const [table, col] = k === "fly" ? ["mine.quantum_days", "fly"] : ["mine.agent_days", "agent_id"];
      const c = [`x.day ${day !== null ? "=" : ">="} ?`]; const a: Arg[] = [from];
      if (subject !== null) { c.push(`x.${col} = ?`); a.push(subject); }
      args.push(...a);
      return `select '${k}'::text as kind, x.${col} as subject, x.day, l.line, l.n from ${table} x
        cross join lateral jsonb_array_elements_text(x.trades) with ordinality as l(line, n) where ${c.join(" and ")}`;
    };
    const parts = [kind !== "agent" ? part("fly") : null, kind !== "fly" ? part("agent") : null].filter(Boolean);
    if (before) { where.push("split_part(t.line, '|', 1) < ?"); args.push(before); }
    if (q) { where.push("position(? in lower(t.line)) > 0"); args.push(q); }
    args.push(n + 1);
    return cachedView(`e:${u.search}`, async () => {
      const rows = await d.pg.all<{ kind: Kind; subject: number; day: number; line: string; n: number; status: string | null; reason: string | null;
        anchor_tx: string | null; anchor_root: string | null; note: string | null }>(
        `select t.kind, t.subject, t.day, t.line, t.n, vt.status, vt.reason, v.tx as anchor_tx, v.root as anchor_root, v.note
         from (${parts.join(" union all ")}) t
           left join mine.validation_tasks vt on vt.kind = t.kind and vt.subject = t.subject and vt.day = t.day
           left join mine.validated_days v on v.day = t.day
         ${where.length ? "where " + where.join(" and ") : ""}
         order by split_part(t.line, '|', 1) desc, t.kind, t.subject, t.n desc limit ?`, ...args);
      const items = rows.slice(0, n).map((r) => ({ kind: r.kind, subject: r.subject, day: dayText(r.day), ...lineFields(r.line),
        status: r.status, reason: r.status === "invalid" ? r.reason : null,
        // in the day's validated tree only if its log was valid; the tree is anchored once tx is set
        anchor: r.status === "valid" && (r.anchor_tx || r.note === "anchored by another submitter")
          ? { tx: r.anchor_tx, root: r.anchor_root, contract: d.anchor?.contract ?? null, chain_id: 4663 } : null }));
      return { items, next: rows.length > n ? items[items.length - 1].time : null, from: dayText(from) };
    });
  }
  /** GET /api/validate/explorer/days?before=YYYY-MM-DD&limit=30: each day's tasks, its validated root and anchor, and its validator signatures. */
  async function explorerDays(u: URL) {
    const sp = u.searchParams, before = sp.get("before") ? dayNum(sp.get("before")!) : null;
    if (sp.get("before") && before === null) throw new d.HttpError(400, "before is YYYY-MM-DD");
    const n = Math.min(60, Math.max(1, Number(sp.get("limit") ?? 30) || 30));
    return cachedView(`d:${u.search}`, async () => {
      const rows = await d.pg.all<any>(
        `select t.day, count(*) filter (where t.status = 'valid')::int as valid, count(*) filter (where t.status = 'invalid')::int as invalid,
           count(*) filter (where t.status = 'open')::int as open,
           count(*) filter (where t.kind = 'fly')::int as flies, count(*) filter (where t.kind = 'agent')::int as agents_out,
           v.root, v.agents, v.tx, v.posted_at, v.note,
           (select count(*)::int from mine.anchor_signatures s where s.day = t.day and s.root = v.root) as sigs,
           (select count(*)::int from mine.anchor_signatures s where s.day = t.day and s.root = v.root and s.sent_tx = v.tx) as sigs_in_tx,
           (select count(*)::int from mine.anchor_signatures s where s.day = t.day and s.root = v.root and s.sent_tx is not null and s.sent_tx <> v.tx) as sigs_carried
         from mine.validation_tasks t left join mine.validated_days v on v.day = t.day
         ${before !== null ? "where t.day < ?" : ""}
         group by t.day, v.day order by t.day desc limit ?`, ...(before !== null ? [before, n] : [n]));
      return { days: rows.map((r) => ({ day: dayText(r.day), tasks: { valid: r.valid, invalid: r.invalid, open: r.open, flies: r.flies, agents: r.agents_out },
        validated: r.root ? { root: r.root, leaves: r.agents, anchor_tx: r.tx, posted_at: r.posted_at, note: r.note,
          signatures: { stored: r.sigs, in_anchor_tx: r.sigs_in_tx, carried_later: r.sigs_carried } } : null })),
        next: rows.length === n ? dayText(rows[rows.length - 1].day) : null };
    });
  }

  async function stats() {
    // registered signers vs the quorum (the page showed only who checked logs, which read as "5 validators")
    const signers = d.anchor?.validatorCount && d.anchor.quorum
      ? await Promise.all([d.anchor.validatorCount(), d.anchor.quorum()]).catch(() => null) : null;
    const [t, w, a, f] = await Promise.all([
      d.pg.one<any>(`select count(*) filter (where status = 'open')::int as open, count(*) filter (where status = 'valid')::int as valid,
        count(*) filter (where status = 'invalid')::int as invalid from mine.validation_tasks`),
      d.pg.one<any>(`select count(distinct wallet)::int as validators_24h, count(*)::int as verdicts_24h,
        count(*) filter (where correct)::int as correct_24h from mine.validation_verdicts where at > now() - interval '1 day'`),
      d.pg.one<any>("select max(day) as day from mine.validated_days where tx is not null or note = 'anchored by another submitter'"),
      d.pg.one<any>(`select (select count(*)::int from mine.outside_agents) as agents,
        (select coalesce(sum(fee_wei::numeric), 0)::text from mine.agent_days where at >= date_trunc('month', now())) as fees_month_wei,
        (select count(*)::int from mine.agent_marks where kind = 'invalid') as invalid_marks,
        (select count(*)::int from mine.agent_marks where kind = 'fraud') as fraud_marks,
        (select coalesce(sum(slashed_wei::numeric), 0)::text from mine.agent_marks where kind = 'fraud' and paid = '[]'::jsonb) as slashed_unpaid_wei`),
    ]);
    return { only: !!d.only, tasks: t, last_24h: w, last_validated_day: a?.day != null ? dayText(a.day) : null, per_task: PER_TASK,
      outside_agents: f?.agents ?? 0, agent_fees_this_month_wei: f?.fees_month_wei ?? "0",
      agent_marks: { invalid: f?.invalid_marks ?? 0, fraud: f?.fraud_marks ?? 0, slashed_unpaid_wei: f?.slashed_unpaid_wei ?? "0" },
      bond_flyai: d.bond ? Number(d.bond.wei / 10n ** 15n) / 1000 : 0,
      anchor: d.anchor ? { contract: d.anchor.contract, chain_id: d.anchor.chainId,
        registered_signers: signers ? signers[0] : null, quorum: signers ? signers[1] : null } : null,
      // what a validator earns, shown on /compute: points per right check and per co-signed day, XP for registering
      rewards: { check_points: units.bundle, sign_points: units.sign, register_xp: d.registerXp ?? 0,
        free_gas_wei: d.gasGrant && d.anchor?.sendValue ? d.gasGrant.wei.toString() : null, free_gas_min_correct: d.gasGrant?.minCorrect ?? null } };
  }

  /**
   * Every look at an agent's classical records, each with the leaf it is in its day's root and, once that day is closed,
   * the Merkle proof and the anchor: when a wallet first appeared is checkable by anyone, not only by this server.
   */
  async function agentLooks(id: number) {
    const rows = await d.pg.all<{ at: Date; wallets: string[]; sources: any }>(
      "select at, wallets, sources from mine.agent_wallet_obs where agent_id = ? order by at, id limit 500", id);
    const days = new Map<number, { root: string; leaves: any[]; tx: string | null; note: string | null } | null>();
    const out = [];
    for (const r of rows) {
      const look: WalletLook = { agentId: id, at: new Date(r.at).toISOString(), owner: String(r.sources?.owner ?? ""), agentWallet: r.sources?.agentWallet ?? null,
        fileHash: r.sources?.fileHash ?? null, wallets: r.wallets ?? [] };
      const day = Math.floor(new Date(r.at).getTime() / DAY_MS), leaf = lookLeaf(look);
      if (!days.has(day)) days.set(day, await d.pg.one<any>("select root, leaves, tx, note from mine.validated_days where day = ?", day) ?? null);
      const v = days.get(day);
      const i = v ? v.leaves.findIndex((l: any) => l.kind === "look" && l.leaf === leaf) : -1;
      out.push({ ...look, message: lookMessage(look), leaf, day: dayText(day), root: v?.root ?? null,
        proof: i >= 0 ? merkle(v!.leaves.map((l: any) => bytes(l.leaf))).proof(i) : null,
        anchor: v && (v.tx || v.note === "anchored by another submitter") ? { contract: d.anchor?.contract ?? null, chain_id: d.anchor?.chainId ?? null, tx: v.tx } : null });
    }
    return { agent: id, looks: out };
  }

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    const p = url.pathname;
    if (!p.startsWith("/api/validate/")) return false;
    let m: RegExpExecArray | null;
    if (req.method === "GET") {
      if (p === "/api/validate/stats") { d.send(res, 200, await stats()); return true; }
      if (p === "/api/validate/explorer") { limit(`view:${d.ip(req)}`, 600); d.send(res, 200, await explorer(url)); return true; }
      if (p === "/api/validate/explorer/days") { limit(`view:${d.ip(req)}`, 600); d.send(res, 200, await explorerDays(url)); return true; }
      if ((m = /^\/api\/validate\/agents\/(\d{1,10})$/.exec(p))) { d.send(res, 200, await agentView(agentId(m[1]))); return true; }
      if ((m = /^\/api\/validate\/agents\/(\d{1,10})\/looks$/.exec(p))) { limit(`view:${d.ip(req)}`, 600); d.send(res, 200, await agentLooks(agentId(m[1]))); return true; }
      if ((m = /^\/api\/validate\/(fly|agents)\/(\d{1,10})\/days\/([\d-]{10})$/.exec(p))) {
        limit(`view:${d.ip(req)}`, 600);
        const day = dayNum(m[3]);
        if (day === null) throw new d.HttpError(400, "day is YYYY-MM-DD");
        d.send(res, 200, await dayView(m[1] === "fly" ? "fly" : "agent", agentId(m[2]), day));
        return true;
      }
      if ((m = /^\/api\/validate\/(fly|agents)\/(\d{1,10})\/days\/([\d-]{10})\/report$/.exec(p))) {
        limit(`view:${d.ip(req)}`, 600);
        const day = dayNum(m[3]);
        if (day === null) throw new d.HttpError(400, "day is YYYY-MM-DD");
        // the exact bytes are the report: keccak256 of them is what a registry response's hash commits to
        const r = await report(m[1] === "fly" ? "fly" : "agent", agentId(m[2]), day);
        res.writeHead(200, { "content-type": "application/json; charset=utf-8", "x-report-keccak256": r.hash,
          "access-control-allow-origin": "*", "access-control-expose-headers": "x-report-keccak256", "cache-control": "no-store" });
        res.end(r.body);
        return true;
      }
      return false;
    }
    if (req.method !== "POST") return false;
    const body = await d.readJson(req);
    if (p === "/api/validate/claim") { d.send(res, 200, await claim(req, body)); return true; }
    if (p === "/api/validate/submit") { d.send(res, 200, await submit(req, body)); return true; }
    if (p === "/api/validate/sign") { d.send(res, 200, await sign(req, body)); return true; }
    if (p === "/api/validate/gas") { d.send(res, 200, await gas(req)); return true; }
    if (p === "/api/validate/registered") { d.send(res, 200, await registered(req, body)); return true; }
    if (p === "/api/validate/agents") { d.send(res, 200, await registerAgent(req, body)); return true; }
    if ((m = /^\/api\/validate\/agents\/(\d{1,10})\/days$/.exec(p))) { d.send(res, 200, await submitDay(req, agentId(m[1]), body)); return true; }
    if ((m = /^\/api\/validate\/agents\/(\d{1,10})\/evidence$/.exec(p))) { d.send(res, 200, await evidence(req, agentId(m[1]), body)); return true; }
    if ((m = /^\/api\/validate\/agents\/(\d{1,10})\/unbond$/.exec(p))) { d.send(res, 200, await unbond(req, agentId(m[1]))); return true; }
    return false;
  }

  /** A look at each checked fly's ERC-8004 records every 6 hours, so each day's root holds some (12-10). */
  async function lookFlies() {
    for (const [, agentId] of d.flyChecks ?? []) {
      const last = await d.pg.one<{ at: Date }>("select max(at) as at from mine.agent_wallet_obs where agent_id = ?", agentId);
      if (!last?.at || now() - new Date(last.at).getTime() >= 6 * 3_600_000) await lookAt(agentId).catch(() => {});
    }
  }

  async function tick() {
    await lookFlies().catch((e) => console.error("validate looks:", e instanceof Error ? e.message : e));
    await makeTasks();
    await settleStale();
    await closeDays();
    if (d.anchor) {
      const q = await d.anchor.quorum().catch(() => null);
      if (q != null) for (const day of await tickDays(Number(q))) await tryAnchor(day).catch((e) => console.error("validate anchor:", e instanceof Error ? e.message : e));
    }
    await postMarks().catch((e) => console.error("validate marks:", e instanceof Error ? e.message : e));
  }

  let timer: NodeJS.Timeout | null = null;
  return {
    route, tick, lookFlies, makeTasks, settle, closeDays, stats, claim, submit, sign, registerAgent, submitDay, dayView, report, evidence, unbond, postMarks, agentView,
    start() {
      if (timer) return;
      const run = () => tick().catch((e) => console.error("validate:", e instanceof Error ? e.message : e));
      setTimeout(run, 45_000);
      timer = setInterval(run, 5 * 60_000);
    },
  };
}
