// npm run test:btcstamps: Bitcoin timestamps of the daily roots (btcstamps.ts) on a real Postgres, with calendars
// and the block check stubbed (ots.ts itself is checked against the OpenTimestamps examples by hand: byte-identical
// round trip, upgrade, block-header check).
import { createHash } from "node:crypto";
import { createBtcStamps, stampFile } from "./btcstamps.ts";
import { parseDetached, bitcoinOf, type Node } from "./ots.ts";
import { startPg } from "./pgtest.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`); if (!ok) failed++; };
class HttpError extends Error { status: number; constructor(status: number, message: string) { super(message); this.status = status; } }

const PG = await startPg(5599);
try {
  const { pg } = PG;
  const day = 20793, root = `0x${"ab".repeat(32)}`;
  await pg.run("insert into mine.quantum_anchors (day, root, flies) values (?, ?, 12)", day, root);
  let now = Date.parse("2026-12-08T00:00:00Z");
  let mined = false, calls = 0;
  const pending = (msg: Uint8Array): Node => ({ msg, attestations: [{ kind: "pending", uri: "https://a.pool.opentimestamps.org" }], ops: [] });
  const s = createBtcStamps({
    pg, HttpError, contracts: { logs: "0xD73082220034a009f51408d902bb0De7416644E1", validated: null }, now: () => now,
    send: (res: any, status, body) => { res.status = status; res.body = body; },
    stamp: async (dg) => { calls++; return pending(dg); },
    upgrade: async (t) => { if (!mined) return false; t.attestations.push({ kind: "bitcoin", height: 930000 }); return true; },
    verify: async (t) => (bitcoinOf(t).length ? { height: 930000, time: 1_796_700_000, block: "00".repeat(32) } : null),
  });
  check("a new root gets stamped once", (await s.stampNew()) === 1 && (await s.stampNew()) === 0 && calls === 1);
  const row = await pg.one<{ file: string; digest: string; ots: string; status: string }>("select file, digest, ots, status from mine.btc_stamps where kind = 'logs' and day = ?", day);
  check("the file names the root, day and contract", !!row && row.file === stampFile("logs", day, root, 12, "0xD73082220034a009f51408d902bb0De7416644E1") && row.file.includes(root) && row.file.includes("2026-12-06"), row?.file);
  const { digest } = parseDetached(new Uint8Array(Buffer.from(row!.ots, "base64")));
  check("the proof is for the file's sha256", Buffer.from(digest).toString("hex") === createHash("sha256").update(row!.file).digest("hex") && row!.digest === Buffer.from(digest).toString("hex"));
  check("pending at first", row!.status === "pending");
  check("not upgraded while the calendar's tx isn't mined", (await s.upgradePending()) === 0);
  mined = true;
  check("tried again only after an hour", (await s.upgradePending()) === 0);
  now += 3_700_000;
  check("then upgraded and confirmed against the block", (await s.upgradePending()) === 1);
  const done = await pg.one<{ status: string; height: number }>("select status, height from mine.btc_stamps where kind = 'logs' and day = ?", day);
  check("status bitcoin with its height", done?.status === "bitcoin" && done.height === 930000, JSON.stringify(done));
  const out: any = {};
  const headers: Record<string, string> = {};
  let body: Buffer | null = null;
  const res: any = Object.assign(out, { writeHead: (_s: number, h: Record<string, string>) => Object.assign(headers, h), end: (b: Buffer) => { body = b; } });
  await s.route({ method: "GET" } as any, res, new URL("https://x/api/validate/btc/logs/2026-12-06"));
  check("the day's status", out.status === 200 && out.body.status === "bitcoin" && out.body.ots.endsWith(".txt.ots"), JSON.stringify(out.body));
  await s.route({ method: "GET" } as any, res, new URL("https://x/api/validate/btc/logs/2026-12-06.txt.ots"));
  check("the .ots download parses and has the Bitcoin attestation", !!body && bitcoinOf(parseDetached(new Uint8Array(body!)).tree).length === 1 && /attachment/.test(headers["content-disposition"]));
  await s.route({ method: "GET" } as any, res, new URL("https://x/api/validate/btc/logs/2026-12-06.txt"));
  check("the .txt download is the stamped file", body!.toString("utf8") === row!.file);
  let err = 0; try { await s.route({ method: "GET" } as any, res, new URL("https://x/api/validate/btc/logs/2026-12-01")); } catch (e: any) { err = e.status; }
  check("an unstamped day: 404", err === 404);
  // a day that does not exist must 400, not silently serve the day Date.parse rolls it over to (2026-02-30 -> Mar 2)
  await pg.run("insert into mine.quantum_anchors (day, root, flies) values (?, ?, 3)", 20514, root);
  check("a second root gets stamped", (await s.stampNew()) === 1);
  let err400 = 0; try { await s.route({ method: "GET" } as any, res, new URL("https://x/api/validate/btc/logs/2026-02-30")); } catch (e: any) { err400 = e.status; }
  check("Feb 30: 400, not Mar 2's stamp", err400 === 400);
  err400 = 0; try { await s.route({ method: "GET" } as any, res, new URL("https://x/api/validate/btc/logs/2026-02-30.txt.ots")); } catch (e: any) { err400 = e.status; }
  check("Feb 30 as a file: 400", err400 === 400);
  await s.route({ method: "GET" } as any, res, new URL("https://x/api/validate/btc/logs/2026-03-02"));
  check("Mar 2 itself still answers", out.status === 200 && out.body.day === "2026-03-02", JSON.stringify(out.body));
} finally {
  await PG.stop();
}
console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
