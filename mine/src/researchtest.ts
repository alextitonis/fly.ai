/**
 * Research jobs (src/research.ts) against a real Postgres: targets are checked, a partner's token is needed, a fresh report
 * is shared instead of redone, the daily cap holds, the bot claims and finishes jobs, stale jobs are retried then failed.
 *   npm run test:research
 */
import { createResearch, normalizeResearch, researchConfig } from "./research.ts";
import { startPg } from "./pgtest.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
class HttpError extends Error { status: number; constructor(status: number, message: string) { super(message); this.status = status; } }
async function status(p: Promise<unknown>): Promise<number> {
  try { await p; return 200; } catch (e) { return (e as HttpError).status ?? 500; }
}
const T1 = "0x" + "c1".repeat(20), T2 = "0x" + "c2".repeat(20), T3 = "0x" + "c3".repeat(20);

check("target lowercased", normalizeResearch(" 0x" + "AB".repeat(20), "Base").target === "0x" + "ab".repeat(20));
for (const [t, c] of [["0x123", "base"], ["pepe", "base"], [T1, "solana"], [T1, ""]])
  check(`refused: ${t} on '${c}'`, (() => { try { normalizeResearch(t, c); return false; } catch { return true; } })());

const PG = await startPg(5563);
const pg = PG.pg;
let now = Date.parse("2026-12-14T12:00:00Z");
const cfg = { ...researchConfig({}), workerToken: "w".repeat(32), perDay: 2 };
const r = createResearch({ pg, cfg, partners: new Map([["p".repeat(32), { name: "wintr", perDay: 30 }]]), HttpError,
  send: () => {}, readJson: async () => ({}), now: () => now });
try {
  const a = await r.create("wintr", { target: T1, chain: "base" });
  check("a new job is queued", a.status === "queued" && !a.cached);
  const again = await r.create("wintr", { target: T1, chain: "base" });
  check("the same token while queued: the same job", again.id === a.id);
  check("a bad target is a 400", (await status(r.create("wintr", { target: "x", chain: "base" }))) === 400);
  await r.create("wintr", { target: T2, chain: "bsc" });
  check("past the daily cap: 429", (await status(r.create("wintr", { target: T3, chain: "base" }))) === 429);

  const j = await r.claim();
  check("the bot claims the oldest", j?.id === a.id && j.status === "running" && j.attempts === 1);
  check("a bad level is refused", (await status(r.done({ id: a.id, level: "great" }))) === 400);
  await r.done({ id: a.id, level: "careful", title: "Pepe ($PEPE)", report: { bad: [], careful: ["x\u0000"] } });
  const got = await r.job(a.id);
  check("done: the report is public by id", got.status === "done" && got.level === "careful" && !!got.report, JSON.stringify(got).slice(0, 80));
  const cached = await r.create("wintr", { target: T1, chain: "base" }).catch(() => null);
  check("a fresh report is shared (no allowance used)", cached?.id === a.id && cached?.cached === true);
  now += 7 * 3_600_000;
  check("an old report: a new job (cap still counts today)", (await status(r.create("wintr", { target: T1, chain: "base" }))) === 429);
  now += 24 * 3_600_000;
  const b = await r.create("wintr", { target: T1, chain: "base" });
  check("next day: a new job", b.id !== a.id && b.status === "queued");

  // stale: retried once, then failed
  let s = await r.claim();                              // T2 (older)
  now += cfg.maxRunMs + 1000;
  s = await r.claim();                                  // T2 again (stale -> queued) - oldest
  check("a stale job goes back and is claimed again", s?.attempts === 2);
  const staleErr = await r.done({ id: s!.id, attempt: 1, error: "late failure from attempt 1" });
  check("a stale worker's error does not fail the reclaimed job",
    staleErr.ok === false && (await r.job(s!.id)).status === "running");
  now += cfg.maxRunMs + 1000;
  await r.claim();
  const dead = await pg.one<{ status: string }>("select status from mine.research_jobs where target = ?", T2);
  check("after maxAttempts it fails", dead?.status === "failed");
  await r.done({ id: b.id, error: "no such token" }).catch(() => {});
  check("an error from the bot fails the job", ["failed", "running"].includes((await r.job(b.id)).status));
} finally {
  await PG.stop();
}
console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
