// Pixel/DIP geometry for the perch watcher (flypet/electron/main.ts). Pure: no Electron import, so plain
// `node` can test it (flypet/src/perch.test.ts). xwininfo reports screen PIXELS, while
// Electron's Display bounds and workArea are in DIPs — never compare the two units directly.
export interface Box { x: number; y: number; width: number; height: number }
export interface DisplayLike { bounds: Box; workArea: Box; scaleFactor: number }
/** the frame around a client window: the border widths the window manager adds, from xprop
 * `_NET_FRAME_EXTENTS(CARDINAL) = left, right, top, bottom` */
export interface FrameExtents { left: number; right: number; top: number; bottom: number }

/** the display a DIP-space box sits on. Falls back to the display holding the box centre, then the
 * first display, when the top-left corner is off every screen. */
export function owningDisplay(box: Box, displays: DisplayLike[]): DisplayLike | null {
  const contains = (px: number, py: number) => displays.find((d) =>
    px >= d.bounds.x && px < d.bounds.x + d.bounds.width
      && py >= d.bounds.y && py < d.bounds.y + d.bounds.height);
  return contains(box.x, box.y)
    ?? contains(box.x + box.width / 2, box.y + box.height / 2)
    ?? displays[0] ?? null;
}

/** maximized-like: the DIP box fills a whole work area. The box must already be in DIPs
 * (screen.screenToDipPoint in main.ts): a pixel box cannot be placed by scaling each display's
 * DIP bounds by its own scaleFactor, because on a mixed-scale desktop the second display's
 * pixel origin is the first display's physical width, not bounds.x * its scale — a window
 * filling that display's work area was reported as not maximized, so the fly tried to perch
 * on a window with no top edge to sit on. */
export function isMaximizedDip(box: Box, displays: DisplayLike[]): boolean {
  const d = owningDisplay(box, displays);   // the display the window sits on, not any display
  if (!d) return false;
  const wa = d.workArea, slack = 8;   // a few DIP: some WMs offset a maximized frame
  // it must also sit on the work area: a work-area-sized window pushed down (bottom off screen) isn't maximized (from #928)
  return box.width >= wa.width && box.height >= wa.height &&
    box.x <= wa.x + slack && box.y <= wa.y + slack &&
    box.x + box.width >= wa.x + wa.width - slack && box.y + box.height >= wa.y + wa.height - slack;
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
