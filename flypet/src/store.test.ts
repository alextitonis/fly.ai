// npm test
import assert from "node:assert/strict";
import { expCached, setExpCached, type ExpView } from "./store.ts";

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

const VIEW: ExpView = {
  on: true, places: [], items: [], sets: [], slots: ["hat"],
  me: { pet_xp: 0, level: 1, level_xp: 0, next_xp: 25, equipped: {}, sets: [], bag: [],
        stamina: { max: 3, used: 0, left: 3, streak: 0 }, trip: null, fed_today: false, speedup: null },
  stats: null,
};

// a shape-corrupt saved expeditions view falls back to null instead of breaking the card
mem.set("exp", JSON.stringify({ v: { on: true } }));
assert.equal(expCached(), null);
mem.set("exp", JSON.stringify({ v: "yesterday" }));
assert.equal(expCached(), null);
mem.set("exp", JSON.stringify({ v: { ...VIEW, items: "nope" } }));
assert.equal(expCached(), null);
mem.set("exp", JSON.stringify({ v: { ...VIEW, me: { ...VIEW.me, stamina: null } } }));
assert.equal(expCached(), null);
mem.set("exp", JSON.stringify({ v: { ...VIEW, me: { ...VIEW.me, bag: {} } } }));
assert.equal(expCached(), null);
// a null element inside an array still breaks the card (it reads p.open / i.slot / x.id off it)
mem.set("exp", JSON.stringify({ v: { ...VIEW, places: [null] } }));
assert.equal(expCached(), null);
mem.set("exp", JSON.stringify({ v: { ...VIEW, items: [null] } }));
assert.equal(expCached(), null);
mem.set("exp", JSON.stringify({ v: { ...VIEW, sets: [null] } }));
assert.equal(expCached(), null);
mem.set("exp", JSON.stringify({ v: { ...VIEW, slots: "hat" } }));
assert.equal(expCached(), null);

// the normal round-trip still works, and clearing it reads as no view
setExpCached(VIEW);
assert.deepEqual(expCached(), VIEW);
setExpCached(null);
assert.equal(expCached(), null);
