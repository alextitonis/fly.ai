// The native side: a small transparent window that only catches the mouse over the character, a tray menu and a settings
// window. Everything else lives in the pages (src/); they reach this file only through preload.ts.
import { execFile, spawn, type ChildProcess } from "node:child_process";
import { writeFile } from "node:fs/promises";
import { join, normalize, sep } from "node:path";
import { pathToFileURL } from "node:url";
import { setLang, t, type Lang } from "../src/i18n.ts";
import { clampFrame } from "./frame.ts";
import { expandFrame, isMaximizedDip, parseFrameExtents, type FrameExtents } from "./perch-geometry.ts";
import { BrowserWindow, Menu, Notification, Tray, app, desktopCapturer, dialog, globalShortcut, ipcMain, nativeImage, net, powerMonitor, protocol, screen, shell } from "electron";

const PET_SIZE = 300, CURSOR_MS = 50, ON_TOP_MS = 2_000;
const DIST = join(app.getAppPath(), "dist");
const LINKS = /^https:\/\/(www\.flyaiworld\.com|flyai-mine\.fly\.dev)\/|^https:\/\/x\.com\/intent\/|^https:\/\/dexscreener\.com\//;
const IDLE_S = 120, COMPUTE_MS = 5000;

let pet: BrowserWindow, settings: BrowserWindow | null = null, panel: BrowserWindow | null = null, tray: Tray;   // kept here so they aren't garbage collected
let hidden = false, quiet = false, coachOn = false;
// updates (2026-11-16, the user: "a function to update the app or show there is an update"): the newest GitHub release
// (tag flypet-v<x.y.z>) against this app's version, at start and every UPDATE_MS. A newer one: a notice from the fly, one
// system notification per version, and "Update to v..." at the top of its menu, which opens the download (the Microsoft
// Store's own page for the Store version, which updates itself)
const RELEASES = "https://api.github.com/repos/alextitonis/fly.ai/releases/latest";
const UPDATE_PAGE = "https://www.flyaiworld.com/flypet", STORE_PAGE = "ms-windows-store://pdp/?productid=9MZXQ4T6R3FC";
const UPDATE_MS = 6 * 3_600_000;
let update: string | null = null;
const parts = (v: string) => v.split(".").map((n) => Number(n) || 0);
export function newerVersion(a: string, b: string): boolean {
  const x = parts(a), y = parts(b);
  for (let i = 0; i < 3; i++) if ((x[i] ?? 0) !== (y[i] ?? 0)) return (x[i] ?? 0) > (y[i] ?? 0);
  return false;
}
async function checkUpdate() {
  try {
    const r = await net.fetch(RELEASES, { headers: { "User-Agent": "FlyPet", Accept: "application/vnd.github+json" } });
    if (!r.ok) return;
    const v = String(((await r.json()) as { tag_name?: string }).tag_name ?? "").replace(/^flypet-v/, "");
    if (!/^\d+\.\d+\.\d+$/.test(v) || !newerVersion(v, app.getVersion()) || update === v) return;
    update = v;
    tray?.setContextMenu(menu());
    pet?.webContents.send("update", v);
    if (Notification.isSupported()) new Notification({ title: "Fly Pet", body: t("updateReady", { v }) }).show();
  } catch { /* offline: the next check */ }
}
function getUpdate() { void shell.openExternal(process.windowsStore ? STORE_PAGE : UPDATE_PAGE); }
const COACH_VOICE_KEY = "Alt+Shift+V";   // ask the coach by voice (2026-12-10): press, speak, it stops when you go quiet
const COACH_KEY = "Alt+Shift+C";   // the coach's hotkey (one hint); not Ctrl+Alt, which is AltGr on Turkish and Spanish keyboards
const ROUND_KEY = "Escape";        // ends a running mini-game; held only while one runs, see ipcMain.on("round")
const ROUND_MAX_MS = 30_000;       // the longest a round may hold the key; matches CRUMB_MS in src/logic.ts
// The pet window is focusable:false, so a mini-game never sees a key press. A round asks us to hold
// Escape for its own length and we forward the key to the window; the round asks again to let go.
// A fallback of that length plus a second covers a page that froze before it could ask, and the
// window's own crash, reload and quit paths let go too. If another app already owns Escape,
// register() returns false and we stay quiet: the round still ends on its timer.
let roundFallback: NodeJS.Timeout | undefined;
function releaseRound() {
  if (roundFallback) { clearTimeout(roundFallback); roundFallback = undefined; }
  globalShortcut.unregister(ROUND_KEY);
}
function holdRound(ms: number) {
  releaseRound();
  const held = Math.min(ms, ROUND_MAX_MS);
  if (held <= 0) return;
  if (!globalShortcut.register(ROUND_KEY, () => pet.webContents.send("escape"))) return;
  roundFallback = setTimeout(releaseRound, held + 1_000);
}
interface ComputeState { phase: "off" | "waiting" | "loading" | "running" | "error"; jobs: number; perMinute: number; engine: string }

// the pages load from app:// rather than file://, which can't fetch avatar.json or read a GIF's pixels
protocol.registerSchemesAsPrivileged([{ scheme: "app", privileges: { standard: true, secure: true, supportFetchAPI: true } }]);

function serveApp() {
  protocol.handle("app", (req) => {
    const file = normalize(join(DIST, decodeURIComponent(new URL(req.url).pathname)));
    if (!file.startsWith(DIST + sep)) return new Response(null, { status: 403 });
    return net.fetch(pathToFileURL(file).toString());
  });
}

function lockDown(win: BrowserWindow) {
  win.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  win.webContents.on("will-navigate", (e) => e.preventDefault());
}

const webPreferences = { preload: join(__dirname, "preload.cjs"), contextIsolation: true, sandbox: true };

function createPet() {
  pet = new BrowserWindow({
    width: PET_SIZE, height: PET_SIZE, title: "Fly Pet", transparent: true, frame: false, hasShadow: false, resizable: false, maximizable: false,
    fullscreenable: false, alwaysOnTop: true, skipTaskbar: true, focusable: false, show: false, webPreferences,
  });
  // always on top (2026-11-13, the user: Alt+Tab dropped it behind other windows): the highest level, put back whenever it
  // loses the focus (its chat takes the keyboard) and every ON_TOP_MS
  keepOnTop();
  pet.on("blur", () => setTimeout(keepOnTop, 50));
  pet.on("hide", () => setTimeout(keepOnTop, 50));
  pet.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
  lockDown(pet);
  pet.webContents.on("render-process-gone", releaseRound);      // a round cannot ask for the key back
  // a reload starts a fresh page with no round; in-page moves and subframes keep the key
  pet.webContents.on("did-start-navigation", (d) => { if (d.isMainFrame && !d.isSameDocument) releaseRound(); });
  pet.once("ready-to-show", () => pet.showInactive());
  void pet.loadURL("app://fly/index.html");
}

// ---- the coach's tip box (2026-12-10): a small click-through box on top of the game, in the corner the player picked, so a
// tip shows where the eyes are in a full-screen game. No input, no focus, gone after a few seconds.
let tipWin: BrowserWindow | null = null, tipTimer: ReturnType<typeof setTimeout> | null = null;
const TIP_W = 380, TIP_H = 120;
const esc = (s: string) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
function showTip(text: string, corner: string) {
  const say = String(text ?? "").slice(0, 400);
  if (!say) return;
  const area = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()).workArea;
  const m = 16, right = corner.endsWith("r"), bottom = corner.startsWith("b");
  const x = right ? area.x + area.width - TIP_W - m : area.x + m, y = bottom ? area.y + area.height - TIP_H - m : area.y + m;
  if (!tipWin || tipWin.isDestroyed()) {
    tipWin = new BrowserWindow({ width: TIP_W, height: TIP_H, frame: false, transparent: true, resizable: false, movable: false,
      focusable: false, skipTaskbar: true, alwaysOnTop: true, hasShadow: false, show: false, fullscreenable: false,
      webPreferences: { contextIsolation: true, sandbox: true, javascript: false } });
    tipWin.setIgnoreMouseEvents(true);
    tipWin.setAlwaysOnTop(true, "screen-saver");
    tipWin.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
    lockDown(tipWin);
  }
  tipWin.setBounds({ x, y, width: TIP_W, height: TIP_H });
  const html = `<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:transparent;overflow:hidden}
div{box-sizing:border-box;max-height:${TIP_H}px;margin:0;padding:12px 14px;border-radius:14px;background:rgba(10,10,10,.88);
border:1px solid #7cf5c4;color:#fff;font:600 14px/1.35 system-ui,sans-serif;display:-webkit-box;-webkit-line-clamp:5;-webkit-box-orient:vertical;overflow:hidden}
b{color:#7cf5c4}</style><div><b>🪰 </b>${esc(say)}</div>`;
  void tipWin.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(html)).then(() => tipWin?.showInactive());
  if (tipTimer) clearTimeout(tipTimer);
  tipTimer = setTimeout(() => tipWin?.hide(), Math.min(14_000, 5_000 + say.length * 55));
}

function keepOnTop() {
  if (!pet || pet.isDestroyed() || !pet.isVisible()) return;
  pet.setAlwaysOnTop(true, "screen-saver");
  pet.moveTop();
}

// made when asked for and gone when closed: a second page held open all day costs about 70 MB. The pet keeps running.
function showSettings(section = "") {
  if (settings) {
    settings.show();
    settings.focus();
    if (section === "share") settings.webContents.send("share");
    return;
  }
  settings = new BrowserWindow({ width: 420, height: 660, title: "Fly Pet Settings", icon: join(DIST, "tray.png"), resizable: false, autoHideMenuBar: true, backgroundColor: "#0b0b0b", webPreferences });
  settings.setMenu(null);
  lockDown(settings);
  settings.on("closed", () => { settings = null; });
  void settings.loadURL(`app://fly/settings.html${section ? `#${section}` : ""}`);
}

// the pet's own window (2026-11-13): sign in, pick the fly, then its log, a chat and the alpha calls (src/panel.ts). Made when
// asked for, gone when closed, like settings
function showPanel(what = "") {
  if (panel) {
    panel.show();
    panel.focus();
    panel.webContents.send("panel", what);
    return;
  }
  panel = new BrowserWindow({ width: 440, height: 680, minWidth: 360, minHeight: 480, title: "Fly Pet", icon: join(DIST, "tray.png"), autoHideMenuBar: true, backgroundColor: "#0b0b0b", webPreferences });
  panel.setMenu(null);
  lockDown(panel);
  panel.on("closed", () => { panel = null; });
  if (!app.isPackaged) panel.webContents.openDevTools({ mode: "detach" });   // npm start: the console, for testing
  void panel.loadURL(`app://fly/panel.html${what ? `#${what}` : ""}`);
}

// the same menu from the tray and from right-clicking the fly: Windows 11 tucks a new tray icon away under its ^ arrow
function menu() {
  return Menu.buildFromTemplate([
    ...(update ? [{ label: t("menu.update", { v: update }), click: getUpdate }, { type: "separator" as const }] : []),
    { label: t("menu.open"), click: () => pet.webContents.send("open", "") },
    { label: t("menu.alpha"), click: () => pet.webContents.send("open", "alpha") },
    { label: t("menu.exp"), click: () => pet.webContents.send("open", "exp") },
    { type: "separator" },
    { label: t("menu.coach"), type: "checkbox", checked: coachOn, click: () => pet.webContents.send("coach", "toggle") },
    { label: t("menu.coachAsk"), accelerator: COACH_KEY, registerAccelerator: false, click: () => pet.webContents.send("coach", "hint") },
    { label: t("menu.coachVoice"), accelerator: COACH_VOICE_KEY, registerAccelerator: false, click: () => pet.webContents.send("coach", "voice") },
    { label: t("menu.coachPick"), click: () => showPanel("coach") },
    { type: "separator" },
    { label: t("menu.feed"), click: () => pet.webContents.send("feed") },
    { label: t("menu.hide"), type: "checkbox", checked: hidden, click: (item) => setHidden(item.checked) },
    { label: t("menu.quiet"), type: "checkbox", checked: quiet, click: (item) => setQuiet(item.checked) },
    { type: "separator" },
    { label: t("menu.share"), click: () => showSettings("share") },
    { label: t("menu.settings"), click: () => showSettings() },
    { label: t("menu.close"), click: () => app.quit() },
  ]);
}
function setHidden(on: boolean) {
  hidden = on;
  if (on) pet.hide(); else pet.showInactive();
  tray.setContextMenu(menu());
}
function setQuiet(on: boolean) {
  quiet = on;
  pet.webContents.send("quiet", on);
  tray.setContextMenu(menu());
}
function createTray() {
  tray = new Tray(join(DIST, "tray.png"));
  tray.setToolTip("Fly Pet");
  tray.setContextMenu(menu());
  tray.on("click", () => pet.webContents.send("open", ""));
}

/**
 * A transparent window still catches clicks, and on Linux a window that ignores clicks gets no mouse moves at all. So
 * the cursor is read here on every system, and the page answers with set-ignore for what's under it.
 */
function watchCursor() {
  let wasInside = false, sent = false;
  let cursorTimer: NodeJS.Timeout | null = null, onTopTimer: NodeJS.Timeout | null = null;
  let locked = false, suspended = false;
  const poll = () => {
    if (pet.isDestroyed() || !pet.isVisible()) return;
    const c = screen.getCursorScreenPoint(), b = pet.getBounds();
    const x = c.x - b.x, y = c.y - b.y;
    const inside = x >= 0 && y >= 0 && x < b.width && y < b.height;
    // The page hit-tests the sprite and the bubbles, so it needs the pointer only while that pointer is
    // over the window. The first message always goes, because it is what makes the window click-through;
    // after that, one message on the way out hands the clicks back to the desktop, and a pointer that
    // stays elsewhere then costs nothing instead of twenty messages a second.
    if (!inside && !wasInside && sent) return;
    sent = true;
    wasInside = inside;
    pet.webContents.send("cursor", { x, y, inside });
  };
  // Nobody can hover a hidden pet or one behind a locked screen, so both timers sleep then instead of
  // waking 20x a second all day (issue #60). On the way back `sent` resets, so the first poll re-sends
  // the click-through state exactly like at start.
  const sync = () => {
    const run = !locked && !suspended && !pet.isDestroyed() && pet.isVisible();
    if (run && !cursorTimer) {
      keepOnTop();
      cursorTimer = setInterval(poll, CURSOR_MS);
      onTopTimer = setInterval(keepOnTop, ON_TOP_MS);   // Windows can drop it
    } else if (!run && cursorTimer) {
      clearInterval(cursorTimer); cursorTimer = null;
      if (onTopTimer) clearInterval(onTopTimer);
      onTopTimer = null;
      sent = false; wasInside = false;
    }
  };
  pet.on("show", sync);
  pet.on("hide", sync);
  powerMonitor.on("lock-screen", () => { locked = true; sync(); });
  powerMonitor.on("unlock-screen", () => { locked = false; sync(); });
  powerMonitor.on("suspend", () => { suspended = true; sync(); });
  powerMonitor.on("resume", () => { suspended = false; sync(); });
  sync();
}

/**
 * Mining runs in its own hidden window, only while it's on and allowed: closing that window is the whole of stopping it, so
 * nothing runs or holds memory otherwise. Never on battery; without "any time", only after IDLE_S with no mouse or keyboard.
 */
let mineOn = false, mineAnyTime = false, miner: BrowserWindow | null = null;
let computeState: ComputeState = { phase: "off", jobs: 0, perMinute: 0, engine: "" };
function setComputeState(s: ComputeState) {
  computeState = s;
  settings?.webContents.send("compute-state", s);
}
function computeTick() {
  const allowed = mineOn && !powerMonitor.isOnBatteryPower() && (mineAnyTime || powerMonitor.getSystemIdleTime() >= IDLE_S);
  if (allowed && !miner) {
    miner = new BrowserWindow({ show: false, title: "Fly Pet mining", webPreferences: { ...webPreferences, backgroundThrottling: false } });
    lockDown(miner);
    miner.on("closed", () => {
      miner = null;
      setComputeState({ phase: mineOn ? "waiting" : "off", jobs: 0, perMinute: 0, engine: "" });
    });
    setComputeState({ phase: "loading", jobs: 0, perMinute: 0, engine: "" });
    void miner.loadURL("app://fly/miner.html");
  } else if (!allowed && miner) {
    miner.close();                             // its page gives its unfinished jobs back as it goes
  } else if (!allowed) {
    const phase = mineOn ? "waiting" : "off";
    if (computeState.phase !== phase) setComputeState({ phase, jobs: 0, perMinute: 0, engine: "" });
  }
}

function handleCalls() {
  ipcMain.on("compute", (_e, on: boolean, anyTime: boolean) => {
    mineOn = !!on;
    mineAnyTime = !!anyTime;
    computeTick();
  });
  ipcMain.handle("compute-state", () => computeState);
  ipcMain.on("compute-report", (e, s: Omit<ComputeState, "phase"> & { phase: "loading" | "running" | "error" }) => {
    if (miner && e.sender === miner.webContents) setComputeState(s);
  });
  ipcMain.handle("save-image", async (_e, dataUrl: string) => {
    const { canceled, filePath } = await dialog.showSaveDialog({ defaultPath: "fly-pet.png", filters: [{ name: "PNG", extensions: ["png"] }] });
    if (!canceled && filePath) await writeFile(filePath, nativeImage.createFromDataURL(dataUrl).toPNG());
  });
  ipcMain.on("place", (_e, x: number, y: number) => {
    // bounds, not position: setPosition can grow a window that crosses screens with different scaling
    pet.setBounds({ x: Math.round(x), y: Math.round(y), width: PET_SIZE, height: PET_SIZE });
  });
  // the fly's own chat (2026-11-13, the user: "the chat etc to be on itself not a separate thing/tab"): the window grows
  // around the fly for the chat panel, and takes the keyboard while it's open
  ipcMain.on("frame", (_e, x: number, y: number, w: number, h: number) => {
    // the chat grows around the fly, so a fly perched high opens it above the screen: keep it in the work area
    const width = Math.round(Math.max(PET_SIZE, Math.min(w, 600))), height = Math.round(Math.max(PET_SIZE, Math.min(h, 1000)));
    pet.setBounds(clampFrame(Math.round(x), Math.round(y), width, height, screen.getDisplayMatching(pet.getBounds()).workArea));
  });
  ipcMain.on("pet-focus", (_e, on: boolean) => {
    pet.setFocusable(!!on);
    if (on) pet.focus(); else pet.blur();
    keepOnTop();
  });
  ipcMain.on("menu", () => menu().popup({ window: pet }));
  ipcMain.on("panel", (_e, what: string) => showPanel(typeof what === "string" ? what : ""));
  ipcMain.on("panel-close", () => { panel?.close(); pet.webContents.send("open", ""); });   // picked: the chat opens on the fly
  ipcMain.on("quit", () => app.quit());
  ipcMain.on("perch", (_e, on: boolean) => perchWatch(!!on));
  ipcMain.on("round", (e, ms: number) => {
    if (e.sender !== pet.webContents) return;            // only the pet page may borrow Escape
    holdRound(typeof ms === "number" ? ms : 0);
  });
  ipcMain.handle("perch-available", () => perchAvailable());   // async: the X11 tool check must not block a preload
  // ---- the game coach (flytrade/COACH-PLAN.md): the pet only looks; it never sends input to a game ----------------
  // the open windows to pick the game from, with small thumbnails: only while the picker is open, never in a loop
  ipcMain.handle("coach-sources", async () => {
    const own = new Set(BrowserWindow.getAllWindows().map((w) => w.getMediaSourceId()));
    const list = await desktopCapturer.getSources({ types: ["window"], thumbnailSize: { width: 240, height: 135 }, fetchWindowIcons: false });
    return list.filter((s) => !own.has(s.id) && s.name && !s.thumbnail.isEmpty())
      .map((s) => ({ id: s.id, name: s.name, thumb: s.thumbnail.toDataURL() }));
  });
  // the picked window's process name, as Task Manager shows it (Windows: tasklist, once per pick) - the coach matches its
  // tuned games on it. Elsewhere none: the server goes by the window title
  ipcMain.handle("coach-process", (_e, title: string) => new Promise<string | null>((resolve) => {
    if (process.platform !== "win32" || typeof title !== "string" || !title) return resolve(null);
    execFile("tasklist", ["/v", "/fo", "csv", "/nh", "/fi", `WINDOWTITLE eq ${title.replace(/"/g, "")}`], { timeout: 8000, windowsHide: true },
      (err, out) => resolve(err ? null : (/^"([^"]+\.exe)"/im.exec(out)?.[1] ?? null)));
  }));
  // finding the game by itself (2026-11-14, the user: "shouldn't it automatically select?"): the capturable windows with
  // their program name and install folder - one PowerShell call when Coach mode starts or a hint is asked, never in a
  // loop. The matching is done in the page (src/coach.ts) against the coach's game list: titles stay on this PC.
  ipcMain.handle("coach-detect", async () => {
    const own = new Set(BrowserWindow.getAllWindows().map((w) => w.getMediaSourceId()));
    const sources = (await desktopCapturer.getSources({ types: ["window"], thumbnailSize: { width: 0, height: 0 }, fetchWindowIcons: false }))
      .filter((s) => !own.has(s.id) && s.name);
    const procs = await windowPrograms();
    return sources.map((s) => {
      const p = procs.find((x) => x.t === s.name);
      return { id: s.id, name: s.name, process: p ? `${p.p}.exe` : null, path: p?.f ?? null };
    });
  });
  // how hard the whole app works (percent of one core, all its processes) and how long the user has been away
  ipcMain.handle("coach-load", () => ({
    cpu: app.getAppMetrics().reduce((s, m) => s + (m.cpu?.percentCPUUsage ?? 0), 0),
    idle: powerMonitor.getSystemIdleTime(),
  }));
  ipcMain.on("coach-tip", (_e, text: string, corner: string) => showTip(String(text ?? ""), ["tl", "tr", "bl", "br"].includes(corner) ? corner : "tr"));
  ipcMain.on("coach-state", (_e, on: boolean) => {
    coachOn = !!on;
    tray?.setContextMenu(menu());
  });
  ipcMain.on("lang", (_e, lang: Lang) => {
    setLang(lang);
    tray?.setContextMenu(menu());
  });
  ipcMain.on("set-ignore", (_e, through: boolean) => pet.setIgnoreMouseEvents(!!through));
  ipcMain.handle("work-area", () => screen.getDisplayMatching(pet.getBounds()).workArea);
  ipcMain.on("notify", (_e, title: string, body: string) => {
    if (Notification.isSupported()) new Notification({ title: String(title), body: String(body), silent: true }).show();
  });
  ipcMain.handle("open-url", (_e, url: string) => {
    if (!LINKS.test(url) && !/^http:\/\/(localhost|127\.0\.0\.1)[:/]/.test(url)) throw new Error("that link isn't ours");
    return shell.openExternal(url);
  });
  // no login items on Linux: the settings window hides the box when this says null
  // the Microsoft Store version (process.windowsStore): Windows itself starts it (the package's StartupTask; the user
  // turns it off in Task Manager > Startup apps), so the box is hidden there too
  ipcMain.handle("autostart-get", () => (process.platform === "linux" || process.windowsStore ? null : app.getLoginItemSettings().openAtLogin));
  ipcMain.on("autostart-set", (_e, on: boolean) => app.setLoginItemSettings({ openAtLogin: !!on }));
}

/** Windows: every program with a window - its name, its window's title and where it is installed (Get-Process). Elsewhere
 * nothing: the coach then goes by the window titles alone. A program run as admin may hide its folder: name only. */
function windowPrograms(): Promise<{ p: string; t: string; f: string | null }[]> {
  if (process.platform !== "win32") return Promise.resolve([]);
  const ps = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Process | Where-Object { $_.MainWindowTitle } | " +
    "ForEach-Object { [pscustomobject]@{ p = $_.ProcessName; t = $_.MainWindowTitle; f = $(try { $_.Path } catch { $null }) } } | ConvertTo-Json -Compress";
  return new Promise((resolve) => {
    execFile("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", ps], { timeout: 12_000, windowsHide: true, encoding: "utf8", maxBuffer: 4 << 20 },
      (err, out) => {
        if (err) return resolve([]);
        try {
          const j = JSON.parse(String(out).trim() || "[]");
          resolve((Array.isArray(j) ? j : [j]).filter((x) => x && x.p && x.t));
        } catch { resolve([]); }
      });
  });
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", () => {            // opening it again brings it back, and shows the way to close it
    if (hidden) setHidden(false);
    pet.webContents.send("open", "");
  });
  app.on("window-all-closed", () => {});     // it lives in the tray
  app.dock?.hide();                          // and on macOS not in the Dock
  if (process.platform === "win32") app.setAppUserModelId("com.flyaiworld.flypet");
  void app.whenReady().then(() => {
    serveApp();
    handleCalls();
    createPet();
    createTray();
    setTimeout(() => void checkUpdate(), 30_000);
    setInterval(() => void checkUpdate(), UPDATE_MS);
    watchCursor();
    setInterval(computeTick, COMPUTE_MS);
    globalShortcut.register(COACH_KEY, () => pet.webContents.send("coach", "hint"));   // false if another app holds it
    globalShortcut.register(COACH_VOICE_KEY, () => pet.webContents.send("coach", "voice"));
  });
  app.on("will-quit", () => { globalShortcut.unregisterAll(); perchWatch(false); });
}

// ---- sitting on your windows (2026-11-18, flypet/EXPEDITIONS-PLAN.md; the user: "Also window perching") -------------------
// Windows: one small PowerShell loop reads the window in front (its box, process and class) every 0.7 s while the
// setting is on, and the pet hears its box in screen DIPs - or null for the desktop, the taskbar, our own windows, a
// minimized or maximized window. Linux on X11: the same watch, built from the tools an X11 desktop already has
// (x11-utils): one long-running `xprop -root -spy _NET_ACTIVE_WINDOW` reports focus changes the moment they happen,
// and a 0.7 s poll re-reads the front window's box — one xwininfo call a tick (dragging a window doesn't change
// focus, so the spy alone would miss it). Wayland has no such query, so it stays off, and so does macOS. It only
// reads where a window is: never its contents, never any input, and the pid is read only to skip our own windows.
const PERCH_PS = `
Add-Type @"
using System; using System.Text; using System.Runtime.InteropServices;
public class FlyW {
  [StructLayout(LayoutKind.Sequential)] public struct Box { public int L; public int T; public int R; public int B; }
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out Box b);
  [DllImport("user32.dll")] public static extern int GetWindowThreadProcessId(IntPtr h, out int p);
  [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
}
"@
while ($true) {
  $h = [FlyW]::GetForegroundWindow(); $b = New-Object FlyW+Box; [void][FlyW]::GetWindowRect($h, [ref]$b)
  $p = 0; [void][FlyW]::GetWindowThreadProcessId($h, [ref]$p); $c = New-Object System.Text.StringBuilder 64; [void][FlyW]::GetClassName($h, $c, 64)
  [Console]::Out.WriteLine("$h|$p|$($b.L)|$($b.T)|$($b.R)|$($b.B)|$([int][FlyW]::IsZoomed($h))|$([int][FlyW]::IsIconic($h))|$c")
  Start-Sleep -Milliseconds 700
}`;
const PERCH_SKIP = new Set(["Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow", "Windows.UI.Core.CoreWindow"]);
let perchProc: ChildProcess | null = null, perchLast = "";
/** whether perching can run here: Windows always; Linux on X11 with xprop + xwininfo installed (checked once) */
let perchX11OK: Promise<boolean> | null = null;
function perchAvailable(): Promise<boolean> {
  if (process.platform === "win32") return Promise.resolve(true);
  if (process.platform !== "linux" || !process.env.DISPLAY || process.env.XDG_SESSION_TYPE === "wayland") return Promise.resolve(false);
  perchX11OK ??= new Promise((resolve) => {
    execFile("sh", ["-c", "command -v xprop >/dev/null && command -v xwininfo >/dev/null"], { timeout: 5_000 },
      (err) => resolve(!err));
  });
  return perchX11OK;
}
/** tell the pet, once per change: the front window's box in DIPs, or null when there is none to sit on */
function perchEmit(msg: { id: string; x: number; y: number; width: number; height: number } | null) {
  const key = JSON.stringify(msg);
  if (key !== perchLast && pet && !pet.isDestroyed()) { perchLast = key; pet.webContents.send("perch", msg); }
}
const execFileP = (cmd: string, args: string[]) => new Promise<string>((ok) => {
  execFile(cmd, args, { timeout: 5_000 }, (err, out) => ok(err ? "" : String(out ?? "")));
});
/** the active window's id on X11, or null (0x0 = no window in front) */
function x11ActiveId(out: string): string | null {
  const m = out.match(/window id # (0x[0-9a-fA-F]+)/);
  return m && m[1] !== "0x0" ? m[1]! : null;
}
/** a window's box from xwininfo, or null when the output doesn't parse; mapped = the window is on screen */
function x11Box(out: string): { x: number; y: number; width: number; height: number; mapped: boolean } | null {
  const num = (re: RegExp) => { const m = out.match(re); return m ? Number(m[1]) : NaN; };
  const x = num(/Absolute upper-left X:\s+(-?\d+)/), y = num(/Absolute upper-left Y:\s+(-?\d+)/);
  const width = num(/Width:\s+(\d+)/), height = num(/Height:\s+(\d+)/);
  if (![x, y, width, height].every(Number.isFinite)) return null;
  return { x, y, width, height, mapped: /Map State:\s+IsViewable/.test(out) };
}
/** a window's pid from xprop, or null when the window doesn't report one (some toolkits don't set it) */
function x11Pid(out: string): number | null {
  const m = out.match(/_NET_WM_PID\(CARDINAL\) = (\d+)/);
  return m ? Number(m[1]) : null;
}
let perchSpy: ChildProcess | null = null, perchTimer: NodeJS.Timeout | null = null, perchBusy = false, perchPending = false, perchWanted = false;
let perchLastId: string | null = null, perchPolls = 0;
const perchPidCache = new Map<string, number | null>();
const perchFrameCache = new Map<string, FrameExtents | null>();
/** read the front window on X11 and tell the pet. full = re-ask who is in front (focus may have changed); otherwise
 * just re-read the last window's box — a drag moves it without changing focus, and that is one xwininfo call. The
 * pid and the frame extents are asked once per window and cached (neither changes for a window id; a new id
 * always re-asks, so a reused id can't serve a stale pid or stale extents). Skips our own windows, unmapped
 * ones, tiny ones, and ones that fill a whole work
 * area (maximized-like: the fly has no top edge to sit on). */
async function perchReadX11(full: boolean) {
  if (perchBusy) { if (full) perchPending = true; return; }   // a focus change mid-tick is queued, not dropped
  perchBusy = true;
  try {
    let id = perchLastId;
    if (full || !id) {
      id = x11ActiveId(await execFileP("xprop", ["-root", "_NET_ACTIVE_WINDOW"]));
      if (!id) { perchLastId = null; perchEmit(null); return; }
      if (id !== perchLastId) {
        perchLastId = id;
        if (perchPidCache.size >= 32 && !perchPidCache.has(id)) perchPidCache.clear();
        perchPidCache.set(id, x11Pid(await execFileP("xprop", ["-id", id, "_NET_WM_PID"])));
        if (perchFrameCache.size >= 32 && !perchFrameCache.has(id)) perchFrameCache.clear();
        perchFrameCache.set(id, parseFrameExtents(await execFileP("xprop", ["-id", id, "_NET_FRAME_EXTENTS"])));
      }
    }
    const client = x11Box(await execFileP("xwininfo", ["-id", id]));
    // xwininfo reports the client box only: grow it by the frame first, so the maximized / minimum-size
    // checks and the DIP conversion all see the frame box, like GetWindowRect on Windows
    const box = client ? { ...expandFrame(client, perchFrameCache.get(id) ?? null), mapped: client.mapped } : null;
    const pid = perchPidCache.get(id) ?? null;
    // screenToDipRect is Windows-only; on Linux convert both corners with screenToDipPoint.
    // The maximized check runs on the DIP box: pixel origins don't follow from DIP bounds on a
    // mixed-scale desktop (see perch-geometry.ts), but Electron's own conversion knows them.
    const dip = !box ? null : (() => {
      const a = screen.screenToDipPoint({ x: box.x, y: box.y });
      const b = screen.screenToDipPoint({ x: box.x + box.width, y: box.y + box.height });
      return { x: a.x, y: a.y, width: b.x - a.x, height: b.y - a.y };
    })();
    const maximized = !!dip && isMaximizedDip(dip, screen.getAllDisplays());
    const skip = !box || !box.mapped || pid === process.pid || !(box.width >= 240 && box.height >= 120) || maximized;
    perchEmit(!skip && dip ? { id, x: dip.x, y: dip.y, width: dip.width, height: dip.height } : null);
  } catch { /* a failed read just skips this tick: the next poll tries again */ } finally {
    perchBusy = false;
    if (perchPending) { perchPending = false; void perchReadX11(true); }
  }
}
function perchSpyStart() {
  if (perchSpy || !perchWanted) return;
  const spy = spawn("xprop", ["-root", "-spy", "_NET_ACTIVE_WINDOW"]);
  perchSpy = spy;
  let buf = "";
  spy.stdout?.setEncoding("utf8");
  spy.stdout?.on("data", (chunk: string) => {
    buf += chunk;
    let i: number;
    while ((i = buf.indexOf("\n")) >= 0) { buf = buf.slice(i + 1); void perchReadX11(true); }
  });
  spy.on("error", () => { if (perchSpy === spy) perchSpy = null; });   // a missing xprop must not crash main
  spy.on("exit", () => {
    if (perchSpy !== spy) return;
    perchSpy = null;
    if (perchWanted) setTimeout(perchSpyStart, 5_000);   // restart while the watcher is on, without a tight loop
  });
}
function perchWatchLinux() {
  if (perchTimer) return;
  perchSpyStart();
  void perchReadX11(true);
  perchTimer = setInterval(() => {
    // a missed spy event heals itself: every 10th tick re-asks who is in front
    void perchReadX11(++perchPolls % 10 === 0);
  }, 700);
}
function perchWatch(on: boolean) {
  perchWanted = on;
  if (!on) {
    perchProc?.kill(); perchProc = null;
    perchSpy?.kill(); perchSpy = null;
    if (perchTimer) { clearInterval(perchTimer); perchTimer = null; }
    perchLast = ""; perchLastId = null;
    return;
  }
  if (process.platform === "win32") {
    if (perchProc) return;
    perchWatchWin();
    return;
  }
  if (process.platform === "linux") void perchAvailable().then((ok) => { if (ok && perchWanted) perchWatchLinux(); });
}
function perchWatchWin() {
  const ps = spawn("powershell.exe", ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", PERCH_PS], { windowsHide: true });
  perchProc = ps;
  let buf = "";
  ps.stdout?.setEncoding("utf8");
  ps.stdout?.on("data", (chunk: string) => {
    buf += chunk;
    let i: number;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
      const [hwnd, pid, l, t_, r, b, zoomed, iconic, cls] = line.split("|");
      const box = { x: Number(l), y: Number(t_), width: Number(r) - Number(l), height: Number(b) - Number(t_) };
      const skip = !hwnd || Number(pid) === process.pid || zoomed === "1" || iconic === "1" || PERCH_SKIP.has(cls ?? "")
        || !(box.width >= 240 && box.height >= 120) || [box.x, box.y, box.width, box.height].some((n) => !Number.isFinite(n));
      const dip = skip ? null : screen.screenToDipRect(null, box);   // Windows-only API, as before this PR
      const msg = dip ? { id: hwnd, x: dip.x, y: dip.y, width: dip.width, height: dip.height } : null;
      const key = JSON.stringify(msg);
      if (key !== perchLast && pet && !pet.isDestroyed()) { perchLast = key; pet.webContents.send("perch", msg); }
    }
  });
  ps.on("exit", () => { if (perchProc === ps) perchProc = null; });
}
