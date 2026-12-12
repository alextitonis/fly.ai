import assert from "node:assert/strict";

import { leaderboard } from "./leaderboard.ts";

globalThis.fetch = async (url: string | URL | Request): Promise<Response> => {
  const u = String(url);
  if (u.includes("/leaderboard")) return new Response(JSON.stringify({ h24: [], d7: [], all: [] }));
  if (u.includes("/partners")) return new Response(JSON.stringify({ partners: [] }));
  throw new Error(`unexpected fetch ${u}`);
};

for (const asked of ["constructor", "__proto__", "bogus", "7d"]) {
  let reply: { embeds: { toJSON(): { title?: string } }[] } | undefined;
  await leaderboard.run({ reply: async (m: never) => { reply = m; } } as never, [asked]);
  assert.equal(reply!.embeds[0]!.toJSON().title,
    asked === "7d" ? "Fly Wallets leaderboard, last 7 days" : "Fly Wallets leaderboard, all time");
}
