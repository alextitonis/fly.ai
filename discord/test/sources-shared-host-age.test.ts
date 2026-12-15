import assert from "node:assert/strict";
import test from "node:test";
import { domainAgeDays, websiteOf } from "../src/sources.ts";

// A token whose site is a page on a site builder lists a builder subdomain as its website:
// mytoken.framer.app, mytoken.jimdosite.com. The page is the project's, so the URL stays its
// website (Fly Scan still scans it), but the builder domain's registration date is the builder's,
// not the project's: jimdosite.com (registered 2017-06-06) must not read as a nine-year track
// record for a token launched yesterday. These hosts hand subdomains to anyone, like the
// vercel.app / wixsite.com entries already in SHARED_HOST, so their age is not read.
test("a builder-subdomain site earns no domain age from the builder", async () => {
  assert.equal(await domainAgeDays("mytoken.framer.app"), null);
  assert.equal(await domainAgeDays("mytoken.deno.dev"), null);
  assert.equal(await domainAgeDays("mytoken.typedream.app"), null);
  assert.equal(await domainAgeDays("mytoken.softr.app"), null);
  assert.equal(await domainAgeDays("mytoken.codeberg.page"), null);
  assert.equal(await domainAgeDays("mytoken.w3spaces.com"), null);
  assert.equal(await domainAgeDays("mytoken.mystrikingly.com"), null);
  assert.equal(await domainAgeDays("mytoken.jimdosite.com"), null);
  assert.equal(await domainAgeDays("mytoken.webnode.page"), null);
});

test("the builder URL is still the project's website, so Fly Scan keeps its target", () => {
  assert.equal(websiteOf(["https://mytoken.framer.app/", "https://x.com/mytoken"]), "https://mytoken.framer.app/");
  assert.equal(websiteOf(["https://mytoken.jimdosite.com/"]), "https://mytoken.jimdosite.com/");
  assert.equal(websiteOf(["https://mytoken.codeberg.page/"]), "https://mytoken.codeberg.page/");
});

test("hosts already treated as shared still earn no age", async () => {
  assert.equal(await domainAgeDays("mytoken.vercel.app"), null);
  assert.equal(await domainAgeDays("mytoken.framer.website"), null);
  assert.equal(await domainAgeDays("mytoken.wixsite.com"), null);
});
