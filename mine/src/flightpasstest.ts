/**
 * FlightPass end to end on a local chain: anvil + a test token + stand-in pass and market contracts + a real server.
 * - the team's prefund, once per existing pass, locked: played but never withdrawn;
 * - deposits by the owner only; withdrawals only after a deposit, only above the prefund, 99% to send + 1% fee,
 *   cancelled back or marked paid by the operator, or sent by the server's payout wallet (up to FLIGHTPASS_AUTO_MAX;
 *   an empty payout wallet just waits);
 * - a listed pass takes no deposits, withdrawals or setting changes;
 * - settings need the roulette terms, belong to the owner who wrote them and lapse when the pass changes hands;
 * - the autopilot bets from the pass, within its daily cap, and stops for a new owner;
 * - the slots autopilot (2026-09-29): settings checked like roulette's, one spin per gap from the pass, up to its max_day;
 * - the race autopilot (2026-09-29): settings checked the same way, podium or win races on a random lane, up to its max_day;
 * - the Flybook worker's list (its key only, unlisted passes with a Flybook game on);
 * - the mining boost: x1.25 on the points of a wallet-day a pass was held throughout, none on a broken day;
 * - off without FLIGHTPASS.
 * The pass and game tables are in Postgres (PGlite here, src/pgtest.ts), as on Supabase.
 * Plays a few real brain turns on the CPU (a minute or two). Needs Foundry (anvil, forge) on PATH.
 *
 *   npm run test:flightpass
 */
import { execFileSync, spawn } from "node:child_process";
import { rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { fileURLToPath } from "node:url";
import { secp256k1 } from "@noble/curves/secp256k1.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import { startPg } from "./pgtest.ts";
import { checksumAddress, personalMessageHash } from "./wallet.ts";

const RPC = "http://127.0.0.1:8549";
const PORT = 8785;
const BASE = `http://localhost:${PORT}`;
const ADMIN = "test-admin-token";
const WORKER = "test-worker-key";
const DB = join(tmpdir(), `mine-flightpasstest-${process.pid}.db`);
const CONTRACTS = fileURLToPath(new URL("../contracts/", import.meta.url));
const WEI = 10n ** 18n;
let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const hex = (b: Uint8Array) => Buffer.from(b).toString("hex");
const PG = await startPg(5544);

const anvil = spawn("anvil", ["--port", "8549"], { stdio: ["ignore", "pipe", "ignore"] });
const anvilKeys: string[] = await new Promise((resolve, reject) => {
  let out = "";
  anvil.stdout!.on("data", (d) => {
    out += d;
    const keys = [...out.matchAll(/\(\d+\) 0x([0-9a-f]{64})/g)].map((m) => m[1]);
    if (keys.length >= 3 && out.includes("Listening on")) resolve(keys);
  });
  anvil.on("exit", () => reject(new Error("anvil exited")));
});
const [owner, alice, bob] = anvilKeys.slice(0, 3).map((k) => {
  const sk = Uint8Array.from(Buffer.from(k, "hex"));
  const sign = (message: string) => {
    const sig = secp256k1.sign(personalMessageHash(message), sk, { prehash: false, format: "recovered" });
    return `0x${hex(sig.subarray(1))}${(sig[0] + 27).toString(16)}`;
  };
  return { key: `0x${k}`, address: checksumAddress(`0x${hex(keccak_256(secp256k1.getPublicKey(sk, false).subarray(1))).slice(-40)}`), sign };
});

const selector = (sig: string) => hex(keccak_256(new TextEncoder().encode(sig)).subarray(0, 4));
const word = (v: bigint | string | boolean) => (typeof v === "boolean" ? (v ? 1n : 0n).toString(16).padStart(64, "0")
  : typeof v === "string" ? v.replace(/^0x/, "").toLowerCase().padStart(64, "0") : v.toString(16).padStart(64, "0"));
const calldata = (sig: string, ...args: (bigint | string | boolean)[]) => `0x${selector(sig)}${args.map(word).join("")}`;

async function rpc(method: string, params: unknown[]): Promise<any> {
  const res = await (await fetch(RPC, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) })).json();
  if (res.error) throw new Error(res.error.message);
  return res.result;
}
async function sendTx(from: string, to: string, data: string): Promise<string> {
  const hash = await rpc("eth_sendTransaction", [{ from, to, data }]);
  for (let i = 0; i < 50; i++) {
    if (await rpc("eth_getTransactionReceipt", [hash])) return hash;
    await sleep(100);
  }
  throw new Error("no receipt");
}
const deploy = (what: string) => /Deployed to: (0x[0-9a-fA-F]{40})/.exec(execFileSync("forge", ["create", what, "--rpc-url", RPC, "--private-key", owner.key, "--broadcast"],
  { cwd: CONTRACTS, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }))![1];

async function api(path: string, session: string | null, body?: unknown, auth?: string): Promise<{ status: number; json: any }> {
  const res = await fetch(BASE + path, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      "content-type": "application/json",
      ...(session ? { "x-flyai-session": session } : {}),
      ...(auth ? { authorization: `Bearer ${auth}` } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: res.status, json: await res.json().catch(() => null) };
}

let server: ReturnType<typeof spawn> | null = null;
let token = "", pass = "", market = "";
async function startServer(extra: Record<string, string> = {}): Promise<void> {
  server = spawn(process.execPath, ["--disable-warning=ExperimentalWarning", fileURLToPath(new URL("./server.ts", import.meta.url))], {
    env: {
      ...process.env, PORT: String(PORT), MINE_DB: DB, MINE_PG_URL: PG.url, VERIFIERS: "1", CANARY_POOL: "0", CANARY_RATE: "0", AUDITS: "0", OPEN_TARGET: "50",
      ADMIN_TOKEN: ADMIN, TOKEN_ADDRESS: token, CLAIM_CHAIN_ID: "31337", CLAIM_CHAIN_NAME: "anvil", CLAIM_RPC: RPC, CLAIM_EXPLORER: "http://localhost",
      PAY_TO: owner.address, SEED_PAID: "0",
      ROULETTE_ON: "1", ROULETTE_EDGE: "0.05", ROULETTE_MIN_BET: "10", ROULETTE_MAX_BET: "1000", ROULETTE_MAX_DAY: "3000",
      ROULETTE_MAX_PAYOUT: "5000", ROULETTE_HOUSE_STOP: "100000", ROULETTE_MAX_LIVE: "8",
      FLIGHTPASS: pass, PASSMARKET: market, FLIGHTPASS_WORKER_KEY: WORKER, FLIGHTPASS_TICK_SEC: "1", FLIGHTPASS_BET_GAP_MIN: "0",
      FLIGHTPASS_DEPOSITS_SINCE: "2020-01-01T00:00:00Z",
      SLOTS_ON: "1", SLOTS_MIN_BET: "10", SLOTS_MAX_BET: "100", SLOTS_MAX_DAY: "3000", SLOTS_MAX_PAYOUT: "40000", SLOTS_HOUSE_STOP: "100000",
      FLIGHTPASS_SLOTS_GAP_SEC: "1",
      RACE_ON: "1", RACE_EDGE: "0.05", RACE_MIN_BET: "10", RACE_MAX_BET: "1000", RACE_MAX_DAY: "3000", RACE_MAX_PAYOUT: "5000",
      RACE_HOUSE_STOP: "100000", RACE_MAX_LIVE: "8", FLIGHTPASS_RACE_GAP_MIN: "0",
      ...extra,
    },
    stdio: ["ignore", "ignore", "inherit"],
  });
  for (let i = 0; ; i++) {
    try { if ((await fetch(`${BASE}/api/stats`)).ok) break; } catch { /* starting */ }
    if (i > 120) throw new Error("server didn't start");
    await sleep(500);
  }
}
async function stopServer(): Promise<void> {
  if (!server) return;
  const s = server;
  server = null;
  const gone = (s.exitCode !== null || s.signalCode !== null ? Promise.resolve() : new Promise((r) => s.once("exit", r)));
  s.kill("SIGKILL");
  await gone;
}
const dbDo = <T>(fn: (db: DatabaseSync) => T): T => {
  const db = new DatabaseSync(DB);
  try { return fn(db); } finally { db.close(); }
};

try {
  for (let i = 0; ; i++) {
    try { await rpc("eth_chainId", []); break; } catch { if (i > 50) throw new Error("anvil didn't start"); await sleep(200); }
  }
  token = deploy("test/MonthlyClaims.t.sol:TestToken");
  pass = deploy("test/MockFlightPass.sol:MockFlightPass");
  market = deploy("test/MockFlightPass.sol:MockPassMarket");
  for (const w of [alice, bob]) await sendTx(owner.address, token, calldata("mint(address,uint256)", w.address, 100_000n * WEI));
  const setOwner = (id: bigint, who: string) => sendTx(owner.address, pass, calldata("set(uint256,address)", id, who));
  const setListed = (id: bigint, on: boolean) => sendTx(owner.address, market, calldata("set(uint256,bool)", id, on));
  await setOwner(1n, alice.address);
  await setOwner(2n, bob.address);
  await setOwner(3n, alice.address);
  const payIn = (from: string, amount: bigint) => sendTx(from, token, calldata("transfer(address,uint256)", owner.address, amount * WEI));

  for (const suffix of ["", "-wal", "-shm"]) rmSync(DB + suffix, { force: true });
  await startServer();

  // ---- config, sign-in, prefund
  const cfg = (await api("/api/flightpass/config", null)).json;
  check("config carries the withdrawal limits", typeof cfg.withdrawals?.max_day === "string" && typeof cfg.withdrawals?.sent_today === "string");
  check("config: slots among the games, with its limits", cfg.games.includes("slots") && cfg.slots?.on === true && cfg.slots.min_bet === "10"
    && cfg.slots.max_bet === "100" && cfg.slots.max_day === "3000" && cfg.slots.spin_gap_min === 1 / 60, JSON.stringify(cfg.slots));
  check("config: on, fee, boost", cfg.on && cfg.withdraw_fee_bps === 100 && cfg.mining_boost === 1.25 && cfg.contract.toLowerCase() === pass.toLowerCase());
  const signIn = async (signer: typeof alice) => {
    const { json } = await api("/api/session/nonce", null, { address: signer.address });
    return (await api("/api/session", null, { nonce: json.nonce, signature: signer.sign(json.message) })).json.session as string;
  };
  const a = await signIn(alice), b = await signIn(bob);
  check("prefund is admin only", (await api("/api/admin/flightpass/prefund", null, { ids: [1], amount: "500" })).status === 403);
  const pf = await api("/api/admin/flightpass/prefund", null, { ids: [1, 2, 3, 9], amount: "500" }, ADMIN);
  check("prefund: existing passes once, a missing one skipped", pf.status === 200 && pf.json.prefunded === 3 && pf.json.skipped === 1, JSON.stringify(pf.json));
  check("prefund again does nothing", (await api("/api/admin/flightpass/prefund", null, { all: true, amount: "500" }, ADMIN)).json.prefunded === 0);

  const mineA = (await api("/api/flightpass/mine", a)).json;
  check("my passes", mineA.passes.map((p: any) => p.id).join() === "1,3");
  const p1 = mineA.passes[0];
  check("a prefunded pass: all locked, nothing to withdraw", p1.balance === "500" && p1.locked === "500" && p1.withdrawable === "0" && !p1.has_deposited, JSON.stringify(p1).slice(0, 200));
  const pub = (await api("/api/flightpass/2", a)).json;
  check("someone else's pass: balance but no settings", pub.balance === "500" && pub.owner === bob.address && pub.settings === undefined);

  // ---- deposits and withdrawals
  check("no withdrawal before a deposit", (await api("/api/flightpass/1/withdraw", a, { amount: "1" })).status === 403);
  const txA = await payIn(alice.address, 1000n);
  check("only the owner deposits", (await api("/api/flightpass/1/deposit", b, { tx: txA })).status === 403);
  const dep = await api("/api/flightpass/1/deposit", a, { tx: txA });
  check("a deposit, no fee", dep.status === 200 && dep.json.balance === "1500" && dep.json.withdrawable === "1000" && dep.json.has_deposited, JSON.stringify(dep.json).slice(0, 200));
  check("the same transaction twice", (await api("/api/flightpass/1/deposit", a, { tx: txA })).status === 409);
  check("not the prefund", (await api("/api/flightpass/1/withdraw", a, { amount: "1000.5" })).status === 400);
  const wd = await api("/api/flightpass/1/withdraw", a, { amount: "1000" });
  check("a withdrawal: 990 to send, 10 fee, leaves the pass at once", wd.status === 200 && wd.json.balance === "500" && wd.json.withdrawals[0].amount === "990" && wd.json.withdrawals[0].fee === "10", JSON.stringify(wd.json.withdrawals));
  const adm = (await api("/api/admin/flightpass", null, undefined, ADMIN)).json;
  check("the operator sees it", adm.withdrawals.length === 1 && adm.withdrawals[0].send === "990" && adm.withdrawals[0].wallet === alice.address && adm.locked === "1500", JSON.stringify(adm).slice(0, 300));
  const wid = adm.withdrawals[0].id;
  check("cancelled: it all goes back", (await api("/api/admin/flightpass/withdrawal", null, { id: wid, cancel: true }, ADMIN)).status === 200
    && (await api("/api/flightpass/1", a)).json.balance === "1500");
  await api("/api/flightpass/1/withdraw", a, { amount: "100" });
  const w2 = (await api("/api/admin/flightpass", null, undefined, ADMIN)).json.withdrawals[0];
  const sent = await sendTx(owner.address, token, calldata("transfer(address,uint256)", alice.address, 99n * WEI));
  check("paid", (await api("/api/admin/flightpass/withdrawal", null, { id: w2.id, tx: sent }, ADMIN)).json.status === "paid"
    && (await api("/api/flightpass/1", a)).json.balance === "1400"
    && (await api("/api/admin/flightpass/withdrawal", null, { id: w2.id, cancel: true }, ADMIN)).status === 409);

  // ---- listed: everything stops
  await setListed(1n, true);
  const txL = await payIn(alice.address, 10n);
  check("listed: no deposits", (await api("/api/flightpass/1/deposit", a, { tx: txL })).status === 409);
  check("listed: no withdrawals", (await api("/api/flightpass/1/withdraw", a, { amount: "1" })).status === 409);
  check("listed: no setting changes", (await api("/api/flightpass/1/settings", a, { flybook: { missions: true } })).status === 409);
  check("listed: shows it, nothing withdrawable", (await api("/api/flightpass/1", a)).json.listed === true && (await api("/api/flightpass/1", a)).json.withdrawable === "0");
  await setListed(1n, false);
  check("unlisted: the deposit goes through", (await api("/api/flightpass/1/deposit", a, { tx: txL })).json.balance === "1410");

  // ---- from the site balance (manual roulette winnings) onto the pass, at once
  const txS = await payIn(alice.address, 300n);
  check("a site-balance deposit", (await api("/api/balance/deposit", a, { tx: txS })).json.balance === "300");
  check("only the owner moves onto a pass", (await api("/api/flightpass/2/from-balance", a, { amount: "10" })).status === 403);
  check("not more than the site balance", (await api("/api/flightpass/1/from-balance", a, { amount: "300.5" })).status === 400);
  await api("/api/balance/withdraw-request", a, { amount: "100" });
  check("not what a hand-sent withdrawal already asked for", (await api("/api/flightpass/1/from-balance", a, { amount: "250" })).status === 400);
  const mv = await api("/api/flightpass/1/from-balance", a, { amount: "200" });
  check("moved: on the pass at once, withdrawable, no fee", mv.status === 200 && mv.json.balance === "1610" && mv.json.withdrawable === "1110", JSON.stringify(mv.json).slice(0, 200));
  check("and off the site balance", (await api("/api/roulette/me", a)).json.balance === "100");
  await setListed(1n, true);
  check("listed: nothing moves onto it", (await api("/api/flightpass/1/from-balance", a, { amount: "1" })).status === 409);
  await setListed(1n, false);
  // back as it was for the checks below: the 200 leave the pass again (198 to send + 2 fee), cancelled by the operator
  // would put them back on the pass, so they are paid out instead
  await api("/api/flightpass/1/withdraw", a, { amount: "200" });
  const wMv = (await api("/api/admin/flightpass", null, undefined, ADMIN)).json.withdrawals[0];
  await api("/api/admin/flightpass/withdrawal", null, { id: wMv.id, tx: "0x" + "cd".repeat(32) }, ADMIN);

  // ---- settings and the Flybook worker's list
  const roulette = { on: true, stake: "100", flies: 2, max_day: "200" };
  const slots = { on: true, stake: "20", max_day: "60" };
  check("slots need the terms", (await api("/api/flightpass/3/settings", a, { slots })).status === 403);
  check("roulette needs the terms", (await api("/api/flightpass/1/settings", a, { roulette })).status === 403);
  await api("/api/roulette/terms", a, { over18: true, accept: true });
  check("a stake below the smallest bet", (await api("/api/flightpass/1/settings", a, { roulette: { ...roulette, stake: "5" } })).status === 400);
  check("not someone else's pass", (await api("/api/flightpass/2/settings", a, { flybook: { missions: true } })).status === 403);
  check("flybook on for pass 3", (await api("/api/flightpass/3/settings", a, { flybook: { missions: true, duels: true } })).json.settings.flybook.duels === true);
  check("worker list: the key only", (await api("/api/flightpass/autopilot?game=flybook", null, undefined, "wrong")).status === 403);
  let list = (await api("/api/flightpass/autopilot?game=flybook", null, undefined, WORKER)).json.passes;
  check("worker list: pass 3 and its owner", list.length === 1 && list[0].pass === 3 && list[0].owner === alice.address && list[0].settings.missions && !list[0].settings.breed, JSON.stringify(list));
  await setListed(3n, true);
  await api("/api/flightpass/3", a); // a fresh read notices the listing
  list = (await api("/api/flightpass/autopilot?game=flybook", null, undefined, WORKER)).json.passes;
  check("worker list: a listed pass is left out", list.length === 0);
  await setListed(3n, false);
  await api("/api/flightpass/3", a);

  // ---- the slots autopilot: one spin per gap from pass 3 (its 500 prefund), three spins of 20 up to its 60 a day
  check("slots: a stake below the smallest spin", (await api("/api/flightpass/3/settings", a, { slots: { ...slots, stake: "5" } })).status === 400);
  check("slots: a stake above the biggest spin", (await api("/api/flightpass/3/settings", a, { slots: { ...slots, stake: "500" } })).status === 400);
  check("slots: max_day must cover a spin", (await api("/api/flightpass/3/settings", a, { slots: { ...slots, max_day: "10" } })).status === 400);
  check("slots: not a number", (await api("/api/flightpass/3/settings", a, { slots: { ...slots, stake: "lots" } })).status === 400);
  const slotsOn = await api("/api/flightpass/3/settings", a, { slots });
  check("slots on for pass 3, flybook kept", slotsOn.status === 200 && slotsOn.json.settings.slots.on === true && slotsOn.json.settings.slots.stake === "20"
    && slotsOn.json.settings.flybook.duels === true && slotsOn.json.slots_day_cap === "60", JSON.stringify(slotsOn.json.settings));
  let sv: any = null;
  for (let i = 0; i < 60; i++) {
    sv = (await api("/api/flightpass/3", a)).json;
    if (sv.spins.length >= 3) break;
    await sleep(500);
  }
  const slotWins = sv.spins.reduce((t: number, x: any) => t + Number(x.payout), 0);
  check("the autopilot spun three times from the pass", sv.spins.length === 3 && sv.slots_day_spent === "60"
    && sv.spins.every((x: any) => x.stake === "20" && x.payout === String(20 * x.mult) && x.symbols.length === 3), `${sv.spins.length} spins, day ${sv.slots_day_spent}`);
  check("and the books add up", Number(sv.balance) === 500 - 60 + slotWins, `balance ${sv.balance}, won ${slotWins}`);
  await sleep(3000);
  const sc = (await api("/api/flightpass/3", a)).json;
  check("the slots daily cap holds, and the page is told why", sc.spins.length === 3 && sc.slots_status?.state === "day_cap" && sc.slots_status.yours === true
    && sc.slots_status.cap === "60" && sc.slots_status.resets_at > Date.now(), JSON.stringify(sc.slots_status));
  check("pass spins live under the pass, not the owner", (await api("/api/slots/me", a)).json.history.length === 0);
  check("pass 1's slots are off", (await api("/api/flightpass/1", a)).json.slots_status?.state === "off");

  // ---- the autopilot: bets from the pass up to its daily cap
  check("roulette on for pass 1", (await api("/api/flightpass/1/settings", a, { roulette })).json.settings.roulette.on === true);
  let v: any = null;
  for (let i = 0; i < 300; i++) {
    v = (await api("/api/flightpass/1", a)).json;
    if (v.games.length >= 2 && v.games.every((g: any) => g.status !== "live")) break;
    await sleep(1000);
  }
  const won = v.games.filter((g: any) => g.won).length;
  check("the autopilot played two games from the pass", v.games.length === 2 && v.day_bet === "200", `${v.games.length} games, day ${v.day_bet}`);
  check("and the books add up", Number(v.balance) === 1410 - 200 + won * 190, `balance ${v.balance}, won ${won}`);
  await sleep(4000);
  check("the daily cap holds", (await api("/api/flightpass/1", a)).json.games.length === 2);

  // ---- history pages: two rows at a time walk back through everything the pass's newest page shows
  {
    const inline = ((await api("/api/flightpass/1", a)).json.history as any[]).map((h) => h.id);
    const paged: number[] = [];
    let before: number | null = null, pages = 0;
    do {
      const pg: any = (await api(`/api/flightpass/1/history?limit=2${before ? `&before=${before}` : ""}`, a)).json;
      paged.push(...pg.items.map((h: any) => h.id));
      before = pg.next;
      pages++;
    } while (before && pages < 50);
    check("history pages: newest first, no gaps or repeats, the same rows as the pass view",
      JSON.stringify(paged) === JSON.stringify(inline) && paged.every((id, i) => i === 0 || id < paged[i - 1]), `${pages} pages, ${paged.length} rows`);
    check("history pages: a bad cursor is refused", (await api("/api/flightpass/1/history?before=abc", a)).status === 400);
    check("history pages: signed out is refused", (await api("/api/flightpass/1/history", null)).status === 401);
  }
  const capped = (await api("/api/flightpass/1", a)).json;
  check("the page is told why: the pass's own daily cap, and when it plays again", capped.roulette_status?.state === "day_cap"
    && capped.roulette_status.yours === true && capped.roulette_status.cap === "200" && capped.day_cap === "200"
    && capped.roulette_status.resets_at > Date.now(), JSON.stringify(capped.roulette_status));
  check("the player's own roulette balance is untouched", (await api("/api/roulette/me", a)).json.balance === "100");   // what the move above left

  // ---- the race autopilot (2026-09-29): pass 3 enters podium races on a random lane, two of 50 up to its 100 a day
  {
    const rcfg = (await api("/api/flightpass/config", null)).json;
    check("config: the race among the games, with its limits", rcfg.games.includes("race") && JSON.stringify(rcfg.race) === JSON.stringify({
      on: true, min_bet: "10", max_bet: "1000", max_day: "3000", bet_types: ["win", "podium"] }), JSON.stringify(rcfg.race));
    const race = { on: true, stake: "50", bet: "podium", pick: "random", max_day: "100" };
    const off = (await api("/api/flightpass/3", a)).json;
    check("race: off by default", off.race_status?.state === "off" && off.settings.race.on === false && off.races.length === 0 && off.race_day_spent === "0", JSON.stringify(off.race_status));
    check("race: a stake below the smallest bet", (await api("/api/flightpass/3/settings", a, { race: { ...race, stake: "5" } })).status === 400);
    check("race: a stake above the biggest bet", (await api("/api/flightpass/3/settings", a, { race: { ...race, stake: "5000" } })).status === 400);
    check("race: a bet type that doesn't exist", (await api("/api/flightpass/3/settings", a, { race: { ...race, bet: "place" } })).status === 400);
    check("race: the lane is always random", (await api("/api/flightpass/3/settings", a, { race: { ...race, pick: 2 } })).status === 400);
    check("race: max_day must cover a race", (await api("/api/flightpass/3/settings", a, { race: { ...race, max_day: "10" } })).status === 400);
    const before = Number((await api("/api/flightpass/3", a)).json.balance);
    const on = await api("/api/flightpass/3/settings", a, { race });
    check("race on for pass 3, slots and flybook kept", on.status === 200 && JSON.stringify(on.json.settings.race) === JSON.stringify(race)
      && on.json.settings.slots.on === true && on.json.settings.flybook.duels === true && on.json.race_day_cap === "100", JSON.stringify(on.json.settings));
    let rv: any = null;
    for (let i = 0; i < 300; i++) {
      rv = (await api("/api/flightpass/3", a)).json;
      if (rv.races.length >= 2 && rv.races.every((r: any) => r.status !== "live")) break;
      await sleep(1000);
    }
    const raceWins = rv.races.filter((r: any) => r.won).length;
    check("the autopilot entered two podium races from the pass", rv.races.length === 2 && rv.race_day_spent === "100"
      && rv.races.every((r: any) => r.bet === "podium" && r.stake === "50" && r.payout === "95" && Number.isInteger(r.pick) && r.pick >= 0 && r.pick < 6
        && r.status === "done" && r.order.length === 6 && r.won === r.order.slice(0, 3).includes(r.pick)), JSON.stringify(rv.races));
    check("and the books add up", Number(rv.balance) === before - 100 + raceWins * 95, `balance ${rv.balance}, won ${raceWins}`);
    await sleep(3000);
    const rc = (await api("/api/flightpass/3", a)).json;
    check("the race daily cap holds, and the page is told why", rc.races.length === 2 && rc.race_status?.state === "day_cap" && rc.race_status.yours === true
      && rc.race_status.cap === "100" && rc.race_status.resets_at > Date.now(), JSON.stringify(rc.race_status));
    check("pass races live under the pass, not the owner", (await api("/api/race/me", a)).json.history.length === 0);
  }

  // ---- a new owner: the old settings lapse
  await setOwner(1n, bob.address);
  const nb = (await api("/api/flightpass/1", b)).json;
  check("the new owner sees the balance, everything off", nb.owner === bob.address && nb.settings.roulette.on === false && nb.balance === v.balance);
  check("the old owner can't touch it", (await api("/api/flightpass/1/withdraw", a, { amount: "1" })).status === 403);

  // ---- mining: x1.25 on a wallet-day a pass was held throughout
  const today = new Date().toISOString().slice(0, 10);
  const carol = "0x000000000000000000000000000000000000c0Fe", dave = "0x000000000000000000000000000000000000dAvE".replace("dAvE", "dA7E");
  await stopServer();
  dbDo((db) => {
    const miner = db.prepare("insert into miners (id, token_hash, created_at, wallet) values (?, ?, 1, ?)");
    const credit = db.prepare("insert into day_credit (day, miner, units, accepted) values (?, ?, 10, 5)");
    for (const [id, w] of [["m-alice", alice.address], ["m-carol", carol], ["m-dave", dave]] as const) { miner.run(id, id, w); credit.run(today, id); }
  });
  await PG.pg.run("delete from mine.flightpass_days");
  const held = "insert into mine.flightpass_days (pass, day, wallet, broken, samples) values (?, ?, ?, ?, 3)";
  await PG.pg.run(held, 3, today, alice.address, 0);
  await PG.pg.run(held, 7, today, dave, 1); // dave's pass changed hands today
  await startServer({ FLIGHTPASS_SAMPLE_MIN: "600" });
  const wallets = new Map(((await api("/api/month", null)).json.wallets as { wallet: string; points: number }[]).map((r) => [r.wallet, r.points]));
  check("a pass held all day: x1.25", wallets.get(alice.address) === 12.5, `${wallets.get(alice.address)}`);
  check("no pass: x1", wallets.get(carol) === 10, `${wallets.get(carol)}`);
  check("a pass that changed hands that day: x1", wallets.get(dave) === 10, `${wallets.get(dave)}`);

  // ---- the server sends withdrawals itself, up to FLIGHTPASS_AUTO_MAX
  // a fresh hot wallet with gas and no FLYAI yet
  const payerKey = secp256k1.utils.randomSecretKey();
  const payer = checksumAddress(`0x${hex(keccak_256(secp256k1.getPublicKey(payerKey, false).subarray(1))).slice(-40)}`);
  await rpc("anvil_setBalance", [payer, "0xde0b6b3a7640000"]);
  await stopServer();
  await startServer({ FLIGHTPASS_SAMPLE_MIN: "600", FLIGHTPASS_PAYOUT_KEY: `0x${hex(payerKey)}`, FLIGHTPASS_PAY_SEC: "1", FLIGHTPASS_AUTO_MAX: "350" });
  const tokensOf = async (who: string) => BigInt(await rpc("eth_call", [{ to: token, data: calldata("balanceOf(address)", who) }, "latest"]));
  const bobBefore = await tokensOf(bob.address);
  const small = await api("/api/flightpass/1/withdraw", b, { amount: "300" });
  check("a withdrawal asked", small.status === 200, JSON.stringify(small.json).slice(0, 200));
  await sleep(3000);
  const dry = (await api("/api/admin/flightpass", null, undefined, ADMIN)).json;
  check("an empty payout wallet: it just waits, no error", dry.payer.address === payer && dry.payer.waiting_for_funds === true && dry.withdrawals.length === 1
    && dry.withdrawals[0].sending_at === null && dry.withdrawals[0].error === null && (await api("/api/flightpass/1", b)).json.withdraw_request?.amount === "297",
    JSON.stringify(dry).slice(0, 400));
  await sendTx(owner.address, token, calldata("mint(address,uint256)", payer, 1000n * WEI));
  let paid: any = null;
  for (let i = 0; i < 30 && !paid; i++) {
    await sleep(1000);
    paid = (await api("/api/flightpass/1", b)).json.withdrawals.find((w: any) => w.status === "paid" && w.amount === "297");
  }
  check("sent by the server, on chain", !!paid && /^0x[0-9a-f]{64}$/.test(paid.tx) && (await tokensOf(bob.address)) - bobBefore === 297n * WEI, JSON.stringify(paid));
  check("and the request is closed", (await api("/api/flightpass/1", b)).json.withdraw_request === null);
  await api("/api/flightpass/1/withdraw", b, { amount: "400" });
  await sleep(3000);
  const big = (await api("/api/admin/flightpass", null, undefined, ADMIN)).json;
  check("above FLIGHTPASS_AUTO_MAX: waits for the operator", big.withdrawals.length === 1 && big.withdrawals[0].send === "396" && big.withdrawals[0].sending_at === null
    && big.payer.sent_today === "297", JSON.stringify(big).slice(0, 400));
  check("the operator still settles it", (await api("/api/admin/flightpass/withdrawal", null, { id: big.withdrawals[0].id, cancel: true }, ADMIN)).status === 200);

  // ---- off
  await stopServer();
  await startServer({ FLIGHTPASS: "" });
  check("off without FLIGHTPASS", (await api("/api/flightpass/config", null)).json.on === false && (await api("/api/flightpass/mine", a)).status === 503);
} catch (err) {
  console.error(err);
  failed++;
} finally {
  await stopServer();
  anvil.kill();
  await PG.stop();
  for (const suffix of ["", "-wal", "-shm"]) rmSync(DB + suffix, { force: true });
  console.log(failed ? `\n${failed} FAILED` : "\nall passed");
  process.exit(failed ? 1 : 0);
}
