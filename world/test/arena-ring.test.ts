import { test } from "node:test";
import assert from "node:assert/strict";
import { Ring } from "../src/arena/ring.ts";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function el(): any {
  const kids = new Map<string, any>();
  return {
    style: {},
    textContent: "",
    hidden: false,
    src: "",
    onerror: null,
    classList: { toggle() {}, add() {}, remove() {} },
    animate: () => ({ finished: Promise.resolve() }),
    querySelector(sel: string) {
      if (!kids.has(sel)) kids.set(sel, el());
      return kids.get(sel);
    },
  };
}

function root(): any {
  const r: any = { fighters: [], sides: [], floor: el(), round: el(), banner: el() };
  Object.defineProperty(r, "innerHTML", {
    set() {
      r.fighters = [el(), el()];
      r.sides = [el(), el()];
      r.floor = el();
      r.round = el();
      r.banner = el();
    },
    get() { return ""; },
  });
  r.querySelector = (sel: string) => (sel === ".ring-floor" ? r.floor : sel === ".rnd" ? r.round : r.banner);
  r.querySelectorAll = (sel: string) => (sel === ".fighter" ? r.fighters : r.sides);
  return r;
}

const fighter = (name: string, hp: number) => ({ fly: 1, name, image: null, hp, aura: null });

test("a round still playing for the old pair does not touch the new pair's bars", async () => {
  const r = root();
  const ring = new Ring(r, { round: (n: number) => `round ${n}`, fury: "FURY", end: (_how: string, w: string) => `${w} wins` });
  ring.set(fighter("A", 200), fighter("B", 200));
  async function* events(): AsyncGenerator<any> {
    yield { type: "round", round: 0, fury: [false, false], dealt: [10, 20], hp: [180, 190] };
    yield { type: "end", winner: 0, how: "ko", rounds: 1 };
  }
  const playing = ring.play(events(), () => 10);
  await sleep(10);
  ring.set(fighter("C", 200), fighter("D", 200));
  assert.equal(await playing, false);
  assert.equal(r.sides[0].querySelector(".hpn").textContent, "200 / 200");
  assert.equal(r.sides[1].querySelector(".hpn").textContent, "200 / 200");
  assert.equal(r.fighters[0].querySelector(".pop").textContent, "");
  assert.equal(r.fighters[1].querySelector(".pop").textContent, "");
});
