"use strict";
// node --test docs/assets/team.test.js
// Neither team form guarded its submit: the fields are only cleared after
// the POST lands, so a double-click / Enter + click before the response
// posted the same report (or the same add-member) twice.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SRC = fs.readFileSync(path.join(__dirname, "team.js"), "utf8");
const tick = async () => { for (let i = 0; i < 10; i++) await new Promise((r) => setTimeout(r, 0)); };

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.listeners = {}; this.attrs = {};
    this.value = ""; this.hidden = false; this.disabled = false; this.textContent = ""; this.className = "";
    this.selectedOptions = [];
  }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; if (k === "value") this.value = v; }
  addEventListener(ev, fn) { this.listeners[ev] = fn; }
  querySelector(sel) {
    if (sel !== "button[type=submit]") return null;
    return this.children.find((c) => c && c.tag === "button" && c.attrs.type === "submit") || null;
  }
}

function load() {
  const byId = {};
  for (const id of ["gate", "app", "admin", "who", "days", "members", "list", "listtitle",
    "form", "what", "links", "formmsg", "addform", "addwallet", "addname", "addmsg"]) byId[id] = new El("div");
  byId.days.value = "7";
  for (const f of ["form", "addform"]) {
    const b = new El("button"); b.setAttribute("type", "submit"); byId[f].append(b);
  }
  const posts = [];
  let hold = null;   // {resolve, reject} for the next report/members POST
  const reply = (j) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(j) });
  const fetchStub = (url, opts) => {
    const u = String(url);
    if (u.endsWith("/api/team/me")) return reply({ member: true, admin: true, wallet: "0xabc" });
    if (u.includes("/api/team/reports?")) return reply({ members: [], reports: [] });
    posts.push({ url: u, body: JSON.parse(opts.body) });
    return new Promise((resolve, reject) => { hold = { resolve: () => resolve(reply({})), reject }; });
  };
  const sandbox = {
    console, setTimeout, URL, URLSearchParams,
    window: { flyNav: { MINE_API: "https://mine.example", session: () => ({ token: "t", expires_at: Date.now() + 1e6 }) } },
    location: { hostname: "fly.ai", search: "", reload() {} },
    localStorage: { getItem: () => null },
    document: { getElementById: (id) => byId[id], createElement: (t) => new El(t) },
    fetch: fetchStub,
    alert: () => {}, confirm: () => true,
  };
  sandbox.window.window = sandbox.window;
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  const submit = (id) => byId[id].listeners.submit({ preventDefault() {} });
  return { byId, posts, submit, held: () => hold };
}

test("a second report submit before the POST lands does not post the same report twice", async () => {
  const { byId, posts, submit, held } = load();
  await tick();
  byId.what.value = "posted a thread"; byId.links.value = "https://x.com/1";
  submit("form");
  submit("form");   // double-click / Enter + click, first POST still in flight
  await tick();
  assert.strictEqual(posts.filter((p) => p.url.includes("/api/team/report")).length, 1);
  assert.strictEqual(byId.form.querySelector("button[type=submit]").disabled, true);
  held().resolve();
  await tick();
  assert.strictEqual(byId.what.value, "");
  assert.strictEqual(byId.formmsg.textContent, "Sent. Thanks!");
  assert.strictEqual(byId.form.querySelector("button[type=submit]").disabled, false);
  // the next report still goes through
  byId.what.value = "answered questions";
  submit("form");
  await tick();
  assert.strictEqual(posts.filter((p) => p.url.includes("/api/team/report")).length, 2);
  held().resolve();
  await tick();
});

test("a second add-member submit is dropped, and a failed save re-enables for retry", async () => {
  const { byId, posts, submit, held } = load();
  await tick();
  byId.addwallet.value = "0x1111111111111111111111111111111111111111"; byId.addname.value = "Ana";
  submit("addform");
  submit("addform");
  await tick();
  assert.strictEqual(posts.filter((p) => p.url.includes("/api/team/members")).length, 1);
  held().reject(new Error("network down"));
  await tick();
  assert.strictEqual(byId.addmsg.textContent, "network down");
  assert.strictEqual(byId.addwallet.value, "0x1111111111111111111111111111111111111111");   // kept for retry
  assert.strictEqual(byId.addform.querySelector("button[type=submit]").disabled, false);
  submit("addform");
  await tick();
  assert.strictEqual(posts.filter((p) => p.url.includes("/api/team/members")).length, 2);
  held().resolve();
  await tick();
  assert.strictEqual(byId.addwallet.value, "");
});
