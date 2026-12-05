// npm test: the chat window stays on screen (electron/frame.ts)
import assert from "node:assert/strict";
import { clampFrame } from "../electron/frame.ts";

// a 1080p screen with a 40 px taskbar
const area = { x: 0, y: 0, width: 1920, height: 1040 };
// the chat window: 380 x 630, grown around the fly (pet.ts openTalk)
const W = 380, H = 630;

// ---- the fly on the ground: the chat fits, nothing moves ----
assert.deepEqual(clampFrame(460, 410, W, H, area), { x: 460, y: 410, width: W, height: H });

// ---- perched high: the fly at the work area's top opens the chat 330 px above the screen ----
assert.deepEqual(clampFrame(460, -330, W, H, area), { x: 460, y: 0, width: W, height: H });

// ---- at the left edge: the chat starts 110 px off the screen ----
assert.deepEqual(clampFrame(-110, 410, W, H, area), { x: 0, y: 410, width: W, height: H });

// ---- at the right edge: the chat runs 110 px past the screen ----
assert.deepEqual(clampFrame(1650, 410, W, H, area), { x: 1540, y: 410, width: W, height: H });

// ---- a window taller than the work area pins to its top ----
assert.deepEqual(clampFrame(460, -330, W, 1200, area), { x: 460, y: 0, width: W, height: 1040 });

// ---- a second monitor: the area's own corner, not the primary's ----
const second = { x: 1920, y: 0, width: 1920, height: 1040 };
assert.deepEqual(clampFrame(1830, -330, W, H, second), { x: 1920, y: 0, width: W, height: H });
