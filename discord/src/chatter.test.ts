import assert from "node:assert/strict";
import { signals, type Post } from "./chatter.ts";

const post = (author: string, text: string): Post => ({ author, text, followers: null, likes: 0, views: 0, replies: 0, at: null, born: null });
const copied = "this project will change everything soon";

assert.equal(signals([post("alice", copied), post("alice", copied)]).repeats, 0);
assert.equal(signals([post("alice", copied), post("Alice", copied), post("ALICE", copied)]).repeats, 0);
assert.equal(signals([post("alice", copied), post("bob", copied)]).repeats, 2);
assert.equal(signals([post("alice", copied), post("alice", copied), post("bob", copied)]).repeats, 3);
assert.equal(signals([post("alice", "short copy"), post("bob", "short copy")]).repeats, 0);
