/** Alpha chain naming (src/alpha.ts): node --disable-warning=ExperimentalWarning src/alphatest.ts */
import { alphaChain, petChain } from "./alpha.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };

check("a desk symbol carries its chain", alphaChain("base:FOO") === "base" && alphaChain("FOO") === "robinhood");
check("a sniper pick keeps its own chain for the pet", petChain("solana") === "solana" && petChain("base") === "base");
check("the home chain is robinhood", petChain("") === "robinhood");

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
