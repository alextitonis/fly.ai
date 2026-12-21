// flychat.js inbox: a slow inbox read for the previous wallet must not
// overwrite the newer wallet's inbox when it finally lands.
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

let wallet = "0xaaa";
const pending = [];
const store = () => { const m = new Map(); return {
  getItem: (k) => (m.has(k) ? m.get(k) : null),
  setItem: (k, v) => m.set(k, String(v)),
}; };
const sandbox = {
  console, setTimeout, clearTimeout, URL, URLSearchParams, AbortSignal,
  location: { hostname: "fly.ai", search: "" },
  localStorage: store(), sessionStorage: store(),
  document: { querySelectorAll: () => [], createElement: () => ({ style: {}, append() {}, setAttribute() {} }),
    head: { append() {} }, body: { append() {} }, addEventListener() {}, documentElement: { classList: { toggle() {} } } },
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  fetch: () => new Promise((resolve) => pending.push(resolve)),
  addEventListener() {},
};
sandbox.window = sandbox;
sandbox.window.flyNav = { session: () => ({ wallet, token: "t" }) };
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(__dirname, "flychat.js"), "utf8"), sandbox);

const answer = (i, flies) => pending[i]({ ok: true, json: async () => ({ flies }) });

(async () => {
  const first = sandbox.window.flyChat.inbox(true);        // wallet A read, slow
  wallet = "0xbbb";                                        // sign in as another wallet
  const second = sandbox.window.flyChat.inbox(true);       // wallet B read, fast
  answer(1, [{ fly: 2, last: { role: "fly", at: Date.now(), text: "b" } }]);
  await second;
  answer(0, [{ fly: 1, last: { role: "fly", at: Date.now(), text: "a" } },
             { fly: 9, last: { role: "fly", at: Date.now(), text: "a2" } }]);
  await first;
  const inbox = await sandbox.window.flyChat.inbox();      // cached: no new fetch
  assert.deepStrictEqual(inbox.map((f) => f.fly), [2],
    "the slow previous-wallet inbox overwrote the newer wallet's inbox: " + JSON.stringify(inbox.map((f) => f.fly)));
  assert.strictEqual(sandbox.window.flyChat.unread(), 1);
  console.log("flychat inbox stale-wallet test ok");
})().catch((e) => { console.error(e.message); process.exit(1); });
