// The research log must record the verdict the card finally shows: log()
// ran before the site read, so a site Fly Scan called dangerous upgraded
// the card to red while the logged row kept the earlier level — and the
// tally and "last time" then read the stale level.
//
// The command reads the chain and the site through its sibling modules,
// so these tests stub those modules with mock.module, which needs:
//   node --experimental-test-module-mocks --test test/research.test.ts
// Without the flag the tests skip instead of failing the suite.
import { mock, test } from "node:test";
import assert from "node:assert/strict";

const hasModuleMocks = typeof (mock as { module?: unknown }).module === "function";
const skipWithoutMocks = hasModuleMocks ? false : "needs node --experimental-test-module-mocks";

type Logged = { symbol: string; chain: string; ca: string; level: string; price: number | null; liq: number | null };
const logged: Logged[] = [];
const siteReads: string[] = [];
const edits: unknown[] = [];
const replies: unknown[] = [];

let siteVerdict: string | null = "danger";
let withWebsite = true;
let grade: { level: string; bad: string[]; careful: string[]; good: string[]; notes: string[] };

const facts = () => ({
  query: "TEST",
  token: {
    name: "Test", symbol: "TEST", chain: "base",
    ca: "0x0000000000000000000000000000000000000001",
    price: "1.5", url: "https://example.com/token", ageH: 100,
  },
  verdict: { mcap: 100000, liq: 50000, vol24: 10000, holders: 100, why: [] },
  deep: withWebsite ? { website: "https://example.com" } : {},
});

class FakeEmbed {
  fields: { name: string; value: string }[] = [];
  setColor() { return this; }
  setTitle() { return this; }
  setDescription() { return this; }
  setURL() { return this; }
  setThumbnail() { return this; }
  addFields(...f: { name: string; value: string }[]) { this.fields.push(...f); return this; }
  setFields(f: { name: string; value: string }[]) { this.fields = f; return this; }
  setFooter() { return this; }
  toJSON() { return { fields: this.fields }; }
}

if (hasModuleMocks) {
  (mock as { module: (spec: string, opts: object) => void }).module("../src/research.ts", {
    cache: false,
    namedExports: {
      bundle: () => ({ level: "clean", line: "clean" }),
      exactTarget: () => ({ kind: "token", value: "TEST" }),
      gather: async () => facts(),
      grade: () => grade,
    },
  });
  (mock as { module: (spec: string, opts: object) => void }).module("../src/format.ts", {
    cache: false,
    namedExports: { embed: () => new FakeEmbed(), usd: (n: number) => `$${n}` },
  });
  (mock as { module: (spec: string, opts: object) => void }).module("../src/alpha.ts", { cache: false, namedExports: { tokenLinks: () => [] } });
  (mock as { module: (spec: string, opts: object) => void }).module("../src/deskfeed.ts", {
    cache: false,
    namedExports: { deskLine: () => null, toDesk: async () => null },
  });
  (mock as { module: (spec: string, opts: object) => void }).module("../src/chatter.ts", {
    cache: false,
    namedExports: {
      canRead: () => true, chatter: async () => null,
      readsBackAt: () => 0, readsReady: async () => {}, readsSpent: () => false,
    },
  });
  (mock as { module: (spec: string, opts: object) => void }).module("../src/track.ts", {
    cache: false,
    namedExports: {
      before: async () => null,
      log: async (r: Logged) => { logged.push(r); },
    },
  });
  (mock as { module: (spec: string, opts: object) => void }).module("../src/commands/scan.ts", {
    cache: false,
    namedExports: {
      scan: { run: async () => {} },
      siteRead: async (url: string) => {
        siteReads.push(url);
        return siteVerdict === null ? null
          : { url, verdict: siteVerdict, title: "Example", text: "t", summary: "bad site", findings: ["bad stuff"], link: "https://scan.example/r/1" };
      },
    },
  });
}

const mod = hasModuleMocks ? await import("../src/commands/research.ts") : null;

const note = { edit: async (payload: unknown) => { edits.push(payload); } };
const message = (authorId: string) => ({
  author: { id: authorId },
  reply: async (payload: unknown) => { replies.push(payload); return note; },
});

const freshGrade = () => { grade = { level: "careful", bad: [], careful: [], good: [], notes: [] }; };

test("a dangerous site upgrades the logged level to red", { skip: skipWithoutMocks }, async () => {
  assert.ok(mod);
  freshGrade();
  siteVerdict = "danger"; withWebsite = true;
  logged.length = 0; siteReads.length = 0;
  await mod.research.run(message("u-red") as never, ["TEST"]);
  assert.equal(siteReads.length, 1, "the site is read");
  assert.equal(logged.length, 1, "one row is logged");
  assert.equal(logged[0]!.level, "red");
  assert.equal(logged[0]!.ca, "0x0000000000000000000000000000000000000001");
});

test("a clean site logs the graded level", { skip: skipWithoutMocks }, async () => {
  assert.ok(mod);
  freshGrade();
  siteVerdict = "ok"; withWebsite = true;
  logged.length = 0;
  await mod.research.run(message("u-clean") as never, ["TEST"]);
  assert.equal(logged.length, 1);
  assert.equal(logged[0]!.level, "careful");
});

test("no site to read logs the graded level without a site read", { skip: skipWithoutMocks }, async () => {
  assert.ok(mod);
  freshGrade();
  withWebsite = false;
  logged.length = 0; siteReads.length = 0;
  await mod.research.run(message("u-nosite") as never, ["TEST"]);
  assert.equal(siteReads.length, 0, "no site read is attempted");
  assert.equal(logged.length, 1);
  assert.equal(logged[0]!.level, "careful");
});
