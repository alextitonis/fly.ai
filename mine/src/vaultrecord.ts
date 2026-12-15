/**
 * Quantum Vault signing records (2026-12-09; ERC-8553 "Lost signer state", from SergeevDmitry on the Magicians thread:
 * a vault restored on another device can't tell whether its current one-time key already signed something that was
 * never mined). The SDK seals what a device signed with a key derived from the 24 words and copies it here BEFORE any
 * signature leaves the device; a new device loads it and knows where it stands.
 *
 * We only keep the sealed blob: it's AES-256-GCM under a key from the 24 words, so the server can't read it. Only the
 * vault owner can replace it: each upload is signed by the owner's wallet (personal_sign) over
 * "fly.ai vault record\n<owner>\n<keccak256(blob)>\n<ts>", with ts within 10 minutes of now and newer than the last.
 * Stored in mine.badge_state under vault_record:<owner> (no migration).
 *
 *   GET  /api/vault/record/<owner>   -> { blob, ts, at } or 404
 *   POST /api/vault/record/<owner>   { blob, ts, signature } -> { ok, ts }
 */
import type { IncomingMessage, ServerResponse } from "node:http";
import { keccak_256 } from "@noble/hashes/sha3.js";
import type { Pg } from "./pg.ts";
import { recoverAddress } from "./wallet.ts";

const OWNER = /^0x[0-9a-f]{40}$/;
const BLOB = /^fqj1\.[A-Za-z0-9_-]+$/;
const MAX_BLOB = 64 * 1024;
const WINDOW_S = 600;

const hex = (b: Uint8Array) => "0x" + Buffer.from(b).toString("hex");
export const recordMessage = (owner: string, blob: string, ts: number) =>
  `fly.ai vault record\n${owner.toLowerCase()}\n${hex(keccak_256(new TextEncoder().encode(blob)))}\n${ts}`;

type Kept = { blob: string; ts: number; at: number };

export function createVaultRecord(d: {
  pg: Pg;
  HttpError: new (status: number, message: string) => Error;
  send: (res: ServerResponse, status: number, body: unknown) => void;
  readJson: (req: IncomingMessage) => Promise<any>;
  ip: (req: IncomingMessage) => string;
  now?: () => number;
}) {
  const { pg, HttpError } = d;
  const now = d.now ?? Date.now;
  const key = (owner: string) => `vault_record:${owner}`;
  // a vault writes its record twice per withdrawal at most: a few hundred per IP per hour is plenty
  const hits = new Map<string, number[]>();
  const limit = (k: string, n: number) => {
    const hour = now() - 3_600_000;
    const h = (hits.get(k) ?? []).filter((t) => t > hour);
    if (h.length >= n) throw new HttpError(429, "too many requests from this address, try later");
    h.push(now()); hits.set(k, h);
    if (hits.size > 50_000) hits.clear();
  };

  async function get(owner: string): Promise<Kept | null> {
    return (await pg.one<{ value: Kept }>("select value from mine.badge_state where key = ?", key(owner)))?.value ?? null;
  }

  async function put(owner: string, body: any) {
    const blob = String(body?.blob ?? ""), ts = Number(body?.ts), signature = String(body?.signature ?? "");
    if (!BLOB.test(blob) || blob.length > MAX_BLOB) throw new HttpError(400, "blob is a sealed record (fqj1.…), at most 64 KB");
    if (!Number.isInteger(ts)) throw new HttpError(400, "ts is unix seconds");
    const t = Math.floor(now() / 1000);
    if (Math.abs(t - ts) > WINDOW_S) throw new HttpError(400, "ts is more than 10 minutes from now");
    let signer: string;
    try { signer = recoverAddress(recordMessage(owner, blob, ts), signature).toLowerCase(); }
    catch { throw new HttpError(400, "bad signature"); }
    if (signer !== owner) throw new HttpError(403, "only the vault owner's wallet can store its record");
    const kept = await get(owner);
    if (kept && kept.blob === blob && kept.ts === ts) return { ok: true, ts };
    // one statement: the newer-than check and the write can't be split by a slow upload that lands later (from #345)
    const landed = await pg.run(`insert into mine.badge_state (key, value) values (?, ?::text::jsonb)
      on conflict (key) do update set value = excluded.value
      where (badge_state.value ->> 'ts')::bigint < (excluded.value ->> 'ts')::bigint`, key(owner), JSON.stringify({ blob, ts, at: now() }));
    if (!landed) throw new HttpError(409, "a newer record is already stored");
    return { ok: true, ts };
  }

  return {
    get, put,
    async route(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
      const m = /^\/api\/vault\/record\/(0x[0-9a-fA-F]{40})$/.exec(url.pathname);
      if (!m) return false;
      const owner = m[1].toLowerCase();
      if (!OWNER.test(owner)) throw new HttpError(400, "owner is an address");
      if (req.method === "GET") {
        limit(`get:${d.ip(req)}`, 600);
        const k = await get(owner);
        if (!k) d.send(res, 404, { error: "no record stored for this vault" });
        else d.send(res, 200, k);
        return true;
      }
      if (req.method === "POST") {
        limit(`put:${d.ip(req)}`, 300);
        d.send(res, 200, await put(owner, await d.readJson(req)));
        return true;
      }
      return false;
    },
  };
}
