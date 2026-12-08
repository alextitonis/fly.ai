// Regression tests for the chatter in-flight dedupe (issue #301): two
// simultaneous asks about the same name must share one read — one daily
// count, one paid Apify + model call — and both callers get the same result.
//
// Run from discord/: node --disable-warning=ExperimentalWarning src/chatter.test.ts
// (same plain-assert style as flypet/src/logic.test.ts and discord/src/deskfeed.test.ts).
// No network, no tokens, no DATA_DIR: fetch is stubbed, the keys are dummy
// values, and store.ts is a no-op without DATA_DIR, so restore()/persist()
// touch nothing on disk.
import assert from "node:assert/strict";

// PER_DAY is read once at import, so the env has to be set before chatter.ts
// loads. Two reads a day: enough to prove the shared pair spent exactly one.
process.env.APIFY_TOKEN = "test";
process.env.OPENROUTER_API_KEY = "test";
process.env.RESEARCH_X_PER_DAY = "2";

const { chatter } = await import("./chatter.ts");

// A fixed day far ahead of any real reads.json, so the day rollover in
// chatter() resets the count no matter what a previous run persisted.
const NOW = Date.parse("2099-06-01T00:00:00Z");

const counts = { apify: 0, rss: 0, llm: 0 };
const post = [{
  text: "TestName is shipping",
  author: { username: "someone", followers: 10 },
  likeCount: 1, viewCount: 2, replyCount: 0, createdAt: "2026-12-01T00:00:00Z",
}];
const modelAnswer = { choices: [{ message: { content: "{}" } }] };

// One canned post so the read has something to show (otherwise `any` is
// falsy and the model call is skipped); the model answer is empty JSON,
// which clean() tolerates — verdict falls back to "Not much to go on."
globalThis.fetch = (async (input: string | URL | Request) => {
  const url = String(input);
  if (url.includes("api.apify.com")) {
    counts.apify++;
    return { ok: true, json: async () => post } as Response;
  }
  if (url.includes("news.google.com")) {
    counts.rss++;
    return { ok: false, text: async () => "" } as Response;
  }
  counts.llm++;
  return { ok: true, json: async () => modelAnswer } as Response;
}) as typeof fetch;

const noSite = Promise.resolve(null);

// The issue's probe: two simultaneous asks about the same name.
const [a, b] = await Promise.all([
  chatter("TestName", [], null, "", null, noSite, NOW),
  chatter("TestName", [], null, "", null, noSite, NOW),
]);

// One read ran, not two: 3 Apify searches + 1 RSS + 1 web read + 1 model ask.
assert.equal(counts.apify, 3);
assert.equal(counts.rss, 1);
assert.equal(counts.llm, 2);
// Both callers got the very same result object.
assert.equal(a, b);
assert.ok(a && a.verdict === "Not much to go on.");

// A sequential ask about the same name is a cache hit: no new fetches.
const cached = await chatter("TestName", [], null, "", null, noSite, NOW);
assert.equal(cached, a);
assert.equal(counts.apify, 3);
assert.equal(counts.llm, 2);

// The shared pair spent exactly one daily read: with PER_DAY=2 a different
// name still runs (second read), and the next one is refused (spent).
const second = await chatter("OtherName", [], null, "", null, noSite, NOW);
assert.ok(second);
assert.equal(counts.apify, 6);
assert.equal(counts.llm, 4);
const spent = await chatter("ThirdName", [], null, "", null, noSite, NOW);
assert.equal(spent, null);
assert.equal(counts.apify, 6);
assert.equal(counts.llm, 4);

console.log("chatter tests ok");
