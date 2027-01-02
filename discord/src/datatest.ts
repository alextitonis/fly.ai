// node discord/src/datatest.ts: stale answers on a failing source
import assert from "node:assert/strict";

let calls = 0, down = false;
(globalThis as any).fetch = async () => {
  calls++;
  if (down) throw new Error("source down");
  return { ok: true, status: 200, json: async () => ({ total: "10" }) };
};
const realNow = Date.now;
let now = realNow();
Date.now = () => now;

const { supply } = await import("./data.ts");
assert.deepEqual(await supply(), { total: "10" });
assert.equal(calls, 1);

// past the cache minute the source is down: the stale answer is served…
now += 61_000;
down = true;
assert.deepEqual(await supply(), { total: "10" });
assert.equal(calls, 2);
// …and kept for the minute, so the next command doesn't re-wait on the failing source
assert.deepEqual(await supply(), { total: "10" });
assert.equal(calls, 2, "no re-fetch inside the cache minute");

Date.now = realNow;
console.log("data tests ok");
