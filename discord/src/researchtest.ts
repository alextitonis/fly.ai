/** exactTarget site domains (src/research.ts): node --disable-warning=ExperimentalWarning src/researchtest.ts */
import { exactTarget } from "./research.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };
const site = (s: string) => exactTarget(s)?.value;

check("a two-part suffix keeps its country label", site("check brandnew.co.uk please") === "brandnew.co.uk");
check("a com.au site is not cut to .com", site("see example.com.au") === "example.com.au");
check("a path after a two-part suffix is kept", site("go shop.example.co.jp/claim") === "shop.example.co.jp/claim");
check("a plain domain still reads whole", site("see example.com.") === "example.com");

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
