/** Alpha chain naming (src/alpha.ts): node --disable-warning=ExperimentalWarning src/alphatest.ts */
import { alphaChain, petChain } from "./alpha.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };

check("a desk symbol carries its chain", alphaChain("base:FOO") === "base" && alphaChain("FOO") === "robinhood");
check("a sniper pick keeps its own chain for the pet", petChain("solana") === "solana" && petChain("base") === "base");
check("the home chain is robinhood", petChain("") === "robinhood");

// parseTargets: the same channel in both lists is one target, role ping kept; a role with no channel is none
import { parseTargets } from "./alpha.ts";
check("a channel listed twice posts once, ping kept", JSON.stringify(parseTargets("111", "111:222,333")) === JSON.stringify([{ channelId: "111", role: "222" }, { channelId: "333" }]));
check("a role with no channel is no target", parseTargets(":222").length === 0);

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
