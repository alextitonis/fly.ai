"use strict";
// node --test docs/assets/ambassadors.test.js
// signedIn() had no ordering guard: it runs on load and on every
// "flyai-session" (sign-in / sign-out / wallet switch). A slow /me read for
// the previous wallet can land after the new wallet's and overwrite the
// application form with the old wallet's saved application - and since the
// submit reads the *current* session token, that stale form would then post
// under the new wallet. Sign-out also left the old form on screen.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = "(async () => {\n" + fs.readFileSync(path.join(__dirname, "ambassadors.js"), "utf8")
  .replace(/^import .*$/m, "") + "\n})();";   // t()/locale() stubbed below; wrap for top-level await
const tick = async () => { for (let i = 0; i < 30; i++) await new Promise((r) => setTimeout(r, 0)); };
const me = (name) => ({ ambassador: false, application: { name, x: "", telegram: "", lang: "en", community: "", why: "", at: "2026-12-01T00:00:00Z" } });

function load() {
  const listeners = {};
  const mkEl = (tag) => ({ tag, children: [], childNodes: [], attrs: {}, textContent: "", className: "", value: "", disabled: false,
    setAttribute(k, v) { this.attrs[k] = v; if (k === "value") this.value = v; },
    append(...kids) { this.children.push(...kids); this.childNodes.push(...kids); },
    replaceChildren(...kids) { this.children = kids; this.childNodes = kids; },
    addEventListener: (ev, fn) => { listeners[tag + ":" + ev] = fn; } });
  const els = { "amb-list": mkEl("div"), "amb-form": mkEl("div") };
  const prompt = mkEl("p"); prompt.textContent = "Sign in with your wallet to apply.";
  els["amb-form"].replaceChildren(prompt, mkEl("button"));
  let session = { wallet: "0xAAAA", token: "tokA" }, nextMe = me("Alice"), hold = false, release, failMe = false;
  const posts = [];
  const fetchStub = (url, opts) => {
    if (String(url).endsWith("/api/ambassadors"))
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ambassadors: [] }) });
    if (String(url).endsWith("/api/ambassadors/apply")) {
      posts.push({ body: JSON.parse(opts.body), token: opts.headers["x-flyai-session"] });
      return Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
    }
    if (failMe) return Promise.reject(new Error("network down"));
    const body = nextMe;
    const reply = () => Promise.resolve({ ok: true, json: () => Promise.resolve(body) });
    if (hold) { hold = false; return new Promise((r) => { release = () => r(reply()); }); }
    return reply();
  };
  const sandbox = {
    console, Date, setTimeout, clearTimeout, URLSearchParams,
    t: (k, v) => k + (v ? JSON.stringify(v) : ""), locale: () => "en",
    window: { flyI18n: {}, flyNav: { session: () => session } },
    document: { getElementById: (id) => els[id], createElement: mkEl },
    location: { hostname: "fly.ai", search: "" },
    localStorage: { getItem: () => null },
    addEventListener: (ev, fn) => { listeners[ev] = fn; },
    fetch: fetchStub,
  };
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  const formName = () => {
    const f = els["amb-form"].children[0];
    if (!f || f.tag !== "form") return null;
    const label = f.children[0];            // first field label wraps the name input
    return label.children[label.children.length - 1].value;
  };
  return { els, listeners, formName, posts,
    setSession: (s) => { session = s; }, setNextMe: (v) => { nextMe = v; },
    holdNext: () => { hold = true; }, release: () => release(),
    setFailMe: (v) => { failMe = v; },
    submit: () => listeners["form:submit"]({ preventDefault() {} }) };
}

test("a slow earlier /me does not overwrite the newer wallet's form", async () => {
  const h = load();
  await tick();                                        // wallet A: Alice
  assert.equal(h.formName(), "Alice");
  h.holdNext();
  h.listeners["flyai-session"]();                      // re-read for A, held in flight
  await tick();
  h.setSession({ wallet: "0xBBBB", token: "tokB" });   // wallet switch meanwhile
  h.setNextMe(me("Bob"));
  h.listeners["flyai-session"]();                      // newer read renders first
  await tick();
  assert.equal(h.formName(), "Bob");
  h.release();                                         // stale Alice read lands last
  await tick();
  assert.equal(h.formName(), "Bob");
});

test("sign-out clears the form and a held read cannot bring it back", async () => {
  const h = load();
  await tick();
  assert.equal(h.formName(), "Alice");
  h.holdNext();
  h.listeners["flyai-session"]();                      // read held in flight
  await tick();
  h.setSession(null);                                  // sign out meanwhile
  h.listeners["flyai-session"]();
  await tick();
  assert.equal(h.formName(), null);
  assert.match(h.els["amb-form"].children[0].textContent, /Sign in/);
  h.release();                                         // held read lands after sign-out
  await tick();
  assert.equal(h.formName(), null);
});

test("a single sign-in still renders that wallet's form", async () => {
  const h = load();
  await tick();
  assert.equal(h.formName(), "Alice");
  h.setNextMe(me("Carol"));
  h.listeners["flyai-session"]();
  await tick();
  assert.equal(h.formName(), "Carol");
});

test("a failed newest /me clears the previous wallet's form", async () => {
  const h = load();
  await tick();
  assert.equal(h.formName(), "Alice");
  h.setSession({ wallet: "0xBBBB", token: "tokB" });   // switch, but B's read fails
  h.setFailMe(true);
  h.listeners["flyai-session"]();
  await tick();
  assert.equal(h.formName(), null);                    // Alice's form is gone
  assert.match(h.els["amb-form"].children[0].textContent, /Sign in/);
});

test("submit after a wallet switch redraws instead of posting the old form", async () => {
  const h = load();
  await tick();
  assert.equal(h.formName(), "Alice");
  h.setSession({ wallet: "0xBBBB", token: "tokB" });   // switched, no redraw yet
  h.setNextMe(me("Bob"));
  await h.submit();
  await tick();
  assert.equal(h.posts.length, 0);                     // nothing posted under B
  assert.equal(h.formName(), "Bob");                   // redrawn for the new wallet
});

test("a same-wallet token refresh still submits the drawn form", async () => {
  const h = load();
  await tick();
  assert.equal(h.formName(), "Alice");
  h.setSession({ wallet: "0xaaaa", token: "tokA2" });  // re-sign-in, same wallet
  await h.submit();
  await tick();
  assert.equal(h.posts.length, 1);
  assert.equal(h.posts[0].body.name, "Alice");
  assert.equal(h.posts[0].token, "tokA2");             // posted under the fresh token
});

test("a failed same-wallet re-read keeps the drawn form", async () => {
  const h = load();
  await tick();
  assert.equal(h.formName(), "Alice");
  h.setSession({ wallet: "0xaaaa", token: "tokA2" });  // token refresh, same wallet
  h.setFailMe(true);                                    // ...but the re-read fails
  h.listeners["flyai-session"]();
  await tick();
  assert.equal(h.formName(), "Alice");                  // form and edits survive
});
