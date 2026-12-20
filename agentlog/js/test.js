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
const line10 = tradeLine({ time: 0, symbol: "NVDA", side: "buy", tx: "0x" + "cd".repeat(32), chain: "eip155:4663", token: "0x" + "ab".repeat(20) });
check("a 10-field line (chain, token) signs and verifies",
  line10.split("|").length === 10 && verifyDay(signDay({ agentId: v.agent, day: v.day, lines: [line10], secretKey: k.secretKey }), v.agent, k.publicKey));
let threw9 = false; try { tradeLine({ time: 0, symbol: "NVDA", side: "buy", chain: "eip155:4663" }); } catch { threw9 = true; }
check("chain without token is refused (no 9-field line)", threw9);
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
// the CLI reads options the way the Python CLI (argparse) does: --key=value works,
// a mistyped option is refused instead of silently falling back to a default file
{
  const { spawnSync } = await import("node:child_process");
  const { mkdtempSync, rmSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const dir = mkdtempSync(join(tmpdir(), "agentlog-cli-"));
  const run = (args) => spawnSync(process.execPath, [new URL("./cli.js", import.meta.url).pathname, ...args], { encoding: "utf8", cwd: dir });
  try {
    const eqForm = run(["entry", "--key=missing-key.json"]);
    check("CLI: --key=value names the key file", eqForm.status === 2 && eqForm.stderr.includes("missing-key.json"));
    const typo = run(["entry", "--kye", "missing-key.json"]);
    check("CLI: a mistyped option is refused, not ignored", typo.status === 2 && typo.stderr.includes("unknown option --kye"));
    const spaceForm = run(["entry", "--key", "missing-key.json"]);
    check("CLI: --key value still works", spaceForm.status === 2 && spaceForm.stderr.includes("missing-key.json"));
    check("CLI: --help exits 0", run(["--help"]).status === 0);
    check("CLI: entry --help exits 0", run(["entry", "--help"]).status === 0);
    const valueless = run(["entry", "--key"]);
    check("CLI: a valueless --key is refused cleanly, no stack", valueless.status === 2 && valueless.stderr.includes("--key needs a value") && !valueless.stderr.includes("TypeError"));
    const emptyVal = run(["entry", "--key="]);
    check("CLI: --key= (empty) is refused cleanly", emptyVal.status === 2 && emptyVal.stderr.includes("--key needs a value"));
    const abbrev = run(["entry", "--ke", "missing-key.json"]);
    check("CLI: an unambiguous abbreviation --ke works like argparse", abbrev.status === 2 && abbrev.stderr.includes("missing-key.json"));
    const beforeCmd = run(["--key", "missing-key.json", "entry"]);
    check("CLI: options may come before the command", beforeCmd.status === 2 && beforeCmd.stderr.includes("missing-key.json"));
    const ambig = run(["entry", "--f", "x"]);
    check("CLI: an ambiguous abbreviation is refused", ambig.status === 2 && ambig.stderr.includes("ambiguous option --f"));
    const forced = run(["keygen", "--force", "--key", "k.json"]);
    check("CLI: --force does not swallow the next option", forced.status === 0 && eqForm.status === 2);
  } finally { rmSync(dir, { recursive: true, force: true }); }
}
console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
