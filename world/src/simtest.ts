/**
 * A rearing spider strikes after its 0.9 s loom, not half of it: the generic
 * prop-life countdown at the top of World.step() must not also tick the
 * spider's rearing timer, which the spider section already ticks.
 *   node --disable-warning=ExperimentalWarning src/simtest.ts
 */
import { World } from "./sim.ts";

const world = new World(1, 1234);
const spider = world.props.find((p) => p.kind === "spider")!;
const fly = world.flies[0];
let rearAt = -1;
let strikeAt = -1;
for (let step = 0; step < 200 && strikeAt < 0; step++) {
  // keep the one fly low and close, so the spider rears and stays rearing
  fly.x = spider.x + 1; fly.z = spider.z; fly.y = 0.5;
  fly.speed = 0; fly.vy = 0; fly.age = 0; fly.sinceFed = 0; fly.dead = "";
  world.step();
  if (rearAt < 0 && spider.life !== Infinity) rearAt = step;
  else if (rearAt >= 0 && spider.life === Infinity) strikeAt = step;
}
// the rearing step itself already ticks the timer once, so count it too
const seconds = (strikeAt - rearAt + 1) * world.params.dt;
console.log(`spider rear->strike: ${strikeAt - rearAt + 1} steps, ${seconds.toFixed(2)}s`);
if (rearAt < 0 || strikeAt < 0 || Math.abs(seconds - 0.9) > world.params.dt) {
  console.error("FAIL spider does not loom for 0.9s before striking");
  process.exit(1);
}
console.log("ok spider looms for 0.9s before striking");
