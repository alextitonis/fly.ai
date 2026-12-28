/**
 * Research jobs (2026-12-14, the user: bring the Discord bot's !research into Wintr's deep scan): a partner app asks about
 * a token, the Discord bot (it has the research code and keys, and only calls out) claims the job, runs the same facts,
 * rules and X / news / web read as !research without the fly.ai parts, and writes a plain JSON report back. Like Fly Scan's
 * worker loop (src/scan.ts); the jobs are public by id, as scan reports are.
 *
 *   POST /api/research/partner { target, chain }   a partner app (x-scan-partner-token, the same tokens as Fly Scan's
 *                                                   partners), RESEARCH_PARTNER_PER_DAY each a UTC day; a fresh report
 *                                                   (RESEARCH_CACHE_HOURS) of the same token is shared, not redone
 *   GET  /api/research/job/<id>                    status, and the report when done
 *   POST /api/research/worker/claim                the bot takes the oldest queued job (Authorization: Bearer RESEARCH_WORKER_TOKEN)
 *   POST /api/research/worker/done { id, level, title, report } | { id, error }
 *
 * Table: flybook/supabase/migrations/20261214180000_mine_research.sql.
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import { randomBytes, timingSafeEqual } from "node:crypto";
import type { Pg } from "./pg.ts";

export const RESEARCH_CHAINS = ["robinhood", "base", "bsc", "arbitrum", "ethereum"] as const;
const ADDRESS = /^0x[0-9a-f]{40}$/;
const ID = /^[0-9a-z]{12}$/;
const LEVELS = ["red", "careful", "clear", "unknown"];

export type ResearchConfig = {
  workerToken: string | null;
  perDay: number;                // per partner, a UTC day
  cacheMs: number;
  maxRunMs: number;
  maxAttempts: number;
};
export function researchConfig(env: NodeJS.ProcessEnv): ResearchConfig {
  return {
    workerToken: env.RESEARCH_WORKER_TOKEN || null,
    perDay: Number(env.RESEARCH_PARTNER_PER_DAY ?? 20),
    cacheMs: Number(env.RESEARCH_CACHE_HOURS ?? 6) * 3_600_000,
    maxRunMs: Number(env.RESEARCH_MAX_RUN_MIN ?? 6) * 60_000,
    maxAttempts: Number(env.RESEARCH_MAX_ATTEMPTS ?? 2),
  };
}

/** A token as researched: a lowercased 0x address on a chain the bot reads. Throws why not. */
export function normalizeResearch(target: unknown, chain: unknown): { target: string; chain: string } {
  const t = String(target ?? "").trim().toLowerCase();
  if (!ADDRESS.test(t)) throw new Error("not a token contract address");
  const c = String(chain ?? "").trim().toLowerCase();
  if (!(RESEARCH_CHAINS as readonly string[]).includes(c)) throw new Error(`research covers ${RESEARCH_CHAINS.join(", ")}`);
  return { target: t, chain: c };
}

type Job = { id: string; target: string; chain: string; partner: string; status: string; attempts: number; created_at: string;
  started_at: string | null; done_at: string | null; level: string | null; title: string | null; report: unknown; error: string | null };

export function createResearch(d: {
  pg: Pg;
  cfg: ResearchConfig;
  partners: Map<string, { name: string; perDay: number }>;   // Fly Scan's partner tokens (token -> partner)
  HttpError: new (status: number, message: string) => Error;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  readJson: (req: IncomingMessage, limit?: number) => Promise<any>;
  now?: () => number;
}) {
  const { pg, cfg, HttpError } = d;
  const now = d.now ?? Date.now;
  const today = () => new Date(now()).toISOString().slice(0, 10);
  const newId = () => [...randomBytes(12)].map((b) => "0123456789abcdefghijklmnopqrstuvwxyz"[b % 36]).join("");
  const same = (got: string, want: string) => got.length === want.length && timingSafeEqual(Buffer.from(got), Buffer.from(want));
  const bearer = (req: IncomingMessage) => {
    const got = String(req.headers.authorization ?? "").replace(/^Bearer /, "");
    if (!cfg.workerToken || !same(got, cfg.workerToken)) throw new HttpError(401, "not allowed");
  };
  const partnerOf = (req: IncomingMessage) => {
    const got = String(req.headers["x-scan-partner-token"] ?? "");
    const p = got ? [...d.partners].find(([k]) => same(got, k))?.[1] : undefined;
    if (!p) throw new HttpError(401, "unauthorized");
    return p;
  };

  async function create(partner: string, body: any) {
    let n;
    try { n = normalizeResearch(body?.target, body?.chain); } catch (e) { throw new HttpError(400, (e as Error).message); }
    return pg.tx(async (q) => {
      // a fresh report, or one being made right now, is shared
      const have = await q.one<Job>(`select * from mine.research_jobs where target = ? and chain = ?
        and (status in ('queued', 'running') or (status = 'done' and done_at > ?::timestamptz)) order by created_at desc limit 1`,
        n.target, n.chain, new Date(now() - cfg.cacheMs).toISOString());
      if (have) return { id: have.id, status: have.status, cached: have.status === "done" };
      const used = await q.one<{ n: number }>(`select count(*)::int as n from mine.research_jobs where partner = ? and created_at >= ?::date`,
        partner, today());
      if ((used?.n ?? 0) >= cfg.perDay) throw new HttpError(429, "today's research is used up");
      const id = newId();
      await q.run("insert into mine.research_jobs (id, target, chain, partner) values (?, ?, ?, ?)", id, n.target, n.chain, partner);
      return { id, status: "queued", cached: false };
    }, `research:${partner}`, `research:${n.chain}:${n.target}`);
  }

  /** Fail a running job. With `attempt`, only that attempt: a stale worker whose job was reclaimed
   *  must not fail (or finish) the attempt now running in its place. */
  async function fail(id: string, error: string, attempt?: number) {
    return pg.run(`update mine.research_jobs set status = 'failed', error = ?, done_at = ?::timestamptz
      where id = ? and status = 'running'${attempt === undefined ? "" : " and attempts = ?"}`,
      error.slice(0, 300), new Date(now()).toISOString(), id, ...(attempt === undefined ? [] : [attempt]));
  }

  /** The oldest queued job, now running; stale running jobs go back to the queue first (or fail after maxAttempts). */
  async function claim(): Promise<Job | null> {
    const stale = await pg.all<Job>(`select * from mine.research_jobs where status = 'running' and started_at < ?::timestamptz`,
      new Date(now() - cfg.maxRunMs).toISOString());
    for (const j of stale) {
      if (j.attempts >= cfg.maxAttempts) await fail(j.id, "the research didn't finish in time", j.attempts);
      else await pg.run("update mine.research_jobs set status = 'queued' where id = ? and status = 'running'", j.id);
    }
    return pg.tx(async (q) => {
      const j = await q.one<Job>(`select * from mine.research_jobs where status = 'queued' order by created_at limit 1 for update skip locked`);
      if (!j) return null;
      await q.run(`update mine.research_jobs set status = 'running', started_at = ?::timestamptz, attempts = attempts + 1 where id = ?`,
        new Date(now()).toISOString(), j.id);
      return { ...j, status: "running", attempts: j.attempts + 1 };
    }, "research:claim");
  }

  async function done(body: any) {
    const id = String(body?.id ?? "");
    if (!ID.test(id)) throw new HttpError(400, "bad id");
    const attempt = Number.isInteger(body.attempt) ? body.attempt : undefined;
    if (body.error) { return { ok: (await fail(id, String(body.error), attempt)) > 0 }; }
    const level = String(body.level ?? "");
    if (!LEVELS.includes(level)) throw new HttpError(400, "bad level");
    const n = await pg.run(`update mine.research_jobs set status = 'done', level = ?, title = ?, report = ?::text::jsonb,
      done_at = ?::timestamptz, error = null where id = ? and status = 'running'${attempt === undefined ? "" : " and attempts = ?"}`, 
      // (jsonb refuses \u0000, which strangers' posts can carry)
      level, String(body.title ?? "").replace(/\0/g, "").slice(0, 160) || null,
      JSON.stringify(body.report ?? null).replace(/\\u0000/g, ""), new Date(now()).toISOString(), id,
      ...(attempt === undefined ? [] : [attempt]));
    return { ok: n > 0 };
  }

  async function job(id: string) {
    if (!ID.test(id)) throw new HttpError(404, "no such research");
    const j = await pg.one<Job>("select * from mine.research_jobs where id = ?", id);
    if (!j) throw new HttpError(404, "no such research");
    return { id: j.id, target: j.target, chain: j.chain, status: j.status, level: j.level, title: j.title,
      report: j.status === "done" ? j.report : null, error: j.status === "failed" ? j.error : null, done_at: j.done_at };
  }

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    const p = url.pathname;
    if (req.method === "POST" && p === "/api/research/partner") {
      const partner = partnerOf(req);
      d.send(res, 200, await create(partner.name, await d.readJson(req)));
      return true;
    }
    const m = /^\/api\/research\/job\/([0-9a-z]+)$/.exec(p);
    if (req.method === "GET" && m) { d.send(res, 200, await job(m[1]!)); return true; }
    if (req.method === "POST" && p === "/api/research/worker/claim") {
      bearer(req);
      d.send(res, 200, { job: await claim() });
      return true;
    }
    if (req.method === "POST" && p === "/api/research/worker/done") {
      bearer(req);
      d.send(res, 200, await done(await d.readJson(req, 512_000)));
      return true;
    }
    return false;
  }

  return { route, create, claim, done, fail, job };
}
