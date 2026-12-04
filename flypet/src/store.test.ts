// npm test
import assert from "node:assert/strict";
import { prefs } from "./store.ts";

const orig = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
const restore = () => {
  if (orig) Object.defineProperty(globalThis, "localStorage", orig);
  else delete (globalThis as { localStorage?: Storage }).localStorage;
};

// 1) storage access throws SecurityError -> prefs() falls back to defaults without throwing
try {
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      getItem() { throw new DOMException("storage disabled", "SecurityError"); },
      setItem() { throw new DOMException("storage disabled", "SecurityError"); },
    },
  });
  const p = prefs();
  assert.equal(p.name, "Fly");
  assert.equal(p.fly, null);
  assert.equal(p.bubbles, true);
} finally {
  restore();
}

// 2) normal accessible storage -> persists born-once defaults on first read, preserves existing values after
try {
  const mem = new Map<string, string>();
  let writes = 0;
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      getItem: (k: string) => (mem.has(k) ? mem.get(k)! : null),
      setItem: (k: string, v: string) => { writes++; mem.set(k, v); },
    },
  });
  const first = prefs();
  assert.equal(writes, 1);
  assert.equal(first.name, "Fly");
  const second = prefs();
  assert.equal(writes, 1);
  assert.equal(second.born, first.born);
} finally {
  restore();
}

console.log("store ok");
