import assert from "node:assert/strict";

process.env.APIFY_TOKEN = "test";
process.env.OPENROUTER_API_KEY = "test";
delete process.env.DATA_DIR;
let modelCalls = 0;
globalThis.fetch = async (url: string | URL | Request, init?: RequestInit): Promise<Response> => {
  const u = String(url);
  if (u.includes("apify.com")) return new Response("[]");
  if (u.includes("news.google.com")) return new Response("<rss></rss>");
  if (u.includes("openrouter.ai")) {
    const body = JSON.parse(String(init?.body ?? "{}")) as { plugins?: unknown };
    if (body.plugins)
      return new Response(
        JSON.stringify({ choices: [{ message: { content: "", annotations: [] } }] }),
      );
    modelCalls++;
    return new Response(
      JSON.stringify({
        choices: [
          {
            message: {
              content: JSON.stringify({ mood: "quiet", verdict: "Site-only verdict." }),
            },
          },
        ],
      }),
    );
  }
  throw new Error(`unexpected fetch ${u}`);
};
const { chatter } = await import("./chatter.ts");
const site = Promise.resolve({
  title: "Obscure",
  text: "We sell widgets and lock liquidity.",
  verdict: "clear",
  findings: [] as string[],
});
const read = await chatter("ObscureProj", [], null, "", null, site);
assert.equal(modelCalls, 1);
assert.equal(read?.verdict, "Site-only verdict.");
assert.equal(read?.siteRead, true);
const none = await chatter("NothingProj", [], null, "", null, Promise.resolve(null));
assert.equal(none, null);
assert.equal(modelCalls, 1);
