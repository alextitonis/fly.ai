"use strict";
// node --test docs/assets/bounties.test.js
// Saving a new bounty inserts a row whenever the POST carries no id
// (mine/src/bounties.ts save(): id -> update, no id -> insert, no dedupe),
// and the admin form only learns the new id after the POST returns. While
// that POST is in flight a second submit (double-click, Enter + click)
// must not send a second id-less save, or the same bounty is created twice.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "bounties.js"), "utf8")
  .replace(/^import .*$/m, 'const t = (k) => k; const locale = () => "en";');
const tick = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0)); };

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.listeners = {}; this.attrs = {};
    this.value = ""; this.hidden = false; this.disabled = false; this.textContent = ""; this.className = "";
    this.classList = { add() {}, remove() {} };
  }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; if (k === "value") this.value = v; }
  addEventListener(ev, fn) { this.listeners[ev] = fn; }
  scrollIntoView() {}
  querySelector() { return this._submit || null; }
}

const FIELDS = ["id", "title", "kind", "category", "status", "reward", "winners", "deadline", "summary", "details"];

function load(postImpl, formDataCtor) {
  const byId = {};
  const posts = [];
  const reply = (j, ok = true) => Promise.resolve({ ok, status: ok ? 200 : 400, json: () => Promise.resolve(j) });
  const af = new El("form");
  af.elements = Object.fromEntries(FIELDS.map((k) => [k, { value: "" }]));
  af._data = { id: "", title: "T", kind: "contest", category: "dev", status: "open",
    reward: "1", winners: "1", deadline: "", summary: "s", details: "" };
  af._submit = new El("button");
  byId.aform = af;
  const sandbox = {
    console, setTimeout, clearTimeout, URL, URLSearchParams,
    location: { hostname: "example.com", search: "", hash: "" },
    localStorage: { getItem: () => null },
    flyI18n: {},
    flyNav: { MINE_API: "https://mine.example", session: () => null },
    FormData: formDataCtor || class { constructor(f) { this._e = Object.entries(f._data); } [Symbol.iterator]() { return this._e[Symbol.iterator](); } },
    document: {
      getElementById: (id) => byId[id] || (byId[id] = new El("div")),
      createElement: (tag) => new El(tag),
    },
    fetch: (url, opts) => {
      if (opts && opts.method === "POST") { posts.push(JSON.parse(opts.body)); return postImpl(posts.length); }
      if (url.endsWith("/api/admin/bounties")) return reply({ bounties: [], entries: [], blocked: [] });
      return reply({ bounties: [], explorer: "" });
    },
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(`__done = (async () => { ${SRC} })();`, sandbox);
  return { byId, af, posts, done: sandbox.__done };
}

test("a second submit while a new-bounty save is in flight does not create it twice", async () => {
  let release;
  const held = new Promise((r) => { release = r; });
  const h = load(() => held.then(() => ({ ok: true, status: 200, json: () => Promise.resolve({ id: 7, status: "open" }) })));
  await h.done; await tick();
  const submit = () => h.af.listeners.submit({ preventDefault() {} });
  submit();
  await tick();
  assert.strictEqual(h.posts.length, 1);
  assert.strictEqual(h.posts[0].id, undefined);
  submit(); // double-click / Enter reaching the handler must not insert a second copy
  await tick();
  assert.strictEqual(h.posts.length, 1);
  assert.match(h.byId.amsg.textContent, /already in flight/, "a dropped submit says why instead of vanishing silently");
  assert.strictEqual(h.af._submit.disabled, true, "save button disabled while the save is in flight");
  release();
  await tick();
  assert.strictEqual(h.af.elements.id.value, 7);
  assert.strictEqual(h.af._submit.disabled, false, "save button re-enabled after the save lands");
});

test("a failed save re-enables the form so it can be retried", async () => {
  const h = load((n) => n === 1
    ? Promise.resolve({ ok: false, status: 400, json: () => Promise.resolve({ error: "nope" }) })
    : new Promise(() => {}));
  await h.done; await tick();
  const submit = () => h.af.listeners.submit({ preventDefault() {} });
  submit();
  await tick();
  assert.strictEqual(h.posts.length, 1);
  assert.strictEqual(h.af._submit.disabled, false);
  submit();
  await tick();
  assert.strictEqual(h.posts.length, 2);
});

test("a synchronous throw building the payload does not wedge the form", async () => {
  let calls = 0;
  class FlakyFormData {
    constructor(f) {
      calls++;
      if (calls === 1) throw new Error("form data unavailable");
      this._e = Object.entries(f._data);
    }
    [Symbol.iterator]() { return this._e[Symbol.iterator](); }
  }
  const h = load(() => new Promise(() => {}), FlakyFormData);
  await h.done; await tick();
  const submit = () => h.af.listeners.submit({ preventDefault() {} });
  submit();
  await tick();
  assert.strictEqual(h.posts.length, 0, "the throw happened before any POST");
  assert.strictEqual(h.af._submit.disabled, false, "save button re-enabled after the payload throw");
  assert.match(h.byId.amsg.textContent, /form data unavailable/);
  submit(); // the guard must have been released, so a retry actually saves
  await tick();
  assert.strictEqual(h.posts.length, 1);
});
