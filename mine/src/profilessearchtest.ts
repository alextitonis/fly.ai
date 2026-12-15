/**
 * People by nickname (src/profiles.ts search): a prefix search, any case. Nicknames may hold an
 * underscore, so searching the name as typed must find it; % and _ typed in the box are literal
 * characters, never LIKE wildcards.
 *   npm run test:profiles-search
 */
import type { ServerResponse } from "node:http";
import { createProfiles } from "./profiles.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
class HttpError extends Error { status: number; constructor(status: number, message: string) { super(message); this.status = status; } }

const ROWS = [
  { wallet: "0x00000000000000000000000000000000000000a1", nickname: "fly_boy" },
  { wallet: "0x00000000000000000000000000000000000000a2", nickname: "flyxboy" },
  { wallet: "0x00000000000000000000000000000000000000a3", nickname: "_abc" },
];

/** Postgres LIKE, as the query uses it: % any run, _ any one character, \ escapes the next. */
function like(value: string, pattern: string): boolean {
  let re = "^";
  for (let i = 0; i < pattern.length; i++) {
    const c = pattern[i]!;
    if (c === "\\" && i + 1 < pattern.length) re += pattern[++i]!.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    else if (c === "%") re += ".*";
    else if (c === "_") re += ".";
    else re += c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }
  return new RegExp(`${re}$`, "is").test(value);
}

const pg = {
  all: async (_sql: string, pattern: string) =>
    ROWS.filter((r) => like(r.nickname.toLowerCase(), pattern.toLowerCase()))
      .sort((a, b) => a.nickname.length - b.nickname.length).slice(0, 8),
  one: async () => null,
  run: async () => 1,
};
let out: { status: number; body: any } = { status: 0, body: null };
const profiles = createProfiles({ pg: pg as any, HttpError,
  send: (_r: ServerResponse, status, body) => { out = { status, body }; },
  readJson: async () => null, sessionWallet: async () => ROWS[0]!.wallet });
const search = async (q: string) => {
  await profiles.route({ method: "GET" } as any, {} as any,
    new URL(`http://x/api/profiles/search?q=${encodeURIComponent(q)}`));
  return (out.body as { nickname: string }[]).map((r) => r.nickname);
};

check("the name as typed, underscore and all, finds its owner",
  JSON.stringify(await search("fly_boy")) === JSON.stringify(["fly_boy"]), JSON.stringify(await search("fly_boy")));
check("any case, still only the underscore name",
  JSON.stringify(await search("FLY_BO")) === JSON.stringify(["fly_boy"]));
check("a name starting with an underscore is searchable by its first two characters",
  JSON.stringify(await search("_ab")) === JSON.stringify(["_abc"]));
check("a typed % is a literal character, not a wildcard",
  JSON.stringify(await search("fly%bo")) === JSON.stringify([]));
check("a plain prefix still finds every name under it",
  JSON.stringify((await search("fly")).sort()) === JSON.stringify(["fly_boy", "flyxboy"]));

if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall passed");
