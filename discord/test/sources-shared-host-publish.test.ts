import assert from "node:assert/strict";
import test from "node:test";
import { domainAgeDays, websiteOf } from "../src/sources.ts";

// A token whose site is published on someone else's platform lists a platform subdomain as its
// website: mytoken.myshopify.com, mytoken.on-fleek.app, a docs site on mintlify.app, a demo on
// hf.space. The page is the project's, so the URL stays its website (Fly Scan still scans it), but
// the platform domain's registration date is the platform's, not the project's: appspot.com
// (registered 2005-03-10) must not read as a 21-year track record for a token launched yesterday.
// These hosts hand subdomains to anyone, like the vercel.app / wixsite.com entries already in
// SHARED_HOST, so their age is not read.
test("a platform-published site earns no domain age from the platform", async () => {
  assert.equal(await domainAgeDays("mytoken.myshopify.com"), null);
  assert.equal(await domainAgeDays("mytoken.appspot.com"), null);
  assert.equal(await domainAgeDays("mytoken.azurewebsites.net"), null);
  assert.equal(await domainAgeDays("mytoken.godaddysites.com"), null);
  assert.equal(await domainAgeDays("main.mytoken.amplifyapp.com"), null);
  assert.equal(await domainAgeDays("mytoken.hashnode.dev"), null);
  assert.equal(await domainAgeDays("mytoken.streamlit.app"), null);
  assert.equal(await domainAgeDays("mytoken-mytoken.hf.space"), null);
  assert.equal(await domainAgeDays("mytoken.mintlify.app"), null);
  assert.equal(await domainAgeDays("mytoken.on-fleek.app"), null);
});

test("the platform URL is still the project's website, so Fly Scan keeps its target", () => {
  assert.equal(websiteOf(["https://mytoken.myshopify.com/", "https://x.com/mytoken"]), "https://mytoken.myshopify.com/");
  assert.equal(websiteOf(["https://mytoken.on-fleek.app/"]), "https://mytoken.on-fleek.app/");
  assert.equal(websiteOf(["https://mytoken-mytoken.hf.space/"]), "https://mytoken-mytoken.hf.space/");
});

test("hosts already treated as shared still earn no age", async () => {
  assert.equal(await domainAgeDays("mytoken.vercel.app"), null);
  assert.equal(await domainAgeDays("mytoken.wixsite.com"), null);
  assert.equal(await domainAgeDays("mytoken.framer.website"), null);
});
