// npm test
import assert from "node:assert/strict";
import { addNote, notes, priceSamples, seenOf, setPriceSamples, setSeen } from "./store.ts";

// localStorage lives in the browser/Electron: a memory stand-in for the test
const mem = new Map<string, string>();
(globalThis as any).localStorage = {
  getItem: (k: string) => mem.get(k) ?? null,
  setItem: (k: string, v: string) => { mem.set(k, String(v)); },
  removeItem: (k: string) => { mem.delete(k); },
  clear: () => { mem.clear(); },
  key: (i: number) => [...mem.keys()][i] ?? null,
  get length() { return mem.size; },
};

// a shape-corrupt saved price value falls back instead of breaking every poll
mem.set("price", JSON.stringify({ samples: {} }));
assert.deepEqual(priceSamples(), []);
mem.set("price", JSON.stringify({ samples: "old-format" }));
assert.deepEqual(priceSamples(), []);

// the normal round-trip still works
setPriceSamples([{ at: 10, usd: 1.5 }]);
assert.deepEqual(priceSamples(), [{ at: 10, usd: 1.5 }]);

// a shape-corrupt saved notes value falls back, and adding a note still works
mem.set("notes", JSON.stringify({ list: "nope" }));
assert.deepEqual(notes(), []);
addNote({ at: 1, text: "hi", mood: "happy", fly: null });
assert.equal(notes().length, 1);
assert.equal(notes()[0].text, "hi");

// a null entry inside an otherwise well-shaped value is dropped, good entries kept
mem.set("price", JSON.stringify({ samples: [{ at: 10, usd: 1.5 }, null, { at: "x", usd: 1 }] }));
assert.deepEqual(priceSamples(), [{ at: 10, usd: 1.5 }]);
mem.set("notes", JSON.stringify({ list: [null, { at: 2, text: "ok", mood: "sad", fly: 3 }] }));
assert.deepEqual(notes(), [{ at: 2, text: "ok", mood: "sad", fly: 3 }]);

// a shape-corrupt saved seen value falls back to NO_SEEN
mem.set("seen:7", JSON.stringify({ lastAt: "yesterday" }));
assert.deepEqual(seenOf("7"), { lastAt: {}, lastKeys: {}, profit: null });
mem.set("seen:7", JSON.stringify({ lastAt: { "318": 10 }, lastKeys: "nope", profit: 1 }));
assert.deepEqual(seenOf("7"), { lastAt: {}, lastKeys: {}, profit: null });
mem.set("seen:7", JSON.stringify({ lastAt: { "318": 10 }, lastKeys: {}, profit: "rich" }));
assert.deepEqual(seenOf("7"), { lastAt: {}, lastKeys: {}, profit: null });
setSeen("7", { lastAt: { "318": 10 }, profit: 1 });
assert.equal(seenOf("7").lastAt["318"], 10);
