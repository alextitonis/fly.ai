// sendPost() must not charge the hourly cap or report success when a post
// reaches no channel (issue #289): an empty Map is truthy, so call()/bet()
// marked the token called for 12h and shared it to Fly Pet anyway.
import { test } from "node:test";
import assert from "node:assert/strict";
import { sendPost, updatePost, type Target } from "../src/alpha.ts";
import type { Message, SendableChannels } from "discord.js";

const HOUR = 3600_000;
const post = () => updatePost("sold", 0x3ddc84);

type FakeChannel = { send: (payload: unknown) => Promise<Message>; calls: unknown[] };
const channel = (fail = false): FakeChannel => {
  const c: FakeChannel = {
    calls: [],
    send: async (payload: unknown) => {
      c.calls.push(payload);
      if (fail) throw new Error("boom");
      return { id: "m1" } as unknown as Message;
    },
  };
  return c;
};
const asSendable = (c: FakeChannel) => c as unknown as SendableChannels;
const resolver = (channels: Map<string, FakeChannel | null>) => async (id: string) => {
  const c = channels.get(id);
  return c ? asSendable(c) : null;
};

test("zero delivery returns null and charges no hourly slot", async () => {
  const sentAt: number[] = [];
  const targets: Target[] = [{ channelId: "dead1" }, { channelId: "dead2" }];
  const out = await sendPost(post(), targets, resolver(new Map()), sentAt);
  assert.equal(out, null);
  assert.equal(sentAt.length, 0);
});

test("zero delivery leaves the slot free for the next post", async () => {
  const sentAt: number[] = [];
  const good = channel();
  const resolve = resolver(new Map([["live", good]]));
  const first = await sendPost(post(), [{ channelId: "dead" }], resolve, sentAt);
  assert.equal(first, null);
  assert.equal(sentAt.length, 0);
  const second = await sendPost(post(), [{ channelId: "live" }], resolve, sentAt);
  assert.equal(second?.size, 1);
  assert.equal(sentAt.length, 1);
});

test("a throwing send counts as no delivery", async () => {
  const sentAt: number[] = [];
  const bad = channel(true);
  const out = await sendPost(post(), [{ channelId: "bad" }], resolver(new Map([["bad", bad]])), sentAt);
  assert.equal(out, null);
  assert.equal(bad.calls.length, 1, "the send was attempted");
  assert.equal(sentAt.length, 0);
});

test("a reply missing in every channel returns null and charges nothing", async () => {
  const sentAt: number[] = [];
  const good = channel();
  const resolve = resolver(new Map([["live", good]]));
  let resolved = 0;
  const counting = async (id: string) => { resolved++; return resolve(id); };
  const out = await sendPost(post(), [{ channelId: "live" }], counting, sentAt, new Map());
  assert.equal(out, null);
  assert.equal(resolved, 0, "no channel is resolved when the reply is nowhere");
  assert.equal(sentAt.length, 0);
});

test("one delivery charges exactly one slot", async () => {
  const sentAt: number[] = [];
  const good = channel();
  const out = await sendPost(post(), [{ channelId: "live" }], resolver(new Map([["live", good]])), sentAt);
  assert.equal(out?.size, 1);
  assert.equal(out?.get("live")?.id, "m1");
  assert.equal(sentAt.length, 1);
  assert.equal(good.calls.length, 1);
});

test("at the hourly cap it returns null without resolving a channel", async () => {
  const now = Date.now();
  const sentAt: number[] = Array.from({ length: 8 }, (_, i) => now - i * 1000);
  const good = channel();
  const resolve = resolver(new Map([["live", good]]));
  let resolved = 0;
  const counting = async (id: string) => { resolved++; return resolve(id); };
  const out = await sendPost(post(), [{ channelId: "live" }], counting, sentAt);
  assert.equal(out, null);
  assert.equal(resolved, 0);
  assert.equal(sentAt.length, 8);
});

test("an entry older than an hour is pruned before the cap is read", async () => {
  const now = Date.now();
  const sentAt: number[] = [now - 2 * HOUR];
  const good = channel();
  const out = await sendPost(post(), [{ channelId: "live" }], resolver(new Map([["live", good]])), sentAt);
  assert.equal(out?.size, 1);
  assert.equal(sentAt.length, 1);
  assert.ok(sentAt[0]! >= now - 1000, "the old entry is gone and the new one took its place");
});
