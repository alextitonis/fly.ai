// npm test: the package on its own (format, signing, tampering, the shared test vector with the Python package)
import { readFileSync } from "node:fs";
import { agentFileEntry, attestationLeaf, checkLog, dayMessage, leafOf, generateKey, merkleRoot, rootFromProof, signDay, tamper, tradeLine, verifyDay } from "./index.js";

let failed = 0;
const check = (name, ok, detail = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`); if (!ok) failed++; };

const v = JSON.parse(readFileSync(new URL("../vectors.json", import.meta.url), "utf8"));
const k = generateKey(v.seed);
check("the same seed gives the vector's public key", k.publicKey === v.public_key);
check("generateKey() without a seed makes a fresh 32-byte seed", /^0x[0-9a-f]{64}$/.test(generateKey().seed));
check("agent file entry", agentFileEntry(k.publicKey).postQuantum.alg === "ML-DSA-65");
const lines = v.trades.map(tradeLine);
check("trade lines match the vector", JSON.stringify(lines) === JSON.stringify(v.lines), JSON.stringify(lines));
check("root matches the vector", merkleRoot(lines) === v.root);
check("message matches the vector", dayMessage(v.agent, v.day, lines.length, v.root) === v.message);
check("the vector's signature (made by Python) verifies", verifyDay({ day: v.day, trades: lines, root: v.root, message: v.message, signature: v.signature }, v.agent, v.public_key));
const s = signDay({ agentId: v.agent, day: v.day, lines, secretKey: k.secretKey });
check("a day signed here verifies", verifyDay(s, v.agent, k.publicKey));
check("not for another agent id", !verifyDay(s, v.agent + 1, k.publicKey));
check("not with another key", !verifyDay(s, v.agent, generateKey().publicKey));
check("not with a changed line", !verifyDay({ ...s, trades: [lines[0].replace("|NVDA|", "|TSLA|"), ...lines.slice(1)] }, v.agent, k.publicKey));
let threw = false; try { tradeLine({ time: 0, symbol: "A|B", side: "buy" }); } catch { threw = true; }
check("a field with | is refused", threw);
check("an empty day has the fixed empty root", merkleRoot([]) === v.empty_root);
const l3 = ["a", "b", "c"]; // proof for "c" (the lone last leaf moves up)
check("rootFromProof walks a proof", rootFromProof(v.proof_check.leaf, v.proof_check.proof) === merkleRoot(l3));
// a real published fly day (fly #615, 2026-12-04), checked offline: genuine, and each wrong copy fails where it should
const fx = JSON.parse(readFileSync(new URL("../log-fixture.json", import.meta.url), "utf8"));
const fails = async (l) => (await checkLog(l, { onChain: false })).checks.filter((c) => c.ok === false).map((c) => c.id).join(",");
check("a real published day checks out", (await checkLog(fx, { onChain: false })).ok);
check("a changed trade fails the lines", (await fails(tamper(fx, "trade"))) === "lines");
check("a flipped signature byte fails the signature", (await fails(tamper(fx, "signature"))) === "signature");
check("a swapped root fails signature, lines and proof", (await fails(tamper(fx, "root"))) === "signature,lines,proof");

// malformed optional metadata is read as absent/undecided, not a crash (or an "undefined" count)
for (const [field, value, id] of [["validation", "x", "validators"], ["validated", "x", null], ["completeness", "x", "completeness"],
    ["completeness", {}, "completeness"], ["key_now", 123, "current-key"], ["bitcoin", "x", "bitcoin"]]) {
  const r = await checkLog({ ...fx, [field]: value }, { onChain: false });
  check(`malformed ${field} ${JSON.stringify(value)} doesn't crash checkLog`, r.ok && (!id || r.checks.find((c) => c.id === id)?.ok === null));
}
check("completeness without a checked count still reads cleanly",
  (await checkLog({ ...fx, completeness: { missing: 0 } }, { onChain: false })).checks.find((c) => c.id === "completeness")?.detail === "all of the agent's token transfers that day are in the log");
check("a Bitcoin stamp without a height still reads cleanly",
  (await checkLog({ ...fx, bitcoin: { status: "bitcoin" } }, { onChain: false })).checks.find((c) => c.id === "bitcoin")?.detail === "timestamped in Bitcoin");
// nested counts are validated too: only finite non-negative integers may be affirmed
for (const bad of [{}, -1, 1.5]) {
  const comp = (await checkLog({ ...fx, completeness: { missing: 0, checked_transfers: bad } }, { onChain: false })).checks.find((c) => c.id === "completeness");
  check(`a ${JSON.stringify(bad)} checked_transfers falls back to the no-count wording`, comp?.ok === true && comp?.detail === "all of the agent's token transfers that day are in the log");
  const miss = (await checkLog({ ...fx, completeness: { missing: bad } }, { onChain: false })).checks.find((c) => c.id === "completeness");
  check(`a ${JSON.stringify(bad)} missing reads as undecided`, miss?.ok === null && miss?.detail === "not checked for this log");
  const btc = (await checkLog({ ...fx, bitcoin: { status: "bitcoin", height: bad } }, { onChain: false })).checks.find((c) => c.id === "bitcoin");
  check(`a ${JSON.stringify(bad)} Bitcoin height falls back to the no-height wording`, btc?.ok === true && btc?.detail === "timestamped in Bitcoin");
}
check("object-valued validator counts fall back to 0",
  (await checkLog({ ...fx, validation: { status: "valid", said_valid: {}, verdicts: {} } }, { onChain: false })).checks.find((c) => c.id === "validators")?.detail === "0 of 0 validators and the server found it valid");

// ERC-8547 pq-leaf-v2: the leaf commits to the signature, so a validated day's proof fails for a changed signature
check("pq-leaf-v2 leaf matches the vector", attestationLeaf(v.message, v.signature) === v.attestation_leaf_v2 && leafOf("pq-leaf-v2", v.message, v.signature) === v.attestation_leaf_v2);
{
  const other = "0x" + "ab".repeat(32), vproof = [{ hash: other, left: false }];
  const vroot = rootFromProof(attestationLeaf(fx.message, fx.signature), vproof);
  const withV = { ...fx, validated: { leaf_format: "pq-leaf-v2", leaf: attestationLeaf(fx.message, fx.signature), root: vroot, proof: vproof, in_day: true } };
  check("a validated pq-leaf-v2 day checks out", (await checkLog(withV, { onChain: false })).checks.find((c) => c.id === "proof:validated")?.ok === true);
  check("a changed signature fails the v2 proof too", (await fails(tamper(withV, "signature"))) === "signature,proof:validated");
}
console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
