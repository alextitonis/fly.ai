// OpenTimestamps proof parsing (src/ots.ts): a proof is exactly its tree, nothing after it.
import { detached, nodeBytes, parseDetached, parseNode, type Node } from "./ots.ts";

let failed = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) failed++; };
const throws = (fn: () => unknown) => { try { fn(); return false; } catch { return true; } };

const digest = new Uint8Array(32).fill(7);
const tree: Node = { msg: digest, attestations: [{ kind: "bitcoin", height: 840_000 }], ops: [] };
const file = detached(digest, tree);
check("a clean proof parses", parseDetached(file).tree.attestations[0]?.kind === "bitcoin");
check("bytes after the tree are refused", throws(() => parseDetached(new Uint8Array([...file, 0x00]))));
check("a clean tree parses", parseNode(nodeBytes(tree), digest).attestations.length === 1);
check("bytes after a bare tree are refused", throws(() => parseNode(new Uint8Array([...nodeBytes(tree), 0xff]), digest)));

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");
