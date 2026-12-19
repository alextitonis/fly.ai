// npm test (part 2): the vault module against the contract's own vectors (flytrade/contracts/test/vectors, copied to
// ../vault-vectors.json): one-time keys, signatures, digests and keyContext exactly as QuantumVault computes them.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { runVault } from "./vault-cli.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import {
  CHAIN_ID, LEN, TOKENS, VAULT, cancelDigest, digits, keyContext, keyHash, newPhrase, phraseKey, phraseValid, seedOf, setupTx, sign,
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

// the CLI: an explicit --phrase-file wins over FLYAI_VAULT_PHRASE, and a mistyped env phrase is refused.
// A stub RPC answers accounts() with the file phrase's key, so `check` only passes if the file phrase is used.
{
  const owner = "0x" + "aa".repeat(20);
  const filePhrase = newPhrase();
  let envPhrase = newPhrase();
  while (envPhrase === filePhrase) envPhrase = newPhrase();
  const key = phraseKey(filePhrase, owner, 0n, { vault: VAULT, chainId: CHAIN_ID });
  let answerKey = key;
  const server = createServer((req, res) => {
    let body = "";
    req.on("data", (c) => { body += c; });
    req.on("end", () => {
      res.setHeader("content-type", "application/json");
      res.end(JSON.stringify({ jsonrpc: "2.0", id: 1, result: answerKey + "0".repeat(192) }));
    });
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const rpc = `http://127.0.0.1:${server.address().port}`;
  const dir = mkdtempSync(join(tmpdir(), "vault-cli-"));
  const file = join(dir, "phrase.txt");
  writeFileSync(file, filePhrase + "\n");
  try {
    process.env.FLYAI_VAULT_PHRASE = envPhrase;
    check("CLI: explicit --phrase-file wins over FLYAI_VAULT_PHRASE",
      (await runVault(["check", "--owner", owner, "--phrase-file", file, "--rpc", rpc])) === 0);
    process.env.FLYAI_VAULT_PHRASE = "not a phrase";
    check("CLI: a mistyped FLYAI_VAULT_PHRASE is refused",
      (await runVault(["check", "--owner", owner, "--rpc", rpc])) === 2);
    process.env.FLYAI_VAULT_PHRASE = envPhrase;
    answerKey = phraseKey(envPhrase, owner, 0n, { vault: VAULT, chainId: CHAIN_ID });
    check("CLI: FLYAI_VAULT_PHRASE is used when no file is named",
      (await runVault(["check", "--owner", owner, "--rpc", rpc])) === 0);
    check("CLI: an empty --phrase-file is refused, not substituted",
      (await runVault(["check", "--owner", owner, "--phrase-file", "", "--rpc", rpc])) === 2);
    check("CLI: a valueless --phrase-file is refused, not substituted",
      (await runVault(["check", "--owner", owner, "--rpc", rpc, "--phrase-file"])) === 2);
  } finally {
    delete process.env.FLYAI_VAULT_PHRASE;
    rmSync(dir, { recursive: true, force: true });
    server.close();
  }
}

console.log(failed ? `${failed} FAILED` : "all ok");
process.exit(failed ? 1 : 0);
