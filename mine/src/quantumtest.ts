/**
 * Quantum-signed flies (src/quantum.ts) against a real Postgres: two flies trade on a day, the day is signed and its
 * tree anchored by a fake keeper; each fly's attestation checks end to end (ML-DSA signature, lines -> root, proof ->
 * the anchored day root); a forged line or another fly's key fails; days with no trades post nothing.
 *   npm run test:quantum
 */
import type { ServerResponse } from "node:http";
import { readFileSync } from "node:fs";
import { ALG, RECOVERY_STARTED, createQuantum, dayText, flyKeys, leafHash, merkle, message, postData, rootFromProof, tradeLine, verifyMessage } from "./quantum.ts";
import { registration } from "./agents.ts";
import { accountCancelDigest, cancelDigest, digits, executeDigest, keyContext, withdrawDigest } from "./wots.ts";
import { keccak_256 } from "@noble/hashes/sha3.js";
import { startPg } from "./pgtest.ts";
import { checkBundle, lineOk, walletSetHash } from "./bundlecheck.ts";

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

{
  const a = flyKeys(SECRET, 7), b = flyKeys(SECRET, 7), c = flyKeys(SECRET, 8);
  check("the same secret and fly give the same keys", hex(a.publicKey) === hex(b.publicKey));
  check("each fly has its own key", hex(a.publicKey) !== hex(c.publicKey));
  check("ML-DSA-65 key sizes", a.publicKey.length === 1952, String(a.publicKey.length));
  const leaves = [1, 2, 3, 4, 5].map((i) => leafHash(utf8(`leaf ${i}`)));
  const t = merkle(leaves);
  check("every leaf's proof walks to the root (odd count)", leaves.every((l, i) => hex(rootFromProof(l, t.proof(i))) === hex(t.root)));
  check("a wrong leaf doesn't", hex(rootFromProof(leafHash(utf8("other")), t.proof(2))) !== hex(t.root));
  const two = merkle([leaves[0], leaves[1]]);
  check("an inner node can't pass for a leaf (0x00/0x01 prefixes)", hex(merkle([two.root]).root) === hex(two.root)
    && hex(leafHash(new Uint8Array([...leaves[0], ...leaves[1]]))) !== hex(two.root));
  check("post calldata: selector + 3 words", postData(20427, `0x${"ab".repeat(32)}`, 96).length === 10 + 3 * 64);
  const r = registration({ fly: 7, wallet: "0x00000000000000000000000000000000000000a7", agentId: 1, strategy: null, active: true, trades: 1, image: null },
    hex(a.publicKey));
  check("the agent file carries the quantum key", (r as any).quantum?.alg === "ML-DSA-65" && (r as any).quantum.publicKey === hex(a.publicKey));
}

// the server's copy of the vault's digests (src/wots.ts) against the CONTRACT's own values (review 2026-12-05):
// flytrade/contracts/test/QuantumVaultDigests.t.sol asserts the contract gives exactly these
// (flytrade/ is a private folder: where it isn't checked out, this part says so and is skipped)
const digestVectors = (() => { try { return readFileSync(new URL("../../flytrade/contracts/test/vectors/digests.json", import.meta.url), "utf8"); } catch { return null; } })();
if (!digestVectors) console.log("skip contract digest vectors (flytrade/ not here)");
else {
  const v = JSON.parse(digestVectors);
  const kh = (x: { of: string }) => hex(keccak_256(utf8(x.of)));
  const base = { chainId: v.chainId, vault: v.vault, owner: v.owner, index: BigInt(v.index), key: kh(v.key) };
  v.withdraw.forEach((w: any, i: number) => check(`withdraw digest #${i + 1} matches the contract`,
    withdrawDigest({ ...base, tokens: w.tokens, amounts: w.amounts.map(BigInt), to: w.to, deadline: BigInt(w.deadline), nextKey: kh(w.nextKey) }) === w.digest));
  v.cancel.forEach((c: any, i: number) => check(`cancel digest #${i + 1} matches the contract`,
    cancelDigest({ ...base, deadline: BigInt(c.deadline), nextKey: kh(c.nextKey) }) === c.digest));
  check("keyContext matches the contract", keyContext(v.chainId, v.vault, v.owner, BigInt(v.keyContext.index)) === v.keyContext.ctx);
}

const PG = await startPg(5597);
try {
  const { pg } = PG;
  const day = Math.floor(Date.parse("2026-12-03T00:00:00Z") / DAY);
  const at = (h: number) => new Date(day * DAY + h * 3_600_000).toISOString();
  const W1 = "0x00000000000000000000000000000000000000A1", W2 = "0x00000000000000000000000000000000000000a2";
  const POT = "0x00000000000000000000000000000000000000a9";   // a shared pot's wallet: no fly id, not signed (live 12-05: it broke the insert)
  await pg.run(`insert into mine.vault_wallets (id, fly_id, address, enc_key, nonce) values ('fly:1', 1, ?, 'x', 'x'), ('fly:2', 2, ?, 'x', 'x'), ('pot:1', null, ?, 'x', 'x')`, W1, W2, POT);
  const trade = (vault: string, h: number, symbol: string, side: string, usd: number, status = "filled") => pg.run(
    `insert into mine.vault_trades (at, vault, book, tag, mode, symbol, side, qty, usd, price, tx_hash, status)
     values (?, ?, 'vault:x', 'brain', 'live', ?, ?, 1, ?, ?, ?, ?)`, at(h), vault.toLowerCase(), symbol, side, usd, usd, `0x${"1".repeat(64)}`, status);
  await trade(W1, 1, "NVDA", "buy", 10);
  await trade(W1, 5, "NVDA", "sell", 11);
  await trade(W1, 6, "SPY", "buy", 3, "skipped");        // not filled: not in the log
  await trade(W2, 2, "ETH", "buy", 20);
  await trade(POT, 3, "ETH", "buy", 50);                  // a pot's trade: skipped
  await trade(W2, 30, "ETH", "sell", 20);                 // the next day: not in this one

  const posts: { to: string; data: string }[] = [];
  let out: { status: number; body: any } = { status: 0, body: null };
  const send = (_res: ServerResponse, status: number, body: unknown) => { out = { status, body }; };
  const now = (day + 2) * DAY + 3 * 3_600_000;           // day+2, 03:00: day and day+1 are both settled
  const q = createQuantum({ pg, send, secret: SECRET, fromDay: day, now: () => now,
    anchor: { contract: "0x00000000000000000000000000000000000000f8", send: async (to, data) => { posts.push({ to, data }); return `0x${"9".repeat(64)}`; } } });
  await q.tick();
  const anchors = await pg.all<{ day: number; flies: number; tx: string | null }>("select day, flies, tx from mine.quantum_anchors order by day");
  check("two days made (the day and the next)", anchors.length === 2 && anchors[0].day === day && anchors[1].day === day + 1, JSON.stringify(anchors));
  check("the day has both flies, the next only fly 2", anchors[0].flies === 2 && anchors[1].flies === 1);
  check("each day anchored by one post", posts.length === 2 && anchors.every((a) => a.tx === `0x${"9".repeat(64)}`), String(posts.length));
  await q.tick();
  check("a second tick makes and posts nothing again", posts.length === 2);

  const get = async (path: string) => {
    const handled = await q.route({ method: "GET" } as any, {} as any, new URL("https://x" + path));
    return handled ? out : null;
  };
  const r = (await get(`/api/agents/fly/1/attest?day=${dayText(day)}`))!;
  const a = r.body;
  check("attest answers", r.status === 200 && a.alg === ALG, JSON.stringify(r.body).slice(0, 200));
  check("only filled trades of that day, in order", a.trades.length === 2 && a.trades[0].includes("|NVDA|buy|") && a.trades[1].includes("|NVDA|sell|"),
    JSON.stringify(a.trades));
  const lineRoot = hex(merkle(a.trades.map((l: string) => leafHash(utf8(l)))).root);
  check("the lines hash to the signed root", lineRoot === a.root);
  check("the message names the fly, the day, the count and the root", a.message === message(1, day, 2, a.root));
  check("the ML-DSA-65 signature verifies with the fly's public key",
    verifyMessage(bytes(a.signature), a.message, bytes(a.public_key)));
  check("the public key is fly 1's", a.public_key === hex(flyKeys(SECRET, 1).publicKey));
  check("the signature is the same every time (deterministic)", (await get(`/api/agents/fly/1/attest?day=${dayText(day)}`))!.body.signature === a.signature);
  check("message -> leaf -> proof -> the anchored day root", hex(leafHash(utf8(a.message))) === a.leaf
    && hex(rootFromProof(bytes(a.leaf), a.proof)) === a.day_root && a.anchor?.tx === `0x${"9".repeat(64)}`);
  check("the anchor's post carried that day root", posts[0].data.includes(a.day_root.slice(2)));
  const forged = a.message.replace('"trades":2', '"trades":3');
  check("a changed message fails the signature", !verifyMessage(bytes(a.signature), forged, bytes(a.public_key)));
  check("another fly's key fails it", !verifyMessage(bytes(a.signature), a.message, flyKeys(SECRET, 2).publicKey));
  const bad = [...a.trades]; bad[0] = bad[0].replace("|10|", "|1000|");
  check("a changed trade line no longer hashes to the root", hex(merkle(bad.map((l: string) => leafHash(utf8(l)))).root) !== a.root);
  check("tradeLine is what was signed", a.trades[0] === tradeLine({ at: day * DAY + 3_600_000, symbol: "NVDA", side: "buy", qty: 1, usd: 10, price: 10,
    tx_hash: `0x${"1".repeat(64)}`, tag: "brain" }), a.trades[0]);
  // ERC-8547 (12-07): from LINE_V2_FROM a line also names chain and token; days before keep 8 fields
  {
    const r = { at: 0, symbol: "NVDA", side: "buy", qty: 1, usd: 10, price: 10, tx_hash: `0x${"1".repeat(64)}`, tag: "brain",
      chain: "eip155:4663", token: "0xABCDEF0000000000000000000000000000000001" };
    const v2 = tradeLine(r, true).split("|"), v1 = tradeLine(r).split("|");
    check("a v2 line has 10 fields, CAIP-2 chain and the lowercase token", v2.length === 10 && v2[8] === "eip155:4663"
      && v2[9] === "0xabcdef0000000000000000000000000000000001" && v1.length === 8, v2.join("|"));
    const sol = tradeLine({ ...r, chain: "solana", token: "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R" }, true).split("|");
    check("a Solana line names its mint under solana mainnet", sol[8].startsWith("solana:5eykt") && sol[9] === "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R");
    const none = tradeLine({ ...r, chain: null, token: null }, true).split("|");
    check("no recorded token: the two fields stay empty", none.length === 10 && none[8] === "" && none[9] === "");
    // 12-17: BNB and Arbitrum trades recorded "bsc" or no chain (bsc:DGAI) and came out blank; ERC-8547 validators read the
    // receipt on the line's eip155 chain
    const bsc = tradeLine({ ...r, symbol: "bsc:DGAI", chain: "bsc" }, true).split("|"), arb = tradeLine({ ...r, symbol: "arbitrum:RAIN", chain: null, token: null }, true).split("|");
    const ely = tradeLine({ ...r, symbol: "HYPE", chain: "elysium", token: null }, true).split("|");
    check("a BNB trade names eip155:56, an Arbitrum one with no recorded chain eip155:42161 (from its symbol), an unknown chain stays blank",
      bsc[8] === "eip155:56" && bsc[9] === "0xabcdef0000000000000000000000000000000001" && arb[8] === "eip155:42161" && arb[9] === "" && ely[8] === "", JSON.stringify([bsc[8], arb[8], ely[8]]));
  }

  const list = (await get("/api/agents/fly/2/quantum"))!.body;
  check("a fly's days list", list.days.length === 2 && list.days.every((x: any) => x.anchored) && list.public_key === hex(flyKeys(SECRET, 2).publicKey),
    JSON.stringify(list.days));
  check("no trades that day: 404", (await get(`/api/agents/fly/1/attest?day=${dayText(day + 1)}`))!.status === 404);
  check("a bad day: 400", (await get("/api/agents/fly/1/attest?day=yesterday"))!.status === 400);
  check("other paths aren't taken", (await get("/api/agents/fly/1/ratings")) === null);

  check("an unknown fly: 404, no key made", (await get("/api/agents/fly/777777/quantum"))!.status === 404);

  // a post that landed while its record didn't: taken from the chain, not sent again (review 2026-12-05)
  await pg.run("update mine.quantum_anchors set tx = null, posted_at = null where day = ?", day);
  const root0 = (await pg.one<{ root: string }>("select root from mine.quantum_anchors where day = ?", day))!.root;
  const sent: string[] = [];
  const q2 = createQuantum({ pg, send, secret: SECRET, fromDay: day, now: () => now, anchor: { contract: "0xf8",
    send: async (_to, data) => { sent.push(data); return `0x${"7".repeat(64)}`; },
    onChain: async (dd) => (dd === day ? { root: root0, tx: `0x${"5".repeat(64)}` } : null) } });
  await q2.tick();
  const fixed = await pg.one<{ tx: string }>("select tx from mine.quantum_anchors where day = ?", day);
  check("an already-posted day is marked from the chain, nothing re-sent", sent.length === 0 && fixed!.tx === `0x${"5".repeat(64)}`, JSON.stringify({ sent, fixed }));

  // RecoveryStarted -> a bell notice to the owner, once
  const OWNER = "0x00000000000000000000000000000000000000c1";
  const recAt = Math.floor(now / 1000) + 30 * 86_400;
  const recLog = { blockNumber: "0x10", transactionHash: `0x${"3".repeat(64)}`, logIndex: "0x0",
    topics: [RECOVERY_STARTED, `0x${OWNER.slice(2).padStart(64, "0")}`], data: `0x${recAt.toString(16).padStart(64, "0")}${"0".repeat(64)}` };
  const q3 = createQuantum({ pg, send, secret: SECRET, fromDay: day, now: () => now,
    recoveries: { vault: "0xqv", fromBlock: 0, head: async () => 100, logs: async (from, to) => (16 >= from && 16 <= to ? [recLog as any] : []) } });
  await q3.tick();
  await q3.tick();
  const notes = await pg.all<{ text: string; href: string }>("select text, href from mine.notices where wallet = ?", OWNER);
  check("a recovery start puts one notice in the owner's bell", notes.length === 1 && /recovery/i.test(notes[0].text) && notes[0].href === "/traderflies/quantum",
    JSON.stringify(notes));

  // an alert failure doesn't stop the day logs; a refused range is split
  await pg.run("delete from mine.vault_public where key = 'qvault:recovery_cursor'");
  let asked: [number, number][] = [];
  const q4 = createQuantum({ pg, send, secret: SECRET, fromDay: day, now: () => now + 2 * DAY,
    anchor: { contract: "0xf8", send: async () => `0x${"8".repeat(64)}` },
    recoveries: { vault: "0xqv", fromBlock: 0, head: async () => 3_000_000, logs: async (from, to) => {
      asked.push([from, to]);
      if (to - from >= 1_000_000) throw new Error("range too large");
      return [];
    } } });
  await q4.tick();
  const days4 = await pg.all<{ day: number }>("select day from mine.quantum_anchors order by day");
  check("a refused log range is split into smaller ones", asked.some(([f, t]) => t - f < 1_000_000) && asked[asked.length - 1][1] >= 2_999_990, JSON.stringify(asked.slice(-2)));
  check("the day logs ran alongside", days4.length >= 3, JSON.stringify(days4));
  const q5 = createQuantum({ pg, send, secret: SECRET, fromDay: day, now: () => now + 3 * DAY,
    recoveries: { vault: "0xqv", fromBlock: 0, head: async () => { throw new Error("rpc down"); }, logs: async () => [] } });
  await q5.tick();
  check("alerts failing: the day logs still go on", (await pg.all("select day from mine.quantum_anchors")).length > days4.length);

  // a day whose on-chain root differs is set aside with a note, and doesn't block later days
  await pg.run("update mine.quantum_anchors set posted_at = null, tx = null, note = null where day = ?", day + 1);
  const q6 = createQuantum({ pg, send, secret: SECRET, fromDay: day, now: () => now + 3 * DAY, anchor: { contract: "0xf8",
    send: async () => `0x${"6".repeat(64)}`, onChain: async (dd) => (dd === day + 1 ? { root: `0x${"ab".repeat(32)}`, tx: null } : null) } });
  await q6.tick();
  const set = await pg.one<{ note: string | null; posted_at: Date | null }>("select note, posted_at from mine.quantum_anchors where day = ?", day + 1);
  check("a different root on chain: set aside with a note, never retried", !!set?.note && set.note.startsWith("on chain:") && set.posted_at === null, JSON.stringify(set));
  const waitingLeft = await pg.all("select day from mine.quantum_anchors where posted_at is null and note is null");
  check("and later days still got posted", waitingLeft.length === 0, JSON.stringify(waitingLeft));

  // version 2 from MSG_V2_FROM: a fly's message signs its wallet set (ERC-8547, 2026-12-08); earlier days stay version 1
  {
    const v2day = day + 10;
    await pg.run(`insert into mine.vault_trades (at, vault, book, tag, mode, symbol, side, qty, usd, price, tx_hash, status)
      values (?, ?, 'vault:x', 'brain', 'live', 'NVDA', 'buy', 1, 7, 7, ?, 'filled')`, new Date(v2day * DAY + 3_600_000).toISOString(), W1.toLowerCase(), `0x${"2".repeat(64)}`);
    const q8 = createQuantum({ pg, send, secret: SECRET, fromDay: day, now: () => (v2day + 2) * DAY + 3 * 3_600_000, msgV2FromDay: v2day,
      anchor: { contract: "0xf8", send: async () => `0x${"5".repeat(64)}` } });
    await q8.tick();
    const g = async (path: string) => { await q8.route({ method: "GET" } as any, {} as any, new URL("https://x" + path)); return out; };
    const a8 = (await g(`/api/agents/fly/1/attest?day=${dayText(v2day)}`)).body;
    const m8 = JSON.parse(a8.message);
    check("from MSG_V2_FROM a fly signs version 2 with its wallet", m8.v === 2 && JSON.stringify(a8.signed_wallets) === JSON.stringify([W1.toLowerCase()])
      && m8.wallets === walletSetHash([W1]) && a8.message === message(1, v2day, 1, a8.root, [W1.toLowerCase()]), JSON.stringify({ m8, sw: a8.signed_wallets }));
    check("and the shared checker passes it", (await checkBundle({ fly: 1, day: a8.day, public_key: a8.public_key, trades: a8.trades, root: a8.root,
      message: a8.message, signature: a8.signature, signed_wallets: a8.signed_wallets }, null)).ok);
    const old = (await g(`/api/agents/fly/1/attest?day=${dayText(day)}`)).body;
    check("days before it keep version 1 and no set", JSON.parse(old.message).v === 1 && old.signed_wallets === undefined);
  }

  // version 4 from IDENTITY_FROM (review 12-12): a fly with an ERC-8004 agent signs chain, registry and agent too
  {
    const idday = day + 13;   // past every day the earlier runs sealed
    await pg.run(`insert into mine.vault_trades (at, vault, book, tag, mode, symbol, side, qty, usd, price, tx_hash, status)
      values (?, ?, 'vault:x', 'brain', 'live', 'NVDA', 'buy', 1, 7, 7, ?, 'filled')`, new Date(idday * DAY + 3_600_000).toISOString(), W1.toLowerCase(), `0x${"3".repeat(64)}`);
    const q9 = createQuantum({ pg, send, secret: SECRET, fromDay: day, now: () => (idday + 2) * DAY + 3 * 3_600_000, msgV2FromDay: day + 10,
      identityFromDay: idday, flyAgents: new Map([[1, 20801]]), anchor: { contract: "0xf8", send: async () => `0x${"5".repeat(64)}` } });
    await q9.tick();
    const g = async (path: string) => { await q9.route({ method: "GET" } as any, {} as any, new URL("https://x" + path)); return out; };
    const a9 = (await g(`/api/agents/fly/1/attest?day=${dayText(idday)}`)).body;
    const m9 = JSON.parse(a9.message);
    check("from IDENTITY_FROM a fly signs version 4: chain, registry and its agent id, with its wallet set",
      m9.v === 4 && m9.fly === 1 && m9.chain === 4663 && m9.registry === "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432" && m9.agent === 20801
      && a9.fly_agent === 20801 && a9.message === message(1, idday, 1, a9.root, [W1.toLowerCase()], 20801), JSON.stringify(m9));
    const bundle = { fly: 1, fly_agent: 20801, day: a9.day, public_key: a9.public_key, trades: a9.trades, root: a9.root, message: a9.message,
      signature: a9.signature, signed_wallets: a9.signed_wallets };
    check("and the shared checker passes it", (await checkBundle(bundle, null)).ok);
    check("a bundle naming another agent is refused", !(await checkBundle({ ...bundle, fly_agent: 20844 }, null)).ok);
    check("one dropping fly_agent is refused", !(await checkBundle({ ...bundle, fly_agent: undefined }, null)).ok);
    const v2 = (await g(`/api/agents/fly/1/attest?day=${dayText(day + 10)}`)).body;
    check("days before it stay version 2, with no fly_agent", JSON.parse(v2.message).v === 2 && v2.fly_agent === undefined);
    check("a version 2 bundle carrying fly_agent is refused", !(await checkBundle({ fly: 1, fly_agent: 20801, day: v2.day, public_key: v2.public_key,
      trades: v2.trades, root: v2.root, message: v2.message, signature: v2.signature, signed_wallets: v2.signed_wallets }, null)).ok);
  }

  // 2026-12-17: an NFT mint's prep transactions (its USDG -> ETH swap and approval, in reason.prep_txs) each get a line,
  // also when the mint itself failed, so the log names every transaction the wallet sent; amounts stay on the mint's line
  {
    const mday = day + 16;
    const t = (h: number) => new Date(mday * DAY + h * 3_600_000).toISOString();
    await pg.run(`insert into mine.vault_trades (at, vault, book, tag, mode, symbol, side, qty, usd, price, tx_hash, status)
      values (?, ?, 'vault:x', 'brain', 'live', 'NVDA', 'buy', 1, 7, 7, ?, 'filled')`, t(1), W1.toLowerCase(), `0x${"7".repeat(64)}`);
    await pg.run(`insert into mine.vault_trades (at, vault, book, tag, mode, symbol, side, qty, usd, tx_hash, status, reason)
      values (?, ?, 'vault:x/mint', 'mint', 'live', 'nft:r00st', 'buy', 1, 2.15, ?, 'filled', ?::text::jsonb)`, t(2), W1.toLowerCase(), `0x${"e".repeat(64)}`,
      JSON.stringify({ why: "mint", prep_txs: [`0x${"a".repeat(64)}`, `0x${"b".repeat(64)}`] }));
    await pg.run(`insert into mine.vault_trades (at, vault, book, tag, mode, symbol, side, status, reason)
      values (?, ?, 'vault:x/mint', 'mint', 'live', 'nft:gone', 'buy', 'refused', ?::text::jsonb)`, t(3), W1.toLowerCase(),
      JSON.stringify({ why: "mint failed: sold out", prep_txs: [`0x${"c".repeat(64)}`, "not-a-hash"] }));
    const q10 = createQuantum({ pg, send, secret: SECRET, fromDay: day, now: () => (mday + 2) * DAY + 3 * 3_600_000, msgV2FromDay: day + 10,
      lineV2FromDay: day + 10, anchor: { contract: "0xf8", send: async () => `0x${"5".repeat(64)}` } });
    await q10.tick();
    const g = async (path: string) => { await q10.route({ method: "GET" } as any, {} as any, new URL("https://x" + path)); return out; };
    const a10 = (await g(`/api/agents/fly/1/attest?day=${dayText(mday)}`)).body;
    const txs = a10.trades.map((l: string) => l.split("|")[6]);
    check("a mint's swap, its approval and a failed mint's swap each get a line; the mint keeps its own; amounts only on the mint",
      a10.trades.length === 5 && JSON.stringify(txs) === JSON.stringify([`0x${"7".repeat(64)}`, `0x${"e".repeat(64)}`, `0x${"a".repeat(64)}`, `0x${"b".repeat(64)}`, `0x${"c".repeat(64)}`])
      && a10.trades.filter((l: string) => l.split("|")[2] === "mint-prep").every((l: string) => { const f = l.split("|"); return f[3] === "" && f[4] === "" && f[8] === "eip155:4663"; })
      && a10.trades.every(lineOk), JSON.stringify(a10.trades));
    check("and the shared checker passes the day", (await checkBundle({ fly: 1, day: a10.day, public_key: a10.public_key, trades: a10.trades, root: a10.root,
      message: a10.message, signature: a10.signature, signed_wallets: a10.signed_wallets }, null)).ok);
  }

  // the vault's waiting signatures: only the signed-in owner, and only GENUINE calls for the vault's current key
  const ME = "0x00000000000000000000000000000000000000d1", QVA = "0x00000000000000000000000000000000000000f7";
  const SEED = keccak_256(utf8("test quantum seed"));
  const chainStart = (i: bigint, j: number) => { const b = new Uint8Array(41); b.set(SEED); new DataView(b.buffer).setBigUint64(32, i); b[40] = j; return keccak_256(b); };
  const walkC = (ctx: string, j: number, x: Uint8Array, from: number, to: number) => {
    const b = new Uint8Array(66); b.set(bytes(ctx)); b[32] = j;
    for (let st = from; st < to; st++) { b[33] = st; b.set(x, 34); x = keccak_256(b); }
    return x;
  };
  const keyOf = (i: bigint) => { const ctx = keyContext(4663, QVA, ME, i); const e = new Uint8Array(67 * 32);
    for (let j = 0; j < 67; j++) e.set(walkC(ctx, j, chainStart(i, j), 0, 15), j * 32); return hex(keccak_256(e)); };
  const signW = (i: bigint, digest: string) => { const ctx = keyContext(4663, QVA, ME, i);
    return digits(digest).map((dg, j) => hex(walkC(ctx, j, chainStart(i, j), 0, dg))); };
  const IDX = 3n, KEY = keyOf(IDX), NEXT = keyOf(IDX + 1n);
  let readFails = false;
  const vault = { address: QVA, chainId: 4663, account: async (o: string) => { if (readFails) throw new Error("rpc"); return o === ME ? { key: KEY, index: IDX } : { key: `0x${"0".repeat(64)}`, index: 0n }; } };
  const wArgs = (amt: bigint, to = "0x00000000000000000000000000000000000000bb") => {
    const tokens = ["0x00000000000000000000000000000000000000aa"], amounts = [amt], dl = 9_999_999_999n;
    const digest = withdrawDigest({ chainId: 4663, vault: QVA, owner: ME, index: IDX, key: KEY, tokens, amounts, to, deadline: dl, nextKey: NEXT });
    return [tokens, [{ $b: String(amt) }], to, { $b: String(dl) }, signW(IDX, digest), NEXT];
  };
  let who: string | null = null;
  let body: any = null;
  const q7 = createQuantum({ pg, send, secret: null, vault, session: async () => (who ? { wallet: who } : null), readJson: async () => body });
  const call = async (method: string, path: string, b?: unknown) => {
    body = b ?? null;
    const handled = await q7.route({ method } as any, {} as any, new URL("https://x" + path));
    return handled ? out : null;
  };
  check("not signed in: 401", (await call("GET", "/api/qvault/pending"))!.status === 401);
  who = ME;
  const rec = { index: "3", key: KEY, fn: "withdraw", args: wArgs(5n) };
  check("a genuine signed call for the current key is kept", (await call("POST", "/api/qvault/pending", rec))!.status === 200, JSON.stringify(out.body));
  check("the same call again: fine, one row", (await call("POST", "/api/qvault/pending", rec))!.status === 200);
  const forgedRec = { ...rec, args: [...rec.args] }; forgedRec.args[1] = [{ $b: "6" }];   // amount changed, signature not
  check("a call whose signature doesn't match: refused", (await call("POST", "/api/qvault/pending", forgedRec))!.status === 400, JSON.stringify(out.body));
  const junk = { index: "999999", key: `0x${"9".repeat(64)}`, fn: "withdraw", args: rec.args };
  check("junk under a made-up index/key: refused (can't flood or hide the real one)", (await call("POST", "/api/qvault/pending", junk))!.status === 400);
  const badSig = { ...rec, args: [...rec.args] }; badSig.args[4] = Array(67).fill(`0x${"1".repeat(64)}`);
  check("random signature bytes: refused", (await call("POST", "/api/qvault/pending", badSig))!.status === 400);
  check("a second genuine call for the same key is kept beside it (the page resends the first)",
    (await call("POST", "/api/qvault/pending", { ...rec, args: wArgs(7n) }))!.status === 200);
  check("a third", (await call("POST", "/api/qvault/pending", { ...rec, args: wArgs(8n) }))!.status === 200);
  check("a fourth for the same key: capped", (await call("POST", "/api/qvault/pending", { ...rec, args: wArgs(9n) }))!.status === 429);
  check("the same call again at the cap: fine (the page re-saves before resending)", (await call("POST", "/api/qvault/pending", rec))!.status === 200);
  const cdig = cancelDigest({ chainId: 4663, vault: QVA, owner: ME, index: IDX, key: KEY, deadline: 123n, nextKey: NEXT });
  const cancelRec = { index: "3", key: KEY, fn: "cancelRecovery", args: [ME, { $b: "123" }, signW(IDX, cdig), NEXT] };
  check("a cancel for someone else: refused", (await call("POST", "/api/qvault/pending",
    { ...cancelRec, args: ["0x00000000000000000000000000000000000000e2", ...cancelRec.args.slice(1)] }))!.status === 400);
  const got = (await call("GET", `/api/qvault/pending?index=3&key=${KEY}`))!.body;
  check("another device reads back this key's calls", got.pending.length === 3 && got.pending.every((p: any) => p.index === "3" && p.key === KEY)
    && JSON.stringify(got.pending[0].args) === JSON.stringify(rec.args), JSON.stringify(got).slice(0, 200));
  who = "0x00000000000000000000000000000000000000e2";
  check("another wallet sees none of it", (await call("GET", "/api/qvault/pending"))!.body.pending.length === 0);
  who = ME;
  check("there is no delete: a stolen sign-in can't erase a record", (await call("POST", "/api/qvault/pending/drop", { index: "3", key: KEY })) === null
    && (await call("GET", `/api/qvault/pending?index=3&key=${KEY}`))!.body.pending.length === 3);
  check("bad input: 400", (await call("POST", "/api/qvault/pending", { index: "x", key: KEY, fn: "withdraw", args: [] }))!.status === 400);
  // intents (12-10): the unsigned call, kept before its on-chain reservation; their own cap, never blocking a signed call
  const intent = (amt: bigint) => { const a = wArgs(amt); a[4] = []; return { ...rec, args: a }; };
  check("an intent (sig = []) for the current key is kept, even with the signed cap full", (await call("POST", "/api/qvault/pending", intent(20n)))!.status === 200, JSON.stringify(out.body));
  const badIntent = intent(21n); badIntent.args[2] = "not an address";
  check("a malformed intent: refused", (await call("POST", "/api/qvault/pending", badIntent))!.status === 400);
  check("an intent under a made-up key: refused", (await call("POST", "/api/qvault/pending", { ...intent(22n), index: "999999", key: `0x${"9".repeat(64)}` }))!.status === 400);
  await call("POST", "/api/qvault/pending", intent(23n)); await call("POST", "/api/qvault/pending", intent(24n));
  check("a fourth intent: capped", (await call("POST", "/api/qvault/pending", intent(25n)))!.status === 429);
  const both = (await call("GET", `/api/qvault/pending?index=3&key=${KEY}`))!.body.pending;
  check("another device reads back the signed calls and the intents", both.length === 6 && both.filter((p: any) => p.args[4].length === 0).length === 3, String(both.length));
  readFails = true;
  check("the vault can't be read: 503, nothing stored", (await call("POST", "/api/qvault/pending", { ...rec, args: wArgs(10n) }))!.status === 503);

  readFails = false;

  // Quantum Accounts (2026-12-09): the same store for an account's signed execute / cancel, checked against the
  // owner's account and ITS current key (key context: the account is both verifier and owner)
  const ACC = "0x00000000000000000000000000000000000000c9";
  const aKeyOf = (i: bigint) => { const ctx = keyContext(4663, ACC, ACC, i); const e = new Uint8Array(67 * 32);
    for (let j = 0; j < 67; j++) e.set(walkC(ctx, j, chainStart(i, j), 0, 15), j * 32); return hex(keccak_256(e)); };
  const aSign = (i: bigint, digest: string) => { const ctx = keyContext(4663, ACC, ACC, i);
    return digits(digest).map((dg, j) => hex(walkC(ctx, j, chainStart(i, j), 0, dg))); };
  const AIDX = 2n, AKEY = aKeyOf(AIDX), ANEXT = aKeyOf(AIDX + 1n);
  const accounts = { chainId: 4663, state: async (o: string) => (o === ME
    ? { account: ACC, exists: true, key: AKEY, index: AIDX } : { account: ACC, exists: false, key: `0x${"0".repeat(64)}`, index: 0n }) };
  const q8 = createQuantum({ pg, send, secret: null, vault, accounts, session: async () => (who ? { wallet: who } : null), readJson: async () => body });
  const call8 = async (b: unknown) => { body = b; await q8.route({ method: "POST" } as any, {} as any, new URL("https://x/api/qvault/pending")); return out; };
  const calls = [{ to: "0x00000000000000000000000000000000000000aa", value: { $b: "0" }, data: `0xa9059cbb${"0".repeat(62)}bb${"0".repeat(63)}5` }];
  const eDig = executeDigest({ chainId: 4663, account: ACC, index: AIDX, key: AKEY, calls: calls.map((c) => ({ ...c, value: 0n })), deadline: 777n, nextKey: ANEXT });
  const exec = { index: "2", key: AKEY, fn: "execute", args: [calls, { $b: "777" }, aSign(AIDX, eDig), ANEXT] };
  who = ME;
  check("account: a genuine signed execute for its current key is kept", (await call8(exec)).status === 200, JSON.stringify(out.body));
  check("account: the execute re-saved as GET returns it (jsonb key order): no second row",
    (await call8({ ...exec, args: [calls.map((c) => ({ to: c.to, data: c.data, value: c.value })), ...exec.args.slice(1)] })).status === 200);
  const changed = { ...exec, args: [[{ ...calls[0], data: calls[0].data.slice(0, -1) + "6" }], ...exec.args.slice(1)] };
  check("account: the calls changed, the signature not: refused", (await call8(changed)).status === 400, JSON.stringify(out.body));
  check("account: signed under the vault's context instead: refused",
    (await call8({ ...exec, args: [calls, { $b: "777" }, signW(AIDX, eDig), ANEXT] })).status === 400);
  const cDig = accountCancelDigest({ chainId: 4663, account: ACC, index: AIDX, key: AKEY, deadline: 55n, nextKey: ANEXT });
  check("account: a genuine cancel is kept", (await call8({ index: "2", key: AKEY, fn: "accountCancel", args: [{ $b: "55" }, aSign(AIDX, cDig), ANEXT] })).status === 200);
  who = "0x00000000000000000000000000000000000000e2";
  check("account: another wallet (no account) can't store it", (await call8(exec)).status === 400);
  who = ME;
  check("account: read back by index and key", (await call("GET", `/api/qvault/pending?index=2&key=${AKEY}`))!.body.pending.length === 2);

  const off = createQuantum({ pg, send, secret: null });
  check("without the secret: off", (await off.route({ method: "GET" } as any, {} as any, new URL("https://x/api/agents/fly/1/quantum"))) && out.status === 503
    && off.publicKey(1) === null);
} finally {
  await PG.stop();
}
console.log(failed ? `\n${failed} FAILED` : "\nall passed");
process.exit(failed ? 1 : 0);
