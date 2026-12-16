// OpenTimestamps proofs (src/ots.ts): an attestation this client doesn't know (a litecoin or ethereum
// one from a calendar) is kept whole and written back, not dropped or making its node unwritable.
//   npm run test:ots
import assert from "node:assert/strict";
import { detached, nodeBytes, parseDetached, parseNode } from "./ots.ts";

const hex = (b: Uint8Array) => Buffer.from(b).toString("hex");
const msg = new Uint8Array(32).fill(0x11);

// one unknown attestation: 0x00, an 8-byte tag that is neither pending nor bitcoin, varbytes payload 01 02 03
const wire = Uint8Array.from([0x00, 0x06, 0x86, 0x9a, 0x0d, 0x73, 0xd7, 0x1b, 0x45, 0x03, 0x01, 0x02, 0x03]);
const node = parseNode(wire, msg);
assert.deepEqual(node.attestations, [{ kind: "unknown", tag: "06869a0d73d71b45", payload: "010203" }]);
assert.equal(hex(nodeBytes(node)), hex(wire));   // the round trip loses nothing

// and through a whole .ots file
const file = detached(msg, node);
const back = parseDetached(file);
assert.equal(hex(back.digest), hex(msg));
assert.deepEqual(back.tree.attestations, node.attestations);
assert.equal(hex(detached(back.digest, back.tree)), hex(file));

// a known attestation beside an unknown one: both survive, in order (0xff = more follow at this node)
const pending = [0x00, 0x83, 0xdf, 0xe3, 0x0d, 0x2e, 0xf9, 0x0c, 0x8e, 34, 33, ...new TextEncoder().encode("https://a.pool.opentimestamps.org")];
const both = Uint8Array.from([0xff, ...wire, ...pending]);
const mixed = parseNode(both, msg);
assert.equal(mixed.attestations.length, 2);
assert.equal(mixed.attestations[0].kind, "unknown");
assert.deepEqual(mixed.attestations[1], { kind: "pending", uri: "https://a.pool.opentimestamps.org" });
assert.equal(hex(nodeBytes(mixed)), hex(both));

console.log("ots: all checks pass");
