import assert from "node:assert/strict";
import test from "node:test";

process.env.APIFY_TOKEN = "test";
process.env.OPENROUTER_API_KEY = "test";
delete process.env.DATA_DIR;

const { chatter } = await import("./chatter.ts");

test("an empty read is not cached: the next ask reads again", async () => {
  let fetches = 0;
  const realFetch = globalThis.fetch;
  globalThis.fetch = (async () => {
    fetches++;
    return { ok: false, status: 503, json: async () => ({}), text: async () => "" } as Response;
  }) as typeof fetch;
  try {
    const now = Date.now();
    assert.equal(await chatter("Some Project", [], null, "", null, Promise.resolve(null), now), null);
    const afterFirst = fetches;
    assert.ok(afterFirst > 0);
    assert.equal(await chatter("Some Project", [], null, "", null, Promise.resolve(null), now + 60_000), null);
    assert.ok(fetches > afterFirst, "the second ask must read again, not serve the cached empty result");
  } finally {
    globalThis.fetch = realFetch;
  }
});
