// Voice for the game coach (2026-12-10, the user: "we can add option to speak via voice also while playing"):
//   ask    Alt+Shift+V (or the chat's 🎤): the mic records one short question - it stops by itself when you go quiet,
//          after 20 s, or on a second press - and it goes to the coach as 16 kHz mono WAV with the game frame. The
//          coach hears it once and drops it; nothing is kept here either.
//   speak  the coach's answer read aloud with the computer's own voice (free, offline), if the player turned it on.
import type { Lang } from "./i18n.ts";

const RATE = 16_000, MAX_MS = 20_000, QUIET_MS = 1_400, NO_SPEECH_MS = 6_000, SPEECH_RMS = 0.02;

export interface Recording { done: Promise<string | null>; stop(): void }

/** Record one question. done = base64 WAV, or null when nothing was said. Throws when the mic can't be opened. */
export async function recordQuestion(): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  let ctx: AudioContext | null = null;
  try {
    ctx = new AudioContext({ sampleRate: RATE });
    const src = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    const parts: Float32Array[] = [];
    const started = Date.now();
    let spoke = false, lastLoud = Date.now(), finished = false;
    let finish: (v: string | null) => void = () => {};
    const done = new Promise<string | null>((r) => { finish = r; });

    const stop = () => {
      if (finished) return;
      finished = true;
      proc.disconnect(); src.disconnect();
      stream.getTracks().forEach((tr) => tr.stop());
      void ctx!.close();
      finish(spoke ? wavBase64(parts, ctx!.sampleRate) : null);
    };
    proc.onaudioprocess = (e) => {
      if (finished) return;
      const x = e.inputBuffer.getChannelData(0);
      parts.push(new Float32Array(x));
      let sum = 0;
      for (let i = 0; i < x.length; i++) sum += x[i]! * x[i]!;
      const now = Date.now();
      if (Math.sqrt(sum / x.length) > SPEECH_RMS) { spoke = true; lastLoud = now; }
      if (now - started > MAX_MS || (spoke && now - lastLoud > QUIET_MS) || (!spoke && now - started > NO_SPEECH_MS)) stop();
    };
    src.connect(proc);
    proc.connect(ctx.destination);           // a script processor only runs while connected; it writes silence
    return { done, stop };
  } catch (e) {
    stream.getTracks().forEach((tr) => tr.stop());
    if (ctx) void ctx.close();
    throw e;
  }
}

/** PCM16 mono WAV, base64 */
export function wavBase64(parts: Float32Array[], rate: number): string {
  const n = parts.reduce((a, p) => a + p.length, 0);
  const buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
  const str = (o: number, s: string) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); str(8, "WAVE"); str(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, "data"); v.setUint32(40, n * 2, true);
  let o = 44;
  for (const p of parts) for (let i = 0; i < p.length; i++, o += 2) v.setInt16(o, Math.max(-1, Math.min(1, p[i]!)) * 0x7fff, true);
  const bytes = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

// ---- speaking -------------------------------------------------------------------------------------------------------
const VOICE_LANG: Record<Lang, string> = { en: "en", "zh-Hans": "zh-CN", "zh-Hant": "zh-TW", ko: "ko", tr: "tr", es: "es" };

/** What is read aloud: the line without emoji and arrows */
export function speakable(text: string): string {
  // arrows and check marks aren't emoji, so the voice read them out ("right arrow"): the coach's run review starts
  // each line with ✓ or → (from #455)
  return text.replace(/[\p{Extended_Pictographic}←-⇿✓✔⟰-⟿⤀-⥿️‍]/gu, "").replace(/\s*[—–]\s*/g, ", ").replace(/\s+/g, " ").trim();
}

export function speak(text: string, lang: Lang, volume: number): void {
  if (!("speechSynthesis" in window)) return;
  const say = speakable(text);
  if (!say) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(say);
  const want = VOICE_LANG[lang] ?? "en";
  u.lang = want;
  const voices = window.speechSynthesis.getVoices();
  const v = voices.find((x) => x.lang.toLowerCase() === want.toLowerCase()) ?? voices.find((x) => x.lang.toLowerCase().startsWith(want.slice(0, 2).toLowerCase()));
  if (v) u.voice = v;
  u.volume = Math.max(0, Math.min(1, volume));
  u.rate = 1.05;
  window.speechSynthesis.speak(u);
}

export function stopSpeaking(): void {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}
