// node --test docs/assets/hunt.test.js
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const src = readFileSync(new URL("./hunt.js", import.meta.url), "utf8")
  .replace(/^import .*$/m, "")
  .replace(/^if \(!window\.flyI18n\).*$/m, "")
  .replace(/await refresh\(\);[\s\S]*$/, "")
  + "\nglobalThis.__tries = tries;\nglobalThis.__msg = msg;\n";

function load() {
  const els = new Map();
  const make = () => ({
    children: [], dataset: {}, hidden: false, textContent: "", className: "", value: "", disabled: false,
    classList: { toggle() {} }, setAttribute() {}, addEventListener() {},
    append(...kids) { this.children.push(...kids); },
    replaceChildren(...kids) { this.children = kids; },
    focus() {}, select() {},
  });
  const document = {
    getElementById: (id) => { if (!els.has(id)) els.set(id, make()); return els.get(id); },
    createElement: () => make(),
  };
  let tick = null;
  const sandbox = {
    console, URL, URLSearchParams, setTimeout, clearTimeout, document,
    setInterval: (fn) => { tick = fn; return 1; }, clearInterval() {},
    fetch: async () => ({ ok: true, json: async () => ({}) }),
    location: { hostname: "example.test", search: "" },
    localStorage: { getItem: () => null },
    addEventListener() {},
    t: (key, vars) => vars ? `${key}:${JSON.stringify(vars)}` : key,
    locale: () => "en",
  };
  sandbox.window = { flyI18n: {}, flyNav: { session: () => null } };
  sandbox.globalThis = sandbox;
  vm.runInNewContext(src, sandbox);
  return { els, sandbox, tick: () => tick && tick() };
}

test("the lock-out message clears once the wait drops to the button countdown", () => {
  const { els, sandbox, tick } = load();
  sandbox.__tries({ tries: { wait_s: 62, left: 0 } });
  assert.match(els.get("hunt-msg").textContent, /hunt\.play\.lockedOut/);
  tick(); tick();                                    // 62s -> 60s: the button counts down now
  assert.equal(els.get("hunt-go").textContent, "60s");
  assert.equal(els.get("hunt-msg").textContent, "");
  for (let i = 0; i < 60; i++) tick();               // wait over: button back, no stale lock-out text
  assert.equal(els.get("hunt-go").disabled, false);
  assert.equal(els.get("hunt-msg").textContent, "");
});

test("a short wait keeps the wrong-answer message", () => {
  const { els, sandbox, tick } = load();
  sandbox.__msg("hunt.play.wrong", "err");
  sandbox.__tries({ tries: { wait_s: 5, left: 2 } });
  tick();
  assert.equal(els.get("hunt-msg").textContent, "hunt.play.wrong");
});
