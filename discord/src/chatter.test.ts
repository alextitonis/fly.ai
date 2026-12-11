// Run: node src/chatter.test.ts (no dependencies; Node strips the types)
import assert from "node:assert/strict";
import { relevant, type Post } from "./chatter.ts";

const post = (text: string): Post => ({ text, author: "someone", followers: 0, likes: 0, views: 0, replies: 0, at: null, born: null });

// a strong term inside a longer one is another token / another account, not this one
assert.equal(relevant(post("$FLYAI is pumping"), "Fly", ["$FLY"]), false);
assert.equal(relevant(post("@flyaiworld posted"), "Fly", ["@fly"]), false);
assert.equal(relevant(post("@fly_ai posted"), "Fly", ["@fly"]), false);
// the term standing on its own still counts, wherever in the post it stands
assert.equal(relevant(post("$FLY is pumping"), "Fly", ["$FLY"]), true);
assert.equal(relevant(post("buying $FLY, nice"), "Fly", ["$FLY"]), true);
assert.equal(relevant(post("@fly posted"), "Fly", ["@fly"]), true);
assert.equal(relevant(post("$FLYAI and $FLY both moved"), "Fly", ["$FLY"]), true);
assert.equal(relevant(post("contract 0xabc123 here"), "Fly", ["0xabc123"]), true);
assert.equal(relevant(post("nothing about it"), "Fly", ["$FLY"]), false);

console.log("chatter.test.ts: all passed");
