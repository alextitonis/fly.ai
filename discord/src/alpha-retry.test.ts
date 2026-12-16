// A desk/wallet trade whose contract lookup fails once (DexScreener hiccup, or no pair indexed yet) must be
// retried on a later poll, not consumed forever by fresh(). Run: node --experimental-test-module-mocks --test src/alpha-retry.test.ts
import assert from "node:assert";
import { mock, test } from "node:test";

class Builder {
  setColor() { return this; } setTimestamp() { return this; } setFooter() { return this; }
  setTitle() { return this; } setURL() { return this; } setDescription() { return this; }
  setLabel() { return this; } setStyle() { return this; }
  addFields() { return this; } setThumbnail() { return this; } addComponents() { return this; }
}
mock.module("discord.js", { exports: {
  ActionRowBuilder: Builder, ButtonBuilder: Builder, ButtonStyle: { Link: 5 }, EmbedBuilder: Builder,
} });

let trades: unknown[] = [];
let contract: string | null = null;
let contractQueue: (string | null)[] = [];   // per-call answers first, then `contract`
mock.module("./data.ts", { exports: {
  SITE: "https://example.invalid",
  desk: async () => ({ recent_trades: trades, positions: {}, alpha: {}, chains: {}, launches: { items: [] } }),
  board: async () => ({ d7: [] }),
  flyLog: async () => ({ rows: [] }),
  snipes: async () => ({ open: [], closed: [] }),
  elysiumSnipes: async () => ({ open: [], closed: [] }),
  contractOf: async () => (contractQueue.length ? contractQueue.shift()! : contract),
} });
mock.module("./screen.ts", { exports: {
  SNIPE_MIN_REAL_LIQ_USD: 0,
  screen: async () => ({ ok: true, why: [], failed: false, mcap: 1000, liq: 1000, vol24: 1000 }),
} });

const { startAlpha } = await import("./alpha.ts");
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

test("a trade whose contract lookup fails once is called on a later poll", async () => {
  const sent: unknown[] = [];
  const channel = { isSendable: () => true, send: async (p: unknown) => { sent.push(p); return { reply: async () => ({}) }; } };
  const client = { channels: { fetch: async () => channel } };
  const stop = startAlpha(client as never, [{ channelId: "1" }], { flies: 5, pollMs: 5 });
  try {
    await sleep(40);                       // first read only remembers what is there
    trades = [{ at: new Date().toISOString(), book: "fly:desk", symbol: "FOO", side: "buy", usd: 100 }];
    await sleep(60);                       // contract lookup fails: nothing posted yet
    assert.equal(sent.length, 0);
    contract = "0x00000000000000000000000000000000000000aa";
    for (let i = 0; i < 100 && !sent.length; i++) await sleep(10);
    assert.equal(sent.length, 1);
  } finally {
    stop?.();
  }
});

test("a sell whose lookup succeeds while its buy is still waiting is not consumed", async () => {
  trades = []; contract = null; contractQueue = [];
  const sent: unknown[] = [], replies: unknown[] = [];
  const channel = { isSendable: () => true,
    send: async (p: unknown) => { sent.push(p); return { reply: async (q: unknown) => { replies.push(q); return {}; } }; } };
  const client = { channels: { fetch: async () => channel } };
  const stop = startAlpha(client as never, [{ channelId: "1" }], { flies: 5, pollMs: 5 });
  try {
    await sleep(40);                       // first read only remembers what is there
    const now = new Date().toISOString();
    // newest first, processed oldest first: the buy's search fails, the sell's re-search succeeds
    trades = [
      { at: now, book: "fly:desk", symbol: "BAR", side: "sell", usd: 50 },
      { at: now, book: "fly:desk", symbol: "BAR", side: "buy", usd: 100 },
    ];
    contractQueue = [null, "0x00000000000000000000000000000000000000bb"];
    await sleep(60);                       // buy waits for a contract; the sell must wait for the buy
    assert.equal(sent.length, 0);
    contract = "0x00000000000000000000000000000000000000bb";
    for (let i = 0; i < 100 && !replies.length; i++) await sleep(10);
    assert.equal(sent.length, 1, "the buy call is posted once the contract resolves");
    assert.equal(replies.length, 1, "the sell reply is posted under the buy call, not lost");
  } finally {
    stop?.();
  }
});
