// The chat window's bounds, kept inside a display's work area (electron/main.ts "frame").
// The window grows around the fly for its chat, so when the fly sits high on the screen — perched on a
// window near the top, its y can be the work area's top — the chat's top would otherwise open above the
// screen and cut the chat off. The size is kept; only the corner moves, and the fly returns to its own
// spot when the chat closes (pet.ts closeTalk calls place()).
export interface Rect { x: number; y: number; width: number; height: number }

/** the rect, moved the least that keeps it inside `area` (a rect bigger than the area pins to its top-left) */
export function clampFrame(x: number, y: number, w: number, h: number, area: Rect): Rect {
  const width = Math.min(w, area.width), height = Math.min(h, area.height);
  return {
    x: Math.min(Math.max(x, area.x), area.x + area.width - width),
    y: Math.min(Math.max(y, area.y), area.y + area.height - height),
    width,
    height,
  };
}
