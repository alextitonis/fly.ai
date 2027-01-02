// node discord/src/leaderboardtest.ts: !leaderboard window argument
import assert from "node:assert/strict";

const board = { h24: [], d7: [], all: [{ flies: [1], holder: "0xabc", profit: 5, profit_24h: 1, profit_7d: 2, active: true }] };
(globalThis as any).fetch = async (url: string) => ({ ok: true, status: 200,
  json: async () => String(url).includes("partners") ? { partners: [] } : String(url).includes("profiles") ? {} : board });

const { leaderboard } = await import("./commands/leaderboard.ts");
const title = async (args: string[]) => {
  let replied: any = null;
  await leaderboard.run({ reply: async (m: any) => { replied = m; } } as any, args);
  return replied.embeds[0].toJSON().title;
};

// a prototype name is not a window: it used to crash on b[w.key], now it's the all-time board
for (const arg of ["constructor", "toString", "hasOwnProperty", "__proto__", "bogus"])
  assert.equal(await title([arg]), "Fly Wallets leaderboard, all time", arg);
assert.equal(await title(["7d"]), "Fly Wallets leaderboard, last 7 days");
assert.equal(await title([]), "Fly Wallets leaderboard, all time");

console.log("leaderboard tests ok");
