"use strict";
// node --test docs/assets/pet-mobile.test.js
// Two notification toggles tapped before the first prefs POST lands must both
// stick: the server replaces the whole prefs object, so the second request
// has to carry the first toggle too.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "pet-mobile.js"), "utf8");
const tick = async () => { await new Promise((r) => setTimeout(r, 0)); await new Promise((r) => setTimeout(r, 0)); };

function load() {
  const els = new Map();
  const el = (id) => {
    if (!els.has(id)) els.set(id, {
      id, hidden: false, textContent: "", innerHTML: "", checked: false, dataset: {},
      classList: { toggle() {} }, _on: {},
      addEventListener(ev, fn) { this._on[ev] = fn; },
    });
    return els.get(id);
  };
  const boxes = ["trades", "money", "chat", "alpha"].map((kind) => {
    const b = el("box-" + kind); b.dataset.kind = kind; return b;
  });
  const posts = []; // {body, resolve, reject} for /api/push/prefs, held open
  const reply = (j) => Promise.resolve({ ok: true, json: () => Promise.resolve(j) });
  const fetchStub = (url, opts) => {
    if (url.includes("/api/push/prefs")) {
      return new Promise((resolve, reject) => posts.push({ body: JSON.parse(opts.body), resolve, reject }));
    }
    if (url.includes("/api/push/me")) return reply({ subscribed: true, prefs: { trades: true, money: true, chat: true, alpha: false } });
    if (url.includes("/api/pet/alpha")) return reply({ calls: [] });
    if (url.includes("/api/pet/wallet/")) return reply({ flies: [] });
    return reply({});
  };
  const reg = { pushManager: { getSubscription: () => Promise.resolve({ endpoint: "https://push.example/1" }) }, update: () => Promise.resolve() };
  const sandbox = {
    console, URLSearchParams, setInterval: () => 0, setTimeout, prompt: () => {},
    navigator: { userAgent: "Android", platform: "Linux", maxTouchPoints: 1, serviceWorker: { register: () => Promise.resolve(reg), ready: Promise.resolve(reg) } },
    document: {
      getElementById: el, hidden: false, addEventListener() {},
      querySelector: () => null,
      querySelectorAll: (sel) => (sel.includes("data-kind") ? boxes : []),
    },
    location: { origin: "https://fly.ai", search: "", reload() {} },
    matchMedia: () => ({ matches: false }),
    Notification: { permission: "granted", requestPermission: () => Promise.resolve("granted") },
    PushManager: function () {},
    fetch: fetchStub,
    addEventListener() {},
    flyNav: { MINE_API: "https://mine.example", MINE_READ: "https://mine.example", session: () => ({ wallet: "0xabc1234567", token: "tok" }) },
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  const toggle = (kind, checked) => {
    const b = boxes.find((x) => x.dataset.kind === kind);
    b.checked = checked;
    b._on.change();
  };
  return { posts, toggle, boxes };
}

test("a second toggle before the first prefs POST lands keeps the first toggle", async () => {
  const { posts, toggle } = load();
  await tick(); // loadSub: sub + prefs in
  toggle("alpha", true);   // alpha on…
  toggle("chat", false);   // …chat off, before the alpha POST answers
  assert.strictEqual(posts.length, 2);
  assert.deepStrictEqual(posts[1].body.prefs, { trades: true, money: true, chat: false, alpha: true });
});

test("a failed prefs POST reverts the box and the next toggle builds on the old prefs", async () => {
  const { posts, toggle, boxes } = load();
  await tick();
  toggle("alpha", true);
  posts[0].reject(new Error("offline"));
  await tick();
  assert.strictEqual(boxes.find((b) => b.dataset.kind === "alpha").checked, false);
  toggle("chat", false);
  assert.deepStrictEqual(posts[1].body.prefs, { trades: true, money: true, chat: false, alpha: false });
});
