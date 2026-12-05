/**
 * Regression tests for the PANIC counter (sim.ts): stats.panics counts panic
 * episodes, once each — a panic in flight counts, and one landed episode does
 * not count once per step.
 *
 * The escape (DNp01) population is stubbed high through World.rate — a sensor
 * double for the brain rate, the same technique as a worker double: every
 * other population runs live. Run with: node --test src/sim.test.ts
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { World, GROUND, type Fly } from "./sim.ts";

/** Drive the escape (DNp01) population high so every fly reads as panicking. */
function panicOn(world: World): void {
  const orig = world.rate.bind(world);
  world.rate = (name, side, fly) => (name === "DNp01" ? 50 : orig(name, side, fly));
}

/** Drive the escape population to zero so no fly reads as panicking. */
function panicOff(world: World): void {
  const orig = world.rate.bind(world);
  world.rate = (name, side, fly) => (name === "DNp01" ? 0 : orig(name, side, fly));
}

function settledWorld(): { world: World; fly: Fly } {
  const world = new World(2, 1234);
  for (let i = 0; i < 10; i++) world.step();
  return { world, fly: world.flies[0] };
}

test("a flying fly entering PANIC counts one panic", () => {
  const { world, fly } = settledWorld();
  panicOn(world);
  fly.y = 5; fly.vy = 0; fly.speed = 2;
  fly.state = "FLYING";
  const before = fly.stats.panics;
  world.step();
  assert.equal(fly.state, "PANIC");
  assert.equal(fly.landed, false);
  assert.equal(fly.stats.panics - before, 1);
});

test("a landed fly staying in PANIC counts one panic, not one per step", () => {
  const { world, fly } = settledWorld();
  panicOn(world);
  fly.y = GROUND; fly.vy = 0; fly.speed = 0;
  fly.state = "LANDED";
  const before = fly.stats.panics;
  world.step(); world.step(); world.step();
  assert.equal(fly.state, "PANIC");
  assert.equal(fly.landed, true);
  assert.equal(fly.stats.panics - before, 1);
});

test("no panic is counted while the escape rate stays low", () => {
  const { world, fly } = settledWorld();
  panicOff(world);
  fly.y = 5; fly.vy = 0;
  const before = fly.stats.panics;
  world.step();
  assert.notEqual(fly.state, "PANIC");
  assert.equal(fly.stats.panics, before);
});
