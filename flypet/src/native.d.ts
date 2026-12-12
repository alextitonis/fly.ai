// electron/preload.ts, absent when a page runs in a plain browser (npm run dev)
interface ComputeState { phase: "off" | "waiting" | "loading" | "running" | "error"; jobs: number; perMinute: number; engine: string }

interface Window {
  flyNative?: {
    menu(): void;
    quit(): void;
    setLang(lang: string): void;
    saveImage(dataUrl: string): Promise<void>;
    compute(on: boolean, anyTime: boolean): void;
    computeState(): Promise<ComputeState>;
    onComputeState(fn: (s: ComputeState) => void): void;
    computeReport(s: { phase: string; jobs: number; perMinute: number; engine: string }): void;
    onShare(fn: () => void): void;
    place(x: number, y: number): void;
    setIgnore(through: boolean): void;
    workArea(): Promise<{ x: number; y: number; width: number; height: number }>;
    notify(title: string, body: string): void;
    openUrl(url: string): Promise<void>;
    autostart(): Promise<boolean | null>;
    setAutostart(on: boolean): void;
    onCursor(fn: (c: { x: number; y: number; inside: boolean }) => void): void;
    round?(ms: number): void;
    onEscape?(fn: () => void): void;
    onQuiet(fn: (on: boolean) => void): void;
    onFeed(fn: () => void): void;
    onUpdate?(fn: (v: string) => void): void;
    openPanel(what?: string): void;
    frame(x: number, y: number, w: number, h: number): void;
    petFocus(on: boolean): void;
    onOpen(fn: (what: string) => void): void;
    closePanel(): void;
    onPanel?(fn: (what: string) => void): void;
    coachSources(): Promise<{ id: string; name: string; thumb: string }[]>;
    coachProcess(title: string): Promise<string | null>;
    coachDetect(): Promise<{ id: string; name: string; process: string | null; path: string | null }[]>;
    coachLoad(): Promise<{ cpu: number; idle: number }>;
    coachState(on: boolean): void;
    coachTip?(text: string, corner: string): void;
    onCoach(fn: (what: string) => void): void;
    perch?(on: boolean): void;
    onPerch?(fn: (w: { id: string; x: number; y: number; width: number; height: number } | null) => void): void;
    perchAvailable?(): Promise<boolean>;
    platform?: string;
  };
}
