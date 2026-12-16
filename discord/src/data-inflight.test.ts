import assert from "node:assert/strict";
import test from "node:test";
import { board } from "./data.ts";

test("two asks at once for one source share one request", async () => {
  let calls = 0;
  const realFetch = globalThis.fetch;
  globalThis.fetch = (async () => {
    calls++;
    await new Promise((r) => setTimeout(r, 20));
    return { ok: true, json: async () => ({ h24: [], d7: [], all: [] }) };
  }) as typeof fetch;
  try {
    const [a, b] = await Promise.all([board(), board()]);
    assert.equal(calls, 1);
    assert.deepEqual(a, b);
  } finally {
    globalThis.fetch = realFetch;
  }
});
