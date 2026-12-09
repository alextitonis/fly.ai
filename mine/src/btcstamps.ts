/**
 * Bitcoin timestamps for the daily roots (2026-12-06, the user: anchor on Bitcoin too). Every day's two roots, the
 * flies' signed-log root (FlyLogRoots, quantum_anchors) and the validated root (FlyLogRootsV2, validated_days), are
 * written into a short text file and that file is timestamped on Bitcoin through OpenTimestamps (src/ots.ts): free,
 * batched by public calendars, checkable by anyone with the standard client:
 *
 *   curl -O https://flyai-mine.fly.dev/api/validate/btc/logs/2026-12-06.txt
 *   curl -O https://flyai-mine.fly.dev/api/validate/btc/logs/2026-12-06.txt.ots
 *   ots verify 2026-12-06.txt.ots
 *
 * The file says which root, which day and where it is anchored on Robinhood Chain, so the Bitcoin proof covers the same
 * root the contract holds. A stamp is "pending" until its calendar's Bitcoin transaction is mined (hours); the tick
 * upgrades it, and marks it "bitcoin" only after the attestation checks out against the block header.
 *
 *   GET /api/validate/btc/(logs|validated)/<YYYY-MM-DD>          -> { status, height, block, block_time, file, ots }
 *   GET /api/validate/btc/(logs|validated)/<YYYY-MM-DD>.txt      -> the stamped file
 *   GET /api/validate/btc/(logs|validated)/<YYYY-MM-DD>.txt.ots  -> the OpenTimestamps proof
 *   GET /api/validate/btc                                        -> recent days and their status
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import { createHash } from "node:crypto";
import type { Pg } from "./pg.ts";
import { detached, parseDetached, stamp as otsStamp, upgrade as otsUpgrade, verifyBitcoin, type Node } from "./ots.ts";

const DAY_MS = 86_400_000;
const dayText = (day: number) => new Date(day * DAY_MS).toISOString().slice(0, 10);
type Kind = "logs" | "validated";

/** The stamped text: one line naming the root, the day and its Robinhood Chain anchor. */
export function stampFile(kind: Kind, day: number, root: string, count: number, contract: string | null): string {
  const what = kind === "logs" ? "Trader Fly signed trade logs (ML-DSA-65), FlyLogRoots" : "validated agent logs (Fly Validators), FlyLogRootsV2";
  return `fly.ai ${what}\nday ${dayText(day)} (unix day ${day})\nroot ${root.toLowerCase()}\nleaves ${count}\nanchor chain 4663 contract ${(contract ?? "none").toLowerCase()} rootOf(${day})\n`;
}

export function createBtcStamps(d: {
  pg: Pg;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  HttpError: new (status: number, message: string) => Error;
  contracts: { logs: string | null; validated: string | null };
  now?: () => number;
  stamp?: (digest: Uint8Array) => Promise<Node>;
  upgrade?: (tree: Node) => Promise<boolean>;
  verify?: (tree: Node) => Promise<{ height: number; time: number; block: string } | null>;
}) {
  const now = d.now ?? Date.now;
  const stampFn = d.stamp ?? ((x) => otsStamp(x));
  const upgradeFn = d.upgrade ?? ((t) => otsUpgrade(t));
  const verifyFn = d.verify ?? ((t) => verifyBitcoin(t));

  /** New roots on either side get a stamp (a few per tick). A root whose stamp failed backs off for an
   *  hour (btc_stamp_tries), so four roots the calendars keep refusing can't starve a healthy fifth. */
  async function stampNew() {
    const since = new Date(now() - 3_600_000).toISOString();
    const rows = await d.pg.all<{ kind: Kind; day: number; root: string; n: number }>(`
      select 'logs' as kind, a.day, a.root, a.flies as n from mine.quantum_anchors a
        where not exists (select 1 from mine.btc_stamps s where s.kind = 'logs' and s.day = a.day)
          and not exists (select 1 from mine.btc_stamp_tries t where t.kind = 'logs' and t.day = a.day and t.tried_at >= ?)
      union all
      select 'validated' as kind, v.day, v.root, v.agents as n from mine.validated_days v
        where not exists (select 1 from mine.btc_stamps s where s.kind = 'validated' and s.day = v.day)
          and not exists (select 1 from mine.btc_stamp_tries t where t.kind = 'validated' and t.day = v.day and t.tried_at >= ?)
      order by day limit 4`, since, since);
    let stamped = 0;
    for (const r of rows) {
      try {
        const file = stampFile(r.kind, r.day, r.root, r.n, d.contracts[r.kind]);
        const digest = createHash("sha256").update(file).digest();
        const tree = await stampFn(new Uint8Array(digest));
        await d.pg.run(`insert into mine.btc_stamps (kind, day, root, file, digest, ots, status) values (?, ?, ?, ?, ?, ?, 'pending')
          on conflict (kind, day) do nothing`, r.kind, r.day, r.root.toLowerCase(), file, digest.toString("hex"),
          Buffer.from(detached(new Uint8Array(digest), tree)).toString("base64"));
        stamped++;
        await d.pg.run("delete from mine.btc_stamp_tries where kind = ? and day = ?", r.kind, r.day).catch(() => {});
      } catch (e) {   // one root the calendars refuse must not hold up the rest, tick after tick
        console.error(`btc stamp ${r.kind} ${dayText(r.day)}:`, e instanceof Error ? e.message : e);
        await d.pg.run(`insert into mine.btc_stamp_tries (kind, day, tried_at) values (?, ?, ?)
          on conflict (kind, day) do update set tried_at = excluded.tried_at`,
          r.kind, r.day, new Date(now()).toISOString()).catch(() => {});
      }
    }
    return stamped;
  }

  /** Pending stamps, at most once an hour each: ask the calendars, and confirm against Bitcoin. */
  async function upgradePending() {
    const rows = await d.pg.all<{ kind: Kind; day: number; ots: string }>(`select kind, day, ots from mine.btc_stamps
      where status = 'pending' and (tried_at is null or tried_at < ?) order by day limit 6`, new Date(now() - 3_600_000).toISOString());
    let done = 0;
    for (const r of rows) {
      try {
        const { digest, tree } = parseDetached(new Uint8Array(Buffer.from(r.ots, "base64")));
        const changed = await upgradeFn(tree).catch(() => false);
        const ok = changed || /"bitcoin"/.test(JSON.stringify(tree)) ? await verifyFn(tree).catch(() => null) : null;
        if (ok) {
          await d.pg.run(`update mine.btc_stamps set ots = ?, status = 'bitcoin', height = ?, block = ?, block_time = ?, tried_at = ?
            where kind = ? and day = ?`, Buffer.from(detached(digest, tree)).toString("base64"), ok.height, ok.block,
            new Date(ok.time * 1000).toISOString(), new Date(now()).toISOString(), r.kind, r.day);
          done++;
        } else if (changed) {
          // the calendar handed over the Bitcoin path but the block check couldn't confirm it this tick:
          // keep the upgraded proof (still pending) instead of throwing it away and re-asking next hour
          await d.pg.run("update mine.btc_stamps set ots = ?, tried_at = ? where kind = ? and day = ?",
            Buffer.from(detached(digest, tree)).toString("base64"), new Date(now()).toISOString(), r.kind, r.day);
        } else await d.pg.run("update mine.btc_stamps set tried_at = ? where kind = ? and day = ?", new Date(now()).toISOString(), r.kind, r.day);
      } catch (e) {   // a corrupt stored proof must not block every later row, hour after hour
        console.error(`btc upgrade ${r.kind} ${dayText(r.day)}:`, e instanceof Error ? e.message : e);
        await d.pg.run("update mine.btc_stamps set tried_at = ? where kind = ? and day = ?", new Date(now()).toISOString(), r.kind, r.day).catch(() => {});
      }
    }
    return done;
  }

  async function tick() {
    await stampNew().catch((e) => console.error("btc stamp:", e instanceof Error ? e.message : e));
    await upgradePending().catch((e) => console.error("btc upgrade:", e instanceof Error ? e.message : e));
  }

  const view = (r: { kind: Kind; day: number; root: string; status: string; height: number | null; block: string | null; block_time: Date | null }) => {
    const base = `/api/validate/btc/${r.kind}/${dayText(r.day)}`;
    return { kind: r.kind, day: dayText(r.day), root: r.root, status: r.status, height: r.height, block: r.block, block_time: r.block_time,
      file: `${base}.txt`, ots: `${base}.txt.ots`, verify: "ots verify <day>.txt.ots (opentimestamps-client)" };
  };

  async function route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    if (req.method !== "GET") return false;
    const p = url.pathname;
    if (p === "/api/validate/btc") {
      const rows = await d.pg.all<any>("select kind, day, root, status, height, block, block_time from mine.btc_stamps order by day desc, kind limit 60");
      d.send(res, 200, { calendars: "OpenTimestamps", stamps: rows.map(view) });
      return true;
    }
    const m = /^\/api\/validate\/btc\/(logs|validated)\/(\d{4}-\d{2}-\d{2})(\.txt|\.txt\.ots)?$/.exec(p);
    if (!m) return false;
    const day = Date.parse(`${m[2]}T00:00:00Z`) / DAY_MS;
    if (!Number.isInteger(day) || dayText(day) !== m[2]) throw new d.HttpError(400, "day is YYYY-MM-DD");   // Date.parse rolls Feb 30 over to Mar 2
    const r = await d.pg.one<any>("select kind, day, root, file, ots, status, height, block, block_time from mine.btc_stamps where kind = ? and day = ?", m[1], day);
    if (!r) throw new d.HttpError(404, "no Bitcoin timestamp for that day yet");
    if (!m[3]) { d.send(res, 200, view(r)); return true; }
    const body = m[3] === ".txt" ? Buffer.from(r.file, "utf8") : Buffer.from(r.ots, "base64");
    res.writeHead(200, {
      "content-type": m[3] === ".txt" ? "text/plain; charset=utf-8" : "application/octet-stream",
      "content-disposition": `attachment; filename="${m[2]}.txt${m[3] === ".txt" ? "" : ".ots"}"`,
      "access-control-allow-origin": "*", "cache-control": r.status === "bitcoin" ? "public, max-age=86400" : "no-store",
    });
    res.end(body);
    return true;
  }

  return { tick, stampNew, upgradePending, route };
}
