// Pixel/DIP geometry for the perch watcher (flypet/electron/main.ts). Pure: no Electron import, so plain
// `node` can test it (flypet/src/perch.test.ts). xwininfo reports screen PIXELS, while
// Electron's Display bounds and workArea are in DIPs — never compare the two units directly.
export interface Box { x: number; y: number; width: number; height: number }
export interface DisplayLike { bounds: Box; workArea: Box; scaleFactor: number }
/** the frame around a client window: the border widths the window manager adds, from xprop
 * `_NET_FRAME_EXTENTS(CARDINAL) = left, right, top, bottom` */
export interface FrameExtents { left: number; right: number; top: number; bottom: number }

/** the display a pixel-space box sits on: bounds are in DIPs, so scale them into pixels first. Falls back to
 * the display holding the box centre, then the first display, when the top-left corner is off every screen. */
export function owningDisplay(box: Box, displays: DisplayLike[]): DisplayLike | null {
  const contains = (px: number, py: number) => displays.find((d) => {
    const s = d.scaleFactor || 1;
    return px >= d.bounds.x * s && px < (d.bounds.x + d.bounds.width) * s
      && py >= d.bounds.y * s && py < (d.bounds.y + d.bounds.height) * s;
  });
  return contains(box.x, box.y)
    ?? contains(box.x + box.width / 2, box.y + box.height / 2)
    ?? displays[0] ?? null;
}

/** maximized-like: the pixel box fills a whole work area. workArea is in DIPs, so scale it into pixels
 * before comparing — a 1000x600 px window on a scale-2 display (960x540 DIP work area) is only 500x300 DIP
 * and must NOT count as maximized. */
export function isMaximized(box: Box, displays: DisplayLike[]): boolean {
  const d = owningDisplay(box, displays);   // the display the window sits on, not any display
  if (!d) return false;
  const s = d.scaleFactor || 1, wa = d.workArea, slack = 8;   // a few px: some WMs offset a maximized frame
  // it must also sit on the work area: a work-area-sized window pushed down (bottom off screen) isn't maximized (from #928).
  // Every edge must land within the slack of the work area's edge: one-sided >= checks also called a window
  // far larger than the work area, shifted up-left off screen, maximized.
  const left = wa.x * s, top = wa.y * s, right = (wa.x + wa.width) * s, bottom = (wa.y + wa.height) * s;
  return Math.abs(box.x - left) <= slack && Math.abs(box.y - top) <= slack &&
    Math.abs(box.x + box.width - right) <= slack && Math.abs(box.y + box.height - bottom) <= slack;
}

/** a window's frame extents from xprop, or null when the WM doesn't set the property (some don't):
 * the box then stays the client box, as before. */
export function parseFrameExtents(out: string): FrameExtents | null {
  const m = out.match(/_NET_FRAME_EXTENTS\(CARDINAL\) = (\d+), (\d+), (\d+), (\d+)/);
  if (!m) return null;
  return { left: Number(m[1]), right: Number(m[2]), top: Number(m[3]), bottom: Number(m[4]) };
}

/** the client box grown by its frame: what GetWindowRect reports on Windows, so the fly stands on the
 * frame's top edge instead of inside the title bar. No extents: the box is unchanged. */
export function expandFrame(box: Box, ext: FrameExtents | null): Box {
  if (!ext) return box;
  return { x: box.x - ext.left, y: box.y - ext.top, width: box.width + ext.left + ext.right, height: box.height + ext.top + ext.bottom };
}
