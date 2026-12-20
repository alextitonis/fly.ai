// npm test (part 2): the vault module against the contract's own vectors (flytrade/contracts/test/vectors, copied to
// ../vault-vectors.json): one-time keys, signatures, digests and keyContext exactly as QuantumVault computes them.
import { readFileSync } from "node:fs";
import { runVault } from "./vault-cli.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import {
  LEN, TOKENS, cancelDigest, digits, keyContext, keyHash, newPhrase, phraseKey, phraseValid, seedOf, setupTx, sign,
  verifyKeyHash, withdrawDigest, withdrawTx,
} from "./vault.js";

let failed = 0;
const check = (name, ok, detail = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`); if (!ok) failed++; };
const hex = (b) => "0x" + Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
const of = (s) => hex(keccak_256(new TextEncoder().encode(s)));

const V = JSON.parse(readFileSync(new URL("../vault-vectors.json", import.meta.url), "utf8"));
const w = V.wots, opts = { chainId: w.chainId, vault: w.vault };
check("the vectors' phrase is valid", phraseValid(w.phrase));
const seed = seedOf(w.phrase);
for (const c of w.cases) {
  const ctx = keyContext(w.owner, c.index, opts);
  check(`key #${c.index}: keyContext`, ctx === c.ctx);
  check(`key #${c.index}: key hash`, keyHash(seed, c.index, ctx) === c.key);
  check(`key #${c.index}: digits`, JSON.stringify(digits(c.digest)) === JSON.stringify(c.digits));
  const sig = sign(seed, c.index, ctx, c.digest);
  check(`key #${c.index}: signature equals the contract test's`, JSON.stringify(sig) === JSON.stringify(c.sig));
  check(`key #${c.index}: verifies to the key`, verifyKeyHash(ctx, c.digest, sig) === c.key);
  const other = "0x" + (c.digest.slice(2, 3) === "0" ? "1" : "0") + c.digest.slice(3);
  check(`key #${c.index}: not for another message`, verifyKeyHash(ctx, other, sig) !== c.key);
  check(`key #${c.index}: phraseKey`, phraseKey(w.phrase, w.owner, c.index, opts) === c.key);
}

const d = V.digests, dopts = { chainId: d.chainId, vault: d.vault }, key = of(d.key.of), index = BigInt(d.index);
for (const [i, x] of d.withdraw.entries())
  check(`withdrawDigest #${i} equals the contract's`, withdrawDigest({ owner: d.owner, index, key, tokens: x.tokens, amounts: x.amounts,
    to: x.to, deadline: x.deadline, nextKey: of(x.nextKey.of), ...dopts }) === x.digest);
for (const [i, x] of d.cancel.entries())
  check(`cancelDigest #${i} equals the contract's`, cancelDigest({ owner: d.owner, index, key, deadline: x.deadline, nextKey: of(x.nextKey.of), ...dopts }) === x.digest);
check("keyContext equals the contract's", keyContext(d.owner, d.keyContext.index, dopts) === d.keyContext.ctx);

// calldata, checked against viem's encoder (../vault-calldata.json, made by the web app's viem)
const cd = V.calldata;
const s = setupTx(w.phrase, w.owner, opts);
check("setupTx calldata", s.data === cd.setup && s.to === w.vault, s.data.slice(0, 20));
const wt = withdrawTx({ tokens: [TOKENS.FLYAI, TOKENS.ETH], amounts: [5n, 7n], to: w.owner, deadline: 99n,
  sig: Array.from({ length: LEN }, (_, j) => of(`s${j}`)), nextKey: of("next") }, opts);
check("withdrawTx calldata", wt.data === cd.withdraw);

const p = newPhrase();
check("newPhrase makes 24 valid words", p.split(" ").length === 24 && phraseValid(p));
check("a changed word fails the checksum", !phraseValid(p.split(" ").map((x, i) => (i === 0 ? (x === "abandon" ? "ability" : "abandon") : x)).join(" ")));
check("case and spaces don't matter", phraseValid("  " + p.toUpperCase().replace(/ /g, "   ") + " "));
// the CLI refuses an amount it can't read exactly, instead of a different amount (1.2.3 read as 1, a bare --raw as 1 wei)
check("vault CLI refuses --amount 1.2.3", (await runVault(["deposit", "--token", "FLYAI", "--amount", "1.2.3"])) === 2);
check("vault CLI refuses --amount .", (await runVault(["deposit", "--token", "FLYAI", "--amount", "."])) === 2);
check("vault CLI refuses a valueless --raw", (await runVault(["deposit", "--token", "ETH", "--raw"])) === 2);
check("vault CLI still takes --amount 1.5", (await runVault(["deposit", "--token", "FLYAI", "--amount", "1.5"])) === 0);

// the vault CLI reads options the way the Python CLI (argparse) does
check("vault CLI takes --token=FLYAI --amount=1.5", (await runVault(["deposit", "--token=FLYAI", "--amount=1.5"])) === 0);
check("vault CLI refuses a mistyped option", (await runVault(["deposit", "--token", "FLYAI", "--amount", "1.5", "--amout", "2"])) === 2);
check("vault CLI refuses a value on the --all flag", (await runVault(["withdraw", "--all=true"])) === 2);
check("vault CLI --help exits 0", (await runVault(["--help"])) === 0);
check("vault CLI deposit --help exits 0", (await runVault(["deposit", "--help"])) === 0);
check("vault CLI refuses a valueless --token", (await runVault(["deposit", "--token"])) === 2);
check("vault CLI refuses an empty --token=", (await runVault(["deposit", "--token=", "--amount", "1.5"])) === 2);
check("vault CLI takes an unambiguous abbreviation --tok", (await runVault(["deposit", "--tok", "FLYAI", "--amount", "1.5"])) === 0);
check("vault CLI takes options before the command", (await runVault(["--token", "FLYAI", "--amount", "1.5", "deposit"])) === 0);
check("vault CLI refuses an ambiguous abbreviation --p", (await runVault(["deposit", "--p", "x"])) === 2);
check("vault CLI --all does not swallow the next option", (await runVault(["deposit", "--all", "--token", "FLYAI", "--amount", "1.5"])) === 0);

console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
