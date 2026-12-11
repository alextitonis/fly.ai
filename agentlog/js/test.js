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

// A published log is untrusted input: a malformed core identity (id, day, root, message) fails the
// message check, not checkLog, and isn't coerced into another log's identity or bytes.
for (const fly of ["abc", 615.5, true, "615", 2 ** 53])
  check(`malformed fly ${JSON.stringify(fly)} fails the message check, not checkLog`, (await fails({ ...fx, fly })) === "message");
check("a malformed agent id fails the message check, not checkLog",
  (await fails({ ...fx, fly: undefined, agent: "abc" })) === "message");
for (const field of ["fly", "day"])
  check(`a missing ${field} fails the message check, not checkLog`,
    (await fails({ ...fx, [field]: undefined })) === "message");
check("a missing root fails the message and lines checks, not checkLog",
  (await fails({ ...fx, root: undefined })) === "message,lines");
for (const message of [123, null, "\ud800", [fx.message], undefined])
  check(`malformed message ${JSON.stringify(message)} fails signature, message and proof, not checkLog`,
    (await fails({ ...fx, message })) === "signature,message,proof");
check("an array-wrapped signature fails the signature and proof checks, not checkLog",
  (await fails({ ...fx, signature: [fx.signature] })) === "signature,proof");
for (const public_key of [[fx.public_key], undefined]) {
  const r = await checkLog({ ...fx, public_key, key_now: fx.public_key }, { onChain: false });
  check("a missing/array-wrapped public_key fails the signature, current-key undecided, not checkLog",
    !r.ok && r.checks.find((c) => c.id === "signature")?.ok === false
    && r.checks.find((c) => c.id === "current-key")?.ok === null);
}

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
