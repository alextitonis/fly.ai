// npm test: store.ts server replies (a JSON null body must not mask the status)
import assert from "node:assert/strict";

const reply = (status: number, body: unknown) => async () => ({ ok: status < 300, status, json: async () => body });

const { publicFeed } = await import("./store.ts");

// a proxy/endpoint answering the JSON literal null: the status is the error, not a TypeError on json.error
for (const body of [null, ["nope"], "nope", 42]) {
  (globalThis as any).fetch = reply(502, body);
  await assert.rejects(publicFeed(), /the server said 502/);
}
// a normal error object still surfaces its message, and a normal reply still comes through
(globalThis as any).fetch = reply(500, { error: "desk is down" });
await assert.rejects(publicFeed(), /desk is down/);
(globalThis as any).fetch = reply(200, { flyai_usd: 1.5, top: null });
assert.deepEqual(await publicFeed(), { flyai_usd: 1.5, top: null });

console.log("store tests ok");
