/** A cursor sample sent to the pet window. */
export interface CursorSample { x: number; y: number; inside: boolean; at: number }

/** Send movement immediately, and keep the animated hit mask fresh while the cursor rests over the pet. */
export function shouldSendCursor(previous: CursorSample | null, next: CursorSample, refreshMs: number): boolean {
  return !previous || next.x !== previous.x || next.y !== previous.y || next.inside !== previous.inside
    || (next.inside && next.at - previous.at >= refreshMs);
}

/** Keep only pixel alpha for hit testing instead of retaining the full RGBA image. */
export function alphaMask(rgba: ArrayLike<number>): Uint8Array {
  const mask = new Uint8Array(rgba.length / 4);
  for (let i = 0; i < mask.length; i++) mask[i] = rgba[i * 4 + 3];
  return mask;
}

export const hitMaskIsStale = (at: number, now: number, maxAge: number) => now - at >= maxAge;

export type PetTickState = "idle" | "walking" | "falling" | "acting" | "sleeping" | "held";
export function nextTickDelay(state: PetTickState, now: number, deadlines: {
  restUntil?: number; busyUntil?: number; perchedUntil?: number | null; reactionAt?: number | null; sleepUntil?: number | null;
  blocked?: boolean; idleMs?: number; frameMs?: number;
} = {}): number {
  const { restUntil = 0, busyUntil = 0, perchedUntil = null, reactionAt = null, sleepUntil = null, blocked = false, idleMs = 5_000, frameMs = 33 } = deadlines;
  if (!deadlines.blocked && (state === "walking" || state === "falling")) return frameMs;
  const due: number[] = [];
  if (reactionAt != null && state !== "held" && state !== "falling") {
    if (reactionAt <= now) return 0;
    due.push(reactionAt);
  }
  if (!blocked) {
    if (state === "idle" && restUntil > 0) due.push(restUntil);
    if (state === "acting" && busyUntil > 0) due.push(busyUntil);
    if (state === "sleeping" && sleepUntil != null) due.push(sleepUntil);
    if (perchedUntil != null) due.push(perchedUntil);
  }
  const upcoming = due.filter((at) => at > now);
  return Math.max(0, Math.min(idleMs, ...upcoming.map((at) => at - now)));
}

export const runtimePaused = (state: { hidden: boolean; locked: boolean; suspended: boolean }) => state.hidden || state.locked || state.suspended;
export const shouldRunComputeTimer = (mineOn: boolean, minerOpen: boolean) => mineOn || minerOpen;
