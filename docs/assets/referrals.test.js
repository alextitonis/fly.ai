"use strict";
// node --test docs/assets/referrals.test.js
// Setting a referrer is once-only and can never be changed
// (mine/src/referrals.ts: POST /api/referral, 409 once set). While that POST
// is in flight the form must not send a second, corrected code: whichever
// request lands first would lock in forever.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "referrals.js"), "utf8")
  .replace(/^import .*$/m, 'const t = (k) => k; const locale = () => "en";');
const tick = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0)); };

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.listeners = {}; this.attrs = {};
    this.value = ""; this.hidden = false; this.disabled = false; this.textContent = ""; this.className = "";
  }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; if (k === "value") this.value = v; }
  addEventListener(ev, fn) { this.listeners[ev] = fn; }
  select() {}
  find(tag) {
    for (const c of this.children) {
      if (c instanceof El) { if (c.tag === tag) return c; const hit = c.find(tag); if (hit) return hit; }
    }
    return null;
  }
}

const ME = {
  link: "/?ref=me", code: "me", total: 0, real: 0,
  tier: { at: 0, cut_pct: 0.5 }, next: null,
  earned: { total_usd: 0, wallet_usd: 0, desk_usd: 0, mining_usd: 0 },
  referrer: null, can_set: true, referred: [], recent: [],
};

function load(postImpl) {
  const byId = {};
  const posts = [];
  const reply = (j, ok = true) => Promise.resolve({ ok, status: ok ? 200 : 409, json: () => Promise.resolve(j) });
  const sandbox = {
    console, setTimeout, clearTimeout, URL, URLSearchParams,
    location: { hostname: "example.com", search: "" },
    localStorage: { getItem: () => null },
    navigator: {},
    flyI18n: {},
    flyNav: { MINE_API: "https://mine.example", session: () => ({ token: "tok" }) },
    document: {
      getElementById: (id) => byId[id] || (byId[id] = new El("div")),
      createElement: (tag) => new El(tag),
      execCommand: () => {},
    },
    fetch: (url, opts) => {
      if (url.endsWith("/api/referral/tiers")) return reply({ tiers: [{ at: 0, cut_pct: 0.5, fee_discount: 0 }] });
      if (opts && opts.method === "POST") { posts.push(JSON.parse(opts.body)); return postImpl(posts.length); }
      return reply(ME);
    },
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(`__done = (async () => { ${SRC} })();`, sandbox);
  return { byId, posts, done: sandbox.__done };
}

async function form(h) {
  await h.done; await tick();
  const box = h.byId["ref-by"];
  return { input: box.find("input"), go: box.find("button") };
}

test("a corrected code typed while the set POST is pending is not sent as a second set", async () => {
  let release;
  const held = new Promise((r) => { release = r; });
  const h = load(() => held.then(() => ({ ok: true, status: 200, json: () => Promise.resolve({ ...ME, referrer: { name: "First", via: "profile" }, can_set: false }) })));
  const { input, go } = await form(h);
  input.value = "first";
  go.listeners.click();
  await tick();
  assert.strictEqual(h.posts.length, 1);
  assert.strictEqual(go.disabled, true, "button disabled while the once-only set is in flight");
  assert.strictEqual(input.disabled, true, "input disabled while the once-only set is in flight");
  input.value = "second";
  go.listeners.click(); // even a click that reaches the handler must not race the first set
  await tick();
  assert.strictEqual(h.posts.length, 1);
  assert.deepStrictEqual(h.posts[0], { code: "first", via: "profile" });
  release();
  await tick();
});

test("a failed set re-enables the form so it can be retried", async () => {
  const h = load((n) => n === 1
    ? Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({ error: "no one has that code" }) })
    : new Promise(() => {}));
  const { input, go } = await form(h);
  input.value = "nope";
  go.listeners.click();
  await tick();
  assert.strictEqual(h.posts.length, 1);
  assert.strictEqual(go.disabled, false);
  assert.strictEqual(input.disabled, false);
  input.value = "real";
  go.listeners.click();
  await tick();
  assert.strictEqual(h.posts.length, 2);
  assert.strictEqual(h.posts[1].code, "real");
});

test("a re-render failure after a successful set does not re-enable the form", async () => {
  // POST succeeds server-side (referrer locked in) but the response shape
  // makes render() throw (tiles reads me.tier.cut_pct): the form must stay
  // disabled, since a retry would only hit the once-only 409.
  const h = load(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ...ME, tier: null, referrer: { name: "First", via: "profile" }, can_set: false }) }));
  const { input, go } = await form(h);
  input.value = "first";
  go.listeners.click();
  await tick();
  assert.strictEqual(h.posts.length, 1);
  assert.strictEqual(go.disabled, true, "button stays disabled after a successful set");
  assert.strictEqual(input.disabled, true, "input stays disabled after a successful set");
  go.listeners.click();
  await tick();
  assert.strictEqual(h.posts.length, 1, "no retry POST is sent");
});
