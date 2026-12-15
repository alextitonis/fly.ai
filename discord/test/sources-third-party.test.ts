import assert from "node:assert/strict";
import test from "node:test";
import { websiteOf } from "../src/sources.ts";

// A token lists pages about itself beside its own links: its launchpad page, an explorer or data
// page, a marketplace collection. Those pages are not the project's site. Picking one as the
// website credits the platform domain's age as the project's track record (four.meme, registered
// 2024-06-12, reads as "over 2 years old" for a token launched yesterday), hides the project's own site
// listed after it, and sends Fly Scan to scan the platform's page as "Its website".
test("launchpad, explorer, data and marketplace pages are not the project's website", () => {
  assert.equal(websiteOf(["https://four.meme/token/0x1111111111111111111111111111111111111111"]), null);
  assert.equal(websiteOf(["https://letsbonk.fun/token/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"]), null);
  assert.equal(websiteOf(["https://www.bonk.fun/token/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"]), null);
  assert.equal(websiteOf(["https://solana.fm/address/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"]), null);
  assert.equal(websiteOf(["https://tronscan.org/#/token20/TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"]), null);
  assert.equal(websiteOf(["https://dex.guru/token/0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"]), null);
  assert.equal(websiteOf(["https://gmgn.ai/sol/token/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"]), null);
  assert.equal(websiteOf(["https://magiceden.io/marketplace/mad_lads"]), null);
});

test("a third-party page listed first does not shadow the project's own site", () => {
  const own = "https://owntoken.xyz/";
  assert.equal(websiteOf(["https://four.meme/token/0x1111111111111111111111111111111111111111", own]), own);
  assert.equal(websiteOf(["https://solana.fm/address/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", own]), own);
});

test("the project's own site is still picked, and lookalike hosts are untouched", () => {
  assert.equal(websiteOf(["https://x.com/owntoken", "https://owntoken.xyz/"]), "https://owntoken.xyz/");
  assert.equal(websiteOf(["https://four.meme.evil.xyz/"]), "https://four.meme.evil.xyz/");
  assert.equal(websiteOf(["https://xfour.meme/"]), "https://xfour.meme/");
  assert.equal(websiteOf(["https://solana.fm.evil.com/"]), "https://solana.fm.evil.com/");
  assert.equal(websiteOf(["https://notletsbonk.fun/"]), "https://notletsbonk.fun/");
});

test("already-excluded platforms stay excluded", () => {
  assert.equal(websiteOf(["https://pump.fun/coin/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"]), null);
  assert.equal(websiteOf(["https://solscan.io/token/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"]), null);
  assert.equal(websiteOf(["https://opensea.io/collection/mad-lads"]), null);
});
