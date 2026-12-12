import assert from "node:assert/strict";
import { domainAgeDays } from "./sources.ts";

let asked = 0;
globalThis.fetch = async () => { asked++; throw new Error("must not ask RDAP about a shared host"); };
for (const host of ["newtoken.blogspot.com", "newtoken.wordpress.com", "newtoken.tumblr.com", "newtoken.wixsite.com"])
  assert.equal(await domainAgeDays(host), null);
assert.equal(asked, 0);
