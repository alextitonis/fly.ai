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
import { secp256k1 } from "@noble/curves/secp256k1.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import { ml_dsa65 } from "@noble/post-quantum/ml-dsa.js";
import { createQuantum, rootFromProof } from "./quantum.ts";
import { createValidate, anchorDayData, recoverKey, dayText, type AgentRegistry } from "./validators.ts";
import { anchorDigest, canonicalMessage, checkBundle, dayRoot, merkleRoot, type ReceiptLookup } from "./bundlecheck.ts";
import { startPg } from "./pgtest.ts";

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
const agentDay = (agent: number, day: string, lines: string[], secretKey: Uint8Array) => {
  const root = merkleRoot(lines.map((l) => { const d = utf8(l); const b = new Uint8Array(d.length + 1); b.set(d, 1); return keccak_256(b); }));
  const message = canonicalMessage({ agent, day, trades: lines.length, root });
  return { day, trades: lines, root, message, signature: hex(ml_dsa65.sign(utf8(message), secretKey)) };
};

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
  const day = Math.floor(Date.parse("2026-12-03T00:00:00Z") / DAY);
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
      send: async (_to, data) => { posts.push(data); return `0x${"9".repeat(64)}`; } },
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
  check("a line with a | too many doesn't pass", (await call("/api/validate/agents/501/days", "", agentDay(501, D, [`${lines1[0]}|x`], A1.secretKey))).status === 400);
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
  await v.closeDays();
  const vd = await pg.one<{ agents: number; leaves: any[]; root: string }>("select agents, leaves, root from mine.validated_days where day = ?", day);
  check("the day's tree has fly 1 and the two agents, not fly 2", vd?.agents === 3 && vd.leaves.map((l) => `${l.kind}${l.subject}`).join(",") === "fly1,agent501,agent502", JSON.stringify(vd?.leaves));

  const keyOf = (m: string) => keyAddr(privs[["m1", "m2", "m3", "m4"].indexOf(m)]);
  const r1 = await call("/api/validate/claim", "m1", { key: keyOf("m1") });
  const sj = r1.body.jobs.find((j: any) => j.kind === "sign");
  check("a registered validator gets a sign job", sj?.day === day && sj.agents === 3, JSON.stringify(r1.body).slice(0, 300));
  check("the root recomputes from the messages it is given", dayRoot(sj.messages) === sj.root && sj.root === vd!.root);
  check("a key the wallet doesn't own gets no sign job", !(await call("/api/validate/claim", "m1", { key: keyOf("m2") })).body.jobs.some((j: any) => j.kind === "sign"));
  const digest = anchorDigest(4663, CONTRACT, sj.day, sj.root, sj.agents);
  check("a signature by another key is refused", (await call("/api/validate/sign", "m1", { day, key: keyOf("m1"), signature: signDigest(privs[1], digest) })).status === 400);
  for (const [i, m] of ["m1", "m2"].entries()) await call("/api/validate/sign", m, { day, key: keyOf(m), signature: signDigest(privs[i], digest) });
  check("two signatures: nothing posted", posts.length === 0);
  await call("/api/validate/sign", "m3", { day, key: keyOf("m3"), signature: signDigest(privs[2], digest) });
  check("the third signature anchors the day", posts.length === 1 && posts[0].includes(sj.root.slice(2)), String(posts.length));
  check("signers earn 300", credits.filter((c) => c.units === 300).length === 3);
  check("an anchored day asks for no more signatures", !(await call("/api/validate/claim", "m4", { key: keyOf("m4") })).body.jobs.some((j: any) => j.kind === "sign"));

  // ---- proofs ----
  const p501 = (await call(`/api/validate/agents/501/days/${D}`, "", undefined, "GET")).body;
  check("an agent's day proves into the anchored root", p501.in_day && hex(rootFromProof(bytes(p501.leaf), p501.proof)) === vd!.root && p501.anchor?.tx === `0x${"9".repeat(64)}`
    && p501.validation.status === "valid", JSON.stringify(p501).slice(0, 300));
  const pf1 = (await call(`/api/validate/fly/1/days/${D}`, "", undefined, "GET")).body;
  check("a fly's day proves too", pf1.in_day && hex(rootFromProof(bytes(pf1.leaf), pf1.proof)) === vd!.root);
  const pf2 = (await call(`/api/validate/fly/2/days/${D}`, "", undefined, "GET")).body;
  check("the invalid log is shown, not in the day", pf2.validation.status === "invalid" && !pf2.in_day && pf2.proof === null);
  const view = (await call("/api/validate/agents/502", "", undefined, "GET")).body;
  check("the agent page lists its day", view.days.length === 1 && view.days[0].status === "valid" && view.days[0].anchored_tx && view.days[0].fee_wei === (100n * 10n ** 18n).toString(), JSON.stringify(view.days));
  const st = await v.stats();
  check("stats", st.tasks.valid === 3 && st.tasks.invalid === 1 && st.last_validated_day === D && st.outside_agents === 2 && st.agent_fees_this_month_wei !== "0", JSON.stringify(st));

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
} finally {
  await PG.stop();
}
console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
