import assert from "node:assert/strict";
import { test } from "node:test";
import { parseTargets } from "./alpha.ts";

test("a channel listed in both lists is one target, keeping its role ping", () => {
  assert.deepEqual(parseTargets("111", "222:333,111:444"), [
    { channelId: "111", role: "444" },
    { channelId: "222", role: "333" },
  ]);
  assert.deepEqual(parseTargets("111:444,111"), [{ channelId: "111", role: "444" }]);
  assert.deepEqual(parseTargets("111, 222:333"), [{ channelId: "111" }, { channelId: "222", role: "333" }]);
});
