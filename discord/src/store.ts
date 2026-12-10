// What has to outlive a restart: the day's read count, saved reads, the log of research verdicts. Plain files on the Fly volume
// (fly.toml [mounts], DATA_DIR). No DATA_DIR, or a failed write: everything still works, it's just forgotten on restart.
import { appendFile, mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { join } from "node:path";

const DIR = process.env.DATA_DIR ?? null;

export async function load<T>(name: string, fallback: T): Promise<T> {
  if (!DIR) return fallback;
  return readFile(join(DIR, name), "utf8").then((s) => JSON.parse(s) as T).catch(() => fallback);
}

// Saves of one file queue up: two at once would share the one tmp path, so all but one rename
// a tmp that is already gone (ENOENT) and whichever rename lands last — possibly the oldest
// value — is what a restart reads back. chatter.ts persist() is fire-and-forget at the start
// of a read and awaited at the end of another, so overlapping saves of reads.json do happen.
const saving = new Map<string, Promise<void>>();

export function save(name: string, value: unknown): Promise<void> {
  if (!DIR) return Promise.resolve();
  let text: string;
  try {
    text = JSON.stringify(value);   // snapshot now: the caller may mutate value while this queues
  } catch (err) {
    console.error("save failed", name, (err as Error).message);
    return Promise.resolve();
  }
  const path = join(DIR, name), tmp = `${path}.tmp`;   // a crash mid-write leaves the old file whole
  const run = () => mkdir(DIR, { recursive: true }).then(() => writeFile(tmp, text)).then(() => rename(tmp, path))
    .catch((err) => console.error("save failed", name, (err as Error).message));
  const next = (saving.get(name) ?? Promise.resolve()).then(run, run);
  saving.set(name, next);
  return next.finally(() => { if (saving.get(name) === next) saving.delete(name); });
}

export async function append(name: string, row: unknown): Promise<void> {
  if (!DIR) return;
  await mkdir(DIR, { recursive: true }).then(() => appendFile(join(DIR, name), `${JSON.stringify(row)}\n`))
    .catch((err) => console.error("append failed", name, (err as Error).message));
}

export async function lines<T>(name: string): Promise<T[]> {
  if (!DIR) return [];
  const text = await readFile(join(DIR, name), "utf8").catch(() => "");
  return text.split("\n").filter(Boolean).flatMap((l) => { try { return [JSON.parse(l) as T]; } catch { return []; } });
}
