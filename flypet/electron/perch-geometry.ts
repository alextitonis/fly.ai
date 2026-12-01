// Pixel/DIP geometry for the perch watcher (flypet/electron/main.ts). Pure: no Electron import, so plain
// `node` can test it (flypet/src/perch.test.ts). xwininfo / GetWindowRect report screen PIXELS, while
// Electron's Display bounds and workArea are in DIPs — never compare the two units directly.
export interface Box { x: number; y: number; width: number; height: number }
export interface DisplayLike { bounds: Box; workArea: Box; scaleFactor: number }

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

/** screen pixels to DIPs: divide by the OWNING display's scaleFactor (getDisplayNearestPoint expects DIPs,
 * so feeding it pixel coordinates picks the wrong display on mixed-scale multi-monitor setups). */
export function toDipRect(box: Box, displays: DisplayLike[]): Box {
  const s = owningDisplay(box, displays)?.scaleFactor || 1;
  return { x: box.x / s, y: box.y / s, width: box.width / s, height: box.height / s };
}

/** maximized-like: the pixel box fills a whole work area. workArea is in DIPs, so scale it into pixels
 * before comparing — a 1000x600 px window on a scale-2 display (960x540 DIP work area) is only 500x300 DIP
 * and must NOT count as maximized. */
export function isMaximized(box: Box, displays: DisplayLike[]): boolean {
  return displays.some((d) => {
    const s = d.scaleFactor || 1;
    return box.width >= d.workArea.width * s && box.height >= d.workArea.height * s;
  });
}
