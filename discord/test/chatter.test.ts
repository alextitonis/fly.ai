// A post found by name only counts if it carries a strong term whole:
// "$FLY" must not match a post about "$FLYAI", nor "@fly" one about "@flyai".
import { test } from "node:test";
import assert from "node:assert/strict";
import { relevant, type Post } from "../src/chatter.ts";

const post = (text: string): Post => ({ text, author: "a", followers: null, likes: 0, views: 0, replies: 0, at: null, born: null });

test("a strong term that is only a prefix of a longer ticker or handle is not relevant", () => {
  assert.equal(relevant(post("$FLYAI to the moon"), "Fly", ["$FLY"]), false);
  assert.equal(relevant(post("gm @flyai"), "Fly", ["@fly"]), false);
  assert.equal(relevant(post("$FLY to the moon"), "Fly", ["$FLY"]), true);
  assert.equal(relevant(post("gm @fly, nice work"), "Fly", ["@fly"]), true);
  assert.equal(relevant(post("contract 0xabc123 is live"), "Fly", ["0xabc123"]), true);
  assert.equal(relevant(post("contract 0xabc1234 is live"), "Fly", ["0xabc123"]), false);
});
