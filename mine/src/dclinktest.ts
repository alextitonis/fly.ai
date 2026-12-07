/**
 * Connect Discord (src/dclink.ts) against a real Postgres and a fake Discord: start, Discord's redirect back, joining the
 * server, the token and Fly Holder roles following the wallet (given, taken back, never taking a role it didn't give), one Discord
 * account per wallet, unlink, used-once states.
 *   npm run test:dclink
 */
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { startPg } from "./pgtest.ts";
import { createDcLink } from "./dclink.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
class HttpError extends Error { status: number; constructor(status: number, message: string) { super(message); this.status = status; } }

const D_PORT = 8821, PORT = 8822, GUILD = "1550787225808019476", TOKEN_ROLE = "999000111", FLY_ROLE = "999000222";
const users = new Map<string, any>();                    // code -> user
const members = new Map<string, Set<string>>();          // in the server: user id -> roles
let roleCalls = 0;
const fakeD = createServer(async (req, res) => {
  const url = new URL(req.url!, "http://d");
  let body = "";
  for await (const c of req) body += c;
  const json = (status: number, j: unknown) => { res.writeHead(status, { "content-type": "application/json" }); res.end(JSON.stringify(j)); };
  if (url.pathname === "/oauth2/token") {
    const f = new URLSearchParams(body);
    const ok = f.get("client_secret") === "sec" && users.has(f.get("code")!);
    return json(ok ? 200 : 400, ok ? { access_token: `tok-${f.get("code")}` } : { error: "invalid_grant" });
  }
  if (url.pathname === "/users/@me") {
    const u = users.get(String(req.headers.authorization).replace("Bearer tok-", ""));
    return json(u ? 200 : 401, u ?? {});
  }
  if (req.headers.authorization !== "Bot bot-token") return json(401, {});
  let m = /^\/guilds\/(\d+)\/members\/(\d+)$/.exec(url.pathname);
  if (m && m[1] === GUILD) {
    if (req.method === "PUT") {                          // guilds.join
      if (!JSON.parse(body).access_token?.startsWith("tok-")) return json(403, {});
      if (members.has(m[2])) { res.writeHead(204); return res.end(); }
      members.set(m[2], new Set());
      return json(201, {});
    }
    const roles = members.get(m[2]);
    return roles ? json(200, { roles: [...roles] }) : json(404, { code: 10007 });
  }
  m = /^\/guilds\/(\d+)\/members\/(\d+)\/roles\/(\d+)$/.exec(url.pathname);
  if (m && m[1] === GUILD) {
    roleCalls++;
    const roles = members.get(m[2]);
    if (!roles) return json(404, { code: 10007 });
    if (req.method === "PUT") roles.add(m[3]); else roles.delete(m[3]);
    res.writeHead(204);
    return res.end();
  }
  json(404, {});
});
await new Promise<void>((ok) => fakeD.listen(D_PORT, ok));

const PG = await startPg(5552);
const send = (res: ServerResponse, status: number, body: unknown) => {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(JSON.stringify(body));
};
const readJson = async (req: IncomingMessage) => { let s = ""; for await (const c of req) s += c; return s ? JSON.parse(s) : {}; };
const sessionWallet = async (req: IncomingMessage) => {
  const w = req.headers["x-test-wallet"];
  if (!w) throw new HttpError(401, "not signed in");
  return String(w);
};
let clock = Date.now();
const dc = createDcLink({
  pg: PG.pg, HttpError, send, readJson, sessionWallet, api: `http://localhost:${D_PORT}`, now: () => clock,
  env: { DISCORD_CLIENT_ID: "cid", DISCORD_CLIENT_SECRET: "sec", DISCORD_REDIRECT_URI: `http://localhost:${PORT}/api/discord/callback`,
    DISCORD_BOT_TOKEN: "bot-token", DISCORD_GUILD_ID: GUILD, DISCORD_TOKEN_ROLE_ID: TOKEN_ROLE, DISCORD_FLY_ROLE_ID: FLY_ROLE, DISCORD_HOLDER_MIN: "10000",
    SITE_ORIGIN: "https://www.flyaiworld.com" },
});
const server = createServer(async (req, res) => {
  try { if (!(await dc.route(req, res, new URL(req.url!, "http://localhost")))) send(res, 404, {}); }
  catch (e: any) { send(res, e.status ?? 500, { error: e.message }); }
});
await new Promise<void>((ok) => server.listen(PORT, ok));

const ALICE = "0x" + "a".repeat(40), BOB = "0x" + "b".repeat(40), CARL = "0x" + "c".repeat(40);
const E18 = 10n ** 18n;
const hold = (w: string, liquid: bigint, flies = 0) => PG.pg.run(`insert into mine.xp_holders (wallet, liquid, flies) values (?, ?::numeric, ?)
  on conflict (wallet) do update set liquid = excluded.liquid, flies = excluded.flies`, w, liquid.toString(), flies);
const api = async (path: string, wallet: string | null, body?: unknown) => {
  const r = await fetch(`http://localhost:${PORT}${path}`, { method: body === undefined ? "GET" : "POST", redirect: "manual",
    headers: { "content-type": "application/json", ...(wallet ? { "x-test-wallet": wallet } : {}) }, body: body === undefined ? undefined : JSON.stringify(body) });
  return { status: r.status, location: r.headers.get("location"), json: await r.json().catch(() => null) };
};
async function link(wallet: string, user: any, code: string, returnTo = "https://www.flyaiworld.com/xp?a=1") {
  const s = await api("/api/discord/start", wallet, { return_to: returnTo });
  const auth = new URL(s.json.url);
  users.set(code, user);
  return { auth, back: (await api(`/api/discord/callback?state=${auth.searchParams.get("state")}&code=${code}`, null)).location! };
}
const hasRole = (id: string, role = TOKEN_ROLE) => !!members.get(id)?.has(role);
const later = async () => { clock += 11 * 60_000; await dc.recheck(); };

try {
  check("start needs a session", (await api("/api/discord/start", null, {})).status === 401);
  await hold(ALICE, 50_000n * E18);
  const a = await link(ALICE, { id: "111111", username: "alice", global_name: "Alice", avatar: "abc" }, "c1");
  check("authorize URL", a.auth.origin === "https://discord.com" && a.auth.searchParams.get("scope") === "identify guilds.join", a.auth.href);
  check("lands back linked", a.back === "https://www.flyaiworld.com/xp?a=1&discord=linked", a.back);
  check("joined the server, got the token role, not the fly one", members.has("111111") && hasRole("111111") && !hasRole("111111", FLY_ROLE));
  const me = (await api("/api/discord", ALICE)).json;
  check("GET shows account, in server, holder", me.enabled && me.roles && me.linked?.username === "alice" && me.linked.in_server && me.linked.holder && !me.linked.fly_holder
    && me.linked.avatar?.includes("/avatars/111111/abc.png"), JSON.stringify(me));
  check("no token kept", !JSON.stringify(await PG.pg.all("select * from mine.discord_links")).includes("tok-"));

  const replay = await api(`/api/discord/callback?state=${a.auth.searchParams.get("state")}&code=c1`, null);
  check("a state works once", replay.location === "https://www.flyaiworld.com/?discord=expired", replay.location ?? "");

  // sells down under the line: the role goes at the next pass
  await hold(ALICE, 5_000n * E18);
  await later();
  check("sold: role taken back", !hasRole("111111") && (await api("/api/discord", ALICE)).json.linked.holder === false);
  // a Trader Fly is enough
  await hold(ALICE, 0n, 1);
  await later();
  check("a Trader Fly gives the Fly Holder role, not the token one", hasRole("111111", FLY_ROLE) && !hasRole("111111"));
  await hold(ALICE, 30_000n * E18, 1);
  await later();
  check("both: both roles", hasRole("111111", FLY_ROLE) && hasRole("111111"));
  await hold(ALICE, 30_000n * E18, 0);
  await later();
  check("fly sold: Fly Holder role taken, token role kept", !hasRole("111111", FLY_ROLE) && hasRole("111111"));
  // the bot is down: a manual check refreshes the holder answers but must not
  // claim the account left the server (membership is unverifiable, not false)
  const dcOff = createDcLink({
    pg: PG.pg, HttpError, send, readJson, sessionWallet, api: `http://localhost:${D_PORT}`, now: () => clock,
    env: { DISCORD_CLIENT_ID: "cid", DISCORD_CLIENT_SECRET: "sec", DISCORD_GUILD_ID: GUILD, DISCORD_TOKEN_ROLE_ID: TOKEN_ROLE, DISCORD_FLY_ROLE_ID: FLY_ROLE, DISCORD_HOLDER_MIN: "10000",
      SITE_ORIGIN: "https://www.flyaiworld.com" },
  });
  await dcOff.check(ALICE);
  const off = (await api("/api/discord", ALICE)).json.linked;
  check("bot off: check again keeps in_server and the role", off.in_server && hasRole("111111") && !hasRole("111111", FLY_ROLE), JSON.stringify(off));
  await hold(ALICE, 0n, 1);
  await later();

  // Bob isn't a holder, but has the role from elsewhere (Collab.Land): the bot never takes it
  members.set("222222", new Set([TOKEN_ROLE, FLY_ROLE]));
  const b = await link(BOB, { id: "222222", username: "bob" }, "c2");
  await later();
  check("roles the bot didn't give stay", b.back.endsWith("discord=linked") && hasRole("222222") && hasRole("222222", FLY_ROLE));

  // Carl links but isn't in the server and the join failed: not in server, no XP; joins later -> picked up
  await hold(CARL, 20_000n * E18);
  const s = await api("/api/discord/start", CARL, {});
  users.set("c3", { id: "333333", username: "carl" });
  const st = new URL(s.json.url).searchParams.get("state");
  const orig = members.set.bind(members);
  (members as any).set = (k: string, v: Set<string>) => k === "333333" ? members : orig(k, v);   // the join is refused
  await api(`/api/discord/callback?state=${st}&code=c3`, null);
  (members as any).set = orig;
  const c0 = (await api("/api/discord", CARL)).json.linked;
  check("not in the server: no XP flag, no role", c0 && !c0.in_server && !hasRole("333333"), JSON.stringify(c0));
  members.set("333333", new Set());
  const c1 = (await api("/api/discord/check", CARL, {})).json.linked;
  check("joined + check again: in server, role given", c1.in_server && hasRole("333333"), JSON.stringify(c1));
  const xpRows = await PG.pg.all<{ wallet: string }>("select wallet from mine.discord_links where in_server order by wallet");
  check("XP rows = linked accounts in the server", xpRows.map((r) => r.wallet).join() === [ALICE, BOB, CARL].join(), JSON.stringify(xpRows));
  members.delete("333333");
  await later();
  check("left the server: XP flag off", (await api("/api/discord", CARL)).json.linked.in_server === false);

  // one Discord account per wallet
  const t = await link(CARL, { id: "111111", username: "alice" }, "c4");
  check("an account on another wallet is taken", t.back.endsWith("discord=taken"), t.back);

  // unlink takes back the role the bot gave
  await api("/api/discord/unlink", ALICE, {});
  check("unlink: row gone, roles taken", (await api("/api/discord", ALICE)).json.linked === null && !hasRole("111111") && !hasRole("111111", FLY_ROLE));
  const denied = await api(`/api/discord/callback?state=${new URL((await api("/api/discord/start", ALICE, {})).json.url).searchParams.get("state")}&error=access_denied`, null);
  check("cancelled on Discord", denied.location === "https://www.flyaiworld.com/?discord=denied", denied.location ?? "");
  check("return_to stays on our site", dc.returnTo("https://evil.example/") === "https://www.flyaiworld.com/"
    && dc.returnTo("http://localhost:8080/xp?discord=linked") === "http://localhost:8080/xp");
  check("role calls stay few", roleCalls <= 11, String(roleCalls));
} finally {
  server.close();
  fakeD.close();
  await PG.stop();
}
console.log(failed ? `${failed} failed` : "all passed");
process.exit(failed ? 1 : 0);
