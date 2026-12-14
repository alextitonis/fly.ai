/**
 * Ambassador applications (src/ambassadors.ts): the X and Telegram handles as
 * people paste them, plain or as profile links. No database.
 *   npm run test:ambassadors
 */
import { createAmbassadors, type Application } from "./ambassadors.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};

class HttpError extends Error {
  status: number;
  constructor(status: number, message: string) { super(message); this.status = status; }
}

async function apply(x: string, telegram: string): Promise<Application> {
  let stored: Application | null = null;
  const amb = createAmbassadors({
    pg: {
      run: async (_sql: string, _key: string, value: string) => { stored = JSON.parse(value); return 1; },
      one: async () => null,
      all: async () => [],
    } as any,
    HttpError,
    send: () => {},
    readJson: async () => ({ name: "Ana", x, telegram, lang: "es", community: "c", why: "x".repeat(25) }),
    sessionWallet: async () => "0xABC",
    isAdmin: () => false,
    now: () => 1,
  });
  const r = await amb.apply({} as any);
  return stored ?? r.application;
}

const plain = await apply("@ana_fly", "@ana_fly");
check("plain handles", plain.x === "ana_fly" && plain.telegram === "ana_fly", JSON.stringify(plain));

const linked = await apply("https://x.com/ana_fly?lang=en", "https://t.me/ana_fly");
check("profile links keep just the handle", linked.x === "ana_fly" && linked.telegram === "ana_fly", JSON.stringify(linked));

const bare = await apply("twitter.com/ana_fly", "telegram.me/ana_fly/");
check("links without a scheme", bare.x === "ana_fly" && bare.telegram === "ana_fly", JSON.stringify(bare));

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
