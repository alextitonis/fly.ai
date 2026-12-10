// exactTarget must match a whole host, not a host that merely ends in the
// same letters: box.com contains "x.com", notopensea.io contains
// "opensea.io", and notdexscreener.com contains "dexscreener.com".
import { test } from "node:test";
import assert from "node:assert/strict";
import { exactTarget } from "../src/research.ts";

test("a lookalike host is not read as X, OpenSea or DexScreener", () => {
  assert.notEqual(exactTarget("check https://box.com/someproject")?.kind, "x");
  assert.notEqual(exactTarget("check https://max.com/someproject")?.kind, "x");
  assert.notEqual(exactTarget("check https://www.box.com/someproject")?.kind, "x");
  assert.notEqual(exactTarget("check https://notopensea.io/collection/foo")?.kind, "nft");
  assert.notEqual(
    exactTarget("check https://notdexscreener.com/solana/So11111111111111111111111111111111111111112")?.kind,
    "token",
  );
});

test("the real hosts still match, bare, www and subdomain", () => {
  assert.deepEqual(exactTarget("check https://x.com/someproject"), { kind: "x", value: "someproject" });
  assert.deepEqual(exactTarget("check www.twitter.com/@someproject"), { kind: "x", value: "someproject" });
  assert.deepEqual(exactTarget("check mobile.twitter.com/someproject"), { kind: "x", value: "someproject" });
  assert.deepEqual(exactTarget("check https://opensea.io/collection/foo"), { kind: "nft", value: "foo" });
  assert.deepEqual(
    exactTarget("check https://dexscreener.com/robinhood/0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C"),
    { kind: "token", value: "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C" },
  );
});

test("hosts wrapped in message punctuation, and protocol-relative links, still match", () => {
  assert.deepEqual(exactTarget("check `x.com/someproject`"), { kind: "x", value: "someproject" });
  assert.deepEqual(exactTarget("check [x.com/someproject]"), { kind: "x", value: "someproject" });
  assert.deepEqual(exactTarget("check,x.com/someproject"), { kind: "x", value: "someproject" });
  assert.deepEqual(exactTarget("check `opensea.io/collection/foo`"), { kind: "nft", value: "foo" });
  assert.deepEqual(exactTarget("//x.com/someproject"), { kind: "x", value: "someproject" });
  assert.notEqual(exactTarget("check https://evil-x.com/someproject")?.kind, "x");
  assert.notEqual(exactTarget("check https://evil.com/x.com/someproject")?.kind, "x");
});
