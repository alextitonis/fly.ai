// npm test: the package on its own (format, signing, tampering, the shared test vector with the Python package)
import { readFileSync } from "node:fs";
import { agentFileEntry, attestationLeaf, checkLog, dayMessage, leafOf, generateKey, merkleRoot, rootFromProof, signDay, tamper, tradeLine, verifyDay } from "./index.js";
import { keccak_256 } from "@noble/hashes/sha3.js";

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
{
  const utf8 = (s) => new TextEncoder().encode(s);
  const kh = (s) => "0x" + Array.from(keccak_256(utf8(s)), (x) => x.toString(16).padStart(2, "0")).join("");
  const sw = ["0x" + "11".repeat(20), "0x" + "22".repeat(20)];
  const rs = [{ day: "2026-12-01", wallet: "0x" + "33".repeat(20), as: "own" }];
  const message = JSON.stringify({ v: 5, kind: "fly.ai trade log", fly: fx.fly, chain: 4663,
    registry: "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432", agent: 7, day: fx.day,
    wallets: kh(JSON.stringify(sw)), resolves: kh(JSON.stringify(rs)), trades: fx.trades.length, root: fx.root });
  const v5 = { ...fx, message, signed_wallets: sw, resolutions: rs, fly_agent: 7 };
  const msgOk = async (l) => (await checkLog(l, { onChain: false })).checks.find((c) => c.id === "message")?.ok;
  check("a v5 fly message checks out", await msgOk(v5) === true);
  check("a v5 message with the wallet set swapped fails", await msgOk({ ...v5, signed_wallets: [sw[1], sw[0]] }) === false);
  check("a v5 message without its resolutions fails", await msgOk({ ...v5, resolutions: [] }) === false);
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
{
  const l10 = tradeLine({ time: "2026-12-03T04:00:00.000Z", symbol: "NVDA", side: "buy", qty: 1, usd: 10, price: 10, tx: "0x" + "cd".repeat(32), tag: "x", chain: "eip155:4663", token: "0x" + "AB".repeat(20) });
  check("a 10-field line names its chain and token", l10.split("|").length === 10 && l10.endsWith("|eip155:4663|0x" + "ab".repeat(20)), l10);
  const s10 = signDay({ agentId: 7, day: "2026-12-03", lines: [l10], secretKey: k.secretKey });
  check("a day of 10-field lines signs and verifies", verifyDay(s10, 7, k.publicKey));
  let threw9 = false; try { signDay({ agentId: 7, day: "2026-12-03", lines: [lines[0] + "|eip155:4663"], secretKey: k.secretKey }); } catch { threw9 = true; }
  check("a 9-field line is refused", threw9);
  let threwLong = false; try { signDay({ agentId: 7, day: "2026-12-03", lines: [lines[0] + "x".repeat(400)], secretKey: k.secretKey }); } catch { threwLong = true; }
  check("a line over 400 chars is refused", threwLong);
  const wallets = ["0x" + "22".repeat(20), "0x" + "11".repeat(20)];
  const s2 = signDay({ agentId: 7, day: "2026-12-03", lines, secretKey: k.secretKey, wallets });
  check("a version 2 day signs its sorted wallet set", JSON.parse(s2.message).v === 2 && JSON.stringify(s2.wallets) === JSON.stringify(["0x" + "11".repeat(20), "0x" + "22".repeat(20)]));
  check("a version 2 day verifies", verifyDay(s2, 7, k.publicKey));
  check("a version 2 day verifies as published (signed_wallets)", verifyDay({ ...s2, signed_wallets: s2.wallets, wallets: undefined }, 7, k.publicKey));
  check("a version 2 day with the set swapped fails", !verifyDay({ ...s2, wallets: [s2.wallets[1], s2.wallets[0]] }, 7, k.publicKey));
  const s3 = signDay({ agentId: 7, day: "2026-12-03", lines, secretKey: k.secretKey, wallets, resolutions: [{ day: "2026-12-01", wallet: "0x" + "33".repeat(20), as: "adopt" }] });
  check("a version 3 day verifies", JSON.parse(s3.message).v === 3 && verifyDay(s3, 7, k.publicKey));
  check("a version 3 day without its resolutions fails", !verifyDay({ ...s3, resolutions: undefined }, 7, k.publicKey));
  let threwRes = false; try { signDay({ agentId: 7, day: "2026-12-03", lines, secretKey: k.secretKey, resolutions: [{ day: "2026-12-01", wallet: "0x" + "33".repeat(20), as: "adopt" }] }); } catch { threwRes = true; }
  check("resolutions without the wallet set are refused", threwRes);
  let threwHalf = false; try { tradeLine({ time: "2026-12-03T04:00:00.000Z", symbol: "NVDA", side: "buy", qty: 1, usd: 10, price: 10, tx: "0x" + "cd".repeat(32), tag: "x", chain: "eip155:4663" }); } catch { threwHalf = true; }
  check("a chain without its token is refused", threwHalf);
  let threwHalf2 = false; try { tradeLine({ time: "2026-12-03T04:00:00.000Z", symbol: "NVDA", side: "buy", qty: 1, usd: 10, price: 10, tx: "0x" + "cd".repeat(32), tag: "x", token: "0x" + "AB".repeat(20) }); } catch { threwHalf2 = true; }
  check("a token without its chain is refused", threwHalf2);
  check("both halves empty emit the 8-field line, not a 10-field line naming no token", tradeLine({ time: "2026-12-03T04:00:00.000Z", symbol: "NVDA", side: "buy", qty: 1, usd: 10, price: 10, tx: "0x" + "cd".repeat(32), tag: "x", chain: "", token: "" }).split("|").length === 8);
  check("a day whose wallets and signed_wallets disagree fails", !verifyDay({ ...s2, signed_wallets: ["0x" + "44".repeat(20)] }, 7, k.publicKey));
  check("a day carrying the same set under both names verifies", verifyDay({ ...s2, signed_wallets: s2.wallets }, 7, k.publicKey));
}
console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
