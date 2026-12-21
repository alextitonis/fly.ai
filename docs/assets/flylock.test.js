// flylock.js mount race: nav.js re-mounts the account-menu item when the signed-in wallet changes.
// A slow RPC read for the old wallet must not overwrite the new wallet's locked amount (the popup
// behind that button withdraws for whoever is connected now).
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

class El {
  constructor(tag) { this.tag = tag; this.children = []; this.hidden = false; this.textContent = ""; this.className = ""; }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  addEventListener() {}
  removeEventListener() {}
  setAttribute() {}
  focus() {}
  remove() {}
}
const word = (v) => BigInt(v).toString(16).padStart(64, "0");
const A = "0x" + "a".repeat(40), B = "0x" + "b".repeat(40);
const pending = {};   // wallet -> resolve(locksOf response)
const pendingReject = {};   // wallet -> reject(locksOf response)
const calls = {};   // wallet -> locksOf read count
const timers = [];   // captured retry timers
const amounts = { 1: 5n * 10n ** 18n, 2: 2n * 10n ** 18n };   // lock id -> amount (A: 5, B: 2)
function fetchStub(url, opts) {
  const data = JSON.parse(opts.body).params[0].data;
  const sel = data.slice(0, 10);
  const reply = (words) => ({ json: async () => ({ result: "0x" + words.map(word).join("") }) });
  if (sel === "0xc3f9ab58") {           // locksOf(wallet)
    const wallet = "0x" + data.slice(-40);
    calls[wallet] = (calls[wallet] || 0) + 1;
    return new Promise((resolve, reject) => {
      pending[wallet] = () => resolve(reply([32, 1, wallet === A ? 1 : 2]));
      pendingReject[wallet] = () => reject(new Error("rpc down"));
    });
  }
  const id = Number(BigInt("0x" + data.slice(10)));   // locks(id) -> [,,end,amount,claimed]
  return Promise.resolve(reply([0, 0, Math.floor(Date.now() / 1000) + 86400, amounts[id], 0]));
}
const sandbox = { console, setTimeout: (fn) => { timers.push(fn); return timers.length; }, clearTimeout, fetch: fetchStub,
  document: { createElement: (t) => new El(t), head: new El("head"), body: new El("body"),
    addEventListener() {}, removeEventListener() {} } };
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(__dirname, "flylock.js"), "utf8"), sandbox);

const flush = async () => { for (let i = 0; i < 10; i++) await new Promise((r) => setTimeout(r, 0)); };
(async () => {
  const li = new El("li");
  sandbox.window.flyLock.mount(li, A);   // old wallet, RPC read hangs
  sandbox.window.flyLock.mount(li, B);   // wallet switched, nav re-mounts the same item
  pending[B]();
  await flush();
  assert.strictEqual(li.children.length, 1);
  assert.match(li.children[0].textContent, /2 FLYAI locked/);
  pending[A]();                          // old wallet's slow read lands last
  await flush();
  assert.match(li.children[0].textContent, /2 FLYAI locked/,
    "slow old-wallet read overwrote the new wallet's locked amount: " + li.children[0].textContent);
  // Stale failure: A's read rejects after B painted; it must not hide B's item or schedule A's retry.
  const li2 = new El("li");
  const timersBefore = timers.length;
  sandbox.window.flyLock.mount(li2, A);
  sandbox.window.flyLock.mount(li2, B);
  pending[B]();
  await flush();
  assert.match(li2.children[0].textContent, /2 FLYAI locked/);
  pendingReject[A]();
  await flush();
  assert.strictEqual(li2.hidden, false, "stale failure hid the new wallet's item");
  assert.match(li2.children[0].textContent, /2 FLYAI locked/);
  assert.strictEqual(timers.length, timersBefore, "stale failure scheduled a retry");
  // Superseded retry: A fails while current (retry scheduled), wallet switches to B, then A's timer
  // fires; it must not issue another read for the old wallet.
  const li3 = new El("li");
  sandbox.window.flyLock.mount(li3, A);
  pendingReject[A]();
  await flush();
  assert.strictEqual(timers.length, timersBefore + 1, "current failure did not schedule a retry");
  sandbox.window.flyLock.mount(li3, B);
  pending[B]();
  await flush();
  assert.match(li3.children[0].textContent, /2 FLYAI locked/);
  const aCalls = calls[A];
  timers[timers.length - 1]();
  await flush();
  assert.strictEqual(calls[A], aCalls, "superseded retry issued a wasted old-wallet read");
  assert.match(li3.children[0].textContent, /2 FLYAI locked/);
  console.log("flylock mount race: ok");
})().catch((e) => { console.error(e); process.exit(1); });
