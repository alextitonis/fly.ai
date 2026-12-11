// domainAgeDays: a site on shared hosting must not inherit the host's registration age.
// Run: node src/sources.test.ts (fetch is stubbed; no network).
import assert from "node:assert";
import { domainAgeDays } from "./sources.ts";

const asked: string[] = [];
globalThis.fetch = (async (url: string) => {
  asked.push(String(url));
  return { ok: true, json: async () => ({ events: [{ eventAction: "registration", eventDate: "2013-01-01T00:00:00Z" }] }) };
}) as typeof fetch;

const now = Date.parse("2026-12-11T00:00:00Z");
const age2013 = Math.round((now - Date.parse("2013-01-01T00:00:00Z")) / 86_400_000);

// a token launched yesterday on free shared hosting: age unknown, not the host's ~14 years
assert.equal(await domainAgeDays("brandnewtoken.github.io", now), null);
assert.equal(await domainAgeDays("brandnewtoken.vercel.app", now), null);
assert.equal(await domainAgeDays("www.brandnewtoken.pages.dev", now), null);
assert.deepEqual(asked, []);   // RDAP is never even asked about the host

// a project's own domain still gets its real age, incl. a two-part public suffix (#317)
assert.equal(Math.round((await domainAgeDays("www.example.com", now))!), age2013);
assert.equal(Math.round((await domainAgeDays("www.example.co.uk", now))!), age2013);
assert.deepEqual(asked, ["https://rdap.org/domain/example.com", "https://rdap.org/domain/example.co.uk"]);

console.log("sources.test.ts: all passed");
