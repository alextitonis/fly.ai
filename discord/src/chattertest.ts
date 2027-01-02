// node discord/src/chattertest.ts: an empty read isn't cached
import assert from "node:assert/strict";

process.env.APIFY_TOKEN = "x";
process.env.OPENROUTER_API_KEY = "x";
let calls = 0;
(globalThis as any).fetch = async () => { calls++; return { ok: false, status: 500, json: async () => ({}), text: async () => "" }; };

const { chatter } = await import("./chatter.ts");
const now = Date.now();

// every source down: nothing to read, and nothing kept — the next ask searches again
assert.equal(await chatter("SomeProject", [], null, "", null, Promise.resolve(null), now), null);
const afterFirst = calls;
assert.ok(afterFirst > 0);
assert.equal(await chatter("SomeProject", [], null, "", null, Promise.resolve(null), now + 1000), null);
assert.ok(calls > afterFirst, "second ask retried instead of serving the cached null");

console.log("chatter tests ok");
