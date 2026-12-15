import assert from "node:assert/strict";
import test from "node:test";
import { domainAgeDays, websiteOf } from "../src/sources.ts";

// Same class as #820/#781 (applied on main): five more publish platforms hand subdomains to
// anyone, so their registration dates are the platforms', not a project's track record.
// pythonanywhere.com (registered 2011-03-24) must not read as a 15-year track record for a
// token whose site is mytoken.pythonanywhere.com. Registration dates read live via rdap.org
// 2026-12-15; pythonanywhere.com, srht.site and zeabur.app are in the Public Suffix List
// private section, and Koyeb / Cargo docs describe the auto-assigned user subdomains.
test("a platform-published site earns no domain age from the platform", async () => {
  assert.equal(await domainAgeDays("mytoken-mytoken.koyeb.app"), null);
  assert.equal(await domainAgeDays("mytoken.pythonanywhere.com"), null);
  assert.equal(await domainAgeDays("mytoken.srht.site"), null);
  assert.equal(await domainAgeDays("mytoken.cargo.site"), null);
  assert.equal(await domainAgeDays("main.mytoken.zeabur.app"), null);
});

test("the platform URL is still the project's website, so Fly Scan keeps its target", () => {
  assert.equal(websiteOf(["https://mytoken.pythonanywhere.com/", "https://x.com/mytoken"]), "https://mytoken.pythonanywhere.com/");
  assert.equal(websiteOf(["https://mytoken.cargo.site/"]), "https://mytoken.cargo.site/");
  assert.equal(websiteOf(["https://mytoken-mytoken.koyeb.app/"]), "https://mytoken-mytoken.koyeb.app/");
});

test("hosts already treated as shared still earn no age", async () => {
  assert.equal(await domainAgeDays("mytoken.vercel.app"), null);
  assert.equal(await domainAgeDays("mytoken.myshopify.com"), null);
  assert.equal(await domainAgeDays("mytoken.framer.website"), null);
});
