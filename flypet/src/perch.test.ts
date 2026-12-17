// npm test: the perch watcher's pixel/DIP geometry (electron/perch-geometry.ts) —
// the gGondalL review on PR #80: on a scaled X11 display a 1000x600 px window was wrongly called maximized.
import assert from "node:assert/strict";
import { expandFrame, isMaximized, parseFrameExtents } from "../electron/perch-geometry.ts";

// one scaled display: 1920x1080 physical, 960x540 DIP (scaleFactor 2)
const scaled = { bounds: { x: 0, y: 0, width: 960, height: 540 }, workArea: { x: 0, y: 0, width: 960, height: 540 }, scaleFactor: 2 };
// the reviewer's counter-example: a 1000x600 px window is only 500x300 DIP, NOT maximized
const win = { x: 100, y: 100, width: 1000, height: 600 };
assert.equal(isMaximized(win, [scaled]), false);
// a window that really does fill the work area IS maximized: 1920x1080 px == 960x540 DIP
assert.equal(isMaximized({ x: 0, y: 0, width: 1920, height: 1080 }, [scaled]), true);
// a scale-1 display: the box passes through unchanged
const plain = { bounds: { x: 0, y: 0, width: 1920, height: 1080 }, workArea: { x: 0, y: 0, width: 1920, height: 1040 }, scaleFactor: 1 };
assert.equal(isMaximized(win, [plain]), false);
// the maximized check uses the display the window sits on: a window as big as the small screen's
// work area is not maximized when it sits on the bigger screen next to it
const small = { bounds: { x: 0, y: 0, width: 800, height: 600 }, workArea: { x: 0, y: 0, width: 800, height: 600 }, scaleFactor: 1 };
const big = { bounds: { x: 800, y: 0, width: 1920, height: 1080 }, workArea: { x: 800, y: 0, width: 1920, height: 1040 }, scaleFactor: 1 };
assert.equal(isMaximized({ x: 900, y: 0, width: 800, height: 600 }, [small, big]), false);
assert.equal(isMaximized({ x: 0, y: 0, width: 800, height: 600 }, [small, big]), true);

// the nalaa-tralalaa review on PR #80: xwininfo reports the client box only, so the frame (a 28 px
// title bar here) is added back before the maximized / DIP checks, like GetWindowRect on Windows
const ext = parseFrameExtents("_NET_FRAME_EXTENTS(CARDINAL) = 1, 1, 28, 1");
assert.deepEqual(ext, { left: 1, right: 1, top: 28, bottom: 1 });
assert.deepEqual(expandFrame({ x: 100, y: 100, width: 1000, height: 600 }, ext), { x: 99, y: 72, width: 1002, height: 629 });
// a WM that doesn't set the property: the box is unchanged
assert.equal(parseFrameExtents(""), null);
assert.deepEqual(expandFrame({ x: 100, y: 100, width: 1000, height: 600 }, null), { x: 100, y: 100, width: 1000, height: 600 });
// a maximized window's client box is smaller than the work area by its frame, so it only counts
// as maximized once expanded
assert.equal(isMaximized({ x: 1, y: 28, width: 1918, height: 1011 }, [plain]), false);
assert.equal(isMaximized(expandFrame({ x: 1, y: 28, width: 1918, height: 1011 }, ext), [plain]), true);

// an oversized window pushed up or left, so its top/left edge is off screen, is not maximized
// either: only its bottom/right edges reaching the work area does not make it fill it
assert.equal(isMaximized({ x: -500, y: 0, width: 2420, height: 1040 }, [plain]), false);
assert.equal(isMaximized({ x: 0, y: -500, width: 1920, height: 1540 }, [plain]), false);
// a few px of WM offset on the top/left is still maximized, like the bottom/right slack
assert.equal(isMaximized({ x: -4, y: -4, width: 1928, height: 1048 }, [plain]), true);
