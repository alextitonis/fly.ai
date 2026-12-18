import assert from "node:assert/strict";
import { test } from "node:test";
import { exactTarget } from "./research.ts";

test("exactTarget: a subdomain of x.com is a site, not the X account in its path", () => {
  assert.deepEqual(exactTarget("check foo.x.com/bar"), { kind: "site", value: "foo.x.com/bar" });
  assert.deepEqual(exactTarget("check api.twitter.com/bar"), { kind: "site", value: "api.twitter.com/bar" });
  // X itself, with or without its usual subdomains, still reads as the account
  assert.deepEqual(exactTarget("check x.com/bar"), { kind: "x", value: "bar" });
  assert.deepEqual(exactTarget("check https://www.x.com/bar"), { kind: "x", value: "bar" });
  assert.deepEqual(exactTarget("check mobile.twitter.com/bar"), { kind: "x", value: "bar" });
});
