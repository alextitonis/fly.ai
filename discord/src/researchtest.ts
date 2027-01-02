/** A DexScreener chart link keeps its chain (src/research.ts exactTarget, src/intent.ts researchOf):
 *  node --disable-warning=ExperimentalWarning src/researchtest.ts */
import { researchOf } from "./intent.ts";
import { exactTarget, findToken } from "./research.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };

const addr = `0x${"a".repeat(40)}`;
const t = exactTarget(`check https://dexscreener.com/base/${addr}`);
check("a chart link carries its chain", t?.kind === "token" && t.value === addr && t.chain === "base");
check("a bare contract names no chain", exactTarget(addr)?.chain === undefined);
check("a tagged chart link keeps its chain for !research",
  researchOf(`check https://dexscreener.com/base/${addr}`) === `https://dexscreener.com/base/${addr}`);

// the same address on the home chain and the linked one: the linked chain's token is the answer
const pair = (chainId: string, liq: number) => ({ chainId, url: `https://dexscreener.com/${chainId}/${addr}`,
  pairAddress: `0x${"b".repeat(40)}`, liquidity: { usd: liq },
  baseToken: { address: addr, name: `${chainId} token`, symbol: "TOK" } });
globalThis.fetch = (async (url: string) => ({ ok: true, json: async () =>
  String(url).includes("/tokens/v1/base/") ? [pair("base", 5_000)]
    : { pairs: [pair("robinhood", 9_000), pair("base", 5_000)] } })) as typeof fetch;
const found = await findToken(t!.value, t!.chain);
check("the linked chain wins over a same-address home token", found?.pair.chainId === "base");

// site domains (from #2301)
const site = (s: string) => exactTarget(s)?.value;

check("a two-part suffix keeps its country label", site("check brandnew.co.uk please") === "brandnew.co.uk");
check("a com.au site is not cut to .com", site("see example.com.au") === "example.com.au");
check("a path after a two-part suffix is kept", site("go shop.example.co.jp/claim") === "shop.example.co.jp/claim");
check("a plain domain still reads whole", site("see example.com.") === "example.com");

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
