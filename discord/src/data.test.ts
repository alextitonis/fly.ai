// Run: node src/data.test.ts
import assert from "node:assert/strict";
import { caps } from "./data.ts";

// supply read failed: FDV is DexScreener's fdv, not its market cap repeated
assert.deepEqual(caps(2, { url: "", dexId: "", marketCap: 800, fdv: 1000 }, null), { mcap: 800, fdv: 1000 });
// no fdv field: fall back to market cap, as before
assert.deepEqual(caps(2, { url: "", dexId: "", marketCap: 800 }, null), { mcap: 800, fdv: 800 });
// supply read: price x circulating / total, DexScreener figures ignored
assert.deepEqual(
  caps(2, { url: "", dexId: "", marketCap: 800, fdv: 1000 }, { total: "500", circulating: "300", burned: "0", minted: "500", excluded: [] }),
  { mcap: 600, fdv: 1000 },
);
console.log("data.test.ts: all passed");
