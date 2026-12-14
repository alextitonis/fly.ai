import assert from "node:assert/strict";
import test from "node:test";
import { FLY, eyes } from "../lib/fly.ts";
import { flyX, newGame } from "../lib/pong.ts";

const at = (bearing: number) => {
  const g = newGame(() => 0.5);
  g.wait = 0;
  g.fly = 250;
  g.ball = { x: flyX - 100, y: 250 + 100 * Math.tan(bearing), vx: 0, vy: 0 };
  return eyes(g);
};

test("one eye gets all of it at spread radians off dead ahead, not at half that", () => {
  assert.ok(Math.abs(at(FLY.spread).L - FLY.volts) < 1e-9);
  assert.ok(Math.abs(at(FLY.spread).R) < 1e-9);
  assert.ok(Math.abs(at(FLY.spread / 2).L - FLY.volts * 0.75) < 1e-9);
  assert.ok(Math.abs(at(-FLY.spread).R - FLY.volts) < 1e-9);
  assert.ok(Math.abs(at(0).L - FLY.volts / 2) < 1e-9);
});
