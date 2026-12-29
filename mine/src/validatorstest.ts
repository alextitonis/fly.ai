/**
 * Fly Validators (src/validators.ts) against a real Postgres. One day: fly 1's log is good, fly 2's has a reverted
 * transaction, and two outside ERC-8004 agents send their signed day (one free, one past its free month, paying the
 * fee). Four wallets claim and check every log in "the browser" (src/bundlecheck.ts); 3 verdicts settle a task, the
 * server re-checks it, right verdicts earn and wrong ones count as rejected. After the window the day's tree is made
 * over the VALID logs only (fly 2 left out), three registered validators sign it and the keeper anchors it; each log
 * then proves into the anchored root.
 *   npm run test:validators
 */
import type { ServerResponse } from "node:http";
import { readFileSync } from "node:fs";
import { secp256k1 } from "@noble/curves/secp256k1.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import { ml_dsa65 } from "@noble/post-quantum/ml-dsa.js";
import { createQuantum, rootFromProof } from "./quantum.ts";
import { countedTransfers, createValidate, anchorDayData, anchorDaySignatures, recoverKey, dayText, jcs, interactionLinks, reportJson, transferFlows, type AgentRegistry } from "./validators.ts";
import { entryTx, inDay, lineChain, uncitedEntries, anchorDigest, attestationLeaf, canonicalMessage, checkBundle, dayRoot, involves, isResolutionList, leafFormatOf, lineOk, lookLeaf, merkleRoot, receiptOf, resolutionList, resolutionsHash, sortLooks, validatedLeaf, validatedRoot, walletSet, walletSetHash, type ReceiptLookup, type Resolution } from "./bundlecheck.ts";
import { cutOff, daysLog, isDated, keyForDay, readPreviousKeys } from "./agentkeys.ts";
import { startPg } from "./pgtest.ts";
import { selector } from "./staking.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
const DAY = 86_400_000;
const hex = (b: Uint8Array) => `0x${Buffer.from(b).toString("hex")}`;
const bytes = (h: string) => Uint8Array.from(Buffer.from(h.replace(/^0x/, ""), "hex"));
const utf8 = (s: string) => new TextEncoder().encode(s);
const SECRET = "test secret, not the real one: 32+ chars of anything";
class HttpError extends Error { status: number; constructor(status: number, message: string) { super(message); this.status = status; } }

const keyAddr = (priv: Uint8Array) => hex(keccak_256(secp256k1.getPublicKey(priv, false).subarray(1)).subarray(12));
const signDigest = (priv: Uint8Array, digest: string) => {
  const s = secp256k1.sign(Buffer.from(digest.slice(2), "hex"), priv, { prehash: false, format: "recovered" }) as Uint8Array;
  return hex(new Uint8Array([...s.subarray(1), 27 + s[0]]));      // r || s || v
};
/** What the SDK does: lines -> root -> canonical message -> ML-DSA-65 signature. */
const agentDay = (agent: number, day: string, lines: string[], secretKey: Uint8Array, wallets?: string[], resolutions?: Resolution[]) => {
  const root = merkleRoot(lines.map((l) => { const d = utf8(l); const b = new Uint8Array(d.length + 1); b.set(d, 1); return keccak_256(b); }));
  const ws = wallets ? walletSet(wallets) : null;     // version 2: the message signs the wallet set (ERC-8547)
  const rs = resolutions ? resolutionList(resolutions) : null;     // version 3: and resolutions of earlier days
  const message = canonicalMessage({ agent, day, trades: lines.length, root, wallets: ws, resolutions: rs });
  return { day, trades: lines, root, message, signature: hex(ml_dsa65.sign(utf8(message), secretKey)), ...(ws ? { wallets: ws } : {}), ...(rs ? { resolutions: rs } : {}) };
};

// ---- ERC-8547 key vectors (12-28): the key for a day, a retired key's cut-off, which message is the day's log ----
{
  const kv = JSON.parse(readFileSync(new URL("../../agentlog/key-vectors.json", import.meta.url), "utf8")), f = kv.file.postQuantum;
  check("key vectors: the key in effect for each day", kv.cases.every((c: any) => keyForDay(f.publicKey, f.previousKeys, c.day).key === c.key));
  check("key vectors: the cut-off", cutOff(kv.dated.cutOff.until) === kv.dated.cutOff.timestamp);
  for (const c of kv.dated.cases) {
    const k = keyForDay(f.publicKey, f.previousKeys, c.day);
    const got = k.until === null ? null : isDated(k.until, c.evidence ? [c.evidence.blockTimestamp] : []);
    check(`key vector: ${c.why}`, k.key === c.key && got === c.dated, String(got));
  }
  for (const c of kv.conflicting.cases) {
    const i = daysLog([c.A, c.B], c.keyRetired), j = daysLog([c.B, c.A], c.keyRetired);
    check(`key vector ${c.id}: ${c.why}`, (i === null ? null : "AB"[i]) === c.daysLog && (j === null ? null : "BA"[j]) === c.daysLog);
  }
  const bad = (v: unknown) => { try { readPreviousKeys(v, 2); return false; } catch { return true; } };
  check("previousKeys: none, or well-formed ones; equal until dates, wrong keys and dates that don't exist are refused",
    readPreviousKeys(undefined, 2).length === 0 && readPreviousKeys([{ publicKey: "0xAAbb", until: "2026-12-05" }], 2)[0].publicKey === "0xaabb"
    && bad([{ publicKey: "0xaabb", until: "2026-12-10" }, { publicKey: "0xccdd", until: "2026-12-10" }]) && bad([{ publicKey: "0xaa", until: "2026-12-10" }])
    && bad([{ publicKey: "0xaabb", until: "2026-02-30" }]) && bad({}) && bad([null]));
}

// ---- who moved tokens to whom (a disown is refused for a wallet that traded with the signed set that day) ----
{
  const T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef", pad = (a: string) => `0x${"0".repeat(24)}${a.slice(2)}`;
  const A = "0x00000000000000000000000000000000000000a1", B = "0x00000000000000000000000000000000000000B2";
  const f = transferFlows([
    { transactionHash: "0xAA", topics: [T, pad(A), pad(B)], data: "0x01" },
    { transactionHash: "0xbb", topics: [T, pad(A), pad(B)], data: "0x00" },                 // zero amount: not a move
    { transactionHash: "0xcc", topics: [T, pad(B), pad(A), "0x07"], data: "0x" },           // an NFT
    { transactionHash: "0xdd", topics: [T, pad(A)], data: "0x05" },                         // malformed
  ]);
  check("transferFlows: non-zero tokens and NFTs, lowercase, malformed and zero dropped",
    JSON.stringify(f) === JSON.stringify([{ from: A, to: B.toLowerCase(), tx: "0xaa" }, { from: B.toLowerCase(), to: A, tx: "0xcc" }]), JSON.stringify(f));
}

// ---- TMerlini's report vectors (ERC-8547 assets, 12-10): our report bytes for U0-U3 equal his, hash for hash ----
{
  const rv = (() => { try { return JSON.parse(readFileSync(new URL("../../agentlog/report-vectors.json", import.meta.url), "utf8")); } catch { return null; } })();
  check("report vectors are there", !!rv?.cases?.length);
  for (const c of rv?.cases ?? []) {
    const body = reportJson({ ...c.report, fly: null });
    check(`report vector ${c.id}: same bytes and responseHash`, body === c.bytes && hex(keccak_256(new TextEncoder().encode(body))) === c.responseHash, body.slice(0, 200));
  }
  // the badly formed ones our serializer can't produce: an empty unevaluated (N1), unsorted entries (N2), uncitedEntries 0 (N5)
  for (const id of ["N1", "N2", "N5", "N6"]) {
    const n = rv?.negative?.find((x: any) => x.id === id);
    check(`report vector ${id}: never produced`, !!n && reportJson({ ...n.report, fly: null }) !== n.bytes);
  }
}

// ---- ERC-8547 receipt vectors (12-17): entry time in the day, the entry's chain, outside step 4 ----
{
  const rv = JSON.parse(readFileSync(new URL("../../agentlog/receipt-vectors.json", import.meta.url), "utf8"));
  for (const c of rv.cases) {
    const ch = lineChain(c.entry), t = Date.parse(c.entry.split("|")[0]) / 1000;
    const want = c.expect.reason;
    const wellFormed = lineOk(c.entry) === (want !== "malformed") && (want !== "malformed" || uncitedEntries([c.entry]) === 1);
    const hash = !c.receipt || !c.receipt.transactionHash || entryTx(c.entry) === c.receipt.transactionHash;
    const ok = wellFormed && hash && (want === "malformed" ? true : want === "entry-time-outside-day" ? !inDay(t, rv.day)
      : want === "no-transaction-hash" ? inDay(t, rv.day) && uncitedEntries([c.entry]) === 1 && !ch.outside
      : want === "non-eip155-chain" ? inDay(t, rv.day) && ch.outside && uncitedEntries([c.entry]) === 1
      : want === "block-outside-day" ? inDay(t, rv.day) && !inDay(c.receipt.blockTimestamp, rv.day)
      : want === "receipt-from-wrong-chain" ? (ch.chainId ?? rv.agentRegistryChain) !== c.receipt.chainId
      : inDay(t, rv.day) && !ch.outside && (ch.chainId ?? rv.agentRegistryChain) === c.receipt.chainId);
    check(`receipt vector ${c.id} (${want}): entry time, chain and step-4 scope read as the ERC says`, ok, JSON.stringify({ ch, t }));
  }
}

// ---- every recorded link between two addresses (a disown is refused for any link with the signed set, 12-10) ----
{
  const pad = (a: string) => `0x${"0".repeat(24)}${a.slice(2)}`, A = "0x00000000000000000000000000000000000000a1", B = "0x00000000000000000000000000000000000000b2", C = "0x00000000000000000000000000000000000000c3";
  const T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef", AP = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925",
    AA = "0x17307eab39ab6107e8899845ad3d59bd9653f200f220920489ca2b5937696c31", DC = "0x3134e8a2e6d97e929a7e54011ea5485d7d196dd5f0ba4d4ef95803e8e3fc257f";
  const l = interactionLinks([
    { transactionHash: "0x01", topics: [T, pad(A), pad(B)], data: "0x00" },                 // a zero transfer: not a link
    { transactionHash: "0x02", topics: [AP, pad(A), pad(B)], data: "0x00" },                // an approval, even a revocation
    { transactionHash: "0x03", topics: [AA, pad(B), pad(A)], data: "0x01" },
    { transactionHash: "0x04", topics: [DC, pad(A), pad(B), pad(C)], data: "0x" },          // delegation: to the old and the new delegate
  ]);
  check("interactionLinks: approvals (revocations too), operator approvals and delegations; zero transfers aren't links",
    JSON.stringify(l.map((x) => `${x.kind}:${x.from.slice(-2)}>${x.to.slice(-2)}`)) === JSON.stringify(["approval:a1>b2", "approval-for-all:b2>a1", "delegation:a1>b2", "delegation:a1>c3"]), JSON.stringify(l));
}

// ---- version 3 messages: resolutions of earlier days' unsigned wallets (ERC-8547, 2026-12-09) ----
{
  const K = ml_dsa65.keygen(new Uint8Array(32).fill(4));
  const WA = "0x00000000000000000000000000000000000000a1", WX = "0x00000000000000000000000000000000000000c3", WY = "0x00000000000000000000000000000000000000b4";
  const rs: Resolution[] = [{ day: "2026-12-06", wallet: WX.toUpperCase().replace("0X", "0x"), as: "disown" }, { day: "2026-12-05", wallet: WY, as: "adopt" }];
  const sent = agentDay(701, "2026-12-08", ["2026-12-08T01:00:00.000Z|NVDA|buy|1|10|10|order:1|x"], K.secretKey, [WA], rs);
  const m = JSON.parse(sent.message);
  check("v3: resolutions lowercased and sorted by day then wallet; the message signs their hash after the wallet set",
    m.v === 3 && JSON.stringify(sent.resolutions) === JSON.stringify([{ day: "2026-12-05", wallet: WY, as: "adopt" }, { day: "2026-12-06", wallet: WX, as: "disown" }])
    && m.resolves === resolutionsHash(rs) && Object.keys(m).join() === "v,kind,chain,registry,agent,day,wallets,resolves,trades,root", sent.message);
  check("v3: the hash is keccak256 of the JSON array", resolutionsHash(rs) === hex(keccak_256(utf8(JSON.stringify(resolutionList(rs))))));
  const b = (extra: object) => ({ agent: 701, day: "2026-12-08", public_key: hex(K.publicKey), trades: sent.trades, root: sent.root,
    message: sent.message, signature: sent.signature, signed_wallets: [WA], ...extra });
  check("v3: passes with exactly its resolutions", (await checkBundle(b({ resolutions: sent.resolutions }) as any, null)).ok);
  check("v3: refused without them", !(await checkBundle(b({}) as any, null)).ok);
  check("v3: refused with one changed (adopt for disown)", !(await checkBundle(b({ resolutions: sent.resolutions!.map((r, i) => (i ? { ...r, as: "adopt" } : r)) }) as any, null)).ok);
  check("v3: a resolution must name an earlier day", !isResolutionList([{ day: "2026-12-08", wallet: WX, as: "adopt" }], "2026-12-08"));
  check("v3: unsorted, duplicated or unknown entries are refused", !isResolutionList([...resolutionList(rs)].reverse(), "2026-12-08")
    && !isResolutionList([{ day: "2026-12-05", wallet: WY, as: "adopt" }, { day: "2026-12-05", wallet: WY, as: "disown" }], "2026-12-08")
    && !isResolutionList([{ day: "2026-12-05", wallet: WY, as: "keep" }], "2026-12-08"));
}

// ---- version 2 messages: the signed wallet set (ERC-8547, 2026-12-08) ----
{
  const K = ml_dsa65.keygen(new Uint8Array(32).fill(3));
  const WA = "0x00000000000000000000000000000000000000a1", WB = "0x00000000000000000000000000000000000000b2";
  const sent = agentDay(700, "2026-12-07", ["2026-12-07T01:00:00.000Z|NVDA|buy|1|10|10|order:1|x"], K.secretKey, [WB.toUpperCase().replace("0X", "0x"), WA, WB]);
  const m = JSON.parse(sent.message);
  check("v2: the set is lowercased, deduplicated and sorted, and the message signs its hash after the day",
    JSON.stringify(sent.wallets) === JSON.stringify([WA, WB]) && m.v === 2 && m.wallets === walletSetHash([WA, WB])
    && Object.keys(m).join() === "v,kind,chain,registry,agent,day,wallets,trades,root", sent.message);
  check("v2: the hash is keccak256 of the JSON array", walletSetHash([WB, WA]) === hex(keccak_256(utf8(JSON.stringify([WA, WB])))));
  const b = (extra: object) => ({ agent: 700, day: "2026-12-07", public_key: hex(K.publicKey), trades: sent.trades, root: sent.root,
    message: sent.message, signature: sent.signature, ...extra });
  check("v2: passes with exactly the signed set", (await checkBundle(b({ signed_wallets: [WA, WB] }) as any, null)).ok);
  check("v2: refused without its set", !(await checkBundle(b({}) as any, null)).ok);
  check("v2: refused with another set (a wallet dropped)", !(await checkBundle(b({ signed_wallets: [WA] }) as any, null)).ok);
  check("v2: refused with the set unsorted or in upper case", !(await checkBundle(b({ signed_wallets: [WB, WA] }) as any, null)).ok
    && !(await checkBundle(b({ signed_wallets: [WA.toUpperCase().replace("0X", "0x"), WB] }) as any, null)).ok);
  const v1 = agentDay(700, "2026-12-07", sent.trades, K.secretKey);
  check("v1: unchanged, and refused if a set is attached to it", JSON.parse(v1.message).v === 1 && !("wallets" in JSON.parse(v1.message))
    && (await checkBundle({ ...b({}), message: v1.message, signature: v1.signature } as any, null)).ok
    && !(await checkBundle({ ...b({ signed_wallets: [WA, WB] }), message: v1.message, signature: v1.signature } as any, null)).ok);
  const TX = `0x${"5a".repeat(32)}`;
  const tx = agentDay(700, "2026-12-07", [`2026-12-07T01:00:00.000Z|NVDA|buy|1|10|10|${TX}|x`], K.secretKey, [WA, WB]);
  const look: ReceiptLookup = async () => ({ status: "success", parties: [WB], from: WB, to: null, emitters: [], transfers: [] });
  const tb = { agent: 700, day: "2026-12-07", public_key: hex(K.publicKey), trades: tx.trades, root: tx.root, message: tx.message, signature: tx.signature,
    wallets: ["0x00000000000000000000000000000000000000c3"], signed_wallets: [WA, WB] };
  check("v2: a transaction sent by a signed wallet counts as the agent's, even if the server's list lacks it", (await checkBundle(tb as any, look)).ok);
}

{
  const priv = secp256k1.utils.randomSecretKey();
  const d = anchorDigest(4663, "0x00000000000000000000000000000000000000f9", 20000, `0x${"ab".repeat(32)}`, 3);
  check("recoverKey finds the signing key", recoverKey(d, signDigest(priv, d)) === keyAddr(priv));
  check("recoverKey rejects junk", recoverKey(d, "0x1234") === null);
  const good = bytes(signDigest(priv, d));
  const v0 = good.slice(); v0[64] -= 27;
  check("v 0/1 is refused (the contract's ECDSA wants 27/28)", recoverKey(d, hex(v0)) === null);
  const N = 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141n;
  const high = good.slice();
  high.set(bytes((N - BigInt(hex(good.subarray(32, 64)))).toString(16).padStart(64, "0")), 32); high[64] = good[64] === 27 ? 28 : 27;
  check("the high-s twin is refused (malleable form)", recoverKey(d, hex(high)) === null);
  const data = anchorDayData(20000, `0x${"ab".repeat(32)}`, 3, [`0x${"11".repeat(65)}`, `0x${"22".repeat(65)}`]);
  // selector + day + root + agents + offset + len + 2 offsets + 2 x (len + 3 words of 65 bytes padded)
  check("anchorDay calldata layout", data.length === 10 + 64 * (4 + 1 + 2 + 2 * (1 + 3)) && data.slice(10 + 64 * 3, 10 + 64 * 4).endsWith("80"), String(data.length));
}

// the SDK's shared test vector (agentlog/vectors.json, signed by the Python package): the validators' check takes it
{
  const { readFileSync } = await import("node:fs");
  const vec = (() => { try { return JSON.parse(readFileSync(new URL("../../agentlog/vectors.json", import.meta.url), "utf8")); } catch { return null; } })();
  if (!vec) console.log("skip SDK vector (agentlog/ not here)");
  else {
    const b = { agent: vec.agent, day: vec.day, public_key: vec.public_key, trades: vec.lines, root: vec.root, message: vec.message, signature: vec.signature };
    const r = await checkBundle(b, null);
    check("the SDK's Python-signed day passes the validators' check", r.ok && r.unverified === 3, JSON.stringify(r));
    check("and fails as another agent's", !(await checkBundle({ ...b, agent: vec.agent + 1 }, null)).ok);
  }
}

const PG = await startPg(5598);
try {
  const { pg } = PG;
  // VALIDATORS_TEST_DAY=2026-12-06 runs the same flow on a pq-leaf-v2 day (validated leaves commit to the signature)
  const day = Math.floor(Date.parse(`${process.env.VALIDATORS_TEST_DAY ?? "2026-12-03"}T00:00:00Z`) / DAY);
  const at = (dd: number, h: number) => new Date(dd * DAY + h * 3_600_000).toISOString();
  const F1 = "0x00000000000000000000000000000000000000a1", F2 = "0x00000000000000000000000000000000000000a2";
  await pg.run(`insert into mine.vault_wallets (id, fly_id, address, enc_key, nonce) values ('fly:1', 1, ?, 'x', 'x'), ('fly:2', 2, ?, 'x', 'x')`, F1, F2);
  const OK_TX = `0x${"1".repeat(64)}`, BAD_TX = `0x${"2".repeat(64)}`;
  const trade = (vault: string, dd: number, h: number, symbol: string, tx: string) => pg.run(
    `insert into mine.vault_trades (at, vault, book, tag, mode, symbol, side, qty, usd, price, tx_hash, status)
     values (?, ?, 'vault:x', 'brain', 'live', ?, 'buy', 1, 10, 10, ?, 'filled')`, at(dd, h), vault, symbol, tx);
  await trade(F1, day, 1, "NVDA", OK_TX);
  await trade(F1, day, 2, "TSLA", "lighter:12345");           // a perps id: unverified, not a failure
  await trade(F2, day, 3, "ETH", BAD_TX);                     // a reverted tx: fly 2's log is invalid
  let now = (day + 1) * DAY + 3 * 3_600_000;                  // the next morning: the day is signed, agents may send it
  const quantum = createQuantum({ pg, send: () => {}, secret: SECRET, fromDay: day, now: () => now, anchor: null });
  await quantum.tick();
  const lookup: ReceiptLookup = async (h) => (h === OK_TX ? "success" : h === BAD_TX ? "reverted" : null);

  // two outside agents: ids 501 (free) and 502 (free month over), each with its own ML-DSA key in its agent file
  const A1 = ml_dsa65.keygen(new Uint8Array(32).fill(1)), A2 = ml_dsa65.keygen(new Uint8Array(32).fill(2));
  const OWNER1 = "0x00000000000000000000000000000000000000C1", OWNER2 = "0x00000000000000000000000000000000000000C2";
  const files: Record<string, any> = {
    "https://agents.example/501.json": { name: "a1", quantum: { alg: "ML-DSA-65", publicKey: hex(A1.publicKey) } },
    "https://agents.example/502.json": { name: "a2", quantum: { alg: "ML-DSA-65", publicKey: hex(A2.publicKey) } },
    "https://agents.example/503.json": { name: "no key" },
  };
  const registry: AgentRegistry = {
    owner: async (id) => (id === 501 ? OWNER1 : id === 502 ? OWNER2 : id === 503 ? OWNER1 : null),
    uri: async (id) => `https://agents.example/${id}.json`,
    file: async (uri) => files[uri],
  };
  let balanceOk = false;
  const chainRoots = new Map<number, string>();   // what FlyLogRootsV2 already holds
  const charges: { owner: string; wei: bigint; ref: string }[] = [];

  const wallets = ["b1", "b2", "b3", "b4"].map((x) => `0x${x.padStart(40, "0")}`);
  const minerWallet: Record<string, string | null> = { m1: wallets[0], m2: wallets[1], m3: wallets[2], m4: wallets[3], m5: null };
  const credits: { miner: string; units: number; ok: boolean }[] = [];
  const posts: string[] = [];
  const sentInputs = new Map<string, string>();
  const privs = [0, 1, 2, 3].map(() => secp256k1.utils.randomSecretKey());
  const registered = new Map(privs.map((p, i) => [keyAddr(p), wallets[i]]));
  const CONTRACT = "0x00000000000000000000000000000000000000f9";
  let out: { status: number; body: any } = { status: 0, body: null };
  const v = createValidate({
    pg, HttpError, lookup, registry, now: () => now,
    send: (_res: ServerResponse, status: number, body: unknown) => { out = { status, body }; },
    readJson: async (req: any) => req.body,
    miner: (req: any) => req.miner, ip: (req: any) => req.ip ?? "1.1.1.1",
    walletOf: (m) => minerWallet[m] ?? null,
    credit: (miner, _day, units, ok) => { credits.push({ miner, units, ok }); },
    flyBundle: (fly, dd) => quantum.attest(fly, dd),
    fee: { wei: 100n * 10n ** 18n, freeDays: 30, charge: async (owner, wei, ref) => { if (!balanceOk) return false; charges.push({ owner, wei, ref }); return true; } },
    anchor: { contract: CONTRACT, chainId: 4663, quorum: async () => 3, rootOf: async (dd) => chainRoots.get(dd) ?? `0x${"0".repeat(64)}`,
      walletOfValidator: async (k) => registered.get(k.toLowerCase()) ?? null,
      // the first anchor's hash is 0x99…9 (the proofs below expect it); later ones differ, so each tx's input can be read back
      send: async (_to, data) => { posts.push(data); const h = posts.length === 1 ? `0x${"9".repeat(64)}` : `0x${posts.length.toString(16).padStart(64, "8")}`; sentInputs.set(h, data); return h; },
      txInput: async (h) => sentInputs.get(h) ?? null },
  });
  const call = async (path: string, miner: string, body: any = {}, method = "POST", ip?: string) => {
    out = { status: 0, body: null };
    try { await v.route({ method, miner, ip, body } as any, {} as any, new URL("https://x" + path)); }
    catch (e: any) { out = { status: e.status ?? 500, body: e.message }; }
    return out;
  };

  // ---- outside agents register and send their day ----
  const r501 = await call("/api/validate/agents", "", { agent_id: 501 });
  check("an agent registers from its ERC-8004 file", r501.status === 200 && r501.body.owner === OWNER1 && r501.body.public_key === hex(A1.publicKey), JSON.stringify(r501).slice(0, 200));
  check("an agent file without a quantum key is refused", (await call("/api/validate/agents", "", { agent_id: 503 })).status === 400);
  check("an unknown agent id: 404", (await call("/api/validate/agents", "", { agent_id: 999 })).status === 404);
  check("refreshing again within 10 minutes: 429", (await call("/api/validate/agents", "", { agent_id: 501 })).status === 429);
  await call("/api/validate/agents", "", { agent_id: 502 });
  await pg.run("update mine.outside_agents set free_until = ? where agent_id = 502", new Date(now - DAY).toISOString());

  const D = dayText(day);
  const lines1 = [`${at(day, 4)}|NVDA|buy|2|20|10|${OK_TX}|momentum`, `${at(day, 9)}|NVDA|sell|2|22|11|order:778|momentum`];
  const send1 = agentDay(501, D, lines1, A1.secretKey);
  check("today can't be sent yet", (await call("/api/validate/agents/501/days", "", { ...agentDay(501, dayText(day + 1), lines1, A1.secretKey) })).status === 400);
  check("two days back is too late", (await call("/api/validate/agents/501/days", "", { ...agentDay(501, dayText(day - 1), lines1, A1.secretKey) })).status === 400);
  check("another agent's key doesn't pass", (await call("/api/validate/agents/501/days", "", agentDay(501, D, lines1, A2.secretKey))).status === 400);
  check("a log signed for another agent id doesn't pass", (await call("/api/validate/agents/501/days", "", agentDay(502, D, lines1, A1.secretKey))).status === 400);
  for (const [what, l] of [["a line break", `${lines1[0]}\n`], ["an empty kind", `${at(day, 4)}||buy|2`], ["two fields", `${at(day, 4)}|NVDA`], ["over 400 characters", `${at(day, 4)}|NVDA|${"x".repeat(400)}`]])
    check(`a line with ${what} doesn't pass`, (await call("/api/validate/agents/501/days", "", agentDay(501, D, [l], A1.secretKey))).status === 400);
  const changed = { ...send1, trades: [lines1[0].replace("|20|", "|2000|"), lines1[1]] };
  check("a changed line doesn't pass", (await call("/api/validate/agents/501/days", "", changed)).status === 400);
  const ok1 = await call("/api/validate/agents/501/days", "", send1);
  check("a free agent's day is taken, no fee", ok1.status === 200 && ok1.body.fee_wei === "0", JSON.stringify(ok1));
  check("a day is sent once", (await call("/api/validate/agents/501/days", "", send1)).status === 409);
  const send2 = agentDay(502, D, [`${at(day, 5)}|ETH|buy|0.1|300|3000|${OK_TX}|`], A2.secretKey);
  check("past the free month with no balance: 402", (await call("/api/validate/agents/502/days", "", send2)).status === 402);
  balanceOk = true;
  const ok2 = await call("/api/validate/agents/502/days", "", send2);
  check("with a balance: taken and charged once", ok2.status === 200 && charges.length === 1 && charges[0].owner === OWNER2 && charges[0].ref === `agentfee:502:${day}`, JSON.stringify(ok2));

  // ---- validating ----
  // the agents' tasks exist, the flies' not yet (made by the tick): even past the window the day can't close without them
  {
    const real = now; now = (day + 2) * DAY + 3_600_000;
    await pg.run("update mine.validation_tasks set status = 'valid' where kind = 'agent'");
    await v.closeDays();
    check("a day doesn't close while a signed fly-day has no task yet", !(await pg.one("select 1 from mine.validated_days where day = ?", day)));
    await pg.run("update mine.validation_tasks set status = 'open' where kind = 'agent'");
    now = real;
  }
  await v.tick();
  const tasks = await pg.all<{ id: number; kind: string; subject: number }>("select id, kind, subject from mine.validation_tasks order by case kind when 'fly' then 0 else 1 end, subject");
  check("a task per log (2 flies + 2 agents)", tasks.length === 4, JSON.stringify(tasks));
  check("a miner with no wallet can't validate", (await call("/api/validate/claim", "m5")).status === 403);

  // each wallet checks what it gets, honestly, except m4 who always says "invalid"
  const seen = new Map<string, number[]>();
  for (let round = 0; round < 3; round++) for (const m of ["m4", "m1", "m2", "m3"]) {
    const r = await call("/api/validate/claim", m, { max: 8 });
    for (const job of (r.body?.jobs ?? []).filter((j: any) => j.kind === "bundle")) {
      (seen.get(m) ?? seen.set(m, []).get(m)!).push(job.task);
      const x = await checkBundle(job.bundle, lookup);
      await call("/api/validate/submit", m, { task: job.task, ...(m === "m4" ? { ...x, ok: false, reason: "lazy" } : x) });
    }
  }
  check("no wallet got the same task twice", [...seen.values()].every((t) => new Set(t).size === t.length), JSON.stringify([...seen]));
  const settled = await pg.all<{ kind: string; subject: number; status: string; reason: string }>(
    "select kind, subject, status, reason from mine.validation_tasks order by case kind when 'fly' then 0 else 1 end, subject");
  check("every task settled with 3 verdicts", settled.every((s) => s.status !== "open"), JSON.stringify(settled));
  check("fly 1 and both agents are valid", settled[0].status === "valid" && settled[2].status === "valid" && settled[3].status === "valid", JSON.stringify(settled));
  check("fly 2's log with a reverted tx is invalid", settled[1].status === "invalid" && /failed on chain/.test(settled[1].reason), settled[1].reason);
  const n = await pg.one<{ n: number; c: number }>("select count(*)::int as n, count(*) filter (where correct)::int as c from mine.validation_verdicts");
  check("3 verdicts per task, no more", n!.n === 12, String(n!.n));
  const m4 = credits.filter((c) => c.miner === "m4");
  check("the lazy wallet earns only on the invalid log and is rejected on the 3 valid ones",
    m4.filter((c) => c.ok && c.units === 100).length === 1 && m4.filter((c) => !c.ok && c.units === 0).length === 3, JSON.stringify(m4));
  check("right verdicts earn 100, wrong ones are rejected", credits.filter((c) => !c.ok).length === 12 - n!.c && credits.filter((c) => c.ok).every((c) => c.units === 100));
  // fly 2's reverted tx: an honest wallet whose RPC couldn't see it said "valid"; that is excused, not counted wrong
  {
    const t2 = tasks.find((t) => t.kind === "fly" && t.subject === 2)!;
    const ex = await pg.all<{ wallet: string; correct: boolean | null }>("select wallet, correct from mine.validation_verdicts where task_id = ?", t2.id);
    check("on the reverted-tx log every verdict was judged (all saw it fail)", ex.every((x) => x.correct !== null), JSON.stringify(ex));
  }
  check("a settled task can't take more verdicts", (await call("/api/validate/submit", "m1", { task: tasks[0].id, ok: true })).status === 409);

  // ---- the day: closed after the window, over valid logs only, signed, anchored ----
  await v.closeDays();
  check("the day isn't closed while agents may still send it", !(await pg.one("select 1 from mine.validated_days where day = ?", day)));
  now = (day + 2) * DAY + 3_600_000;
  // two looks at agent 501's classical records during the day (12-10): anchored with the day, after the attestations
  await pg.run("delete from mine.agent_wallet_obs");
  for (const [h, ws] of [[5, ["0x00000000000000000000000000000000000000a1"]], [9, ["0x00000000000000000000000000000000000000a1", "0x00000000000000000000000000000000000000b2"]]] as const)
    await pg.run(`insert into mine.agent_wallet_obs (agent_id, at, wallets, sources) values (501, ?, ?::text::jsonb, ?::text::jsonb)`, new Date(day * DAY + h * 3_600_000).toISOString(),
      JSON.stringify(ws), JSON.stringify({ owner: ws[0], agentWallet: null, file: ws.slice(1), fileHash: `0x${String(h).repeat(64).slice(0, 64)}` }));
  await v.closeDays();
  const vd = await pg.one<{ agents: number; leaves: any[]; root: string }>("select agents, leaves, root from mine.validated_days where day = ?", day);
  const withLooks = leafFormatOf(day) === "pq-leaf-v2";        // looks are anchored from pq-leaf-v2 days on
  check(`the day's tree has fly 1 and the two agents, not fly 2${withLooks ? ", then the day's two looks" : " (a pq-leaf-v1 day: no looks)"}`, vd?.agents === 3
    && vd.leaves.map((l) => `${l.kind}${l.subject}`).join(",") === (withLooks ? "fly1,agent501,agent502,look501,look501" : "fly1,agent501,agent502"),
    JSON.stringify(vd?.leaves?.map((l: any) => l.kind)));
  if (withLooks) {
    const looks = vd!.leaves.filter((l) => l.kind === "look").map((l) => l.look);
    check("looks: each leaf is lookLeaf of its record, and no looks gives the same root as before", vd!.leaves.filter((l) => l.kind === "look").every((l) => l.leaf === lookLeaf(l.look))
      && validatedRoot(day, [{ message: "m", signature: "0x01" }], []) === validatedRoot(day, [{ message: "m", signature: "0x01" }]) && looks[0].fileHash.length === 66);
    const lv = (await call(`/api/validate/agents/501/looks`, "", undefined, "GET")).body;
    check("an agent's looks come with their leaf and a proof into the day's root", lv.looks.length === 2 && lv.looks.every((x: any) => x.day === D && x.root === vd!.root
      && hex(rootFromProof(bytes(x.leaf), x.proof)) === vd!.root && JSON.parse(x.message).kind === "pq-agent-wallet-look"), JSON.stringify(lv).slice(0, 300));
  }

  const keyOf = (m: string) => keyAddr(privs[["m1", "m2", "m3", "m4"].indexOf(m)]);
  // three older days stuck short of the quorum, each signed by m1 only (2026-12-08: they used to fill the whole queue)
  for (const old of [day - 5, day - 4, day - 3]) {
    await pg.run("insert into mine.validated_days (day, root, agents, leaves) values (?, ?, 1, '[]'::jsonb)", old, `0x${String(old).padStart(64, "0")}`);
    await pg.run("insert into mine.anchor_signatures (day, key, wallet, miner, root, signature) values (?, ?, ?, 'm1', ?, '0x')",
      old, keyOf("m1"), wallets[0], `0x${String(old).padStart(64, "0")}`);
  }
  const r1 = await call("/api/validate/claim", "m1", { key: keyOf("m1") });
  const sj = r1.body.jobs.find((j: any) => j.kind === "sign");
  check("a registered validator gets a sign job for the newest day, past three older days stuck short of the quorum it already signed",
    sj?.day === day && sj.agents === 3, JSON.stringify(r1.body).slice(0, 300));
  check("a validator that hasn't signed the stuck days is still offered the oldest of them",
    (await call("/api/validate/claim", "m2", { key: keyOf("m2") })).body.jobs.find((j: any) => j.kind === "sign")?.day === day - 5);
  check("the root recomputes from what the job gives, in the day's leaf format", sj.leaf_format === leafFormatOf(day) && sj.root === vd!.root
    && (sj.leaf_format === "pq-leaf-v2"
      ? sj.signatures.length === 3 && sj.public_keys.length === 3 && sj.looks?.length === 2
        && validatedRoot(day, sj.messages.map((message: string, i: number) => ({ message, signature: sj.signatures[i] })), sj.looks) === sj.root
        && validatedRoot(day, sj.messages.map((message: string, i: number) => ({ message, signature: sj.signatures[i] }))) !== sj.root
        && sj.messages.every((m: string, i: number) => ml_dsa65.verify(bytes(sj.signatures[i]), new TextEncoder().encode(m), bytes(sj.public_keys[i])))
      : dayRoot(sj.messages) === sj.root), JSON.stringify({ f: sj.leaf_format, n: sj.signatures?.length }));
  check("a key the wallet doesn't own gets no sign job", !(await call("/api/validate/claim", "m1", { key: keyOf("m2") })).body.jobs.some((j: any) => j.kind === "sign"));
  const digest = anchorDigest(4663, CONTRACT, sj.day, sj.root, sj.agents);
  check("a signature by another key is refused", (await call("/api/validate/sign", "m1", { day, key: keyOf("m1"), signature: signDigest(privs[1], digest) })).status === 400);
  for (const [i, m] of ["m1", "m2"].entries()) await call("/api/validate/sign", m, { day, key: keyOf(m), signature: signDigest(privs[i], digest) });
  check("two signatures: nothing posted", posts.length === 0);
  await call("/api/validate/sign", "m3", { day, key: keyOf("m3"), signature: signDigest(privs[2], digest) });
  check("the third signature anchors the day", posts.length === 1 && posts[0].includes(sj.root.slice(2)), String(posts.length));
  check("signers earn 300", credits.filter((c) => c.units === 300).length === 3);
  check("an anchored day asks for no more signatures",
    !(await call("/api/validate/claim", "m4", { key: keyOf("m4") })).body.jobs.some((j: any) => j.kind === "sign" && j.day === day));
  check("the anchor tx's signatures decode back, each signer's row marked with it",
    JSON.stringify(anchorDaySignatures(posts[0])?.signatures) === JSON.stringify((await pg.all<{ signature: string }>(
      "select signature from mine.anchor_signatures where day = ? order by at", day)).map((x) => x.signature.toLowerCase()))
    && (await pg.all<{ sent_tx: string }>("select sent_tx from mine.anchor_signatures where day = ?", day)).every((x) => x.sent_tx === `0x${"9".repeat(64)}`));
  // a signature that arrived after the day went out, and a row from before sent_tx existed (its own anchor carried it)
  const lateSig = signDigest(privs[3], digest);
  await pg.run("insert into mine.anchor_signatures (day, key, wallet, miner, root, signature) values (?, ?, ?, 'm4', ?, ?)", day, keyOf("m4"), wallets[3], sj.root, lateSig);
  await pg.run("update mine.anchor_signatures set sent_tx = null where day = ? and key = ?", day, keyOf("m1"));
  {
    // two more wallets sign one stuck day: the tick finds it (it holds a quorum now) and sends it; the others stay
    const stuck = day - 3, root = `0x${String(stuck).padStart(64, "0")}`, before = posts.length;
    for (const [i, m] of [[1, "m2"], [2, "m3"]] as const)
      await pg.run("insert into mine.anchor_signatures (day, key, wallet, miner, root, signature) values (?, ?, ?, ?, ?, '0x')", stuck, keyOf(m), wallets[i], m, root);
    await v.tick();
    check("the tick sends a stuck day once it holds a quorum, and only that one (the other two hold one signature each)",
      posts.length === before + 1 && posts[posts.length - 1].includes(root.slice(2)), String(posts.length - before));
    const carried = anchorDaySignatures(posts[posts.length - 1])!, txh = `0x${posts.length.toString(16).padStart(64, "8")}`;
    const row = async (k: string) => (await pg.one<{ sent_tx: string | null }>("select sent_tx from mine.anchor_signatures where day = ? and key = ?", day, k))?.sent_tx;
    check("the late signature of the earlier day rides in this anchor tx, after the day's own signatures, and its row names this tx",
      carried.day === stuck && carried.signatures.length === 4 && carried.signatures[3] === lateSig.toLowerCase() && await row(keyOf("m4")) === txh,
      JSON.stringify({ n: carried.signatures.length, sent: await row(keyOf("m4")) }));
    check("a row its own anchor already carried isn't carried again: it gets its own day's tx back from that tx's calldata",
      await row(keyOf("m1")) === `0x${"9".repeat(64)}` && !carried.signatures.includes((await pg.one<{ signature: string }>(
        "select signature from mine.anchor_signatures where day = ? and key = ?", day, keyOf("m1")))!.signature.toLowerCase()));
    // the contract's view: under the stuck day's digest the carried signature recovers to no validator, so it doesn't count
    const sdig = anchorDigest(4663, CONTRACT, stuck, root, 1);
    check("under the carrying day's digest the late signature recovers to no registered validator (the contract skips it)",
      !registered.has(recoverKey(sdig, lateSig) ?? "") && recoverKey(digest, lateSig) === keyOf("m4"));
    const again = posts.length;
    await v.tick();
    check("a carried signature is carried once", posts.slice(again).every((p) => !anchorDaySignatures(p)?.signatures.includes(lateSig.toLowerCase())));
  }

  // ---- proofs ----
  const p501 = (await call(`/api/validate/agents/501/days/${D}`, "", undefined, "GET")).body;
  check("an agent's day proves into the anchored root", p501.in_day && hex(rootFromProof(bytes(p501.leaf), p501.proof)) === vd!.root && p501.anchor?.tx === `0x${"9".repeat(64)}`
    && p501.validation.status === "valid", JSON.stringify(p501).slice(0, 300));
  const pf1 = (await call(`/api/validate/fly/1/days/${D}`, "", undefined, "GET")).body;
  // a fly's top level is its own FlyLogRoots tree (V1); the validated tree (FlyLogRootsV2) is under validated
  check("a fly's day proves into the validated root", pf1.validated.in_day && hex(rootFromProof(bytes(pf1.validated.leaf), pf1.validated.proof)) === vd!.root,
    JSON.stringify(pf1.validated).slice(0, 200));
  check("and into its own FlyLogRoots tree", pf1.in_day && pf1.leaf_format === "pq-leaf-v1" && hex(rootFromProof(bytes(pf1.leaf), pf1.proof)) === pf1.day_root);
  check("each leaf_format names its tree", pf1.tree === "FlyLogRoots" && pf1.validated.tree === "FlyLogRootsV2", JSON.stringify({ t: pf1.tree, v: pf1.validated.tree }));
  const pf2 = (await call(`/api/validate/fly/2/days/${D}`, "", undefined, "GET")).body;
  check("the invalid log is shown, not in the validated day", pf2.validation.status === "invalid" && !pf2.validated.in_day && pf2.validated.proof === null);
  const view = (await call("/api/validate/agents/502", "", undefined, "GET")).body;
  check("the agent page lists its day", view.days.length === 1 && view.days[0].status === "valid" && view.days[0].anchored_tx && view.days[0].fee_wei === (100n * 10n ** 18n).toString(), JSON.stringify(view.days));
  const st = await v.stats();
  check("stats", st.tasks.valid === 3 && st.tasks.invalid === 1 && st.last_validated_day === D && st.outside_agents === 2 && st.agent_fees_this_month_wei !== "0", JSON.stringify(st));

  // ---- explorer (12-14) ----
  {
    const ex = (await call("/api/validate/explorer", "", undefined, "GET")).body;
    const f1 = ex.items.filter((x: any) => x.kind === "fly" && x.subject === 1), f2 = ex.items.filter((x: any) => x.kind === "fly" && x.subject === 2);
    const ag = ex.items.filter((x: any) => x.kind === "agent");
    check("explorer: the flies' and the agents' signed lines, newest first",
      f1.length > 0 && ag.length > 0 && ex.items.every((x: any, i: number) => i === 0 || ex.items[i - 1].time >= x.time), JSON.stringify(ex.items.map((x: any) => `${x.kind}${x.subject}`)));
    check("explorer: a valid log's lines carry the day's anchor, an invalid log's carry its reason and no anchor",
      f1.every((x: any) => x.status === "valid" && x.anchor?.tx === `0x${"9".repeat(64)}` && x.day === D)
      && f2.every((x: any) => x.status === "invalid" && x.anchor === null && /failed on chain/.test(x.reason ?? "")), JSON.stringify({ f1: f1[0], f2: f2[0] }));
    const onlyAgents = (await call("/api/validate/explorer?kind=agent", "", undefined, "GET")).body;
    check("explorer: filtered to outside agents", onlyAgents.items.length === ag.length && onlyAgents.items.every((x: any) => x.kind === "agent"));
    const one = ex.items.find((x: any) => /^0x[0-9a-f]{64}$/.test(x.tx));
    const found = one ? (await call(`/api/validate/explorer?q=${one.tx.slice(2, 20)}`, "", undefined, "GET")).body : null;
    check("explorer: search by a tx hash", !!found && found.items.length >= 1 && found.items.every((x: any) => x.tx.includes(one.tx.slice(2, 20))));
    const page = (await call("/api/validate/explorer?limit=1", "", undefined, "GET")).body;
    const page2 = page.next ? (await call(`/api/validate/explorer?limit=1&before=${encodeURIComponent(page.next)}`, "", undefined, "GET")).body : null;
    check("explorer: pages by time", page.items.length === 1 && (!page2 || page2.items.every((x: any) => x.time < page.next)));
    check("explorer: a bad filter is refused", (await call("/api/validate/explorer?kind=nope", "", undefined, "GET")).status === 400);
    const days = (await call("/api/validate/explorer/days", "", undefined, "GET")).body;
    const dd = days.days.find((x: any) => x.day === D);
    check("explorer days: the day's tasks, its anchored root, and which signatures went out where",
      dd?.tasks.valid === 3 && dd.tasks.invalid === 1 && dd.validated?.anchor_tx === `0x${"9".repeat(64)}` && dd.validated.root === vd!.root
      && dd.validated.signatures.stored === 4 && dd.validated.signatures.in_anchor_tx === 3 && dd.validated.signatures.carried_later === 1, JSON.stringify(dd));
  }

  // ---- free gas and XP for registering a validator key (2026-12-08) ----
  {
    const sentGas: { to: string; wei: bigint }[] = [];
    const ethOf = new Map<string, bigint>(), keyOfW = new Map<string, string>();
    let failNext = false, gout: { status: number; body: any } = { status: 0, body: null };
    const mk = (perDay: number, counts: { validatorCount?: () => Promise<number>; approvedCount?: () => Promise<number | null> } = {}) => createValidate({ pg, HttpError, lookup, send: (_r: ServerResponse, status: number, body: unknown) => { gout = { status, body }; },
      readJson: async (r: any) => r.body, miner: (r: any) => r.miner, ip: () => "6.6.6.6", walletOf: (m) => minerWallet[m] ?? null, credit: () => {},
      flyBundle: (f, dd) => quantum.attest(f, dd), now: () => now,
      anchor: { contract: CONTRACT, chainId: 4663, quorum: async () => 3, rootOf: async () => `0x${"0".repeat(64)}`,
        walletOfValidator: async (k) => registered.get(k.toLowerCase()) ?? null, send: async () => `0x${"9".repeat(64)}`,
        keyOfWallet: async (w) => keyOfW.get(w) ?? null, ethBalance: async (w) => ethOf.get(w) ?? 0n, validatorCount: async () => 1, ...counts,
        sendValue: async (to, wei) => { if (failNext) { failNext = false; throw Object.assign(new Error("rpc down"), { unsent: true }); } sentGas.push({ to, wei }); return `0x${"7".repeat(64)}`; } },
      gasGrant: { wei: 20_000_000_000_000n, perDay, minCorrect: 3 }, registerXp: 100 });
    const g = async (vv: ReturnType<typeof mk>, path: string, miner: string, body: any = {}) => {
      gout = { status: 0, body: null };
      try { await vv.route({ method: "POST", miner, body } as any, {} as any, new URL("https://x" + path)); }
      catch (e: any) { gout = { status: e.status ?? 500, body: e.message }; }
      return gout;
    };
    const vg = mk(10);
    const rights = await pg.all<{ wallet: string; n: number }>("select wallet, count(*) filter (where correct)::int as n from mine.validation_verdicts group by wallet order by wallet");
    const lazy = rights.find((r) => r.n < 3), good = rights.filter((r) => r.n >= 3);
    check("gas: needs 3 right checks", !!lazy && (await g(vg, "/api/validate/gas", Object.keys(minerWallet).find((m) => minerWallet[m] === lazy!.wallet)!)).status === 403, JSON.stringify(rights));
    const goodMiner = Object.keys(minerWallet).find((m) => minerWallet[m] === good[0].wallet)!;
    const goodWallet = good[0].wallet;
    ethOf.set(goodWallet, 30_000_000_000_000n);
    check("gas: not to a wallet that already has gas", (await g(vg, "/api/validate/gas", goodMiner)).status === 409);
    ethOf.set(goodWallet, 0n); keyOfW.set(goodWallet, "0x00000000000000000000000000000000000000ee");
    check("gas: not to a wallet with a key already", (await g(vg, "/api/validate/gas", goodMiner)).status === 409);
    keyOfW.delete(goodWallet);
    failNext = true;
    const failed = await g(vg, "/api/validate/gas", goodMiner);
    check("gas: a send that never left is unbooked", failed.status === 502 && !(await pg.one("select 1 from mine.validator_gas where wallet = ?", goodWallet)), JSON.stringify(failed));
    const okGas = await g(vg, "/api/validate/gas", goodMiner);
    check("gas: sent once, booked with its tx", okGas.status === 200 && sentGas.length === 1 && sentGas[0].to === goodWallet && sentGas[0].wei === 20_000_000_000_000n
      && (await pg.one<{ tx: string }>("select tx from mine.validator_gas where wallet = ?", goodWallet))?.tx === `0x${"7".repeat(64)}`, JSON.stringify(okGas));
    check("gas: once per wallet", (await g(vg, "/api/validate/gas", goodMiner)).status === 409 && sentGas.length === 1);
    const other = good.find((r) => r.wallet !== goodWallet);
    if (other) {
      const otherMiner = Object.keys(minerWallet).find((m) => minerWallet[m] === other.wallet)!;
      check("gas: the daily cap holds", (await g(mk(1), "/api/validate/gas", otherMiner)).status === 429 && sentGas.length === 1);
    }
    check("gas: a miner with no wallet can't ask", (await g(vg, "/api/validate/gas", "m5")).status === 403);
    const st = await vg.stats();
    check("stats show registered signers against the quorum", st.anchor?.registered_signers === 1 && st.anchor?.quorum === 3, JSON.stringify(st.anchor));
    check("stats: no approved signers while the contract has no approvals", st.anchor?.approved_signers === null, JSON.stringify(st.anchor));
    const counted = async (registered: number, approved: () => Promise<number | null>) =>
      (await mk(1, { validatorCount: async () => registered, approvedCount: approved }).stats()).anchor;
    const up = await counted(16, async () => 11), few = await counted(9, async () => 11), down = await counted(16, async () => { throw new Error("rpc"); });
    check("stats: 11 approved of 16 registered", up?.approved_signers === 11 && up?.registered_signers === 16, JSON.stringify(up));
    check("stats: approved wallets without a key aren't signers", few?.approved_signers === 9, JSON.stringify(few));
    check("stats: a failed read shows no number, not the registered one", down?.approved_signers === null && down?.registered_signers === null, JSON.stringify(down));
    check("stats show the rewards", st.rewards.sign_points === 300 && st.rewards.register_xp === 100 && st.rewards.free_gas_wei === "20000000000000", JSON.stringify(st.rewards));
    // XP once, after the chain says the key is this wallet's
    const myKey = [...registered.entries()].find(([, w]) => w === wallets[0])![0];
    check("xp: not for a key registered to someone else", (await g(vg, "/api/validate/registered", "m2", { key: myKey })).status === 409);
    const x1 = await g(vg, "/api/validate/registered", "m1", { key: myKey });
    const x2 = await g(vg, "/api/validate/registered", "m1", { key: myKey });
    const xpRows = await pg.all<{ xp: number }>("select xp from mine.xp_events where wallet = ? and source = 'validator'", wallets[0]);
    check("xp: 100 once for registering", x1.body?.xp === 100 && x2.body?.xp === 0 && xpRows.length === 1 && Number(xpRows[0].xp) === 100, JSON.stringify({ x1, x2, xpRows }));
  }

  // ---- caps ----
  const capped = createValidate({ pg, HttpError, lookup, send: () => {}, readJson: async (r: any) => r.body, miner: (r: any) => r.miner, ip: () => "9.9.9.9",
    walletOf: () => wallets[0], credit: () => {}, flyBundle: (f, dd) => quantum.attest(f, dd), caps: { wallet: 60, ip: 0 } });
  await pg.run("insert into mine.validation_tasks (kind, subject, day) values ('fly', 1, ?)", day + 5);
  check("the IP cap stops claims", (await capped.claim({ miner: "m1" } as any, {})).jobs.length === 0);

  // ---- a day someone else anchored first: recorded, never resent; another root: set aside ----
  {
    const R1 = `0x${"a1".repeat(32)}`, R2 = `0x${"b2".repeat(32)}`;
    await pg.run(`insert into mine.validated_days (day, root, agents, leaves) values (?, ?, 1, '[]'::jsonb), (?, ?, 1, '[]'::jsonb)`, day + 10, R1, day + 11, R2);
    chainRoots.set(day + 10, R1); chainRoots.set(day + 11, `0x${"cc".repeat(32)}`);
    const before = posts.length;
    await v.tick();
    const notes = await pg.all<{ day: number; note: string | null }>("select day, note from mine.validated_days where day >= ? order by day", day + 10);
    check("already on chain: marked, nothing sent", posts.length === before && notes[0].note === "anchored by another submitter", JSON.stringify(notes));
    check("another root on chain: set aside", /another root/.test(notes[1].note ?? ""));
  }

  // ---- after a restart: a verdict for an open task is taken without the lost assignment; the cap holds at submit ----
  {
    await pg.run("insert into mine.validation_tasks (kind, subject, day) values ('agent', 501, ?)", day - 3);
    const t = (await pg.one<{ id: number }>("select id from mine.validation_tasks where kind = 'agent' and subject = 501 and day = ?", day - 3))!.id;
    const fresh = (caps: { wallet: number; ip: number }) => createValidate({ pg, HttpError, lookup, send: () => {}, readJson: async (r: any) => r.body,
      miner: (r: any) => r.miner, ip: () => "7.7.7.7", walletOf: (m) => minerWallet[m] ?? null, credit: () => {}, flyBundle: (f, dd) => quantum.attest(f, dd), caps });
    const err = async (p: Promise<unknown>) => { try { await p; return 0; } catch (e: any) { return e.status; } };
    check("over the wallet cap: refused at submit too", await err(fresh({ wallet: 1, ip: 100 }).submit({ miner: "m1" } as any, { task: t, ok: true })) === 429);
    check("just restarted: taken without an assignment", await err(fresh({ wallet: 100, ip: 100 }).submit({ miner: "m1" } as any, { task: t, ok: true })) === 0);
  }

  // ---- a chain-status disagreement (different RPCs) is excused, not counted wrong ----
  {
    await pg.run("delete from mine.validation_tasks where kind = 'fly' and subject = 2 and day = ?", day);
    await pg.run("insert into mine.validation_tasks (kind, subject, day) values ('fly', 2, ?)", day);
    const t = (await pg.one<{ id: number }>("select id from mine.validation_tasks where kind = 'fly' and subject = 2 and day = ?", day))!.id;
    const got: { miner: string; ok: boolean }[] = [];
    const blind = createValidate({ pg, HttpError, lookup: async () => null, send: () => {}, readJson: async (r: any) => r.body,   // the server's RPC can't see it
      miner: (r: any) => r.miner, ip: (r: any) => r.miner, walletOf: (m) => minerWallet[m] ?? null,
      credit: (miner, _d, _u, ok) => { got.push({ miner, ok }); }, flyBundle: (f, dd) => quantum.attest(f, dd), caps: { wallet: 1000, ip: 1000 } });
    for (const m of ["m1", "m2", "m3"]) {
      const job = (await blind.claim({ miner: m } as any, { max: 8 })).jobs.find((j: any) => j.task === t);
      const said = m === "m1" ? await checkBundle(job.bundle, lookup) : await checkBundle(job.bundle, null);   // m1's RPC saw the revert
      await blind.submit({ miner: m } as any, { task: t, ...said });
    }
    const st2 = await pg.one<{ status: string }>("select status from mine.validation_tasks where id = ?", t);
    const m1 = await pg.one<{ correct: boolean | null }>("select correct from mine.validation_verdicts where task_id = ? and wallet = ?", t, wallets[0]);
    check("server and two wallets saw nothing: valid; the wallet that saw the revert is excused (no penalty, no pay)",
      st2?.status === "valid" && m1?.correct === null && !got.some((g) => g.miner === "m1") && got.filter((g) => g.ok).length === 2, JSON.stringify({ st2, m1, got }));
  }

  // ---- consequences (2026-12-06): wallets, marks, the bond, fraud proof, unbond, completeness, Reputation feedback ----
  {
    const savedNow = now;
    now = (day + 1) * DAY + 3 * 3_600_000;           // the next morning again: day D may be sent
    await pg.run("delete from mine.validation_tasks where kind = 'fly' and subject = 1 and day = ?", day);
    await pg.run("insert into mine.validation_tasks (kind, subject, day) values ('fly', 1, ?)", day);
    const O6 = "0x00000000000000000000000000000000000000D6", W6 = "0x00000000000000000000000000000000000000E6";
    const O7 = "0x00000000000000000000000000000000000000D7", O8 = "0x00000000000000000000000000000000000000D8";
    const A6 = ml_dsa65.keygen(new Uint8Array(32).fill(6)), A7 = ml_dsa65.keygen(new Uint8Array(32).fill(7)), A8 = ml_dsa65.keygen(new Uint8Array(32).fill(8));
    const OWN_TX = `0x${"6".repeat(64)}`, SMART_TX = `0x${"5".repeat(64)}`, FOREIGN_TX = `0x${"4".repeat(64)}`, LEFT_OUT = `0x${"3".repeat(64)}`, DISPUTED_TX = `0x${"d".repeat(64)}`;
    const MULTI = "0x00000000000000000000000000000000000000F6";
    const files2: Record<string, any> = {
      "https://agents.example/601.json": { quantum: { alg: "ML-DSA-65", publicKey: hex(A6.publicKey), wallets: [MULTI, "nope"] } },
      "https://agents.example/602.json": { quantum: { alg: "ML-DSA-65", publicKey: hex(A7.publicKey) } },
      "https://agents.example/603.json": { quantum: { alg: "ML-DSA-65", publicKey: hex(A8.publicKey) } },
      "https://agents.example/604.json": { quantum: { alg: "ML-DSA-65", publicKey: hex(A6.publicKey) } },
      "https://agents.example/605.json": { postQuantum: { alg: "ML-DSA-65", publicKey: hex(A8.publicKey) } },   // the ERC-8547 name
    };
    const owners2: Record<number, string> = { 601: O6, 602: O7, 603: O8, 604: O6, 605: O8 };
    const registry2: AgentRegistry = {
      owner: async (id) => owners2[id] ?? null,
      agentWallet: async (id) => (id === 601 ? W6 : null),
      uri: async (id) => `https://agents.example/${id}.json`,
      file: async (uri) => files2[uri],
    };
    // receipts: who each tx involves (a smart account's tx is sent by a bundler, but its Transfer names the account)
    const lookup2: ReceiptLookup = async (h) => h === OWN_TX ? { status: "success", parties: [W6.toLowerCase(), "0x00000000000000000000000000000000000000aa"] }
      : h === SMART_TX ? { status: "success", parties: ["0x00000000000000000000000000000000000000bb", MULTI.toLowerCase()] }
      : h === FOREIGN_TX ? { status: "success", parties: ["0x00000000000000000000000000000000000000cc"] }
      : h === OK_TX ? { status: "success", parties: [F1.toLowerCase()] } : h === BAD_TX ? "reverted" : null;
    const balances = new Map<string, bigint>([[O6.toLowerCase(), 0n], [O7.toLowerCase(), 10_000n * 10n ** 18n], [O8.toLowerCase(), 10_000n * 10n ** 18n]]);
    const BOND = 5_000n * 10n ** 18n;
    const feedback: { to: string; data: string }[] = [];
    let signedIn: string | null = null;
    let out2: { status: number; body: any } = { status: 0, body: null };
    const got: { miner: string; ok: boolean; units: number }[] = [];
    const v2 = createValidate({
      pg, HttpError, lookup: lookup2, registry: registry2, now: () => now,
      send: (_res: ServerResponse, status: number, body: unknown) => { out2 = { status, body }; },
      readJson: async (req: any) => req.body, miner: (req: any) => req.miner, ip: (req: any) => req.ip ?? "2.2.2.2",
      walletOf: (m) => minerWallet[m] ?? null, credit: (miner, _d, units, ok) => { got.push({ miner, ok, units }); },
      flyBundle: (fly, dd) => quantum.attest(fly, dd), flyWallet: async (f) => (f === 1 ? F1 : f === 2 ? F2 : null),
      caps: { wallet: 1000, ip: 1000 },
      bond: { wei: BOND, charge: async (owner, wei, ref) => {
        const b = balances.get(owner.toLowerCase()) ?? 0n;
        if (b < wei) return false;
        balances.set(owner.toLowerCase(), b - wei);
        await pg.run("insert into mine.ledger (wallet, order_id, kind, amount_wei, month, at, ref) values (?, null, 'fee', ?, '2026-12', 0, ?)", owner, wei.toString(), ref);
        return true;
      } },
      session: async () => signedIn,
      // W6 is signed by 601; MULTI is only in its agent file: its unlogged transfer is "disputed", not "missing"
      activity: async (ws, _dd) => ({ sent: [...(ws.includes(W6.toLowerCase()) ? [OWN_TX, LEFT_OUT] : []), ...(ws.includes(MULTI.toLowerCase()) ? [DISPUTED_TX] : [])],
        contracts: [], flows: [],        // no transfers between MULTI and the signed set (a link is set by hand below)
        // the watcher saw every wallet all day; W6 executed its one logged transaction (tx-from: nothing missing)
        executed: { covered: ws.map((w) => w.toLowerCase()), txs: ws.includes(W6.toLowerCase()) ? [{ hash: OWN_TX, wallet: W6.toLowerCase(), to: null }] : [] } }),
      reputation: "0x8004baa17c55a88189ae136b182e5fda19de9b63", publicUrl: "https://mine.example",
      anchor: { contract: CONTRACT, chainId: 4663, quorum: async () => 3, rootOf: async () => `0x${"0".repeat(64)}`, walletOfValidator: async () => null,
        send: async (to, data) => { feedback.push({ to, data }); return `0x${"8".repeat(64)}`; } },
    });
    const call2 = async (path: string, miner: string, body: any = {}, method = "POST") => {
      out2 = { status: 0, body: null };
      try { await v2.route({ method, miner, body } as any, {} as any, new URL("https://x" + path)); }
      catch (e: any) { out2 = { status: e.status ?? 500, body: e.message }; }
      return out2;
    };
    const err = async (p: Promise<unknown>) => { try { await p; return 0; } catch (e: any) { return e.status; } };

    const r6 = await call2("/api/validate/agents", "", { agent_id: 601 });
    check("its wallets: owner, agentWallet and the file's list (junk dropped)",
      JSON.stringify(r6.body.wallets) === JSON.stringify([O6, W6, MULTI].map((w) => w.toLowerCase())), JSON.stringify(r6.body.wallets));
    await call2("/api/validate/agents", "", { agent_id: 602 });
    await call2("/api/validate/agents", "", { agent_id: 603 });
    await call2("/api/validate/agents", "", { agent_id: 604 });
    // the free month asks for no bond (the user, 12-06): 604 stays in it, 601-603 are past it
    const free = await call2("/api/validate/agents/604/days", "", agentDay(604, dayText(day), [`${at(day, 4)}|NVDA|buy|1|10|10|order:9|x`], A6.secretKey));
    const b604 = await pg.one<{ bond_wei: string }>("select bond_wei from mine.outside_agents where agent_id = 604");
    check("in the free month a day is taken with no bond, even with no balance", free.status === 200 && b604?.bond_wei === "0", JSON.stringify({ free, b604 }));
    await pg.run("update mine.outside_agents set free_until = ? where agent_id in (601, 602, 603)", new Date(now - DAY).toISOString());

    const D = dayText(day);
    const l6 = [`${at(day, 4)}|NVDA|buy|1|10|10|${OWN_TX}|x`, `${at(day, 5)}|NVDA|sell|1|11|11|${SMART_TX}|x`];
    const day6 = agentDay(601, D, l6, A6.secretKey, [O6, W6]);   // version 2, signing its wallet set
    const nb = await call2("/api/validate/agents/601/days", "", day6);
    check("no balance for the bond: 402, nothing taken", nb.status === 402 && /bond/.test(nb.body) && !(await pg.one("select 1 from mine.agent_days where agent_id = 601")), JSON.stringify(nb));
    balances.set(O6.toLowerCase(), 6_000n * 10n ** 18n);
    // an earlier day that signed a wallet 601 drops today: the report must name it (ERC-8547 removedWallets)
    const GONE = "0x00000000000000000000000000000000000000f6";
    await pg.run(`insert into mine.agent_days (agent_id, day, trades, root, message, signature, public_key, leaf, fee_wei, wallets)
      values (601, ?, '[]'::jsonb, ?, '{}', '0x', '0x', ?, '0', ?::text::jsonb)`, day - 3, `0x${"0".repeat(64)}`, `0x${"1".repeat(64)}`,
      JSON.stringify(walletSet([O6, W6, GONE])));
        // a version 1 day between the signed day and today must not hide the dropped wallet
        await pg.run(`insert into mine.agent_days (agent_id, day, trades, root, message, signature, public_key, leaf, fee_wei, wallets)
              values (601, ?, '[]'::jsonb, ?, '{}', '0x', '0x', ?, '0', null)`, day - 1, `0x${"0".repeat(64)}`, `0x${"1".repeat(64)}`);
    const ok6 = await call2("/api/validate/agents/601/days", "", day6);
    const b6 = await pg.one<{ bond_wei: string; bonds_posted: number }>("select bond_wei, bonds_posted from mine.outside_agents where agent_id = 601");
    check("the first day posts the bond from the owner's balance", ok6.status === 200 && b6?.bond_wei === BOND.toString() && b6.bonds_posted === 1
      && balances.get(O6.toLowerCase()) === 1_000n * 10n ** 18n, JSON.stringify({ ok6, b6 }));

    const l7 = [`${at(day, 4)}|NVDA|buy|1|10|10|${FOREIGN_TX}|x`];
    check("an agent citing someone else's trade still gets in (validators judge the chain)", (await call2("/api/validate/agents/602/days", "", agentDay(602, D, l7, A7.secretKey))).status === 200);
    const l8 = [`${at(day, 4)}|NVDA|buy|1|10|10|order:1|x`];
    await call2("/api/validate/agents/603/days", "", agentDay(603, D, l8, A8.secretKey));

    const task = async (id: number) => (await pg.one<{ id: number }>("select id from mine.validation_tasks where kind = 'agent' and subject = ? and day = ?", id, day))!.id;
    const t6 = await task(601), t7 = await task(602);
    const b7 = (await v2.claim({ miner: "m1" } as any, { max: 8 })).jobs.find((j: any) => j.task === t7)?.bundle;
    const said7 = await checkBundle(b7, lookup2);
    check("the bundle carries the agent's wallets and the check flags fraud", JSON.stringify(b7.wallets) === JSON.stringify([O7.toLowerCase()]) && !said7.ok && said7.fraud === true, JSON.stringify(said7));
    const bf = await v2.claim({ miner: "m2" } as any, { max: 8 });
    const f1 = bf.jobs.find((j: any) => j.bundle?.fly === 1)?.bundle;
    check("a fly's bundle carries its wallet, and its own trades pass", !!f1 && JSON.stringify(f1.wallets) === JSON.stringify([F1.toLowerCase()]) && (await checkBundle(f1, lookup2)).ok, JSON.stringify(f1?.wallets));
    // m1 and m2 (checker v2) say fraud, m3's old page says valid: m3 is excused, not counted wrong
    await v2.submit({ miner: "m1" } as any, { task: t7, ...said7, v: 2 });
    await v2.claim({ miner: "m3" } as any, { max: 8 });
    await v2.submit({ miner: "m2" } as any, { task: t7, ...said7, v: 2 });
    await v2.submit({ miner: "m3" } as any, { task: t7, ok: true, reason: "ok" });
    const s7 = await pg.one<{ status: string }>("select status from mine.validation_tasks where id = ?", t7);
    const m3 = await pg.one<{ correct: boolean | null }>("select correct from mine.validation_verdicts where task_id = ? and wallet = ?", t7, wallets[2]);
    check("someone else's trade: invalid; an older page that couldn't see it is excused", s7?.status === "invalid" && m3?.correct === null, JSON.stringify({ s7, m3 }));
    const a7 = await pg.one<{ bond_wei: string; banned_until: Date | null }>("select bond_wei, banned_until from mine.outside_agents where agent_id = 602");
    const pays = await pg.all<{ wallet: string; amount_wei: string; kind: string }>("select wallet, amount_wei, kind from mine.ledger where ref like 'agentbond-reward:602:%' order by wallet");
    check("proven fraud: the bond is slashed to the two validators who caught it, and the agent is banned 90 days",
      a7?.bond_wei === "0" && !!a7.banned_until && new Date(a7.banned_until).getTime() > now + 89 * DAY && pays.length === 2 && pays.every((p) => p.kind === "payout")
      && pays.reduce((s, p) => s + BigInt(p.amount_wei), 0n) === BOND, JSON.stringify({ a7, pays }));
    check("a banned agent can't send days", (await call2("/api/validate/agents/602/days", "", agentDay(602, dayText(day + 0), l7.map((l) => l.replace("|x", "|y")), A7.secretKey))).status === 403);

    // 601: valid, but one token transfer of its wallet that day is left out of its log -> incomplete (public, not invalid)
    const dv6 = (await call2(`/api/validate/agents/601/days/${D}`, "", {}, "GET")).body;
    const said6 = await checkBundle(dv6, lookup2);
    for (const m of ["m1", "m2", "m3"]) await v2.submit({ miner: m } as any, { task: t6, ...said6, v: 2 });
    const view6 = await v2.agentView(601);
    check("a smart-account trade counts as the agent's (its Transfer names a listed wallet)", view6.days[0].status === "valid", JSON.stringify(view6.days[0]));
    check("a left-out transfer marks the day incomplete, not invalid", view6.days[0].incomplete?.missing === 1 && view6.days[0].incomplete.examples[0] === LEFT_OUT && view6.record.incomplete_days === 1,
      JSON.stringify(view6.days[0]));
    check("v2 day: its bundle carries the signed set and passes", JSON.stringify(dv6.signed_wallets) === JSON.stringify(walletSet([O6, W6])) && said6.ok,
      JSON.stringify({ sw: dv6.signed_wallets, said6 }));
    const rep6 = JSON.parse((await v2.report("agent", 601, day)).body);
    check("the report names the wallet the agent stopped signing (removedWallets)", JSON.stringify(rep6.completeness?.removedWallets) === JSON.stringify([GONE]),
      JSON.stringify(rep6.completeness));
    check("a wallet only the agent file names: listed in unsignedWallets, its unlogged transfer disputed, not missing",
      JSON.stringify(rep6.completeness?.unsignedWallets) === JSON.stringify([MULTI.toLowerCase()]) && JSON.stringify(rep6.completeness?.disputed) === JSON.stringify([DISPUTED_TX])
      && JSON.stringify(rep6.completeness?.missing) === JSON.stringify([LEFT_OUT]) && rep6.results.completeness === "false", JSON.stringify(rep6.completeness));

    // resolutions (ERC-8547, 12-09): a later signed day settles the disputed wallet by reference, never by editing day D
    {
      const real = now;
      // the later days count only once anchored (ERC-8547, 12-17): mark each day 601 sent after D as anchored with its leaf
      const anchorSent = async () => {
        for (const r of await pg.all<{ day: number; leaf: string }>("select day, leaf from mine.agent_days where agent_id = 601 and day > ?", day))
          await pg.run(`insert into mine.validated_days (day, root, agents, leaves, tx) values (?, ?, 1, ?::text::jsonb, ?)
            on conflict (day) do update set tx = coalesce(mine.validated_days.tx, excluded.tx),
              leaves = case when mine.validated_days.leaves @> excluded.leaves then mine.validated_days.leaves else mine.validated_days.leaves || excluded.leaves end`,
            r.day, `0x${String(r.day).padStart(64, "0")}`, JSON.stringify([{ kind: "agent", subject: 601, leaf: r.leaf }]), `0x${"7".repeat(64)}`);
      };
      now = (day + 2) * DAY + 3 * 3_600_000;                // the next day, D+1, can be sent now
      const D1 = dayText(day + 1), l61 = [`${at(day + 1, 4)}|NVDA|buy|1|10|10|order:61|x`];
      const bad1 = await call2("/api/validate/agents/601/days", "", agentDay(601, D1, l61, A6.secretKey, [O6, W6], [{ day: D, wallet: W6.toLowerCase(), as: "adopt" }]));
      check("a resolution can't name a wallet the day already signed", bad1.status === 400 && /already in that day's signed set/.test(bad1.body), JSON.stringify(bad1));
      const bad2 = await call2("/api/validate/agents/601/days", "", agentDay(601, D1, l61, A6.secretKey, [O6, W6], [{ day: dayText(day - 2), wallet: MULTI.toLowerCase(), as: "adopt" }]));
      check("a resolution must name a day the agent sent", bad2.status === 400 && /sent no log that day/.test(bad2.body), JSON.stringify(bad2));
      // disown is admitted only on evidence (ERC-8547, 12-09, LinkedIn review): MULTI was in the agent file when it
      // registered (after day D), and nothing shows it was added after D, so a disown is refused and MULTI stays disputed
      const ok61 = await call2("/api/validate/agents/601/days", "", agentDay(601, D1, l61, A6.secretKey, [O6, W6, MULTI], [{ day: D, wallet: MULTI.toLowerCase(), as: "disown" }]));
      // ERC-8547 (12-17): while D+1 isn't anchored its resolution is refused as "unanchored" and changes nothing
      const repU0 = JSON.parse((await v2.report("agent", 601, day)).body);
      check("a resolution from a day not yet anchored is refused as unanchored; the wallet stays disputed",
        !repU0.completeness?.resolved && repU0.completeness?.refusedResolutions?.[0]?.reason === "unanchored"
        && JSON.stringify(repU0.completeness?.unsignedWallets) === JSON.stringify([MULTI.toLowerCase()]), JSON.stringify(repU0.completeness));
      const rep0 = JSON.parse((await anchorSent(), await v2.report("agent", 601, day)).body);
      check("disown refused when nothing shows the wallet was added after the day; it stays disputed, the refusal is reported",
        ok61.status === 200 && !rep0.completeness?.resolved && rep0.completeness?.refusedResolutions?.[0]?.as === "disown"
        && /no look at the agent's wallets/.test(rep0.completeness.refusedResolutions[0].reason) && rep0.completeness.refusedResolutions[0].by === D1
        && JSON.stringify(rep0.completeness?.disputed) === JSON.stringify([DISPUTED_TX]) && JSON.stringify(rep0.completeness?.unsignedWallets) === JSON.stringify([MULTI.toLowerCase()]),
        JSON.stringify(rep0.completeness));
      // a refused disown doesn't block a later adopt
      now = (day + 3) * DAY + 3 * 3_600_000;
      const D2 = dayText(day + 2);
      const ok62 = await call2("/api/validate/agents/601/days", "", agentDay(601, D2, [`${at(day + 2, 4)}|NVDA|buy|1|10|10|order:62|x`], A6.secretKey,
        [O6, W6, MULTI], [{ day: D, wallet: MULTI.toLowerCase(), as: "adopt" }]));
      check("a version 3 day adopting the earlier day's unsigned wallet is taken", ok62.status === 200, JSON.stringify(ok62));
      const repA = JSON.parse((await anchorSent(), await v2.report("agent", 601, day)).body);
      check("adopt after a refused disown: the disputed transfer becomes missing, the wallet is no longer unsigned, the report names the resolving day",
        JSON.stringify(repA.completeness?.missing) === JSON.stringify([DISPUTED_TX, LEFT_OUT].sort()) && repA.completeness?.unsignedWallets === null
        && repA.completeness?.disputed === null && repA.completeness?.resolved?.[0]?.as === "adopt" && repA.completeness.resolved[0].by === D2
        && /^0x[0-9a-f]{64}$/.test(repA.completeness.resolved[0].messageHash) && repA.results.completeness === "false", JSON.stringify(repA.completeness));
      const dvA = (await call2(`/api/validate/agents/601/days/${D}`, "", {}, "GET")).body;
      check("the day view shows the same resolution", dvA.completeness?.resolved?.[0]?.wallet === MULTI.toLowerCase() && dvA.completeness.missing === 2, JSON.stringify(dvA.completeness));
      check("day D's own record is untouched (same message, same leaf)", dvA.message === dv6.message && dvA.leaf === dv6.leaf);
      const dv62 = (await call2(`/api/validate/agents/601/days/${D2}`, "", {}, "GET")).body;
      check("the resolving day's bundle carries its resolutions and passes the check", JSON.stringify(dv62.resolutions) === JSON.stringify([{ day: D, wallet: MULTI.toLowerCase(), as: "adopt" }])
        && (await checkBundle(dv62, null)).ok, JSON.stringify(dv62.resolutions));
      // a later, conflicting resolution doesn't change it: the first admitted one is final
      now = (day + 4) * DAY + 3 * 3_600_000;
      const ok63 = await call2("/api/validate/agents/601/days", "", agentDay(601, dayText(day + 3), [`${at(day + 3, 4)}|NVDA|buy|1|10|10|order:63|x`], A6.secretKey,
        [O6, W6, MULTI], [{ day: D, wallet: MULTI.toLowerCase(), as: "disown" }]));
      const repB = JSON.parse((await anchorSent(), await v2.report("agent", 601, day)).body);
      check("the first admitted resolution of a (day, wallet) is final", ok63.status === 200 && repB.completeness?.resolved?.[0]?.as === "adopt" && repB.completeness.resolved[0].by === D2,
        JSON.stringify({ ok63, r: repB.completeness?.resolved }));

      // an admissible disown: the server looked during day D and MULTI wasn't listed; it first appeared after D ended,
      // and it moved no tokens with the signed wallets that day
      await pg.run("delete from mine.validation_tasks where kind = 'agent' and subject = 601 and day > ?", day);
      await pg.run("delete from mine.agent_days where agent_id = 601 and day > ?", day);
      await pg.run("delete from mine.agent_wallet_obs where agent_id = 601");
      const look = (t: number, ws: string[]) => pg.run("insert into mine.agent_wallet_obs (agent_id, at, wallets, sources) values (601, ?, ?::text::jsonb, '{}'::jsonb)",
        new Date(t).toISOString(), JSON.stringify(ws.map((w) => w.toLowerCase())));
      await look(day * DAY + 3_600_000, [O6, W6]);
      await look((day + 1) * DAY + 3_600_000, [O6, W6, MULTI]);
      now = (day + 2) * DAY + 3 * 3_600_000;
      const ok64 = await call2("/api/validate/agents/601/days", "", agentDay(601, D1, l61, A6.secretKey, [O6, W6, MULTI], [{ day: D, wallet: MULTI.toLowerCase(), as: "disown" }]));
      const repC = JSON.parse((await anchorSent(), await v2.report("agent", 601, day)).body);
      check("disown admitted on evidence: added after the day, no transfers with the signed set; its disputed action is dropped",
        ok64.status === 200 && repC.completeness?.resolved?.[0]?.as === "disown" && !repC.completeness?.refusedResolutions
        && repC.completeness?.unsignedWallets === null && repC.completeness?.disputed === null
        && JSON.stringify(repC.completeness?.missing) === JSON.stringify([LEFT_OUT]), JSON.stringify(repC.completeness));
      // the same disown, if MULTI had moved tokens to or from the signed wallets that day: refused
      await pg.run(`update mine.validation_tasks set incomplete = jsonb_set(incomplete, '{linked_by}', ?::text::jsonb) where kind = 'agent' and subject = 601 and day = ?`,
        JSON.stringify({ [MULTI.toLowerCase()]: [DISPUTED_TX] }), day);
      const repD = JSON.parse((await anchorSent(), await v2.report("agent", 601, day)).body);
      check("disown refused: the wallet moved tokens to or from the signed wallets that day",
        !repD.completeness?.resolved && /dealt with the signed wallets that day/.test(repD.completeness?.refusedResolutions?.[0]?.reason ?? ""), JSON.stringify(repD.completeness));
      await pg.run(`update mine.validation_tasks set incomplete = jsonb_set(incomplete, '{linked_by}', ?::text::jsonb) where kind = 'agent' and subject = 601 and day = ?`,
        JSON.stringify({ [MULTI.toLowerCase()]: [] }), day);
      check("tx-from is checked beside transfer-from: every signed wallet watched all day, the one executed transaction logged",
        repC.completeness?.txFrom?.source === "eip155:4663/tx-from" && repC.completeness.txFrom.evidence === "available" && repC.completeness.txFrom.executed === 1
        && repC.completeness.txFrom.missing.length === 0, JSON.stringify(repC.completeness?.txFrom));
      // ...and if MULTI executed a transaction that day (tx-from: those are actions): refused
      await pg.run(`update mine.validation_tasks set incomplete = jsonb_set(incomplete, '{executed_by}', ?::text::jsonb) where kind = 'agent' and subject = 601 and day = ?`,
        JSON.stringify({ [MULTI.toLowerCase()]: { covered: true, txs: [`0x${"e".repeat(64)}`] } }), day);
      const repX = JSON.parse((await anchorSent(), await v2.report("agent", 601, day)).body);
      check("disown refused: the wallet executed a transaction that day",
        !repX.completeness?.resolved && /executed 1 transaction that day/.test(repX.completeness?.refusedResolutions?.[0]?.reason ?? ""), JSON.stringify(repX.completeness));
      await pg.run(`update mine.validation_tasks set incomplete = jsonb_set(incomplete, '{executed_by}', ?::text::jsonb) where kind = 'agent' and subject = 601 and day = ?`,
        JSON.stringify({ [MULTI.toLowerCase()]: { covered: true, txs: [] } }), day);
      // ...and if no look during or after the day shows it was added later: refused
      await pg.run("delete from mine.agent_wallet_obs where agent_id = 601 and not (wallets @> ?::text::jsonb)", JSON.stringify([MULTI.toLowerCase()]));
      const repE = JSON.parse((await anchorSent(), await v2.report("agent", 601, day)).body);
      check("disown refused: nothing shows the wallet was added after the day",
        !repE.completeness?.resolved && /no look at the agent's wallets/.test(repE.completeness?.refusedResolutions?.[0]?.reason ?? ""), JSON.stringify(repE.completeness));
      // ...and if a look before the day ended already listed it: refused (the agent had it then)
      await look(day * DAY + 7_200_000, [O6, W6, MULTI]);
      const repF = JSON.parse((await anchorSent(), await v2.report("agent", 601, day)).body);
      check("disown refused: the wallet was among the agent's wallets by that day's end",
        !repF.completeness?.resolved && /by that day's end/.test(repF.completeness?.refusedResolutions?.[0]?.reason ?? ""), JSON.stringify(repF.completeness));
      // a binding the file declares under a profile this server doesn't implement: "unevaluated", not "never bound" (12-10)
      check("no binding declared: the report has no unevaluated field", repF.unevaluated === undefined, JSON.stringify(repF.unevaluated));
      await pg.run("insert into mine.agent_wallet_obs (agent_id, at, wallets, sources) values (601, ?, '[]'::jsonb, ?::text::jsonb)",
        new Date(day * DAY + 10_800_000).toISOString(), JSON.stringify({ binding: { profile: "pq_key_binding.v2" } }));
      const repU = JSON.parse((await anchorSent(), await v2.report("agent", 601, day)).body);
      check("a declared binding this server can't evaluate is reported as unevaluated (unknown_profile), authority stays unknown",
        JSON.stringify(repU.unevaluated) === JSON.stringify([{ reason: "unknown_profile", value: "pq_key_binding.v2", what: "binding" }])   // RFC 8785 key order
        && repU.results.actionTimeAuthority === "unknown" && repU.results.anchorTimeAuthority === "unknown", JSON.stringify(repU.unevaluated));
      check("the server keeps a look at the agent's records with every day it sends",
        ((await pg.one<{ n: number }>("select count(*)::int as n from mine.agent_wallet_obs where agent_id = 601"))?.n ?? 0) >= 1);
      // leave 601 as the tests below expect it: only day D (the two later days were only needed for their resolutions)
      await pg.run("delete from mine.validation_tasks where kind = 'agent' and subject = 601 and day > ?", day);
      await pg.run("delete from mine.agent_days where agent_id = 601 and day > ?", day);

      // ---- a few flies get the outside agents' checks too (12-10): looks at their ERC-8004 records, completeness ----
      {
        const FLY_AGENT = 7001;
        const vf = createValidate({
          pg, HttpError, lookup: lookup2, now: () => now, send: () => {}, readJson: async (req: any) => req.body, miner: (req: any) => req.miner, ip: () => "3.3.3.3",
          walletOf: () => null, credit: () => {}, flyBundle: (fly, dd) => quantum.attest(fly, dd), flyWallet: async (f) => (f === 1 ? F1 : null),
          registry: { owner: async (id) => (id === FLY_AGENT ? F1 : null), uri: async () => "https://mine.example/api/agents/fly/1.json",
            file: async () => ({ quantum: { wallets: [F1] } }), agentWallet: async () => F1 },
          activity: async (ws) => ({ sent: [], contracts: [], flows: [], executed: { covered: ws.map((w) => w.toLowerCase()), txs: [] } }),
          flyChecks: new Map([[1, FLY_AGENT]]),
        });
        await vf.lookFlies(); await vf.lookFlies();
        const fl = await pg.all<{ sources: any }>("select sources from mine.agent_wallet_obs where agent_id = ?", FLY_AGENT);
        check("a checked fly gets a look at its ERC-8004 records, once per 6 hours (it has no outside-agent row)",
          fl.length === 1 && fl[0].sources.owner === F1.toLowerCase() && /^0x[0-9a-f]{64}$/.test(fl[0].sources.fileHash), JSON.stringify(fl));
        const ft = await pg.one<{ id: number }>("select id from mine.validation_tasks where kind = 'fly' and subject = 1 and day = ?", day);
        await pg.run("update mine.validation_tasks set status = 'open', incomplete = null where id = ?", ft!.id);
        await vf.settle(ft!.id, true);
        const fi = (await pg.one<{ status: string; incomplete: any }>("select status, incomplete from mine.validation_tasks where id = ?", ft!.id))!;
        check("a checked fly's valid day gets completeness (transfer-from and tx-from), marked as checked by its own operator",
          fi.status === "valid" && fi.incomplete?.source === "eip155:4663/transfer-from" && fi.incomplete.missing === 0 && fi.incomplete.tx_from?.evidence === "available"
          && /both run by fly.ai/.test(fi.incomplete.same_operator ?? ""), JSON.stringify(fi).slice(0, 400));
        await pg.run("update mine.validation_tasks set incomplete = null where id = ?", ft!.id);
        await pg.run("delete from mine.agent_wallet_obs where agent_id = ?", FLY_AGENT);
      }
      now = real;
    }

    // 603: a second signed log for the same day is proof: the bond goes to the wallet that sent it
    const other = agentDay(603, D, [`${at(day, 6)}|NVDA|buy|9|90|10|order:2|x`], A8.secretKey);
    check("evidence needs a signed-in wallet", (await call2("/api/validate/agents/603/evidence", "", other)).status === 401);
    signedIn = "0x00000000000000000000000000000000000000ab";
    check("the same log isn't evidence", (await call2("/api/validate/agents/603/evidence", "", agentDay(603, D, l8, A8.secretKey))).status === 400);
    check("a log signed by another key isn't evidence", (await call2("/api/validate/agents/603/evidence", "", agentDay(603, D, other.trades, A7.secretKey))).status === 400);
    const ev = await call2("/api/validate/agents/603/evidence", "", other);
    const paid8 = await pg.one<{ wallet: string; amount_wei: string }>("select wallet, amount_wei from mine.ledger where ref like 'agentbond-reward:603:%'");
    check("a second signed log proves fraud: bond to the reporter, agent banned", ev.status === 200 && paid8?.wallet === "0x00000000000000000000000000000000000000AB"
      && paid8.amount_wei === BOND.toString() && !!(await pg.one("select 1 from mine.outside_agents where agent_id = 603 and banned_until is not null")), JSON.stringify({ ev, paid8 }));
    check("proving it twice: 409", (await call2("/api/validate/agents/603/evidence", "", other)).status === 409);
    // a second log signed with a version 2 / 3 message is evidence too: it gets past the signature check to the
    // already-proven one (it was refused as "needs its signed wallet set" before #378)
    const l2 = [`${at(day, 7)}|NVDA|buy|1|10|10|order:3|x`], WX = "0x00000000000000000000000000000000000000c3";
    check("a version 2 second log is evidence too", (await call2("/api/validate/agents/603/evidence", "", agentDay(603, D, l2, A8.secretKey, [WX]))).status === 409);
    check("a version 3 second log is evidence too", (await call2("/api/validate/agents/603/evidence", "", agentDay(603, D, l2, A8.secretKey, [WX],
      [{ day: "2000-01-01", wallet: "0x00000000000000000000000000000000000000c4", as: "adopt" }]))).status === 409);

    // marks go to the ERC-8004 Reputation Registry from the keeper
    await v2.postMarks();
    const marks = await pg.all<{ agent_id: number; kind: string; tx: string | null }>("select agent_id, kind, tx from mine.agent_marks order by agent_id");
    check("fraud marks for 602 and 603, each sent as feedback", marks.length === 2 && marks.every((m) => m.kind === "fraud" && m.tx) && feedback.length === 2
      && feedback.every((f) => f.to === "0x8004baa17c55a88189ae136b182e5fda19de9b63" && f.data.startsWith(selector("giveFeedback(uint256,int128,uint8,string,string,string,string,bytes32)"))),
      JSON.stringify(marks));
    check("the feedback names the agent and the tag", feedback[0].data.slice(10, 74) === (602).toString(16).padStart(64, "0") && Buffer.from(feedback[0].data.slice(10), "hex").toString("latin1").includes("pq-log-v1"));
    await v2.postMarks();
    check("a mark is sent once", feedback.length === 2);
    const st = await v2.stats();
    check("stats count the marks", st.agent_marks.fraud === 2 && st.bond_flyai === 5000, JSON.stringify(st.agent_marks));

    // the owner takes the bond back a week after the last day, nothing open
    signedIn = O8;
    check("another wallet can't take the bond", (await err(v2.unbond({} as any, 601))) === 403);
    signedIn = O6;
    check("not within a week of the last day", (await err(v2.unbond({} as any, 601))) === 409);
    now += 8 * DAY;
    const back = await v2.unbond({} as any, 601);
    const ret = await pg.one<{ wallet: string; kind: string; amount_wei: string }>("select wallet, kind, amount_wei from mine.ledger where ref like 'agentbond-return:601:%'");
    check("the owner gets the bond back once", back.wei === BOND.toString() && ret?.wallet === O6 && ret.kind === "payout" && (await err(v2.unbond({} as any, 601))) === 409, JSON.stringify(ret));
    // ERC-8547 fields in the day view: completeness and the key in force now
    const dv6b = (await call2(`/api/validate/agents/601/days/${D}`, "", {}, "GET")).body;
    check("the day view reports completeness and the current key", dv6b.completeness?.missing === 1 && dv6b.key_now === dv6b.public_key, JSON.stringify({ c: dv6b.completeness, k: !!dv6b.key_now }));

    // ERC-8547 report: six results apart, the completeness check as run, a stable hash over the exact bytes
    const rep = await v2.report("agent", 601, day), rj = JSON.parse(rep.body);
    check("report: integrity true, completeness false with the left-out tx, attribution and past authority unknown, current key true",
      rj.standard === "pq-agent-log-report" && rj.agentId === "601" && rj.agentRegistry === "eip155:4663:0x8004a169fb4a3325136eb29fa0ceb6d2e539a432"
      && rj.results.integrity === "true" && rj.results.completeness === "false" && rj.results.historicalAttribution === "unknown"
      && rj.results.actionTimeAuthority === "unknown" && rj.results.anchorTimeAuthority === "unknown" && rj.results.currentAuthority === "true"
      && rj.validation === undefined, rep.body.slice(0, 400));   // no member the ERC's report doesn't define (12-10)
    check("report: completeness names source, interval, wallets, rules, exclusions, evidence and every missing tx",
      rj.completeness?.source === "eip155:4663/transfer-from" && rj.completeness.from === `${D}T00:00:00Z` && rj.completeness.to === `${dayText(day + 1)}T00:00:00Z`
      && JSON.stringify(rj.completeness.wallets) === JSON.stringify([O6, W6, MULTI].map((w) => w.toLowerCase())) && typeof rj.completeness.rules === "string"
      && Array.isArray(rj.completeness.exclusions) && rj.completeness.evidence === "available" && JSON.stringify(rj.completeness.missing) === JSON.stringify([LEFT_OUT]),
      JSON.stringify(rj.completeness));
    check("report: messageHash is keccak256 of the message, the hash is keccak256 of the bytes, and it's stable",
      rj.messageHash === hex(keccak_256(new TextEncoder().encode(dv6b.message))) && rep.hash === hex(keccak_256(new TextEncoder().encode(rep.body)))
      && (await v2.report("agent", 601, day)).body === rep.body);
    check("report bytes are RFC 8785: keys sorted at every level, no whitespace",
      rep.body.startsWith('{"agentId":"601","agentRegistry":') && rep.body === jcs(JSON.parse(rep.body)) && !/\s"|":\s/.test(rep.body)
      && Object.keys(rj.results).join() === [...Object.keys(rj.results)].sort().join(), rep.body.slice(0, 80));
    // ERC-8547 pq-leaf-v2 from 2026-12-06 (day 20793): the leaf commits to the signature; earlier days keep pq-leaf-v1
    const ercV = JSON.parse(readFileSync(new URL("../../flytrade/erc/assets/test-vectors.json", import.meta.url), "utf8"));
    check("pq-leaf-v2 reproduces the ERC vector", attestationLeaf(ercV.message, ercV.signature) === ercV.attestationLeafV2);
    check("leaf format switches on 2026-12-06", leafFormatOf(20792) === "pq-leaf-v1" && leafFormatOf(20793) === "pq-leaf-v2"
      && validatedLeaf(20792, ercV.message, ercV.signature) === ercV.messageLeaf && validatedLeaf(20793, ercV.message, ercV.signature) === ercV.attestationLeafV2);
    // ERC-8547's one leaf order (12-23): two looks of one agent at the same instant go by leaf value, whatever order they came in
    const tieLook = (wallets: string[]) => ({ agentId: 9, at: "2026-12-08T06:00:00.000Z", owner: "0x" + "a".repeat(40), agentWallet: null, fileHash: null, wallets });
    const ties = [["b"], ["b", "d"], ["c"]].map((w) => tieLook(w.map((x) => "0x" + x.repeat(40))));
    const tieLeaves = (ls: typeof ties) => sortLooks(ls).map(lookLeaf).join();
    check("looks at the same instant are ordered by leaf value, so the day root doesn't depend on row order",
      tieLeaves(ties) === ties.map(lookLeaf).sort().join() && tieLeaves([...ties].reverse()) === tieLeaves(ties)
      && validatedRoot(20795, [{ message: "m", signature: "0x01" }], ties) === validatedRoot(20795, [{ message: "m", signature: "0x01" }], [...ties].reverse()));
    check("a v2 root changes when a signature changes", validatedRoot(20793, [{ message: ercV.message, signature: ercV.signature }])
      !== validatedRoot(20793, [{ message: ercV.message, signature: ercV.signature.slice(0, -2) + (ercV.signature.endsWith("00") ? "01" : "00") }]));
    check("the report names its day's leaf format", rj.leafFormat === leafFormatOf(day) && dv6b.validated?.leaf_format === leafFormatOf(day) && dv6b.leaf_format === leafFormatOf(day),
      JSON.stringify({ r: rj.leafFormat, v: dv6b.validated?.leaf_format, t: dv6b.leaf_format }));
    // ERC-8547 transfer-from after Zealynx (12-07): spam Transfer events naming the wallet, zero amounts and other
    // senders' transactions don't count; an NFT transfer does; an unreadable sender makes it unavailable
    {
      const W = "0x" + "aa".repeat(20), X = "0x" + "bb".repeat(20), tx = (n: number) => "0x" + String(n).padStart(64, "0");
      const t = (h: string, data: string, nft = false) => ({ transactionHash: h, data, topics: nft ? ["0xT", "0xF", "0xTo", "0x1"] : ["0xT", "0xF", "0xTo"] });
      const logs = [t(tx(1), "0x" + "0".repeat(63) + "5"), t(tx(2), "0x" + "0".repeat(64)), t(tx(3), "0x" + "0".repeat(63) + "9"), t(tx(4), "0x", true)];
      const senders = new Map<string, string | null>([[tx(1), W], [tx(2), W], [tx(3), X], [tx(4), W.toUpperCase().replace("0X", "0x")]]);
      check("completeness counts only the wallets' own non-zero transfers (and NFTs), not spam or zero amounts",
        JSON.stringify(countedTransfers(logs, senders, [W])) === JSON.stringify([tx(1), tx(4)]), JSON.stringify(countedTransfers(logs, senders, [W])));
      senders.set(tx(1), null);
      check("a sender that couldn't be read makes the check unavailable, not a guess", countedTransfers(logs, senders, [W]) === null);
      const missing = new Map<string, string | null>([[tx(2), W], [tx(3), X], [tx(4), W]]);
      check("a sender the batch never returned makes the check unavailable, not a guess (#282)", countedTransfers(logs, missing, [W]) === null);
    }
    // checker 3 (12-07, Zealynx): a 10-field line names its token; a bare address topic no longer proves involvement
    {
      const W = "0x" + "aa".repeat(20), TOK = "0x" + "cc".repeat(20), FAKE = "0x" + "dd".repeat(20), X = "0x" + "ee".repeat(20);
      const T0 = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef", pad = (a: string) => "0x" + "0".repeat(24) + a.slice(2);
      const amt = (n: number) => "0x" + n.toString(16).padStart(64, "0");
      const rc = (from: string, to: string, logs: any[]) => receiptOf({ status: "0x1", from, to, logs });
      const tlog = (token: string, f: string, t: string, n: number) => ({ address: token, topics: [T0, pad(f), pad(t)], data: amt(n) });
      const line10 = (token: string) => `2026-12-08T01:00:00.000Z|NVDA|buy|1|10|10|0x${"1".repeat(64)}|brain|eip155:4663|${token}`;
      const line8 = `2026-12-08T01:00:00.000Z|NVDA|buy|1|10|10|0x${"1".repeat(64)}|brain`;
      const ws = new Set([W]);
      check("a line may have any number of fields from three up, whatever its kind", lineOk(line8) && lineOk(line10(TOK)) && lineOk(line8 + "|x") && lineOk("2026-12-08T01:00:00Z|refusal|"));
      check("a time that doesn't exist is malformed, not another day's", ["2026-12-08T24:00:00Z", "2026-02-30T01:00:00Z", "2026-12-08", "t"].every((t) => !lineOk(`${t}|a|b`)));
      {
        const h = "0x" + "12".repeat(32), h2 = "0x" + "34".repeat(32), gen = `2026-12-08T01:00:00Z|swap|eip155:4663|${TOK}|buy|1|2|3|${h}`;
        const relayed = `2026-12-08T01:00:00Z|relayed|eip155:4663|${TOK}|x|1|${h2}|`;   // 8 fields, a hash that isn't last
        check("the hash is the last field, or field 7 of our own line", entryTx(gen) === h && entryTx(line8) === "0x" + "1".repeat(64) && entryTx(relayed) === "" && uncitedEntries([gen, relayed]) === 1);
        check("an entry in the general form names its token after its chain", involves(rc(X, X, [tlog(TOK, X, W, 5)]), ws, gen) && !involves(rc(X, X, [tlog(FAKE, X, W, 5)]), ws, gen));
        // whole logs through the checker
        const k = ml_dsa65.keygen(new Uint8Array(32).fill(9)), hx = (b: Uint8Array) => "0x" + Buffer.from(b).toString("hex"), day = "2026-12-08";
        const log = (trades: string[]): any => {
          const root = merkleRoot(trades.map((l) => keccak_256(Uint8Array.of(0, ...new TextEncoder().encode(l)))));
          const message = canonicalMessage({ fly: null, agent: 7, flyAgent: null, day, trades: trades.length, root, wallets: null, resolutions: null } as any);
          return { agent: 7, day, public_key: hx(k.publicKey), trades, root, message, signature: hx(ml_dsa65.sign(new TextEncoder().encode(message), k.secretKey)), wallets: [W] };
        };
        const look = (r: any) => async () => ({ ...r, time: Date.parse("2026-12-08T01:00:00Z") / 1000 });
        const good = await checkBundle(log([gen]), look(rc(W, X, [])));
        check("a log of 9-field entries is valid and its transaction is checked", good.ok && good.checked === 1, JSON.stringify(good));
        const other = await checkBundle(log([gen]), look(rc(X, X, []))), ours = await checkBundle(log([line10(TOK)]), look(rc(X, X, [])));
        check("someone else's transaction: invalid in any form, a bond only on our own line", !other.ok && !other.fraud && !!other.intact && !ours.ok && !!ours.fraud, JSON.stringify({ other, ours }));
        const mal = await checkBundle(log([gen, "2026-12-08T01:00:00+00:00|swap|x"]), null), late = await checkBundle(log(["2026-12-09T00:00:00Z|swap|x"]), null);
        check("a malformed or misdated entry fails the log and leaves integrity true", !mal.ok && !!mal.intact && /malformed/.test(mal.reason) && !late.ok && !!late.intact, JSON.stringify({ mal, late }));
        const forged = await checkBundle({ ...log([gen]), trades: [gen + "x"] }, null);
        check("changed lines are not intact", !forged.ok && !forged.intact, JSON.stringify(forged));
      }
      check("a spoofed Transfer from another token doesn't involve the wallet",
        !involves(rc(X, X, [tlog(FAKE, W, X, 5)]), ws, line10(TOK)));
      check("but the 8-field line's older check still takes it (that's why the token is named now)",
        involves(rc(X, X, [tlog(FAKE, W, X, 5)]), ws, line8));
      check("a non-zero Transfer of the named token involves it, even sent by a relayer",
        involves(rc(X, X, [tlog(TOK, X, W, 5)]), ws, line10(TOK)));
      check("a zero Transfer of the named token doesn't", !involves(rc(X, X, [tlog(TOK, W, X, 0)]), ws, line10(TOK)));
      check("sent or received by the wallet, or a log the wallet emitted (a smart account): involved",
        involves(rc(W, X, []), ws, line10(TOK)) && involves(rc(X, W, []), ws, line10(TOK))
        && involves(rc(X, X, [{ address: W, topics: ["0x" + "12".repeat(32)], data: "0x" }]), ws, line10(TOK)));
      check("no token named on a 10-field line: only sender, recipient or the wallet's own log count",
        !involves(rc(X, X, [tlog(TOK, W, X, 5)]), ws, line10("")));
    }
    check("jcs sorts nested keys and keeps arrays in order", jcs({ b: [2, { d: 1, c: "x" }], a: null }) === '{"a":null,"b":[2,{"c":"x","d":1}]}');
    const rf = JSON.parse((await v2.report("fly", 1, day)).body);
    check("a fly's report: no completeness source checked -> unknown, never true", rf.fly === 1 && rf.agentId === null && rf.results.completeness === "unknown"
      && rf.completeness === null && rf.results.integrity === "true", JSON.stringify(rf.results));
    await pg.run("update mine.validation_tasks set incomplete = ?::text::jsonb where kind = 'agent' and subject = 601 and day = ?",
      JSON.stringify({ source: "s", from: "a", to: "b", wallets: [], rules: "r", exclusions: [], evidence: "unavailable" }), day);
    const ru = JSON.parse((await v2.report("agent", 601, day)).body);
    const dvu = (await call2(`/api/validate/agents/601/days/${D}`, "", {}, "GET")).body;
    check("an unavailable source: completeness unknown in the report, none in the day view",
      ru.results.completeness === "unknown" && ru.completeness.evidence === "unavailable" && dvu.completeness === null && /\/report$/.test(dvu.report), JSON.stringify({ r: ru.results, c: dvu.completeness }));
    // a wallet with code (Safe, 4337 account): its moves can be in transactions others send, so evidence is partial
    const partial = (missing: string[]) => pg.run("update mine.validation_tasks set incomplete = ?::text::jsonb where kind = 'agent' and subject = 601 and day = ?",
      JSON.stringify({ source: "s", from: "a", to: "b", wallets: [MULTI.toLowerCase()], rules: "r", exclusions: [], evidence: "partial",
        contract_wallets: [MULTI.toLowerCase()], missing: missing.length, examples: missing, missing_all: missing, checked_transfers: missing.length }), day);
    await partial([]);
    const rp = JSON.parse((await v2.report("agent", 601, day)).body);
    const dvp = (await call2(`/api/validate/agents/601/days/${D}`, "", {}, "GET")).body;
    check("a contract wallet with nothing missing: evidence partial, completeness unknown, never true",
      rp.results.completeness === "unknown" && rp.completeness.evidence === "partial" && dvp.completeness?.evidence === "partial"
      && dvp.completeness.contract_wallets[0] === MULTI.toLowerCase(), JSON.stringify({ r: rp.results, c: dvp.completeness }));
    await partial([LEFT_OUT]);
    const rp2 = JSON.parse((await v2.report("agent", 601, day)).body);
    check("a contract wallet with a left-out transfer: completeness false", rp2.results.completeness === "false"
      && JSON.stringify(rp2.completeness.missing) === JSON.stringify([LEFT_OUT]), JSON.stringify(rp2.results));

    // an agent file using "postQuantum" (the ERC's name) registers too
    const r5 = await call2("/api/validate/agents", "", { agent_id: 605 });
    check("a postQuantum entry in the agent file is read", r5.status === 200 && r5.body.public_key === hex(A8.publicKey), JSON.stringify(r5).slice(0, 160));
    await pg.run("update mine.outside_agents set free_until = ? where agent_id = 605", new Date(0).toISOString());

    // the agent changes owner: the old owner's bond goes back to them, the new owner registers again
    now = (day + 1) * DAY + 3 * 3_600_000;
    const l5 = [`${at(day, 4)}|NVDA|buy|1|10|10|order:55|x`];
    const before8 = balances.get(O8.toLowerCase())!;
    const p5 = await call2("/api/validate/agents/605/days", "", agentDay(605, dayText(day), l5, A8.secretKey));
    const b5 = await pg.one<{ bond_owner: string; bond_wei: string }>("select bond_owner, bond_wei from mine.outside_agents where agent_id = 605");
    check("the bond is posted by, and recorded as, the owner", p5.status === 200 && b5?.bond_owner === O8 && b5.bond_wei === BOND.toString() && balances.get(O8.toLowerCase()) === before8 - BOND, JSON.stringify({ p5, b5 }));
    owners2[605] = O7;
    now = (day + 2) * DAY + 3 * 3_600_000;
    const moved = await call2("/api/validate/agents/605/days", "", agentDay(605, dayText(day + 1), l5.map((l) => l.replace(at(day, 4), at(day + 1, 4))), A8.secretKey));
    const back5 = await pg.one<{ wallet: string; amount_wei: string; kind: string }>("select wallet, amount_wei, kind from mine.ledger where ref like 'agentbond-return:605:%'");
    const a5 = await pg.one<{ owner: string; bond_wei: string }>("select owner, bond_wei from mine.outside_agents where agent_id = 605");
    check("after a transfer: the day is refused, the bond goes back to the old owner", moved.status === 409 && /changed owner/.test(moved.body)
      && back5?.wallet.toLowerCase() === O8.toLowerCase() && back5.kind === "payout" && back5.amount_wei === BOND.toString() && a5?.owner === O7 && a5.bond_wei === "0", JSON.stringify({ moved, back5, a5 }));
    check("the new owner can register again right away", (await call2("/api/validate/agents", "", { agent_id: 605 })).status === 200);
    signedIn = O7;
    check("the new owner can't take a bond it didn't post", (await err(v2.unbond({} as any, 605))) === 403);
    signedIn = O8;
    check("and the old owner's bond isn't paid twice", (await err(v2.unbond({} as any, 605))) === 409);
    now = savedNow;
  }

  // ---- a key rotation (12-28): the old key signs its last day, conflicts are kept, a leaked old key can't cost the bond ----
  {
    const saved = now, D0 = day + 40, D = dayText(D0), next = dayText(D0 + 1);
    const K1 = ml_dsa65.keygen(new Uint8Array(32).fill(71)), K2 = ml_dsa65.keygen(new Uint8Array(32).fill(72));
    const OWNER = "0x00000000000000000000000000000000000000D7", W7 = "0x00000000000000000000000000000000000000D8";
    let file: any = { postQuantum: { alg: "ML-DSA-65", publicKey: hex(K1.publicKey) } };
    let root = `0x${"0".repeat(64)}`, at = 0, chainDown = false, o: { status: number; body: any } = { status: 0, body: null };
    const v7 = createValidate({
      pg, HttpError, lookup: null, now: () => now, send: (_r: ServerResponse, status: number, body: unknown) => { o = { status, body }; },
      registry: { owner: async () => OWNER, uri: async () => "https://agents.example/7.json", file: async () => file },
      readJson: async (r: any) => r.body, miner: (r: any) => r.miner, ip: () => "7.7.7.7", walletOf: () => null, credit: () => {},
      flyBundle: async () => null, session: async () => W7,
      anchor: { contract: CONTRACT, chainId: 4663, quorum: async () => 3, walletOfValidator: async () => null, send: async () => "0x",
        rootOf: async () => { if (chainDown) throw new Error("rpc"); return root; }, anchoredAt: async () => at },
    });
    const c7 = async (path: string, body: any, method = "POST") => {
      o = { status: 0, body: null };
      try { await v7.route({ method, miner: "", body } as any, {} as any, new URL("https://x" + path)); } catch (e: any) { o = { status: e.status ?? 500, body: e.message }; }
      return o;
    };
    const register = async (id: number) => { await pg.run("update mine.outside_agents set refreshed_at = ? where agent_id = ?", new Date(0).toISOString(), id); return c7("/api/validate/agents", { agent_id: id }); };
    const view = async (id: number) => (await c7(`/api/validate/agents/${id}/days/${D}`, undefined, "GET")).body;
    const line = (q: number) => [`${at7(q)}|NVDA|buy|${q}|10|10|order:${q}|x`], at7 = (q: number) => new Date(D0 * DAY + q * 60_000).toISOString();
    now = (D0 + 1) * DAY + 3_600_000;
    for (const id of [701, 702]) await register(id);
    // both rotate on the next day: K1 covered the days before `next`
    file = { postQuantum: { alg: "ML-DSA-65", publicKey: hex(K2.publicKey), previousKeys: [{ publicKey: hex(K1.publicKey), until: next }, { publicKey: hex(K1.publicKey), until: next }] } };
    check("an agent file with an ambiguous key history is refused", (await register(701)).status === 400);
    file.postQuantum.previousKeys.pop();
    for (const id of [701, 702]) await register(id);
    check("after a rotation the new key can't sign the old key's day", (await c7("/api/validate/agents/701/days", agentDay(701, D, line(1), K2.secretKey))).status === 400);
    const a1 = agentDay(701, D, line(1), K1.secretKey), b1 = agentDay(702, D, line(1), K1.secretKey);
    check("the old key still signs its last day", (await c7("/api/validate/agents/701/days", a1)).status === 200 && (await c7("/api/validate/agents/702/days", b1)).status === 200, JSON.stringify(o));
    const v0 = await view(701);
    check("the day view says which key covered it, and that it isn't dated yet", v0.key?.in_effect && v0.key.retired && v0.key.until === next
      && v0.key.cut_off === new Date((D0 + 3) * DAY).toISOString() && v0.key.dated_by_anchor === false && v0.conflicting_messages === null, JSON.stringify(v0.key));
    const plain = (await v7.report("agent", 701, D0)).body;
    check("no conflict: the report has no such member", !plain.includes("conflictingMessages"));
    // the same lines in another message: kept, no penalty
    const same = await c7("/api/validate/agents/701/evidence", agentDay(701, D, line(1), K1.secretKey, [W7]));
    check("the same lines signed in another message are kept without a penalty", same.status === 200 && same.body.status === "recorded", JSON.stringify(same));
    // before the cut-off a second log is fraud, as before - with a malformed entry too: the key signed it all the same
    const mal = await c7("/api/validate/agents/702/evidence", agentDay(702, D, [`${at7(5)}||x`], K1.secretKey));
    check("before the cut-off a second log is proven fraud, even with a malformed entry", mal.status === 200 && mal.body.status === "proven"
      && !!(await pg.one("select 1 from mine.agent_marks where agent_id = 702 and kind = 'fraud'")), JSON.stringify(mal));
    // after it, the old key proves nothing about the agent
    now = (D0 + 3) * DAY;
    const late = agentDay(701, D, line(9), K1.secretKey), lateHash = hex(keccak_256(utf8(late.message)));
    const ev = await c7("/api/validate/agents/701/evidence", late);
    check("after the cut-off a second log by the retired key is kept, and costs nothing", ev.status === 200 && ev.body.status === "recorded" && ev.body.message_hash === lateHash
      && !(await pg.one("select 1 from mine.agent_marks where agent_id = 701")) && !(await pg.one("select 1 from mine.outside_agents where agent_id = 701 and banned_until is not null")), JSON.stringify(ev));
    await c7("/api/validate/agents/701/evidence", late);
    const hashes = [lateHash, same.body.message_hash].sort();
    const rep = JSON.parse((await v7.report("agent", 701, D0)).body), without = { ...rep }; delete without.conflictingMessages;
    check("the report names both, sorted, once each, and nothing else changes", JSON.stringify(rep.conflictingMessages) === JSON.stringify(hashes) && jcs(without) === plain, JSON.stringify(rep));
    const v1 = await view(701);
    check("the messages and signatures are there for anyone to check; none is the day's log while none is anchored or dated", v1.conflicting_messages.length === 2 && v1.days_log === false
      && v1.conflicting_messages.every((x: any) => ml_dsa65.verify(Uint8Array.from(Buffer.from(x.signature.slice(2), "hex")), utf8(x.message), K1.publicKey)));
    // the day is anchored: before the cut-off it dates the log, at the cut-off it doesn't, and either way it's the only one in the root
    const leaf = validatedLeaf(D0, a1.message, a1.signature);
    root = leaf;
    await pg.run("insert into mine.validated_days (day, root, agents, leaves) values (?, ?, 1, ?::text::jsonb)", D0, root, JSON.stringify([{ kind: "agent", subject: 701, leaf }]));
    at = (D0 + 2) * DAY / 1000 + 189;                 // when this server's anchors land: minutes after the day closes
    check("the normal anchor is in time for the old key's last day", (await view(701)).key.dated_by_anchor === true);
    at = (D0 + 3) * DAY / 1000 - 1;
    const v2 = await view(701); at++;
    const v3 = await view(701); root = `0x${"5".repeat(64)}`;
    const v4 = await view(701); chainDown = true;
    const v5 = await view(701);
    check("anchored just before the cut-off: dated, and the day's log", v2.key.dated_by_anchor === true && v2.days_log === true, JSON.stringify(v2.key));
    check("anchored at the cut-off: not dated, still the only one in the root", v3.key.dated_by_anchor === false && v3.days_log === true);
    check("another root on chain: neither", v4.key.dated_by_anchor === false && v4.days_log === false);
    check("the chain can't be read: unknown, not a guess", v5.key.dated_by_anchor === null && v5.days_log === null);
    now = saved;
  }
} finally {
  await PG.stop();
}
console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
