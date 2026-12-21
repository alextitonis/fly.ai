// welcome.js first-visit popup: on the first page it waits for a scroll past the
// first screen. A visitor who lands already past it (an anchor link, or the
// browser restoring their scroll) fires no scroll event, so arming must check
// the current position too, not only listen for the next scroll.
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.parent = null;
    this.className = ""; this.textContent = ""; this.innerHTML = ""; this.lang = "";
    this.classList = { add() {}, remove() {} };
  }
  append(...kids) { for (const k of kids) { if (k && typeof k === "object") k.parent = this; this.children.push(k); } }
  addEventListener() {}
  querySelector() { return new El("button"); }
  focus() {}
  remove() {}
}
const body = new El("body");
const store = new Map();
const sandbox = {
  console, setTimeout, clearTimeout, URL, URLSearchParams,
  location: { hostname: "flyaiworld.com", protocol: "https:", pathname: "/", search: "" },
  localStorage: {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
  },
  sessionStorage: { getItem: () => null, setItem() {} },   // first page of the session
  fetch: () => Promise.reject(new Error("no i18n in the test")),
  document: {
    readyState: "complete",
    activeElement: null,
    createElement: (t) => new El(t),
    head: new El("head"),
    body,
    addEventListener() {},
    removeEventListener() {},
  },
  scrollY: 2000,          // already well past the first screen when the script arms
  innerHeight: 800,
  addEventListener() {},  // no scroll event ever fires in this test
  removeEventListener() {},
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(__dirname, "welcome.js"), "utf8"), sandbox);

(async () => {
  await new Promise((r) => setTimeout(r, 50));   // let show()'s words() settle
  const sheets = body.children.filter((c) => c && c.className === "fw-sheet").length;
  assert.strictEqual(sheets, 1,
    "already past the first screen, but the welcome popup never showed (" + sheets + " sheets)");
  console.log("welcome already-scrolled first page: ok");
})().catch((e) => { console.error(e); process.exit(1); });
