/**
 * Copy a fly (src/follow.ts) against a real Postgres: free to start and stop, the holder rule, one row per pair, the copied
 * fly in and out of the follower's track option, the terms and the funded-copier count.
 *   npm run test:follow
 */
import type { ServerResponse } from "node:http";
import { COPY_SHARE_PCT, TOP_SHARE_PCT, createFollow } from "./follow.ts";
import { startPg } from "./pgtest.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
class HttpError extends Error { status: number; constructor(status: number, message: string) { super(message); this.status = status; } }
const E18 = 10n ** 18n;
const addr = (n: number) => `0x${n.toString(16).padStart(40, "0")}`;

const PG = await startPg(5557);
try {
  const { pg } = PG;
  const ME = addr(0xa1), OWNER = addr(0xb1), POOR = addr(0xc1);
  const FLY_ME = addr(0x1001), FLY_TARGET = addr(0x1002), FLY_POOR = addr(0x1003);
  const PARTNER_WALLET = addr(0x2001);
  await pg.run(`insert into mine.vault_wallets (id, fly_id, address, enc_key, nonce) values ('fly:1', 1, ?, 'x', 'x'), ('fly:2', 2, ?, 'x', 'x'), ('fly:3', 3, ?, 'x', 'x')`,
    FLY_ME, FLY_TARGET, FLY_POOR);
  await pg.run("insert into mine.vault_ledger (wallet, chain, holder, principal_usd) values (?, 'robinhood', ?, 50), (?, 'robinhood', ?, 10)", FLY_ME, ME, FLY_POOR, POOR);
  await pg.run(`insert into mine.vault_settings (vault, doc, version, updated_by, updated_at_ms) values (?, ?::text::jsonb, 'v', ?, 1)`,
    FLY_ME, JSON.stringify({ starter: "custom", options: [{ id: "core", on: true, share_pct: 30, params: {} }] }), ME);
  await pg.run(`insert into mine.vault_settings (vault, doc, version, updated_by, updated_at_ms) values (?, ?::text::jsonb, 'v', ?, 1)`,
    `p_enjoyoors:${PARTNER_WALLET}`, JSON.stringify({ starter: "partner", options: [{ id: "core", on: true, share_pct: 25, params: {} }] }), ME);
  const held = new Map([[ME, 600_000n * E18], [POOR, 150_000n * E18]]);
  const receipts = new Map<string, any>();
  let session = ME, body: any = null, now = 1_800_000_000_000;
  let out: { status: number; body: any } = { status: 0, body: null };
  const f = createFollow({ pg, HttpError, send: (_r: ServerResponse, status, b) => { out = { status, body: b }; }, readJson: async () => body,
    sessionWallet: async () => session, holdings: async (w) => held.get(w) ?? 0n, starterSettings: async () => ({ starter: "let_it_fly", options: [] }),
    partnerWallet: async (partner, token) => partner === "enjoyoors" && token === 42 ? { wallet: PARTNER_WALLET, vault: `p_enjoyoors:${PARTNER_WALLET}`, owner: ME, holder: null } : null,
    partnerCandidates: async () => [{ partner: "enjoyoors", name: "Enjoyooors", token: 42, wallet: PARTNER_WALLET }],
    receipt: async (tx) => receipts.get(tx) ?? null, ownerOf: async (n) => (n === 2 ? OWNER : n === 1 ? ME : POOR), now: () => now });
  const call = async (method: string, path: string, b?: unknown) => {
    body = b ?? null;
    try { await f.route({ method } as any, {} as any, new URL(`http://x${path}`)); } catch (e) { out = { status: (e as HttpError).status ?? 500, body: { error: (e as Error).message } }; }
    return out;
  };

  let r = await call("GET", "/api/follow/fly/2");
  check("info: copy terms, no followers yet", r.body?.terms?.share_pct === COPY_SHARE_PCT && r.body.terms.top_share_pct === TOP_SHARE_PCT
    && r.body.terms.now_pct === COPY_SHARE_PCT && r.body.followers === 0 && r.body.owner === OWNER, JSON.stringify(r.body));
  r = await call("POST", "/api/follow/fly/2", { follower_fly: 1 });
  check("copying is free: no payment asked", r.status === 200 && r.body.copying === true && r.body.target_fly === 2, JSON.stringify(r.body));
  const row = await pg.one<{ kind: string; ends_at: Date; owner_tx: string | null }>("select kind, ends_at, owner_tx from mine.follow_passes where follower_wallet = ?", FLY_ME);
  check("a copy row with no end and no payment", row?.kind === "copy" && row.owner_tx === null && new Date(row.ends_at).getUTCFullYear() === 2100, JSON.stringify(row));
  const doc = (await pg.one<{ doc: any }>("select doc from mine.vault_settings where vault = ?", FLY_ME))!.doc;
  const tr = doc.options.find((o: any) => o.id === "track");
  check("the copied fly is in the follower's track option, the rest kept", tr?.on && tr.wallets[0].address === FLY_TARGET && doc.options.some((o: any) => o.id === "core"), JSON.stringify(doc));
  r = await call("POST", "/api/follow/fly/2", { follower_fly: 1 });
  const rows = (await pg.one<{ n: number }>("select count(*)::int as n from mine.follow_passes where follower_wallet = ?", FLY_ME))!.n;
  const again = (await pg.one<{ doc: any }>("select doc from mine.vault_settings where vault = ?", FLY_ME))!.doc;
  check("copying twice: one row, tracked once", r.status === 200 && rows === 1 && again.options.find((o: any) => o.id === "track").wallets.length === 1);
  r = await call("GET", "/api/follow/fly/2");
  check("info: 1 follower, 1 funded ($50 in), mine shows", r.body.followers === 1 && r.body.funded_followers === 1 && r.body.mine[0]?.follower_fly === 1, JSON.stringify(r.body));

  r = await call("POST", "/api/follow/fly/2", { follower_partner: "enjoyoors", follower_token: 42 });
  check("a partner NFT can copy", r.status === 200 && r.body.follower_partner === "enjoyoors" && r.body.follower_token === 42, JSON.stringify(r.body));
  const partnerDoc = (await pg.one<{ doc: any }>("select doc from mine.vault_settings where vault = ?", `p_enjoyoors:${PARTNER_WALLET}`))!.doc;
  check("the partner wallet tracks the copied fly and keeps its settings", partnerDoc.options.find((o: any) => o.id === "track")?.wallets[0]?.address === FLY_TARGET && partnerDoc.options.some((o: any) => o.id === "core"), JSON.stringify(partnerDoc));

  r = await call("POST", "/api/follow/fly/2", { follower_fly: 1, stop: true });
  const stopped = (await pg.one<{ doc: any }>("select doc from mine.vault_settings where vault = ?", FLY_ME))!.doc;
  const live = (await pg.one<{ n: number }>("select count(*)::int as n from mine.follow_passes where follower_wallet = ? and ends_at > ?", FLY_ME, new Date(now).toISOString()))!.n;
  check("stop: the row ends and the fly leaves the track list", r.status === 200 && r.body.stopped && live === 0
    && !stopped.options.find((o: any) => o.id === "track").wallets.some((w: any) => w.address === FLY_TARGET), JSON.stringify(stopped));
  now += 1000;
  r = await call("POST", "/api/follow/fly/2", { follower_fly: 1 });
  check("copy again after stopping", r.status === 200 && r.body.copying);

  // a full track list refuses the copy in the same transaction
  const five = [0x3001, 0x3002, 0x3003, 0x3004, 0x3005].map((n) => ({ address: addr(n), chain: "robinhood" }));
  await pg.run(`insert into mine.vault_settings (vault, doc, version, updated_by, updated_at_ms) values (?, ?::text::jsonb, 'v', ?, 1)`,
    FLY_POOR, JSON.stringify({ starter: "custom", options: [{ id: "track", on: true, share_pct: 20, params: {}, wallets: five }] }), POOR);
  session = POOR;
  const before = (await pg.one<{ n: number }>("select count(*)::int as n from mine.follow_passes"))!.n;
  r = await call("POST", "/api/follow/fly/2", { follower_fly: 3 });
  const after = (await pg.one<{ n: number }>("select count(*)::int as n from mine.follow_passes"))!.n;
  check("a full track list: refused, nothing written", r.status === 400 && /already tracks/.test(r.body.error) && after === before, JSON.stringify(r.body));
  session = ME;
  r = await call("POST", "/api/follow/fly/1", { follower_fly: 1 });
  check("a fly can't copy itself", r.status === 400);
  session = OWNER;
  r = await call("POST", "/api/follow/fly/2", { follower_fly: 1 });
  check("not your fly: refused", r.status === 403);
  r = await call("POST", "/api/follow/fly/2", { follower_fly: 1, stop: true });
  check("not your fly: can't stop it either", r.status === 403);
} finally {
  await PG.stop();
}
console.log(failed ? `\n${failed} FAILED` : "\nall passed");
process.exit(failed ? 1 : 0);
