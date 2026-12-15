/**
 * The Fly Desk's NFT mints from the admin panel (2026-12-14, flytrade/desk/deskmint.py, MINT-PLAN.md; the user: "desks
 * can use it too, no? so it'd need also in the ui there too").
 *
 *   GET  /api/admin/deskmint        its settings (desk_config "mint", the defaults under them), what it holds and is
 *                                   minting (desk_state "desk_mint"), its log, and the mint radar's feed
 *   POST /api/admin/deskmint        {mint: {...}} - the settings, checked and written into desk_config (the desk reads
 *                                   them on its next bar)
 *   GET  /api/mints/picks           public (2026-12-15, "with timer and waiting for mint"): fly.ai's picks from the
 *                                   mint radar's feed - live and upcoming public mints, for the fly page's countdown
 *   POST /api/admin/deskmint/sell   {slug, token_id} - one NFT sold into its best offer on the desk's next mint step
 *                                   (desk_state "mint_desk_sell", done once by its id)
 *
 * Admins: BOUNTY_ADMINS wallets signed in as usual, or the ADMIN_TOKEN bearer.
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import { randomUUID } from "node:crypto";
import type { Pg } from "./pg.ts";

const ADDRESS = /^0x[0-9a-fA-F]{40}$/;
const SLUG = /^[a-z0-9][a-z0-9_-]{0,79}$/;
export const DESK_MINT_DEFAULT = { on: false, team: true, budget_usd: 50, max_usd: 10, per_drop: 1, take_x: 2, hold_h: 48, watch: [] as string[] };
const BOUNDS: Record<string, [number, number]> = {
  budget_usd: [5, 1000], max_usd: [1, 200], per_drop: [1, 10], take_x: [1.1, 20], hold_h: [1, 720],
};

/** A watch entry: an OpenSea collection slug, or a link to it. null: not one. */
export type MintPick = {
  slug: string; name: string; chain: string; url: string; image: string | null; price_usd: number; free: boolean;
  start: number | null; end: number | null; minted: number; supply: number; why: string;
};

/** The radar's team picks still to come or minting now, soonest first: what the fly page counts down. */
export function picksOf(feed: any, now: number): { at: number | null; picks: MintPick[] } {
  const items = Array.isArray(feed?.items) ? feed.items : [];
  const picks: MintPick[] = items
    .filter((i: any) => i?.team && i?.stage && !(i.stage.end && i.stage.end <= now) && !(i.supply && i.minted >= i.supply))
    .map((i: any) => ({
      slug: String(i.slug), name: String(i.name ?? i.slug).slice(0, 80), chain: String(i.chain ?? ""),
      url: String(i.url ?? `https://opensea.io/collection/${i.slug}`), image: i.image ? String(i.image) : null,
      price_usd: Number(i.price_usd ?? 0), free: !!i.free, start: i.stage.start ?? null, end: i.stage.end ?? null,
      minted: Number(i.minted ?? 0), supply: Number(i.supply ?? 0), why: String(i.why ?? "").slice(0, 120),
    }))
    .sort((a: MintPick, b: MintPick) => (a.start ?? 0) - (b.start ?? 0));
  return { at: feed?.at ?? null, picks: picks.slice(0, 12) };
}

export function slugOf(v: unknown): string | null {
  let s = String(v ?? "").trim();
  const m = /opensea\.io\/(?:[a-z-]+\/)?collection\/([^/?#\s]+)/i.exec(s);
  if (m) s = m[1];
  s = s.toLowerCase();
  return SLUG.test(s) ? s : null;
}

/** The settings as saved: known keys only, numbers clamped, the watch list cleaned (10 at most). */
export function cleanMint(body: any, cur: Record<string, unknown> = {}): typeof DESK_MINT_DEFAULT {
  const out: any = { ...DESK_MINT_DEFAULT, ...cur };
  if (!body || typeof body !== "object" || Array.isArray(body)) throw new Error("mint must be an object");
  if ("on" in body) out.on = !!body.on;
  if ("team" in body) out.team = !!body.team;
  for (const [k, [lo, hi]] of Object.entries(BOUNDS)) {
    if (!(k in body)) continue;
    const n = Number(body[k]);
    if (!Number.isFinite(n)) throw new Error(`${k} must be a number`);
    out[k] = Math.min(hi, Math.max(lo, k === "per_drop" ? Math.round(n) : n));
  }
  if ("watch" in body) {
    if (!Array.isArray(body.watch)) throw new Error("watch must be a list");
    out.watch = [...new Set(body.watch.map(slugOf).filter((s: string | null): s is string => !!s))].slice(0, 10);
  }
  return out;
}

export function createDeskMint(d: {
  pg: Pg;
  HttpError: new (status: number, message: string) => Error;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  readJson: (req: IncomingMessage) => Promise<any>;
  sessionWallet: (req: IncomingMessage) => Promise<string>;
  isAdminToken: (req: IncomingMessage) => boolean;
  admins: string[];
}) {
  const { pg, HttpError } = d;
  const admins = new Set(d.admins.map((w) => w.trim().toLowerCase()).filter((w) => ADDRESS.test(w)));

  async function adminOnly(req: IncomingMessage): Promise<void> {
    if (d.isAdminToken(req)) return;
    if (admins.size && req.headers["x-flyai-session"]) {
      try { if (admins.has((await d.sessionWallet(req)).toLowerCase())) return; } catch { /* below */ }
    }
    throw new HttpError(403, "admins only");
  }

  const stateOf = async <T>(key: string): Promise<T | undefined> =>
    (await pg.one<{ value: T }>("select value from public.desk_state where key = ?", key))?.value;
  const settingsOf = async () =>
    (await pg.one<{ m: any }>("select settings->'mint' as m from public.desk_config where id = 1"))?.m ?? {};

  async function view() {
    const [saved, st, feed, sells] = await Promise.all([
      settingsOf(), stateOf<any>("desk_mint"), stateOf<any>("mint_feed"), stateOf<any>("mint_desk_sell")]);
    const done = new Set<string>((st?.done ?? []).map(String));
    return {
      settings: { ...DESK_MINT_DEFAULT, ...(saved ?? {}) },
      nfts: st?.nfts ?? [], pending: st?.pending ?? [], log: (st?.log ?? []).slice(-50).reverse(),
      selling: (sells?.reqs ?? []).filter((r: any) => !done.has(String(r.id))),
      feed: { at: feed?.at ?? null, items: (feed?.items ?? []).slice(0, 30) },
    };
  }

  async function save(body: any) {
    let mint;
    try { mint = cleanMint(body?.mint, await settingsOf()); } catch (e) { throw new HttpError(400, (e as Error).message); }
    const n = await pg.run(`update public.desk_config set settings = jsonb_set(coalesce(settings, '{}'::jsonb), '{mint}', ?::text::jsonb),
      updated_at = now() where id = 1`, JSON.stringify(mint));
    if (!n) throw new HttpError(500, "no desk_config row");
    return { settings: mint };
  }

  async function sell(body: any) {
    const slug = slugOf(body?.slug);
    const tokenId = String(body?.token_id ?? "");
    if (!slug || !/^\d{1,80}$/.test(tokenId)) throw new HttpError(400, "slug and token_id are required");
    const st = await stateOf<any>("desk_mint");
    if (!(st?.nfts ?? []).some((n: any) => n.slug === slug && String(n.token_id) === tokenId)) {
      throw new HttpError(404, "the desk doesn't hold that NFT");
    }
    const req = { id: randomUUID(), slug, token_id: tokenId, at: Date.now() / 1000 };
    // appended in one statement (two admins at once both land); the newest 50 kept
    await pg.run(`insert into public.desk_state (key, value, updated_at) values ('mint_desk_sell', jsonb_build_object('reqs', jsonb_build_array(?::text::jsonb)), now())
      on conflict (key) do update set value = jsonb_build_object('reqs', (
        with a as (select coalesce(public.desk_state.value->'reqs', '[]'::jsonb) || jsonb_build_array(?::text::jsonb) as arr)
        select coalesce(jsonb_agg(r order by i), '[]'::jsonb) from a, jsonb_array_elements(a.arr) with ordinality as t(r, i)
        where i > jsonb_array_length(a.arr) - 50)), updated_at = now()`, JSON.stringify(req), JSON.stringify(req));
    return { id: req.id, status: "queued" };
  }

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    const p = url.pathname;
    if (p === "/api/mints/picks" && req.method === "GET") {
      return d.send(res, 200, picksOf(await stateOf<any>("mint_feed"), Date.now() / 1000)), true;
    }
    if (p === "/api/admin/deskmint" && req.method === "GET") {
      await adminOnly(req);
      return d.send(res, 200, await view()), true;
    }
    if (p === "/api/admin/deskmint" && req.method === "POST") {
      await adminOnly(req);
      return d.send(res, 200, await save(await d.readJson(req))), true;
    }
    if (p === "/api/admin/deskmint/sell" && req.method === "POST") {
      await adminOnly(req);
      return d.send(res, 200, await sell(await d.readJson(req))), true;
    }
    return false;
  }

  return { route, view };
}
