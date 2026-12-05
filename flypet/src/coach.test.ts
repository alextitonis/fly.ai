// npm test (needs --experimental-transform-types: store.ts uses parameter
// properties, which plain type-stripping cannot parse).
// The coach, stopped in the middle of a frame encode: turning Coach mode off
// while a hint's JPEG is still being encoded must not kill the coach for the
// rest of the session. The encode worker is a stub here with the web Worker's
// terminate() semantics (pending replies never arrive); everything else is the
// real module, with the browser/Electron globals stubbed.
import assert from "node:assert/strict";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

const lsData = new Map<string, string>();
(globalThis as any).localStorage = {
  getItem: (k: string) => (lsData.has(k) ? lsData.get(k)! : null),
  setItem: (k: string, v: string) => lsData.set(String(k), String(v)),
  removeItem: (k: string) => lsData.delete(k),
};
lsData.set("prefs", JSON.stringify({ coachSource: { id: "win1", name: "Game", process: "game.exe" },
  petToken: "test-token", petTokenUntil: Date.now() + 30 * 86_400_000 }));

(globalThis as any).window = {
  flyNative: undefined,
  addEventListener: () => {},
  setTimeout: (...a: any[]) => setTimeout(...(a as [any, any])),
  clearTimeout: (...a: any[]) => clearTimeout(...(a as [any])),
  setInterval: (...a: any[]) => setInterval(...(a as [any, any])),
  clearInterval: (...a: any[]) => clearInterval(...(a as [any])),
};
const fakeTrack = { addEventListener: () => {}, stop: () => {} };
const fakeStream = { getVideoTracks: () => [fakeTrack], getTracks: () => [fakeTrack] };
const fakeVideo = { readyState: 4, videoWidth: 1280, videoHeight: 720, muted: true, srcObject: null, play: async () => {} };
(globalThis as any).document = { createElement: (tag: string) => { if (tag === "video") return fakeVideo; throw new Error("unexpected " + tag); } };
Object.defineProperty(globalThis, "navigator", { value: { mediaDevices: { getUserMedia: async () => fakeStream }, language: "en" }, configurable: true });
(globalThis as any).OffscreenCanvas = class {
  constructor(_w: number, _h: number) {}
  getContext() { return { drawImage: () => {}, getImageData: () => ({ data: new Uint8ClampedArray(64 * 36 * 4) }) }; }
};
(globalThis as any).createImageBitmap = async () => ({ width: 1280, height: 720, close: () => {} });
Object.defineProperty(globalThis, "fetch", { value: async () => ({ ok: true, status: 200, json: async () => ({ say: "coach says hi" }) }), configurable: true });

let workersMade = 0;
(globalThis as any).Worker = class FakeWorker {
  terminated = false;
  onmessage: ((e: any) => void) | null = null;
  private _timers = new Set<any>();
  constructor(_url?: any, _opts?: any) { workersMade++; }
  postMessage(msg: any) {
    const t = setTimeout(() => {
      this._timers.delete(t);
      if (this.terminated) return; // terminate() drops pending work: no reply ever arrives
      this.onmessage?.({ data: { id: msg.id, jpeg: "aGVsbG8=" } });
    }, 60);
    this._timers.add(t);
  }
  terminate() { this.terminated = true; for (const t of this._timers) clearTimeout(t); this._timers.clear(); }
};

// coach.ts reads window at import time, so it loads after the stubs above
const { setupCoach } = await import("./coach.ts");

const says: string[] = [], thinks: boolean[] = [];
const coach = setupCoach({
  say: (t: string) => says.push(t),
  note: () => {},
  think: (on: boolean) => thinks.push(on),
  state: () => {},
});

coach.toggle(); // Coach mode on
for (let i = 0; i < 30 && !coach.isOn(); i++) await sleep(100);
assert.equal(coach.isOn(), true);

coach.hint(); // a hint starts an encode in the worker
await sleep(20); // the encode is still in flight (the worker answers at +60ms)
coach.toggle(); // Coach mode off mid-encode: stop() terminates the worker
await sleep(300);

assert.equal(workersMade, 1);
assert.ok(says.includes("I couldn't look right now: try again in a bit.")); // the stopped hint fails loudly, not silently
assert.deepEqual(thinks, [true, false]); // send() finished: inFlight is clear again

coach.hint(); // the next hint must work, not be silently ignored
await sleep(300);
assert.equal(workersMade, 2); // a new encode started
assert.ok(says.includes("coach says hi"));
assert.deepEqual(thinks, [true, false, true, false]);
assert.equal(coach.isOn(), false); // the coach is off, and no timer is left running

console.log("coach tests ok");
