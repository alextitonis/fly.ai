// Regression tests for the scout's candidate list (issue #298): a
// shape-corrupt found entry must not throw — it is skipped, and the run
// still sees the good entries.
import assert from "node:assert/strict";

import { candidates } from "./scout.ts";
import type { Desk } from "./data.ts";

// The wire can send shapes the static type rules out (desk() casts the desk
// JSON without validation): feed them through casts so the test typechecks.
const deskWith = (alpha: unknown): Desk => ({ alpha }) as unknown as Desk;

const NOW = 1_800_000_000_000;

// The issue's probes: missing token, missing symbol, null — plus one good entry.
assert.deepEqual(
  candidates(
    deskWith({
      found: [
        { at: 2, symbol: "base:FOO" },
        { at: 2, token: "0xABC" },
        null,
        { at: 1, symbol: "base:GOOD", token: "0xGood" },
      ],
    }),
    {},
    NOW,
  ),
  [{ key: "base:0xgood", ca: "0xGood" }],
);

// Well-formed found entries still rank newest first.
assert.deepEqual(
  candidates(
    deskWith({
      found: [
        { at: 1, symbol: "base:OLD", token: "0xOld" },
        { at: 3, symbol: "solana:NEW", token: "0xNew" },
      ],
    }),
    {},
    NOW,
  ),
  [
    { key: "solana:0xnew", ca: "0xNew" },
    { key: "base:0xold", ca: "0xOld" },
  ],
);

// Seen this week stays skipped; a null desk is no candidates.
assert.deepEqual(
  candidates(deskWith({ found: [{ at: 1, symbol: "base:GOOD", token: "0xGood" }] }), { "base:0xgood": NOW - 1000 }, NOW),
  [],
);
assert.deepEqual(candidates(null, {}, NOW), []);

// The fomo branch is untouched: its entries still flow through.
assert.deepEqual(
  candidates(deskWith({ fomo: { tokens: [{ token: "0xFomo" }] } }), {}, NOW),
  [{ key: "robinhood:0xfomo", ca: "0xFomo" }],
);

console.log("scout tests ok");
