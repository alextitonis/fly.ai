/** Price history windows (src/sources.ts): node --disable-warning=ExperimentalWarning src/sourcestest.ts */
import { historyOf } from "./sources.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };

const DAY = 86_400_000, now = Date.UTC(2027, 0, 1);
const row = (daysAgo: number, close: number): number[] => [(now - daysAgo * DAY) / 1000, 0, 0, 0, close, 0];

check("a close 30 days ago gives the 30-day change", historyOf([row(30, 1), row(0, 2)], now)?.change30d === 1);
check("a few missing days at either end still count", historyOf([row(33, 1), row(3, 2)], now)?.change30d === 1);
check("no close anywhere near 30 days ago is unknown, not a 90-day move", historyOf([row(90, 1), row(0, 2)], now)?.change30d === null);
check("a latest close weeks old is unknown, not a 30-day move", historyOf([row(30, 1), row(29, 2)], now)?.change30d === null);

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
