// npm test: the perch watcher's DIP geometry (electron/perch-geometry.ts) —
// the gGondalL review on PR #80: on a scaled X11 display a 1000x600 px window was wrongly called maximized.
// The box arrives in DIPs (main.ts converts with screen.screenToDipPoint), so that window is 500x300 here.
import assert from "node:assert/strict";
import { expandFrame, isMaximizedDip, parseFrameExtents } from "../electron/perch-geometry.ts";

// one scaled display: 1920x1080 physical, 960x540 DIP (scaleFactor 2)
const scaled = { bounds: { x: 0, y: 0, width: 960, height: 540 }, workArea: { x: 0, y: 0, width: 960, height: 540 }, scaleFactor: 2 };
// the reviewer's counter-example in DIP: a 1000x600 px window is only 500x300 DIP, NOT maximized
assert.equal(isMaximizedDip({ x: 50, y: 50, width: 500, height: 300 }, [scaled]), false);
// a window that really does fill the work area IS maximized
assert.equal(isMaximizedDip({ x: 0, y: 0, width: 960, height: 540 }, [scaled]), true);
// a scale-1 display
const plain = { bounds: { x: 0, y: 0, width: 1920, height: 1080 }, workArea: { x: 0, y: 0, width: 1920, height: 1040 }, scaleFactor: 1 };
assert.equal(isMaximizedDip({ x: 100, y: 100, width: 1000, height: 600 }, [plain]), false);
// the maximized check uses the display the window sits on: a window as big as the small screen's
// work area is not maximized when it sits on the bigger screen next to it
const small = { bounds: { x: 0, y: 0, width: 800, height: 600 }, workArea: { x: 0, y: 0, width: 800, height: 600 }, scaleFactor: 1 };
const big = { bounds: { x: 800, y: 0, width: 1920, height: 1080 }, workArea: { x: 800, y: 0, width: 1920, height: 1040 }, scaleFactor: 1 };
assert.equal(isMaximizedDip({ x: 900, y: 0, width: 800, height: 600 }, [small, big]), false);
assert.equal(isMaximizedDip({ x: 0, y: 0, width: 800, height: 600 }, [small, big]), true);
// mixed scales: a scale-2 display (960 DIP wide) left of a scale-1 display whose DIP bounds start
// at x=960. In pixels that second display starts at 1920, not 960 — scaling bounds.x by each
// display's own scaleFactor placed it wrong and a window filling its work area read as not maximized.
const right = { bounds: { x: 960, y: 0, width: 1920, height: 1080 }, workArea: { x: 960, y: 0, width: 1920, height: 1040 }, scaleFactor: 1 };
assert.equal(isMaximizedDip({ x: 960, y: 0, width: 1920, height: 1040 }, [scaled, right]), true);
assert.equal(isMaximizedDip({ x: 960, y: 0, width: 960, height: 540 }, [scaled, right]), false);

// the nalaa-tralalaa review on PR #80: xwininfo reports the client box only, so the frame (a 28 px
// title bar here) is added back before the maximized / DIP checks, like GetWindowRect on Windows
const ext = parseFrameExtents("_NET_FRAME_EXTENTS(CARDINAL) = 1, 1, 28, 1");
assert.deepEqual(ext, { left: 1, right: 1, top: 28, bottom: 1 });
assert.deepEqual(expandFrame({ x: 100, y: 100, width: 1000, height: 600 }, ext), { x: 99, y: 72, width: 1002, height: 629 });
// a WM that doesn't set the property: the box is unchanged
assert.equal(parseFrameExtents(""), null);
assert.deepEqual(expandFrame({ x: 100, y: 100, width: 1000, height: 600 }, null), { x: 100, y: 100, width: 1000, height: 600 });
// a maximized window's client box is smaller than the work area by its frame, so it only counts
// as maximized once expanded (scale-1 display, so px and DIP agree here)
assert.equal(isMaximizedDip({ x: 1, y: 28, width: 1918, height: 1011 }, [plain]), false);
assert.equal(isMaximizedDip(expandFrame({ x: 1, y: 28, width: 1918, height: 1011 }, ext), [plain]), true);
console.log("perch.test ok");
