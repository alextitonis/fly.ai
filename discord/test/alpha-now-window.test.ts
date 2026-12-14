import assert from "node:assert/strict";
import test from "node:test";
import { alphaNow } from "../src/alpha.ts";

const OLD = "0x" + "11".repeat(20);
const FRESH = "0x" + "22".repeat(20);

test("alphaNow does not screen a found pool from before the last day", async () => {
  const screened: string[] = [];
  const nowS = Math.floor(Date.now() / 1000);
  const realFetch = globalThis.fetch;
  globalThis.fetch = (async (url: string) => {
    const u = String(url);
    if (u.includes("flytrade-desk")) {
      return Response.json({
        recent_trades: [],
        alpha: {
          fomo: { at: nowS, tokens: [] },
          found: [
            { at: nowS - 3 * 86_400, symbol: "OLD", token: OLD },
            { at: nowS - 3600, symbol: "FRESH", token: FRESH },
          ],
        },
      });
    }
    if (u.includes("api.dexscreener.com")) {
      screened.push(u);
      return Response.json([]);
    }
    return new Response("no", { status: 500 });
  }) as typeof fetch;
  try {
    const posts = await alphaNow(3, 0);
    assert.equal(posts.length, 0);
    assert.equal(screened.some((u) => u.includes(OLD)), false);
    assert.equal(screened.some((u) => u.includes(FRESH)), true);
  } finally {
    globalThis.fetch = realFetch;
  }
});
