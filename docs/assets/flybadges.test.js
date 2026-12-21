// node --test docs/assets/flybadges.test.js
// The account-menu badge popup names every badge the server returns, including the
// newer ones (champion, the Flyverse and Fly Box badges) — not their raw keys.
const { test } = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

function makeEl(tag) {
  return {
    tag, children: [], textContent: "", className: "", href: "", src: "", width: 0, height: 0,
    append(...kids) { this.children.push(...kids.flat()); },
    replaceChildren(...kids) { this.children = kids.flat(); },
    setAttribute() {}, addEventListener() {}, remove() {}, focus() {},
  };
}

async function loadPopup() {
  const badges = [
    { key: "larva", id: 1, state: "held" },
    { key: "champion", id: 13, state: "held" },
    { key: "fvtester", id: 14, state: "held" },
    { key: "fvcreator", id: 15, state: "held" },
    { key: "fvace", id: 16, state: "held" },
    { key: "boxopener", id: 17, state: "held" },
    { key: "boxhoarder", id: 18, state: "held" },
    { key: "jackpot", id: 19, state: "held" },
  ];
  const fetchStub = async (url) => {
    const u = String(url);
    if (u.endsWith("/api/badges/me")) return { ok: true, json: async () => ({ on: true, badges }) };
    if (u.endsWith("/api/badges/leaderboard")) return { ok: true, json: async () => ({ total: 10 }) };
    return { ok: true, json: async () => ({ badges: badges.map((b) => ({ key: b.key, claimed: 1 })) }) };
  };
  const sandbox = {
    console, URL, URLSearchParams, fetch: fetchStub,
    location: { hostname: "flyaiworld.com", search: "" },
    document: {
      currentScript: null,
      createElement: (tag) => makeEl(tag),
      head: makeEl("head"), body: makeEl("body"),
      addEventListener() {}, removeEventListener() {},
    },
  };
  sandbox.window = sandbox;
  const src = fs.readFileSync(process.env.FLYBADGES_SRC || path.join(__dirname, "flybadges.js"), "utf8");
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  sandbox.flyBadges.open({ token: "tok" });
  await new Promise((r) => setTimeout(r, 20));
  const texts = [];
  const walk = (e) => { if (!e || typeof e !== "object") return; if (e.textContent) texts.push(e.textContent); (e.children || []).forEach(walk); };
  walk(sandbox.document.body);
  return texts;
}

test("newer badges show their names, not their raw keys", async () => {
  const texts = await loadPopup();
  for (const name of ["Larva", "League Champion", "Flyverse Tester", "Flyverse Creator", "Flyverse Ace",
    "Box Opener", "Box Hoarder", "Jackpot"]) {
    assert.ok(texts.includes(name), `popup shows "${name}" (got: ${texts.join(" | ")})`);
  }
  for (const key of ["champion", "fvtester", "fvcreator", "fvace", "boxopener", "boxhoarder", "jackpot"]) {
    assert.ok(!texts.includes(key), `popup does not show the raw key "${key}"`);
  }
});
