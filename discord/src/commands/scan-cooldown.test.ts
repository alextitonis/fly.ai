// A scan that never started (mine server down, allowance exhausted) must not burn the per-person
// one-scan-a-minute cooldown: the user can retry at once. Run: node --experimental-test-module-mocks --test src/commands/scan-cooldown.test.ts
import assert from "node:assert";
import { mock, test } from "node:test";

class Builder {
  setColor() { return this; } setTitle() { return this; } setURL() { return this; }
  setDescription() { return this; } addFields() { return this; } setFooter() { return this; }
}
mock.module("../data.ts", { exports: { SITE: "https://example.invalid" } });
mock.module("../format.ts", { exports: { embed: () => new Builder() } });
mock.module("../research.ts", { exports: { exactTarget: () => null } });

process.env.SCAN_BOT_TOKEN = "test-token";
let starts = 0;
globalThis.fetch = (async (url: string) => {
  if (String(url).includes("/api/scan/job/")) {
    return { ok: true, status: 200, json: async () => ({ status: "done", verdict: "clear", title: "Token", target: "0x0", report: { report: { summary: "ok", findings: [] } } }) };
  }
  starts++;
  if (starts === 1) return { ok: false, status: 500, json: async () => ({ error: "mine down" }) };
  if (starts === 3) throw Object.assign(new Error("The operation was aborted due to timeout"), { name: "TimeoutError" });
  return { ok: true, status: 200, json: async () => ({ id: "job1" }) };
}) as typeof fetch;

const { scan } = await import("./scan.ts");

test("a scan that fails to start does not consume the cooldown", async () => {
  const replies: string[] = [];
  const message = {
    author: { id: "user1" },
    reply: async (p: unknown) => {
      replies.push(typeof p === "string" ? p : JSON.stringify(p));
      return { edit: async () => ({}) };
    },
  };
  const addr = "0x" + "a".repeat(40);
  await scan.run(message as never, [addr]);
  assert.match(replies[0]!, /Couldn't start the scan/);
  await scan.run(message as never, [addr]);
  assert.equal(starts, 2, "second attempt should reach the scan API, not the cooldown");
  assert.doesNotMatch(replies.join("\n"), /One scan a minute/);
});

test("a start whose outcome is unknown (timeout) keeps the cooldown", async () => {
  const replies: string[] = [];
  const message = {
    author: { id: "user2" },
    reply: async (p: unknown) => {
      replies.push(typeof p === "string" ? p : JSON.stringify(p));
      return { edit: async () => ({}) };
    },
  };
  const addr = "0x" + "b".repeat(40);
  await scan.run(message as never, [addr]);   // POST may have created the job; the response timed out
  assert.match(replies[0]!, /Couldn't start the scan/);
  await scan.run(message as never, [addr]);
  assert.equal(starts, 3, "immediate retry must not POST a second job");
  assert.match(replies.join("\n"), /One scan a minute/);
});
