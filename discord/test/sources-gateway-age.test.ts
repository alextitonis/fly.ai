import assert from "node:assert/strict";
import test from "node:test";
import { domainAgeDays, websiteOf } from "../src/sources.ts";

// A token whose site lives on IPFS or Arweave lists a gateway URL as its website. The content is
// the project's, so the URL stays its website (Fly Scan still scans it), but the gateway domain's
// registration date is the gateway's, not the project's: dweb.link (2017) must not read as a
// nine-year track record for a token launched yesterday.
test("a subdomain-gateway site earns no domain age from the gateway", async () => {
  assert.equal(await domainAgeDays("bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi.ipfs.dweb.link"), null);
  assert.equal(await domainAgeDays("bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi.ipfs.cf-ipfs.com"), null);
  assert.equal(await domainAgeDays("mytoken.mypinata.cloud"), null);
  assert.equal(await domainAgeDays("mytoken.eth.link"), null);
});

test("a path-gateway site earns no domain age from the gateway", async () => {
  assert.equal(await domainAgeDays("cloudflare-ipfs.com"), null);
  assert.equal(await domainAgeDays("gateway.pinata.cloud"), null);
  assert.equal(await domainAgeDays("arweave.net"), null);
  assert.equal(await domainAgeDays("ipfs.io"), null);
});

test("the gateway URL is still the project's website, so Fly Scan keeps its target", () => {
  const gw = "https://bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi.ipfs.dweb.link/";
  assert.equal(websiteOf([gw, "https://x.com/mytoken"]), gw);
  assert.equal(websiteOf(["https://ipfs.io/ipfs/bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"]), "https://ipfs.io/ipfs/bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi");
});

test("a shared host still reads as no age, as before", async () => {
  assert.equal(await domainAgeDays("mytoken.vercel.app"), null);
});
