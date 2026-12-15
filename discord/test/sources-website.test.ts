import assert from "node:assert/strict";
import test from "node:test";
import { websiteOf } from "../src/sources.ts";

// A token lists pages about itself beside its own links (DexScreener's extra links, GeckoTerminal's
// websites, the X profile's website field). A data page, a launchpad coin page or an explorer page is
// not the project's site: its domain's age must not read as the project's track record, and Fly Scan
// must not scan it as the project's site.
test("a CoinMarketCap page is not the project's website, so its domain age is not the project's", () => {
  assert.equal(websiteOf(["https://coinmarketcap.com/currencies/sometoken/", "https://x.com/sometoken"]), null);
});

test("a launchpad coin page listed before the real site does not hide the real site", () => {
  assert.equal(websiteOf(["https://pump.fun/coin/Abc123", "https://brandnew-token.xyz"]), "https://brandnew-token.xyz");
  assert.equal(websiteOf(["https://pump.fun/coin/Abc123"]), null);
});

test("explorer, swap and shared-doc pages are not the project's website", () => {
  assert.equal(websiteOf(["https://solscan.io/token/Abc123"]), null);
  assert.equal(websiteOf(["https://etherscan.io/token/0xabc"]), null);
  assert.equal(websiteOf(["https://raydium.io/swap/?inputMint=abc"]), null);
  assert.equal(websiteOf(["https://docs.google.com/document/d/abc"]), null);
  assert.equal(websiteOf(["https://forms.gle/abc"]), null);
});

test("the project's own site still wins, and socials-only still reads as no site", () => {
  assert.equal(websiteOf(["https://oldproject.com", "https://x.com/oldproject"]), "https://oldproject.com");
  assert.equal(websiteOf(["https://x.com/onlysocial", "https://t.me/onlysocial"]), null);
  assert.equal(websiteOf(["https://dexscreener.com/solana/abc"]), null);
});

test("a lookalike host is not the data page it imitates", () => {
  assert.equal(websiteOf(["https://coinmarketcap.com.evil.xyz/currencies/x"]), "https://coinmarketcap.com.evil.xyz/currencies/x");
  assert.equal(websiteOf(["https://notpump.fun/coin/abc"]), "https://notpump.fun/coin/abc");
});
