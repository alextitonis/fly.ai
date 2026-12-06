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
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import { secp256k1 } from "@noble/curves/secp256k1.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import type { Pg } from "./pg.ts";
import { anchorDigest, checkBundle, messageLeaf, type Bundle, type ReceiptLookup } from "./bundlecheck.ts";
import { merkle } from "./quantum.ts";
import { selector } from "./staking.ts";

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

/** FlyLogRootsV2.anchorDay(uint32 day, bytes32 root, uint32 agents, bytes[] signatures) calldata. */
export function anchorDayData(day: number, root: string, agents: number, sigs: string[]): string {
  const w = (n: number | bigint) => BigInt(n).toString(16).padStart(64, "0");
  const parts = sigs.map((s) => { const b = s.replace(/^0x/, ""); const padded = b + "0".repeat((64 - (b.length % 64)) % 64); return w(b.length / 2) + padded; });
  let off = 32 * sigs.length;
  const offsets = parts.map((p) => { const o = off; off += p.length / 2; return w(o); });
  return selector("anchorDay(uint32,bytes32,uint32,bytes[])") + w(day) + root.replace(/^0x/, "").padStart(64, "0") + w(agents) + w(128)
    + w(sigs.length) + offsets.join("") + parts.join("");
}

export type AnchorChain = {
  contract: string; chainId: number;
  /** the wallet a validator key is registered to, if it currently counts (FlyLogRootsV2.isValidator + walletOf) */
  walletOfValidator(key: string): Promise<string | null>;
  quorum(): Promise<number>;
  /** FlyLogRootsV2.rootOf(day): what the chain already holds (0x00…: nothing) */
  rootOf(day: number): Promise<string>;
  send(to: string, data: string): Promise<string>;
};

/** Reads an outside agent's record on the ERC-8004 Identity Registry and its registration file. */
export type AgentRegistry = {
  owner(agentId: number): Promise<string | null>;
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
  flyBundle(fly: number, day: number): Promise<Bundle | null>;
  lookup: ReceiptLookup | null;
  anchor?: AnchorChain | null;
  registry?: AgentRegistry | null;
  /** the fee per logged agent-day after the free days, in $FLYAI wei, taken from the owner's mine balance (false: too little) */
  fee?: { wei: bigint; freeDays: number; charge(owner: string, wei: bigint, ref: string, month: string): Promise<boolean> } | null;
  /** VALIDATE_ONLY: validating is the only mining job (miners load no connectome) */
  only?: boolean;
  now?: () => number;
  caps?: { wallet: number; ip: number };
  units?: { bundle: number; sign: number };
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
    const r = await d.pg.one<{ trades: string[]; root: string; message: string; signature: string; public_key: string }>(
      "select trades, root, message, signature, public_key from mine.agent_days where agent_id = ? and day = ?", agent, day);
    return r ? { agent, day: dayText(day), public_key: r.public_key, trades: r.trades, root: r.root, message: r.message, signature: r.signature } : null;
  }
  async function bundle(kind: Kind, subject: number, day: number): Promise<Bundle | null> {
    const b = kind === "fly" ? await d.flyBundle(subject, day) : await agentBundle(subject, day);
    if (!b) return null;
    // only what a validator needs (attest also carries the proof and anchor)
    return kind === "fly"
      ? { fly: subject, day: b.day, public_key: b.public_key, trades: b.trades, root: b.root, message: b.message, signature: b.signature }
      : b;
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
    await d.pg.run(`insert into mine.validation_verdicts (task_id, wallet, miner, ok, reason, checked, unverified, ip) values (?, ?, ?, ?, ?, ?, ?, ?)
      on conflict do nothing`, task, wallet, miner, body?.ok === true, String(body?.reason ?? "").slice(0, 200),
      Math.max(0, Math.min(1e6, Number(body?.checked) | 0)), Math.max(0, Math.min(1e6, Number(body?.unverified) | 0)), ip);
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
    const verdicts = await d.pg.all<{ wallet: string; miner: string; ok: boolean; reason: string | null; at: Date }>(
      "select wallet, miner, ok, reason, at from mine.validation_verdicts where task_id = ?", task);
    const chain = (r: string | null) => /failed on chain/.test(r ?? "");
    for (const x of verdicts) {
      const correct = x.ok === v.ok;
      const excused = !correct && (chain(v.reason) || chain(x.reason));
      await d.pg.run("update mine.validation_verdicts set correct = ? where task_id = ? and wallet = ?", excused ? null : correct, task, x.wallet);
      if (!excused) d.credit(x.miner, new Date(x.at).toISOString().slice(0, 10), correct ? units.bundle : 0, correct);
    }
    inflight.delete(task);
  }

  /** Tasks nobody finished within 2 days: the server settles them alone (the verdicts it got are still paid). */
  async function settleStale() {
    const stale = await d.pg.all<{ id: number }>("select id from mine.validation_tasks where status = 'open' and made_at < now() - interval '2 days' limit 50");
    for (const s of stale) await settle(s.id, true);
  }

  // ---- the day: a tree over its valid logs, signed by validators, anchored with a quorum ----

  /** The messages of a day's valid logs, in tree order. */
  async function validMessages(day: number) {
    return d.pg.all<{ kind: Kind; subject: number; message: string }>(`select t.kind, t.subject,
        coalesce(q.message, a.message) as message
      from mine.validation_tasks t
        left join mine.quantum_days q on t.kind = 'fly' and q.fly = t.subject and q.day = t.day
        left join mine.agent_days a on t.kind = 'agent' and a.agent_id = t.subject and a.day = t.day
      where t.day = ? and t.status = 'valid' order by ${KIND_ORDER}`, day);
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
      const msgs = await validMessages(day);
      if (!msgs.length || msgs.some((m) => !m.message)) continue;
      const leaves = msgs.map((m) => ({ kind: m.kind, subject: m.subject, leaf: messageLeaf(m.message) }));
      const root = hex(merkle(leaves.map((l) => bytes(l.leaf))).root);
      made += await d.pg.run("insert into mine.validated_days (day, root, agents, leaves) values (?, ?, ?, ?::text::jsonb) on conflict do nothing",
        day, root, leaves.length, JSON.stringify(leaves));
    }
    return made;
  }

  const readyDays = () => d.pg.all<{ day: number; root: string; agents: number }>(
    "select day, root, agents from mine.validated_days where tx is null and note is null order by day limit 3");

  async function signJob(wallet: string, key: string) {
    if (!d.anchor || !/^0x[0-9a-f]{40}$/.test(key)) return null;
    if ((await d.anchor.walletOfValidator(key).catch(() => null))?.toLowerCase() !== wallet) return null;
    for (const day of await readyDays()) {
      if (await d.pg.one("select 1 from mine.anchor_signatures where day = ? and wallet = ?", day.day, wallet)) continue;
      const messages = (await validMessages(day.day)).map((r) => r.message);
      return { kind: "sign", day: day.day, date: dayText(day.day), root: day.root, agents: day.agents, messages,
        contract: d.anchor.contract, chainId: d.anchor.chainId };
    }
    return null;
  }

  async function sign(req: IncomingMessage, body: any) {
    if (!d.anchor) throw new d.HttpError(503, "anchoring isn't switched on");
    const miner = d.miner(req), wallet = walletOfMiner(miner);
    const day = Number(body?.day), key = String(body?.key ?? "").toLowerCase(), sig = String(body?.signature ?? "");
    const a = (await readyDays()).find((x) => x.day === day);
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
    const tx = await d.anchor.send(d.anchor.contract, anchorDayData(day, a.root, a.agents, counting.map((s) => s.signature)));
    await d.pg.run("update mine.validated_days set tx = ?, posted_at = now() where day = ?", tx, day);
    for (const s of counting) d.credit(s.miner, new Date(s.at).toISOString().slice(0, 10), units.sign, true);
  }

  // ---- outside agents ----

  const agentId = (v: unknown) => {
    const n = Number(v);
    if (!Number.isSafeInteger(n) || n < 0 || n > 2 ** 31 - 1) throw new d.HttpError(400, "agent_id is the agent's ERC-8004 id");
    return n;
  };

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
    const q = file?.quantum;
    const pk = typeof q?.publicKey === "string" ? q.publicKey.toLowerCase() : "";
    if (q?.alg !== "ML-DSA-65" || !/^0x[0-9a-f]+$/.test(pk) || (pk.length - 2) / 2 !== ML_DSA65_PUBLIC)
      throw new d.HttpError(400, 'the agent file needs "quantum": {"alg": "ML-DSA-65", "publicKey": "0x..."} (1952-byte key; the SDK makes it)');
    const freeUntil = new Date(now() + (d.fee?.freeDays ?? 30) * DAY_MS).toISOString();
    await d.pg.run(`insert into mine.outside_agents (agent_id, owner, public_key, uri, free_until) values (?, ?, ?, ?, ?)
      on conflict (agent_id) do update set owner = excluded.owner, public_key = excluded.public_key, uri = excluded.uri, refreshed_at = now()`,
      id, owner, pk, uri.slice(0, 2000), freeUntil);
    return agentView(id);
  }

  async function agentView(id: number) {
    const a = await d.pg.one<{ owner: string; public_key: string; uri: string; registered_at: Date; free_until: Date }>(
      "select owner, public_key, uri, registered_at, free_until from mine.outside_agents where agent_id = ?", id);
    if (!a) throw new d.HttpError(404, "this agent isn't registered here: POST /api/validate/agents {agent_id}");
    const days = await d.pg.all<{ day: number; trades: number; fee_wei: string; status: string | null; tx: string | null }>(`select a.day,
        jsonb_array_length(a.trades) as trades, a.fee_wei, t.status, v.tx
      from mine.agent_days a left join mine.validation_tasks t on t.kind = 'agent' and t.subject = a.agent_id and t.day = a.day
        left join mine.validated_days v on v.day = a.day
      where a.agent_id = ? order by a.day desc limit 60`, id);
    return {
      agent_id: id, owner: a.owner, public_key: a.public_key, uri: a.uri, registered_at: a.registered_at, free_until: a.free_until,
      fee_flyai_per_day: d.fee ? Number(d.fee.wei / 10n ** 15n) / 1000 : 0,
      days: days.map((x) => ({ day: dayText(x.day), trades: x.trades, status: x.status ?? "open", anchored_tx: x.tx, fee_wei: x.fee_wei })),
    };
  }

  /** An outside agent's signed day: checked (signature, message, lines -> root) before it is taken; the fee, then a task. */
  async function submitDay(req: IncomingMessage, id: number, body: any) {
    limit(d.ip(req), 30);
    const a = await d.pg.one<{ owner: string; public_key: string; free_until: Date }>("select owner, public_key, free_until from mine.outside_agents where agent_id = ?", id);
    if (!a) throw new d.HttpError(404, "register the agent first: POST /api/validate/agents {agent_id}");
    const day = dayNum(String(body?.day ?? ""));
    if (day === null) throw new d.HttpError(400, "day is YYYY-MM-DD (UTC)");
    if (day >= todayNum()) throw new d.HttpError(400, "only a finished UTC day can be sent");
    if (day < todayNum() - 1) throw new d.HttpError(400, "too late: a day can be sent until the end of the next UTC day");
    const trades = body?.trades;
    if (!Array.isArray(trades) || trades.length > 5000) throw new d.HttpError(400, "trades: up to 5000 lines");
    const b: Bundle = { agent: id, day: dayText(day), public_key: a.public_key, trades: trades.map(String), root: String(body?.root ?? "").toLowerCase(),
      message: String(body?.message ?? ""), signature: String(body?.signature ?? "").toLowerCase() };
    if (!/^0x[0-9a-f]{64}$/.test(b.root)) throw new d.HttpError(400, "root is 0x + 64 hex");
    const v = await checkBundle(b, null);   // signature, canonical message and root here; the chain is the validators' part
    if (!v.ok) throw new d.HttpError(400, `rejected: ${v.reason}`);
    if (await d.pg.one("select 1 from mine.agent_days where agent_id = ? and day = ?", id, day)) throw new d.HttpError(409, "this day was already sent (a day is sent once)");
    let fee = 0n;
    if (d.fee && d.fee.wei > 0n && now() > new Date(a.free_until).getTime()) {
      fee = d.fee.wei;
      if (!(await d.fee.charge(a.owner, fee, `agentfee:${id}:${day}`, dayText(day).slice(0, 7))))
        throw new d.HttpError(402, `the free month is over: the owner's mine balance needs ${Number(fee / 10n ** 15n) / 1000} $FLYAI per logged day`);
    }
    const leaf = messageLeaf(b.message);
    await d.pg.tx(async (q) => {
      await q.run(`insert into mine.agent_days (agent_id, day, trades, root, message, signature, public_key, leaf, fee_wei)
        values (?, ?, ?::text::jsonb, ?, ?, ?, ?, ?, ?)`, id, day, JSON.stringify(b.trades), b.root, b.message, b.signature, a.public_key, leaf, fee.toString());
      await q.run("insert into mine.validation_tasks (kind, subject, day) values ('agent', ?, ?) on conflict do nothing", id, day);
    });
    return { status: "received", day: b.day, leaf, fee_wei: fee.toString() };
  }

  /** One log's bundle, its validation and its proof into the anchored day root. */
  async function dayView(kind: Kind, id: number, day: number) {
    const b = await cachedBundle(kind, id, day);
    if (!b) throw new d.HttpError(404, "no signed log for that day");
    const t = await d.pg.one<{ id: number; status: string; reason: string | null }>("select id, status, reason from mine.validation_tasks where kind = ? and subject = ? and day = ?", kind, id, day);
    const verdicts = t ? (await d.pg.one<{ n: number; ok: number }>("select count(*)::int as n, count(*) filter (where ok)::int as ok from mine.validation_verdicts where task_id = ?", t.id)) : null;
    const v = await d.pg.one<{ root: string; agents: number; leaves: { kind: Kind; subject: number; leaf: string }[]; tx: string | null; posted_at: Date | null; note: string | null }>(
      "select root, agents, leaves, tx, posted_at, note from mine.validated_days where day = ?", day);
    let proof = null;
    if (v) {
      const i = v.leaves.findIndex((l) => l.kind === kind && l.subject === id);
      if (i >= 0) proof = merkle(v.leaves.map((l) => bytes(l.leaf))).proof(i);
    }
    return {
      ...b, leaf: messageLeaf(b.message),
      validation: { status: t?.status ?? "open", reason: t?.reason ?? null, verdicts: verdicts?.n ?? 0, said_valid: verdicts?.ok ?? 0 },
      day_root: v?.root ?? null, proof, in_day: proof !== null,
      anchor: v?.tx || v?.note === "anchored by another submitter"
        ? { contract: d.anchor?.contract ?? null, chain_id: d.anchor?.chainId ?? null, tx: v.tx, posted_at: v.posted_at, note: v.note } : null,
    };
  }

  async function stats() {
    const [t, w, a, f] = await Promise.all([
      d.pg.one<any>(`select count(*) filter (where status = 'open')::int as open, count(*) filter (where status = 'valid')::int as valid,
        count(*) filter (where status = 'invalid')::int as invalid from mine.validation_tasks`),
      d.pg.one<any>(`select count(distinct wallet)::int as validators_24h, count(*)::int as verdicts_24h,
        count(*) filter (where correct)::int as correct_24h from mine.validation_verdicts where at > now() - interval '1 day'`),
      d.pg.one<any>("select max(day) as day from mine.validated_days where tx is not null or note = 'anchored by another submitter'"),
      d.pg.one<any>(`select (select count(*)::int from mine.outside_agents) as agents,
        (select coalesce(sum(fee_wei::numeric), 0)::text from mine.agent_days where at >= date_trunc('month', now())) as fees_month_wei`),
    ]);
    return { only: !!d.only, tasks: t, last_24h: w, last_validated_day: a?.day != null ? dayText(a.day) : null, per_task: PER_TASK,
      outside_agents: f?.agents ?? 0, agent_fees_this_month_wei: f?.fees_month_wei ?? "0",
      anchor: d.anchor ? { contract: d.anchor.contract, chain_id: d.anchor.chainId } : null };
  }

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    const p = url.pathname;
    if (!p.startsWith("/api/validate/")) return false;
    let m: RegExpExecArray | null;
    if (req.method === "GET") {
      if (p === "/api/validate/stats") { d.send(res, 200, await stats()); return true; }
      if ((m = /^\/api\/validate\/agents\/(\d{1,10})$/.exec(p))) { d.send(res, 200, await agentView(agentId(m[1]))); return true; }
      if ((m = /^\/api\/validate\/(fly|agents)\/(\d{1,10})\/days\/([\d-]{10})$/.exec(p))) {
        limit(`view:${d.ip(req)}`, 600);
        const day = dayNum(m[3]);
        if (day === null) throw new d.HttpError(400, "day is YYYY-MM-DD");
        d.send(res, 200, await dayView(m[1] === "fly" ? "fly" : "agent", agentId(m[2]), day));
        return true;
      }
      return false;
    }
    if (req.method !== "POST") return false;
    const body = await d.readJson(req);
    if (p === "/api/validate/claim") { d.send(res, 200, await claim(req, body)); return true; }
    if (p === "/api/validate/submit") { d.send(res, 200, await submit(req, body)); return true; }
    if (p === "/api/validate/sign") { d.send(res, 200, await sign(req, body)); return true; }
    if (p === "/api/validate/agents") { d.send(res, 200, await registerAgent(req, body)); return true; }
    if ((m = /^\/api\/validate\/agents\/(\d{1,10})\/days$/.exec(p))) { d.send(res, 200, await submitDay(req, agentId(m[1]), body)); return true; }
    return false;
  }

  async function tick() {
    await makeTasks();
    await settleStale();
    await closeDays();
    for (const r of await readyDays()) await tryAnchor(r.day).catch((e) => console.error("validate anchor:", e instanceof Error ? e.message : e));
  }

  let timer: NodeJS.Timeout | null = null;
  return {
    route, tick, makeTasks, settle, closeDays, stats, claim, submit, sign, registerAgent, submitDay, dayView,
    start() {
      if (timer) return;
      const run = () => tick().catch((e) => console.error("validate:", e instanceof Error ? e.message : e));
      setTimeout(run, 45_000);
      timer = setInterval(run, 5 * 60_000);
    },
  };
}
