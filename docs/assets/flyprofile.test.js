// flyprofile.js stacked modals: the "?" help modal opens on top of the profile card.
// One Escape must close only the top modal, not the profile underneath it as well.
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.parent = null;
    this.className = ""; this.textContent = ""; this.listeners = {};
    this.classList = { add() {}, remove() {} };
  }
  append(...kids) { for (const k of kids) { if (k && typeof k === "object") k.parent = this; this.children.push(k); } }
  prepend(...kids) { for (const k of kids) { if (k && typeof k === "object") k.parent = this; } this.children.unshift(...kids); }
  replaceChildren(...kids) { this.children = []; this.append(...kids); }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  removeEventListener() {}
  setAttribute() {}
  focus() {}
  remove() {
    if (!this.parent) return;
    const i = this.parent.children.indexOf(this);
    if (i >= 0) this.parent.children.splice(i, 1);
    this.parent = null;
  }
  get isConnected() { return !!this.parent; }
}
const keydown = new Set();
const body = new El("body");
const sandbox = {
  console, setTimeout, clearTimeout, URL, URLSearchParams,
  location: { hostname: "fly.ai", search: "" },
  fetch: () => new Promise(() => {}),   // profile read hangs: the card stays in its loading state
  document: {
    currentScript: null,
    createElement: (t) => new El(t),
    head: new El("head"),
    body,
    addEventListener: (ev, fn) => { if (ev === "keydown") keydown.add(fn); },
    removeEventListener: (ev, fn) => { if (ev === "keydown") keydown.delete(fn); },
  },
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(__dirname, "flyprofile.js"), "utf8"), sandbox);

const escape = () => { for (const fn of [...keydown]) fn({ key: "Escape" }); };
const modals = () => body.children.filter((c) => c && c.className === "flyprof-back").length;

(async () => {
  sandbox.window.flyProfile.open("0x" + "a".repeat(40));   // the profile card
  assert.strictEqual(modals(), 1);
  sandbox.window.flyProfile.help();                          // the "?" help, stacked on top
  assert.strictEqual(modals(), 2);
  escape();                                                  // close the help only
  assert.strictEqual(modals(), 1,
    "one Escape closed the profile under the help as well (" + modals() + " modals left)");
  escape();                                                  // now close the profile
  assert.strictEqual(modals(), 0);
  console.log("flyprofile stacked-modal Escape: ok");
})().catch((e) => { console.error(e); process.exit(1); });
