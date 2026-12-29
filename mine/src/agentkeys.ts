/**
 * ERC-8547: which key covers a day, when a retired key's log counts as dated, and which of several signed messages is the
 * day's log (2026-12-28). Pure rules, checked against the ERC's key vectors (agentlog/key-vectors.json).
 */
export type PreviousKey = { publicKey: string; until: string };

const DATE = /^\d{4}-\d{2}-\d{2}$/;
const realDate = (s: string) => DATE.test(s) && !Number.isNaN(Date.parse(`${s}T00:00:00Z`)) && new Date(`${s}T00:00:00Z`).toISOString().slice(0, 10) === s;

/** A registration file's postQuantum.previousKeys, checked; throws what is wrong with it. Absent: none. */
export function readPreviousKeys(v: unknown, keyBytes: number): PreviousKey[] {
  if (v == null) return [];
  if (!Array.isArray(v) || v.length > 100) throw new Error("previousKeys is a list of up to 100 keys");
  const out = v.map((x: any) => {
    const publicKey = typeof x?.publicKey === "string" ? x.publicKey.toLowerCase() : "", until = x?.until;
    if (!/^0x[0-9a-f]+$/.test(publicKey) || (publicKey.length - 2) / 2 !== keyBytes) throw new Error(`previousKeys: each publicKey is a ${keyBytes}-byte key`);
    if (typeof until !== "string" || !realDate(until)) throw new Error("previousKeys: each until is a UTC date, YYYY-MM-DD");
    return { publicKey, until };
  });
  if (new Set(out.map((x) => x.until)).size !== out.length) throw new Error("previousKeys: two keys have the same until date, so the key for a day is ambiguous");
  // the same key twice, under two until dates, is ambiguous the other way: keyForDay picks the earlier until for a day
  // before both, so that key's cut-off would fall while the file still puts it in effect until the later date
  if (new Set(out.map((x) => x.publicKey)).size !== out.length) throw new Error("previousKeys: the same key is listed twice, so its cut-off is ambiguous");
  return out;
}

/** The key in effect for a day (until is exclusive), and the until it came from (null: the file's current publicKey). */
export function keyForDay(publicKey: string, previous: PreviousKey[], day: string): { key: string; until: string | null } {
  let hit: PreviousKey | null = null;
  for (const p of previous) if (p.until > day && (!hit || p.until < hit.until)) hit = p;
  return hit ? { key: hit.publicKey, until: hit.until } : { key: publicKey, until: null };
}

/** The end of the UTC day after the one named by until, in seconds (a day to send the last log, a day to anchor it): from then on a signature by that key needs an on-chain date. */
export const cutOff = (until: string) => Date.parse(`${until}T00:00:00Z`) / 1000 + 2 * 86_400;

/** Is a retired key's log dated: did one of these blocks (an anchor it proves into, a validation request) come first? */
export const isDated = (until: string, blockTimes: number[]) => blockTimes.some((t) => t < cutOff(until));

/**
 * Which of a day's signed messages is the day's log: the index, or null for none. A retired key's undated messages are
 * set aside once one is dated; then the only one left is it, or the only one proving into the anchored root.
 */
export function daysLog(messages: { dated: boolean | null; provesIntoRoot: boolean }[], keyRetired: boolean): number | null {
  let left = messages.map((m, i) => ({ ...m, i }));
  if (keyRetired && left.some((m) => m.dated)) left = left.filter((m) => m.dated);
  if (left.length === 1) return left[0].i;
  const proven = left.filter((m) => m.provesIntoRoot);
  return proven.length === 1 ? proven[0].i : null;
}
