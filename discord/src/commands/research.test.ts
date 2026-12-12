import assert from "node:assert/strict";
import { pastLines } from "./research.ts";

const facts = (count: number, dead: number) => ({ query: "x", deep: { launches:
  { creator: "0x0", count, last7d: 0, dead, others: [] } } }) as any;
assert.match(pastLines(facts(100, 25)).join("\n"), /launched 100 other tokens, of the latest 30, 25 now under \$1k/);
assert.match(pastLines(facts(4, 3)).join("\n"), /launched 4 other tokens, 3 now under \$1k/);
