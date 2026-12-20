// node --test docs/assets/deskchat.test.js
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

let submitHandler = null;
let releasePost = null;
let postCount = 0;
function stubEl() {
  return {
    innerHTML: "", textContent: "", hidden: false, disabled: false, value: "",
    dataset: {}, scrollHeight: 0, scrollTop: 0, clientHeight: 0,
    addEventListener(ev, fn) { if (ev === "submit") submitHandler = fn; },
  };
}
const els = {};
global.window = globalThis;
global.location = { hostname: "fly.ai", search: "" };
global.addEventListener = () => {};
global.setInterval = () => 0;
global.document = {
  getElementById: (id) => (els[id] ||= stubEl()),
  querySelector: () => null,
  createElement: () => stubEl(),
  head: { appendChild() {} },
};
global.flyI18n = { lang: "en", t: (k) => k };
global.flyNav = { session: () => ({ token: "tok", wallet: "0x1111111111111111111111111111111111111111" }) };
global.fetch = async (url, opts) => {
  const u = String(url);
  if (opts && opts.method === "POST") {
    postCount++;
    await new Promise((r) => { releasePost = r; }); // the send is in flight
    return { ok: true, json: async () => ({ id: postCount, at: Date.now(), kind: "msg",
      wallet: "0x1111111111111111111111111111111111111111", text: JSON.parse(opts.body).text }) };
  }
  if (u.endsWith("/me")) return { ok: true, json: async () => ({ wallet: "0x1111111111111111111111111111111111111111",
    can_post: true, weight: 1, held: 20000, days: 3, min_hold: 10000 }) };
  return { ok: true, json: async () => ({ messages: [] }) };
};

vm.runInThisContext(fs.readFileSync(path.join(__dirname, "deskchat.js"), "utf8"));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const input = () => els["chat-input"];

test("a draft typed while a send is pending is not wiped when the send lands", async () => {
  await sleep(20); // start(): history + me
  input().value = "first message";
  const sending = submitHandler({ preventDefault() {} });
  await sleep(5);
  input().value = "next draft"; // typed while the POST is still in flight (the input stays enabled)
  releasePost();
  await sending;
  assert.strictEqual(input().value, "next draft");
});

test("an untouched input still clears after a send", async () => {
  input().value = "second message";
  const sending = submitHandler({ preventDefault() {} });
  await sleep(5);
  releasePost();
  await sending;
  assert.strictEqual(input().value, "");
});
