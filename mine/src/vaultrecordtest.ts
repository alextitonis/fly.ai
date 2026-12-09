/**
 * Vault signing records (src/vaultrecord.ts) with an in-memory store: only the owner's wallet can store a record, a
 * replayed or older upload is refused, and what was stored comes back byte for byte.
 */
import { secp256k1 } from "@noble/curves/secp256k1.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import { createVaultRecord, recordMessage } from "./vaultrecord.ts";
import { personalMessageHash } from "./wallet.ts";
import { startPg } from "./pgtest.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`); if (!ok) failed++; };

function wallet() {
  const key = secp256k1.utils.randomSecretKey();
  const address = "0x" + Buffer.from(keccak_256(secp256k1.getPublicKey(key, false).slice(1)).slice(12)).toString("hex");
  const sign = (message: string) => {
    const s = secp256k1.sign(personalMessageHash(message), key, { prehash: false, format: "recovered" });
    return "0x" + Buffer.from(s.slice(1, 65)).toString("hex") + (27 + s[0]).toString(16);
  };
  return { address, sign };
}

class HttpError extends Error { status: number; constructor(status: number, message: string) { super(message); this.status = status; } }
const kv = new Map<string, unknown>();
const pg = {
  one: async (_sql: string, k: string) => (kv.has(k) ? { value: kv.get(k) } : undefined),
  run: async (_sql: string, k: string, v: string) => {   // the store's conditional upsert: only a newer ts lands
    const next = JSON.parse(v), was = kv.get(k) as { ts: number } | undefined;
    if (was && was.ts >= next.ts) return 0;
    kv.set(k, next);
    return 1;
  },
} as any;
let clock = 1_800_000_000_000;
const vr = createVaultRecord({ pg, HttpError, send: () => {}, readJson: async () => ({}), ip: () => "1.2.3.4", now: () => clock });
const status = async (f: () => Promise<unknown>) => { try { await f(); return 200; } catch (e: any) { return e.status ?? 500; } };

const owner = wallet(), other = wallet();
const blob = "fqj1.AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8";
const ts = Math.floor(clock / 1000);

check("the owner stores a record", (await status(() => vr.put(owner.address, { blob, ts, signature: owner.sign(recordMessage(owner.address, blob, ts)) }))) === 200);
check("it comes back byte for byte", (await vr.get(owner.address))?.blob === blob);
check("another wallet can't replace it", (await status(() => vr.put(owner.address, { blob, ts: ts + 1, signature: other.sign(recordMessage(owner.address, blob, ts + 1)) }))) === 403);
check("the same upload again is refused (replay)", (await status(() => vr.put(owner.address, { blob, ts, signature: owner.sign(recordMessage(owner.address, blob, ts)) }))) === 409);
const blob2 = blob + "x";
check("a signature over another blob fails", (await status(() => vr.put(owner.address, { blob: blob2, ts: ts + 2, signature: owner.sign(recordMessage(owner.address, blob, ts + 2)) }))) === 403);
check("a newer one replaces it", (await status(() => vr.put(owner.address, { blob: blob2, ts: ts + 3, signature: owner.sign(recordMessage(owner.address, blob2, ts + 3)) }))) === 200
  && (await vr.get(owner.address))?.blob === blob2);
check("an old timestamp is refused", (await status(() => vr.put(owner.address, { blob, ts: ts - 3600, signature: owner.sign(recordMessage(owner.address, blob, ts - 3600)) }))) === 400);
check("not a sealed record is refused", (await status(() => vr.put(owner.address, { blob: "hello", ts: ts + 4, signature: owner.sign(recordMessage(owner.address, "hello", ts + 4)) }))) === 400);
check("an unknown vault has nothing", (await vr.get(other.address)) === null);

// the same against real Postgres: the newer-than check is part of the write, so an older upload landing late can't roll
// a newer record back (#345)
const PG = await startPg(5563);
try {
  const real = createVaultRecord({ pg: PG.pg, HttpError, send: () => {}, readJson: async () => ({}), ip: () => "1.2.3.4", now: () => clock });
  const up = (b: string, t: number) => status(() => real.put(owner.address, { blob: b, ts: t, signature: owner.sign(recordMessage(owner.address, b, t)) }));
  check("postgres: a record stores", (await up(blob, ts + 10)) === 200 && (await real.get(owner.address))?.blob === blob);
  check("postgres: an older one after it is refused, the newer stays", (await up(blob2, ts + 9)) === 409 && (await real.get(owner.address))?.blob === blob);
  check("postgres: the same ts again is refused", (await up(blob2, ts + 10)) === 409);
  const blob3 = blob + "y", blob4 = blob + "z";
  await Promise.all([up(blob4, ts + 20), up(blob3, ts + 19)]);
  const kept = await real.get(owner.address);
  check("postgres: two uploads at once end with the newer one", kept?.blob === blob4 && kept?.ts === ts + 20, `${kept?.ts}`);
} finally {
  await PG.stop();
}

console.log(failed ? `${failed} FAILED` : "all vault record checks passed");
process.exit(failed ? 1 : 0);
