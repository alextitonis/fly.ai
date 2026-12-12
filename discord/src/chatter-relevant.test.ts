import assert from "node:assert/strict";

import { relevant, type Post } from "./chatter.ts";

const post = (text: string): Post => ({ text, author: "x", followers: 1, likes: 0, views: 0, replies: 0, at: null, born: null });
const CA = "0x00000000000000000000000000000000000000aa";

assert.equal(relevant(post("$FLYAI to the moon"), "Fly", ["$FLY", CA]), false);
assert.equal(relevant(post("$FLY to the moon"), "Fly", ["$FLY", CA]), true);
assert.equal(relevant(post("gm @flyaiworld"), "Fly", ["@fly"]), false);
assert.equal(relevant(post("gm @fly"), "Fly", ["@fly"]), true);
assert.equal(relevant(post(`chart https://dexscreener.com/base/${CA}`), "Fly", ["$FLY", CA]), true);
assert.equal(relevant(post("Flytoken is shipping"), "Flytoken", ["$FLY"]), true);
