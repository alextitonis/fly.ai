import assert from "node:assert/strict";
import { setImmediate } from "node:timers/promises";

const source = { id: "test-window", name: "Test game", process: null };
const workers: TestWorker[] = [];
const thinking: boolean[] = [];
const messages: string[] = [];
let requests = 0;

class TestWorker {
  jobId?: number;
  terminated = false;
  onmessage?: (event: { data: { id: number; jpeg: string } }) => void;

  constructor() { workers.push(this); }
  postMessage(job: { id: number }) { this.jobId = job.id; }
  terminate() { this.terminated = true; }
  finish() {
    assert.ok(this.onmessage && this.jobId !== undefined && !this.terminated);
    this.onmessage({ data: { id: this.jobId, jpeg: "data:image/jpeg;base64,AA==" } });
  }
}

// Stub the renderer boundaries so the test controls exactly when JPEG encoding finishes.
Object.assign(globalThis, {
  localStorage: {
    getItem: (key: string) => key === "prefs" ? JSON.stringify({ coachSource: source, petToken: "test" }) : null,
  },
  window: {
    flyNative: {
      coachSources: async () => [source],
      coachState() {},
      coachLoad: async () => ({ cpu: 0, idle: 0 }),
    },
    addEventListener() {},
    setTimeout: () => 0,
    setInterval: () => 0,
  },
  OffscreenCanvas: class { getContext() { return {}; } },
  document: { createElement: () => ({ readyState: 2, videoWidth: 640, play: async () => {} }) },
  createImageBitmap: async () => ({}),
  Worker: TestWorker,
  fetch: async (url: string) => {
    assert.match(url, /\/hint$/);
    requests++;
    return Response.json({ say: "Ready" });
  },
});
const track = { stop() {}, addEventListener() {} };
Object.defineProperty(navigator, "mediaDevices", {
  value: { getUserMedia: async () => ({ getTracks: () => [track], getVideoTracks: () => [track] }) },
});

const { setupCoach } = await import("./coach.ts");
const coach = setupCoach({
  say: (text) => messages.push(text),
  note() {},
  think: (on) => thinking.push(on),
});

coach.toggle();
await setImmediate();
assert.equal(coach.isOn(), true);
coach.hint();
await setImmediate();
assert.equal(workers.length, 1);
assert.ok(workers[0].jobId);
assert.deepEqual(thinking, [true]);

coach.toggle();
assert.equal(coach.isOn(), false);
const messageCount = messages.length;
await setImmediate();
assert.equal(workers[0].terminated, true);
assert.deepEqual(thinking, [true, false], "stopping must clear the pending hint's thinking indicator");
assert.equal(messages.length, messageCount, "canceling the encode must not display an error");
assert.equal(requests, 0, "a canceled frame must not be sent");

coach.hint();
await setImmediate();
assert.equal(workers.length, 2, "a new hint must start encoding");
workers[1].finish();
await setImmediate();
assert.equal(requests, 1);
assert.equal(messages.at(-1), "Ready");
assert.deepEqual(thinking, [true, false, true, false]);
console.log("coach: cancellation clears thinking and the next hint completes");
