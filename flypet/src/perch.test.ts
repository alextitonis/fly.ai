// npm test: the perch watcher's pixel/DIP geometry (electron/perch-geometry.ts) —
// the gGondalL review on PR #80: on a scaled X11 display a 1000x600 px window was wrongly called maximized.
import assert from "node:assert/strict";
import { isMaximized, owningDisplay, toDipRect } from "../electron/perch-geometry.ts";

// one scaled display: 1920x1080 physical, 960x540 DIP (scaleFactor 2)
const scaled = { bounds: { x: 0, y: 0, width: 960, height: 540 }, workArea: { x: 0, y: 0, width: 960, height: 540 }, scaleFactor: 2 };
// the reviewer's counter-example: a 1000x600 px window is only 500x300 DIP, NOT maximized
const win = { x: 100, y: 100, width: 1000, height: 600 };
assert.equal(isMaximized(win, [scaled]), false);
assert.deepEqual(toDipRect(win, [scaled]), { x: 50, y: 50, width: 500, height: 300 });
// a window that really does fill the work area IS maximized: 1920x1080 px == 960x540 DIP
assert.equal(isMaximized({ x: 0, y: 0, width: 1920, height: 1080 }, [scaled]), true);
// a scale-1 display: the box passes through unchanged
const plain = { bounds: { x: 0, y: 0, width: 1920, height: 1080 }, workArea: { x: 0, y: 0, width: 1920, height: 1040 }, scaleFactor: 1 };
assert.deepEqual(toDipRect(win, [plain]), win);
assert.equal(isMaximized(win, [plain]), false);
// mixed-scale multi-monitor: the second display is 960x540 DIP at scale 2, to the right of the scale-1 one,
// so its pixel bounds start at x = 1920 * 2 = 3840 — a box there uses the second display's factor
const second = { bounds: { x: 1920, y: 0, width: 960, height: 540 }, workArea: { x: 1920, y: 0, width: 960, height: 540 }, scaleFactor: 2 };
assert.equal(owningDisplay({ x: 4000, y: 100, width: 100, height: 100 }, [plain, second]), second);
assert.deepEqual(toDipRect({ x: 4000, y: 100, width: 1000, height: 600 }, [plain, second]), { x: 2000, y: 50, width: 500, height: 300 });
assert.equal(owningDisplay({ x: 100, y: 100, width: 100, height: 100 }, [plain, second]), plain);
