import assert from "node:assert/strict";

const partner = (i: number) => ({ id: `p${i}`, name: `Partner ${i}`, fee_bps: 100, hold_flyai: 1,
  wallets: { on: true }, house_token: null,
  collection: { chain: "ethereum", image: null, url: null } });
globalThis.fetch = async () => new Response(JSON.stringify({ partners: Array.from({ length: 7 }, (_, i) => partner(i)) }),
  { headers: { "content-type": "application/json" } });

const { partners } = await import("./partners.ts");
let sent: any;
await partners.run({ reply: async (m: any) => { sent = m; } } as any, []);
assert.equal(sent.embeds.length, 7);
assert.equal(sent.content, undefined);
