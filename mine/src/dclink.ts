/**
 * Connect Discord (2026-12-07, the user: "add oauth to connect your account with discord? so also the bot can be giving
 * holder role automatically"): a signed-in wallet links its Discord account through Discord's OAuth 2.0 (code grant,
 * confidential client, scopes identify + guilds.join). The token is used once - who signed in, and to add them to the
 * fly.ai server if they aren't in it yet - and then dropped: only the account (id, username, name, avatar) is kept.
 *
 * Two holder roles (2026-12-07, the user gave both ids): the fly.ai bot (its token, the same one the discord/ bot runs on)
 * gives the linked account
 *   the token role  (DISCORD_TOKEN_ROLE_ID) while the wallet holds DISCORD_HOLDER_MIN $FLYAI (liquid + staked + locked,
 *                   as XP counts it in mine.xp_holders; columns holder / role_given)
 *   the Fly Holder role (DISCORD_FLY_ROLE_ID) while it holds a Trader Fly (columns fly_holder / fly_role_given)
 * and takes each back when the wallet no longer qualifies. Checked at the link and every 10 minutes after. The bot only
 * ever takes back a role it gave itself, so roles given another way (Collab.Land, by hand) are left alone.
 * Like Telegram's group, a linked account that is in the fly.ai server earns 50 XP (src/xp.ts "discord"), and leaving
 * the server takes it back at the next check.
 *
 *   POST /api/discord/start { return_to } -> { url }  the signed-in wallet's Discord sign-in page
 *   GET  /api/discord/callback            <- Discord sends the browser back here; we redirect to return_to with
 *                                            ?discord=linked|denied|expired|taken|failed
 *   GET  /api/discord                     -> { enabled, roles, invite, holder_min, linked: { username, name, avatar, in_server, holder, fly_holder, linked_at } | null }
 *   POST /api/discord/check               -> the same, after checking again now ("I joined the server, check again")
 *   POST /api/discord/unlink              -> { linked: null }  (the roles the bot gave are taken back)
 *
 * One Discord account per wallet and one wallet per account. Env: DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET,
 * DISCORD_REDIRECT_URI (the callback as registered in the Discord developer portal), DISCORD_BOT_TOKEN,
 * DISCORD_GUILD_ID (the fly.ai server), DISCORD_TOKEN_ROLE_ID, DISCORD_FLY_ROLE_ID, DISCORD_HOLDER_MIN (whole $FLYAI),
 * DISCORD_INVITE, SITE_ORIGIN. Tables mine.discord_links, mine.discord_oauth (flybook/supabase/migrations/
 * 20261207120000_mine_discord_links.sql, 20261207130000_mine_discord_fly_role.sql).
 * The bot needs Manage Roles, and its own role above both holder roles in the server's role list.
 */
import { randomBytes } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";
import type { Pg } from "./pg.ts";

const STATE_TTL_MS = 10 * 60_000;
const RECHECK_MS = 10 * 60_000;
// where the browser may be sent back to: the site, its apex, and a local docs server
const RETURN_HOSTS = /^(www\.)?flyaiworld\.com$|^localhost$|^127\.0\.0\.1$/;

type Holds = { token: boolean; fly: boolean };
type LinkRow = { wallet: string; discord_id: string; role_given: boolean; fly_role_given: boolean };
const LINK = "wallet, discord_id, role_given, fly_role_given";

export function createDcLink(d: {
  pg: Pg;
  HttpError: new (status: number, message: string) => Error;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  readJson: (req: IncomingMessage) => Promise<any>;
  sessionWallet: (req: IncomingMessage) => Promise<string>;
  env: Record<string, string | undefined>;
  /** Discord's API root (…/api/v10); tests point it at a fake */
  api?: string;
  now?: () => number;
}) {
  const { pg, HttpError } = d;
  const clientId = d.env.DISCORD_CLIENT_ID ?? "1560341574657769603";
  const secret = d.env.DISCORD_CLIENT_SECRET ?? "";
  const redirectUri = d.env.DISCORD_REDIRECT_URI ?? "https://flyai-mine.fly.dev/api/discord/callback";
  const botToken = d.env.DISCORD_BOT_TOKEN ?? "";
  const guild = (d.env.DISCORD_GUILD_ID ?? "1550787225808019476").split(",")[0].trim();
  const tokenRole = d.env.DISCORD_TOKEN_ROLE_ID ?? d.env.DISCORD_HOLDER_ROLE_ID ?? "1560572851004768336";
  const flyRole = d.env.DISCORD_FLY_ROLE_ID ?? "1572243364735094784";
  const minTokens = Math.max(0, Number(d.env.DISCORD_HOLDER_MIN ?? 10_000) || 0);
  const minWei = (BigInt(Math.floor(minTokens)) * 10n ** 18n).toString();
  const invite = d.env.DISCORD_INVITE ?? "https://discord.gg/2KqfZs4aK8";
  const site = d.env.SITE_ORIGIN ?? "https://www.flyaiworld.com";
  const api = d.api ?? "https://discord.com/api/v10";
  const authorize = d.env.DISCORD_AUTHORIZE_URL ?? "https://discord.com/oauth2/authorize";
  const now = d.now ?? Date.now;
  const enabled = !!(clientId && secret);
  const botOn = !!(botToken && guild);   // the bot reads who's in the server (XP)
  // ... and gives the holder roles: which wallets qualify, and which columns keep the answer and whether the bot gave it
  const ROLES = !botOn ? [] : ([
    { id: tokenRole, holds: (h: Holds) => h.token, held: "holder", given: "role_given" },
    { id: flyRole, holds: (h: Holds) => h.fly, held: "fly_holder", given: "fly_role_given" },
  ] as const).filter((r) => /^\d{5,25}$/.test(r.id));
  const roles = ROLES.length > 0;

  /** A page of ours to come back to; anything else is the site's home. */
  function returnTo(raw: unknown): string {
    try {
      const u = new URL(String(raw ?? ""));
      if ((u.protocol === "https:" || u.hostname === "localhost" || u.hostname === "127.0.0.1") && RETURN_HOSTS.test(u.hostname)) {
        u.searchParams.delete("discord");
        u.hash = "";
        return u.href;
      }
    } catch { /* not a URL */ }
    return `${site}/`;
  }

  function back(to: string, status: string): string {
    const u = new URL(to);
    u.searchParams.set("discord", status);
    return u.href;
  }

  /** Holds enough $FLYAI (liquid + staked + locked) / a Trader Fly, as the XP ticks last saw it. */
  async function holds(wallet: string): Promise<Holds> {
    const r = await pg.one<Holds>(
      "select (liquid + staked + locked >= ?::numeric) as token, (flies > 0) as fly from mine.xp_holders where wallet = ?", minWei, wallet);
    return { token: !!r?.token, fly: !!r?.fly };
  }

  const bot = (path: string, method: string, body?: unknown) => fetch(`${api}${path}`, {
    method, signal: AbortSignal.timeout(10_000),
    headers: { authorization: `Bot ${botToken}`, "x-audit-log-reason": "fly.ai holder (wallet linked on flyaiworld.com)",
      ...(body ? { "content-type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });

  /** Give or take the role. "ok": done; "away": not in the server (or unknown); "busy": Discord said wait / didn't answer. */
  async function setRole(discordId: string, role: string, on: boolean): Promise<"ok" | "away" | "busy"> {
    try {
      const r = await bot(`/guilds/${guild}/members/${discordId}/roles/${role}`, on ? "PUT" : "DELETE");
      if (r.ok) return "ok";
      if (r.status === 404) return "away";
      if (r.status === 429 || r.status >= 500) return "busy";
      console.error(`discord role ${role} ${on ? "give" : "take"} ${discordId}: ${r.status} ${(await r.text().catch(() => "")).slice(0, 200)}`);
      return "busy";
    } catch {
      return "busy";
    }
  }

  /** In the server, with which roles; null: Discord is busy or didn't answer. */
  async function member(discordId: string): Promise<{ in: boolean; roles: string[] } | null> {
    try {
      const r = await bot(`/guilds/${guild}/members/${discordId}`, "GET");
      if (r.status === 404) return { in: false, roles: [] };
      if (!r.ok) return null;
      const m = await r.json().catch(() => null) as { roles?: string[] } | null;
      return m ? { in: true, roles: Array.isArray(m.roles) ? m.roles : [] } : null;
    } catch {
      return null;
    }
  }

  /** Take back every role the bot gave this account (unlink, or the wallet linked another account). */
  async function takeAll(row: LinkRow) {
    for (const r of ROLES) if (row[r.given]) await setRole(row.discord_id, r.id, false);
  }

  /**
   * One link brought up to date: in the server or not (XP), the holder answers, and each role to match. A holder without
   * the role gets it (also when taken by hand: the role follows the wallet); a non-holder loses it only if the bot gave
   * it. false: Discord is busy, stop for now. Without the bot, membership cannot be checked at all: refresh only the
   * holder answers the local tables know, and leave in_server and the role columns exactly as they are, rather than
   * writing in_server = false for a member we simply cannot see.
   */
  async function syncOne(row: LinkRow): Promise<boolean> {
    const h = await holds(row.wallet);
    if (!botOn) {
      await pg.run(`update mine.discord_links set holder = ?, fly_holder = ?, checked_at_ms = ? where wallet = ?`,
        h.token, h.fly, now(), row.wallet);
      return true;
    }
    let inServer = false;
    const given = { role_given: row.role_given, fly_role_given: row.fly_role_given };
    const m = await member(row.discord_id);
    if (!m) return false;
    inServer = m.in;
    for (const r of ROLES) {
      const has = m.in && m.roles.includes(r.id), want = r.holds(h);
      if (!m.in) given[r.given] = false;
      else if (want && !has) {
        const res = await setRole(row.discord_id, r.id, true);
        if (res === "busy") return false;
        given[r.given] = res === "ok";
      } else if (!want && has && given[r.given]) {
        if ((await setRole(row.discord_id, r.id, false)) === "busy") return false;
        given[r.given] = false;
      } else if (!has) given[r.given] = false;
    }
    await pg.run(`update mine.discord_links set in_server = ?, holder = ?, fly_holder = ?, role_given = ?, fly_role_given = ?,
      checked_at_ms = ? where wallet = ?`, inServer, h.token, h.fly, given.role_given, given.fly_role_given, now(), row.wallet);
    return true;
  }

  async function start(req: IncomingMessage, body: any) {
    const me = (await d.sessionWallet(req)).toLowerCase();
    if (!enabled) throw new HttpError(503, "Connect Discord isn't set up yet");
    const state = randomBytes(24).toString("hex");
    const t = now();
    await pg.run("delete from mine.discord_oauth where created_at_ms < ?", t - STATE_TTL_MS);
    await pg.run("insert into mine.discord_oauth (state, wallet, return_to, created_at_ms) values (?, ?, ?, ?)",
      state, me, returnTo(body?.return_to), t);
    const q = new URLSearchParams({
      response_type: "code", client_id: clientId, redirect_uri: redirectUri, state, prompt: "none",
      scope: botOn ? "identify guilds.join" : "identify",
    });
    return { url: `${authorize}?${q}` };
  }

  /** Discord's redirect back: code -> token -> who signed in -> the link (+ into the server, + the role). Always a redirect to the site. */
  async function callback(url: URL): Promise<string> {
    const state = url.searchParams.get("state") ?? "";
    // used once: taken out before anything else, so a replayed redirect finds nothing
    const row = /^[0-9a-f]{48}$/.test(state)
      ? await pg.one<{ wallet: string; return_to: string; created_at_ms: number }>(
        "delete from mine.discord_oauth where state = ? returning wallet, return_to, created_at_ms", state)
      : undefined;
    if (!row || now() - Number(row.created_at_ms) > STATE_TTL_MS) return back(`${site}/`, "expired");
    const code = url.searchParams.get("code");
    if (!code || url.searchParams.get("error")) return back(row.return_to, "denied");
    try {
      const { user, token } = await whoIs(code);
      const other = await pg.one<{ wallet: string }>("select wallet from mine.discord_links where discord_id = ? and wallet <> ?", user.id, row.wallet);
      if (other) return back(row.return_to, "taken");
      // a wallet re-linking another Discord account: the role the bot gave the old one goes first
      const old = await pg.one<LinkRow>(`select ${LINK} from mine.discord_links where wallet = ?`, row.wallet);
      if (old && old.discord_id !== user.id) await takeAll(old);
      const avatar = user.avatar ? `https://cdn.discordapp.com/avatars/${user.id}/${user.avatar}.png?size=64` : null;
      await pg.run(`insert into mine.discord_links (wallet, discord_id, username, name, avatar, linked_at_ms, checked_at_ms)
        values (?, ?, ?, ?, ?, ?, 0)
        on conflict (wallet) do update set discord_id = excluded.discord_id, username = excluded.username, name = excluded.name,
          avatar = excluded.avatar, linked_at_ms = excluded.linked_at_ms,
          role_given = mine.discord_links.role_given and mine.discord_links.discord_id = excluded.discord_id,
          fly_role_given = mine.discord_links.fly_role_given and mine.discord_links.discord_id = excluded.discord_id`,
        row.wallet, user.id, user.username, user.global_name ?? null, avatar, now());
      if (botOn) {
        // not in the server yet: guilds.join adds them (already in: Discord answers 204 and changes nothing)
        await bot(`/guilds/${guild}/members/${user.id}`, "PUT", { access_token: token }).catch(() => null);
        const link = await pg.one<LinkRow>(`select ${LINK} from mine.discord_links where wallet = ?`, row.wallet);
        if (link) await syncOne(link);
      }
      return back(row.return_to, "linked");
    } catch (err) {
      console.error("discord link:", err instanceof Error ? err.message : err);
      return back(row.return_to, "failed");
    }
  }

  async function whoIs(code: string) {
    const tok = await fetch(`${api}/oauth2/token`, {
      method: "POST", signal: AbortSignal.timeout(10_000),
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ grant_type: "authorization_code", code, redirect_uri: redirectUri, client_id: clientId, client_secret: secret }),
    });
    const t = await tok.json().catch(() => ({})) as any;
    if (!tok.ok || !t.access_token) throw new Error(`token ${tok.status}: ${t.error_description ?? t.error ?? "no token"}`);
    const me = await fetch(`${api}/users/@me`, { headers: { authorization: `Bearer ${t.access_token}` }, signal: AbortSignal.timeout(10_000) });
    const u = await me.json().catch(() => ({})) as any;
    if (!me.ok || !/^\d{5,25}$/.test(String(u?.id ?? "")) || !u?.username) throw new Error(`users/@me ${me.status}`);
    return { user: u as { id: string; username: string; global_name?: string | null; avatar?: string | null }, token: String(t.access_token) };
  }

  async function mine(wallet: string) {
    const row = await pg.one<{ username: string; name: string | null; avatar: string | null; in_server: boolean; holder: boolean; fly_holder: boolean; linked_at_ms: string }>(
      "select username, name, avatar, in_server, holder, fly_holder, linked_at_ms::text from mine.discord_links where wallet = ?", wallet);
    return { enabled, roles, invite, holder_min: minTokens,
      linked: row ? { username: row.username, name: row.name, avatar: row.avatar, in_server: row.in_server, holder: row.holder,
        fly_holder: row.fly_holder, linked_at: Number(row.linked_at_ms) } : null };
  }

  /** The owner's "check again" (e.g. after joining the server): the holder answer and the role, now. */
  async function check(wallet: string) {
    const row = await pg.one<LinkRow>(`select ${LINK} from mine.discord_links where wallet = ?`, wallet);
    if (row) await syncOne(row);
    return mine(wallet);
  }

  async function unlink(wallet: string) {
    const row = await pg.one<LinkRow>(`select ${LINK} from mine.discord_links where wallet = ?`, wallet);
    if (row) await takeAll(row);
    await pg.run("delete from mine.discord_links where wallet = ?", wallet);
    return { linked: null };
  }

  /** Every link checked again every 10 minutes, a few hundred at a time: buying gives the role, selling takes it back. */
  async function recheck(max = 200) {
    if (!botOn) return;
    const due = await pg.all<LinkRow>(`select ${LINK} from mine.discord_links where checked_at_ms < ? order by checked_at_ms limit ?`,
      now() - RECHECK_MS, max);
    for (const r of due) {
      if (!(await syncOne(r))) break;                       // Discord is busy: the rest next time
      await new Promise((ok) => setTimeout(ok, 250));       // well under Discord's per-route limits
    }
  }

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    const p = url.pathname;
    if (req.method === "GET" && p === "/api/discord/callback") {
      res.writeHead(302, { location: await callback(url), "cache-control": "no-store" });
      res.end();
      return true;
    }
    if (p !== "/api/discord" && !p.startsWith("/api/discord/")) return false;
    if (req.method === "POST" && p === "/api/discord/start") return d.send(res, 200, await start(req, await d.readJson(req))), true;
    const wallet = (await d.sessionWallet(req)).toLowerCase();
    if (req.method === "GET" && p === "/api/discord") return d.send(res, 200, await mine(wallet)), true;
    if (req.method === "POST" && p === "/api/discord/check") return d.send(res, 200, await check(wallet)), true;
    if (req.method === "POST" && p === "/api/discord/unlink") return d.send(res, 200, await unlink(wallet)), true;
    return false;
  }

  function startSync(everyMs = 5 * 60_000) {
    if (!botOn) return;
    const run = () => recheck().catch((e) => console.error(`discord: ${e?.message ?? e}`));
    setTimeout(run, 90_000).unref();
    setInterval(run, everyMs).unref();
  }

  return { route, start: startSync, recheck, check, returnTo, holds };
}
