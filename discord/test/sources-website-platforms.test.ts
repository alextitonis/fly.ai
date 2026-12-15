import assert from "node:assert/strict";
import test from "node:test";
import { websiteOf } from "../src/sources.ts";

// A token lists profile and listing pages on other platforms beside its own links (DexScreener's extra
// links, GeckoTerminal's websites, the X profile's website field, with their labels discarded). A
// Facebook page, a link-aggregator page or an app-store listing is not the project's site: its domain's
// age must not read as the project's track record, and Fly Scan must not scan it as the project's site.
test("a social profile page is not the project's website, so its domain age is not the project's", () => {
  assert.equal(websiteOf(["https://www.facebook.com/sometoken", "https://x.com/sometoken"]), null);
  assert.equal(websiteOf(["https://www.reddit.com/r/sometoken/"]), null);
  assert.equal(websiteOf(["https://discordapp.com/invite/abc123"]), null);
});

test("a link-aggregator or shortener page is not the project's website", () => {
  assert.equal(websiteOf(["https://beacons.ai/sometoken"]), null);
  assert.equal(websiteOf(["https://bio.link/sometoken"]), null);
  assert.equal(websiteOf(["https://bit.ly/sometoken-site"]), null);
});

test("an app-store listing or a platform-hosted page is not the project's website", () => {
  assert.equal(websiteOf(["https://play.google.com/store/apps/details?id=com.sometoken"]), null);
  assert.equal(websiteOf(["https://apps.apple.com/us/app/sometoken/id123"]), null);
  assert.equal(websiteOf(["https://sites.google.com/view/sometoken"]), null);
  assert.equal(websiteOf(["https://www.notion.so/Sometoken-abc123"]), null);
});

test("a platform page listed before the real site does not hide the real site", () => {
  assert.equal(websiteOf(["https://sometoken.substack.com/p/launch", "https://brandnew-token.xyz"]), "https://brandnew-token.xyz");
  assert.equal(websiteOf(["https://sometoken.notion.site/whitepaper", "https://brandnew-token.xyz"]), "https://brandnew-token.xyz");
});

test("the project's own site still wins, and socials-only still reads as no site", () => {
  assert.equal(websiteOf(["https://oldproject.com", "https://x.com/oldproject"]), "https://oldproject.com");
  assert.equal(websiteOf(["https://x.com/onlysocial", "https://t.me/onlysocial", "https://linktr.ee/onlysocial"]), null);
  assert.equal(websiteOf(["https://sometoken.carrd.co"]), "https://sometoken.carrd.co");
});

test("a lookalike host is not the platform it imitates", () => {
  assert.equal(websiteOf(["https://facebook.com.evil.xyz/sometoken"]), "https://facebook.com.evil.xyz/sometoken");
  assert.equal(websiteOf(["https://notfacebook.com/sometoken"]), "https://notfacebook.com/sometoken");
  assert.equal(websiteOf(["https://beacons.ai.evil.xyz/sometoken"]), "https://beacons.ai.evil.xyz/sometoken");
});
