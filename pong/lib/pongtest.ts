/** The serve wait (lib/pong.ts): node --experimental-strip-types lib/pongtest.ts */
import { FIELD, newGame, step } from "./pong.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };

// a new game shows the ball at centre court during the wait, and the serve that
// is played is drawn when the wait runs out -- not drawn, shown, then re-drawn
let draws = 0;
const rand = () => { draws++; return 0.5; };
const g = newGame(rand);
check("no serve is drawn before the wait", draws === 0 && g.ball.x === FIELD.w / 2 && g.ball.y === FIELD.h / 2 && g.ball.vx === 0);
step(g, 0.95, rand);
check("the ball still waits at centre court", draws === 0 && g.ball.x === FIELD.w / 2 && g.wait > 0);

// the step that ends the wait moves the ball only for the part after the wait:
// 0.05 s of wait left in a 0.1 s step at vx 380 is 19 px, not 38
step(g, 0.1, rand);
check("the serve is drawn once, when the wait ends", draws === 2);
check("only the overshoot moves the ball", Math.abs(g.ball.x - FIELD.w / 2 - 19) < 1e-9 && g.wait === 0);

// after a point the same rule holds: the next serve does not get a full step free
g.wait = 0.9; g.serveTo = -1;
step(g, 1.0, rand);
check("a post-point serve moves only the overshoot", Math.abs(g.ball.x - FIELD.w / 2 + 38) < 1e-9);

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
