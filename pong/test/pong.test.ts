import assert from "node:assert/strict";
import test from "node:test";
import { newGame, step } from "../lib/pong.ts";

test("a long step does not tunnel the ball through an aligned paddle", () => {
  const g = newGame(() => 0.5);
  g.wait = 0;
  g.ball = { x: 100, y: 250, vx: -760, vy: 0 };
  g.you = 250;
  step(g, 0.2, () => 0.5);
  assert.equal(g.score.fly, 0);
  assert.ok(g.ball.vx > 0, "the paddle returned the ball");
  assert.equal(g.hits.you, 1);
});

test("a long step still scores when the paddle is elsewhere", () => {
  const g = newGame(() => 0.5);
  g.wait = 0;
  g.ball = { x: 100, y: 250, vx: -760, vy: 0 };
  g.you = 60;
  step(g, 0.2, () => 0.5);
  assert.equal(g.score.fly, 1);
  assert.equal(g.event, "point-fly");
});
