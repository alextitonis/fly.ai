// Regression tests for the desk line (issue #297): a shape-corrupt desk view
// must not throw — the desk line is advisory, so it degrades instead of
// crashing the research card.
import assert from "node:assert/strict";

import { deskLine, type DeskView } from "./deskfeed.ts";

// The wire can send shapes the static type rules out (toDesk casts j.desk
// without a shape check): feed them through casts so the test typechecks.
const memeNoWhy = { meme: { ok: false }, scan: null } as unknown as DeskView;
const scanNoHigh = { meme: null, scan: { verdict: "warn" } } as unknown as DeskView;

// The issue's two probes: no throw, and the sound half still shows.
assert.equal(deskLine(memeNoWhy), "• Its meme gate would refuse it");
assert.equal(deskLine(scanNoHigh), "• Fly Scan: warn");

// Well-formed views are unchanged.
assert.equal(
  deskLine({ meme: { ok: false, why: "meme gate: creator sold early" }, scan: null }),
  "• Its meme gate would refuse it: creator sold early",
);
assert.equal(
  deskLine({ meme: { ok: true, why: "" }, scan: { verdict: "warn", why: null, high: ["unverified mint"] } }),
  "• Passes its meme gate (creator, early buyers, socials, the sell path)\n• Fly Scan: unverified mint",
);
assert.equal(
  deskLine({ meme: null, scan: { verdict: "danger", why: "honeypot", high: [] } }),
  "• Fly Scan: DANGER, honeypot",
);
assert.equal(deskLine({ meme: { ok: null, why: "" }, scan: null }), "• Its meme gate is still checking it");
assert.equal(deskLine({ meme: null, scan: null }), null);
assert.equal(deskLine(null), null);

console.log("deskfeed tests ok");
