// handleOf: a token's listed "twitter" social must be on X itself — a lookalike host
// (notx.com, faketwitter.com) or an x.com path on someone else's site is not the
// project's X account, and must not be read and presented as it.
// Run: node src/research.test.ts (no network).
import assert from "node:assert";
import { handleOf } from "./research.ts";

// lookalike hosts and foreign paths name no X handle
assert.equal(handleOf("https://notx.com/@someone"), null);
assert.equal(handleOf("https://faketwitter.com/@someone"), null);
assert.equal(handleOf("https://evil.example/x.com/@someone"), null);
assert.equal(handleOf("https://x.com.evil.example/@someone"), null);
// a second "//" in a foreign path is not a scheme separator
assert.equal(handleOf("https://evil.example//x.com/@someone"), null);
assert.equal(handleOf("https://evil.example/path//twitter.com/fly"), null);
// a handle longer than X allows is not truncated into somebody else's
assert.equal(handleOf("https://x.com/abcdefghijklmnop"), null);

// real X links still read, with or without scheme, @, or the usual subdomains
assert.equal(handleOf("https://x.com/@fly"), "fly");
assert.equal(handleOf("https://twitter.com/fly"), "fly");
assert.equal(handleOf("https://www.x.com/fly"), "fly");
assert.equal(handleOf("https://mobile.twitter.com/fly"), "fly");
assert.equal(handleOf("x.com/fly"), "fly");
assert.equal(handleOf("https://x.com/i/status/1"), "i");

console.log("research.test.ts: all passed");
