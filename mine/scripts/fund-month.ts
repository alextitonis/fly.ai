// Funds and opens a snapshotted mining month on MonthlyClaims from the dev wallet: approve(claims, pool_wei) on $FLYAI,
// then openMonth(month_id, root, pool_wei). The month's weekly release starts at openMonth.
//
//   npm run fund:month -- 2026-11          checks everything and shows what would be sent, sends nothing
//   npm run fund:month -- 2026-11 --send   the same, then sends both after you type "yes"
//
// The root and pool come from the live server's snapshot (POST /api/admin/snapshot must have run first); the root is
// re-checked against a real claim's Merkle proof before anything is sent. The dev wallet key comes from PAY_TO_KEY,
// else DEV_MNEMONIC (account index 1) in flytrade/.env, else a hidden prompt; it is never printed or written anywhere.
import { readFileSync } from "node:fs";
import { createInterface } from "node:readline";
import { secp256k1 } from "@noble/curves/secp256k1.js";
import { hmac } from "@noble/hashes/hmac.js";
import { pbkdf2 } from "@noble/hashes/pbkdf2.js";
import { sha512 } from "@noble/hashes/sha2.js";
import { keccak_256 } from "@noble/hashes/sha3.js";
import { Relayer } from "../src/relay.ts";
import { selector } from "../src/staking.ts";
import { rpc } from "../src/orders.ts";

const API = "https://flyai-mine.fly.dev";
const RPC = process.env.CLAIM_RPC ?? "https://rpc.mainnet.chain.robinhood.com";
const FLYAI = "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C";
const CLAIMS = "0x6868821d751016B466DF04667D4DDfd4e7B6D410";   // MonthlyClaimsV2 proxy
const OWNER = "0x625862521777E19Ad54Ce6C7ABeD9Ca54D6589ea";    // the dev wallet
const WEI = 10n ** 18n;
const EXPLORER = "https://robinhoodchain.blockscout.com/tx/";

const word = (n: bigint) => n.toString(16).padStart(64, "0");
const hex = (b: Uint8Array) => Buffer.from(b).toString("hex");
const fromWei = (w: bigint) => {
  const frac = (w % WEI).toString().padStart(18, "0").slice(0, 4).replace(/0+$/, "");
  return `${(w / WEI).toLocaleString("en-US")}${frac ? `.${frac}` : ""}`;
};
/** a decimal token string ("2541468" or "12.5") to wei, exactly */
const toWei = (s: string) => {
  const [whole, frac = ""] = s.split(".");
  if (!/^\d+$/.test(whole) || !/^\d*$/.test(frac) || frac.length > 18) throw new Error(`bad amount ${s}`);
  return BigInt(whole) * WEI + BigInt(frac.padEnd(18, "0") || "0");
};

function ask(question: string, hidden = false): Promise<string> {
  const rl = createInterface({ input: process.stdin, output: process.stdout, terminal: true });
  if (hidden) (rl as any)._writeToOutput = (s: string) => { if (s.startsWith(question)) process.stdout.write(question); };
  return new Promise((resolve) => rl.question(question, (a) => { rl.close(); if (hidden) process.stdout.write("\n"); resolve(a.trim()); }));
}

/** BIP39 seed + BIP32 m/44'/60'/0'/0/<index>, enough for the dev wallet; returns the private key as hex */
function keyFromMnemonic(words: string, index: number): string {
  const seed = pbkdf2(sha512, words.normalize("NFKD"), "mnemonic", { c: 2048, dkLen: 64 });
  let I = hmac(sha512, new TextEncoder().encode("Bitcoin seed"), seed);
  let key = I.slice(0, 32), chain = I.slice(32);
  const n = secp256k1.Point.CURVE().n;
  for (const [i, hard] of [[44, true], [60, true], [0, true], [0, false], [index, false]] as const) {
    const idx = (hard ? 0x80000000 : 0) + i;
    const data = new Uint8Array(37);
    if (hard) data.set(key, 1);
    else data.set(secp256k1.getPublicKey(key, true), 0);
    new DataView(data.buffer).setUint32(33, idx);
    I = hmac(sha512, chain, data);
    const k = (BigInt(`0x${hex(I.slice(0, 32))}`) + BigInt(`0x${hex(key)}`)) % n;
    key = Uint8Array.from(Buffer.from(word(k), "hex"));
    chain = I.slice(32);
  }
  return hex(key);
}

function devKeyFromEnv(): string | undefined {
  try {
    const line = readFileSync(new URL("../../flytrade/.env", import.meta.url), "utf8").split(/\r?\n/).find((l) => l.startsWith("DEV_MNEMONIC="));
    const words = line?.slice("DEV_MNEMONIC=".length).trim().replace(/^["']|["']$/g, "");
    return words ? keyFromMnemonic(words, 1) : undefined;
  } catch {
    return undefined;
  }
}

/** sorted-pair keccak Merkle check, the same as OpenZeppelin's MerkleProof with a double-hashed leaf */
function proofRoot(wallet: string, amount: bigint, proof: string[]): string {
  let h = keccak_256(keccak_256(Buffer.from(word(BigInt(wallet)) + word(amount), "hex")));
  for (const p of proof) {
    const s = Buffer.from(p.slice(2), "hex");
    h = keccak_256(Buffer.compare(Buffer.from(h), s) <= 0 ? Buffer.concat([h, s]) : Buffer.concat([s, h]));
  }
  return `0x${hex(h)}`;
}

const call = async (to: string, sig: string, ...a: bigint[]) =>
  (await rpc(RPC, "eth_call", [{ to, data: `${selector(sig)}${a.map(word).join("")}` }, "latest"])) as string;
const callInt = async (to: string, sig: string, ...a: bigint[]) => BigInt(await call(to, sig, ...a));

// ---- what to fund
const args = process.argv.slice(2);
const month = args.find((a) => /^\d{4}-\d{2}$/.test(a));
if (!month) throw new Error("which month? e.g. npm run fund:month -- 2026-11");
const sending = args.includes("--send");
const monthId = BigInt(month.replace("-", ""));

const view = await (await fetch(`${API}/api/month?month=${month}`)).json();
if (!view.snapshot) throw new Error(`${month} has no snapshot yet: run POST /api/admin/snapshot first`);
const root: string = view.snapshot.root;
const poolWei = toWei(String(view.snapshot.pool));
console.log(`${month} (id ${monthId}): pool ${fromWei(poolWei)} FLYAI, root ${root}`);

// the root must match what claimers will prove against: check the top wallet's real claim
const top = view.wallets?.[0]?.wallet;
if (top) {
  const c = (await (await fetch(`${API}/api/claims?wallet=${top}`)).json()).claims.find((x: { month: string }) => x.month === month);
  if (!c) throw new Error(`${top} (rank 1) has no ${month} claim on the server`);
  if (c.root !== root || proofRoot(top, BigInt(c.amount_wei), c.proof) !== root) throw new Error(`${top}'s proof doesn't lead to the root`);
  console.log(`  proof check: ${top} gets ${fromWei(BigInt(c.amount_wei))} FLYAI, proof leads to the root`);
}

// ---- the contract's state
const existing = await call(CLAIMS, "months(uint256)", monthId);
if (BigInt(existing.slice(0, 66)) !== 0n) throw new Error(`${month} is already open on ${CLAIMS}`);
const vest = await call(CLAIMS, "vesting()");
const parts = BigInt(`0x${vest.slice(2, 66)}`), step = BigInt(`0x${vest.slice(66, 130)}`);
console.log(`  vesting: ${parts} parts, ${Number(step) / 86400} days apart`);
if (parts !== 4n || step !== 604800n) throw new Error("vesting() isn't 4 x 7 days; the schedule is fixed at open, so stopping");
const owner = `0x${(await call(CLAIMS, "owner()")).slice(-40)}`;
if (owner.toLowerCase() !== OWNER.toLowerCase()) throw new Error(`the contract's owner is ${owner}, not the dev wallet`);

const flyai = await callInt(FLYAI, "balanceOf(address)", BigInt(OWNER));
const allowance = await callInt(FLYAI, "allowance(address,address)", BigInt(OWNER), BigInt(CLAIMS));
const eth = BigInt(await rpc(RPC, "eth_getBalance", [OWNER, "latest"]));
console.log(`  dev wallet: ${fromWei(flyai)} FLYAI, ${fromWei(eth)} ETH, allowance to claims ${fromWei(allowance)}`);
if (flyai < poolWei) throw new Error(`not enough FLYAI: needs ${fromWei(poolWei)}`);
if (eth === 0n) throw new Error("no ETH for gas");

console.log(`plan: ${allowance >= poolWei ? "(already approved) " : `approve ${fromWei(poolWei)} FLYAI, then `}openMonth(${monthId}, ${root}, ${poolWei})`);
if (!sending) {
  console.log("dry run; add --send to fund it");
  process.exit(0);
}

const key = process.env.PAY_TO_KEY ?? devKeyFromEnv() ?? (await ask("dev wallet private key (hidden): ", true));
const payer = new Relayer(key, RPC, "dev wallet key");
if (payer.address.toLowerCase() !== OWNER.toLowerCase()) throw new Error(`that key is ${payer.address}, not the dev wallet ${OWNER}`);

if ((await ask(`send ${fromWei(poolWei)} FLYAI into MonthlyClaims and open ${month}? type yes: `)).toLowerCase() !== "yes") {
  console.log("nothing sent");
  process.exit(0);
}

if (allowance < poolWei) {
  const tx = await payer.send(FLYAI, `${selector("approve(address,uint256)")}${word(BigInt(CLAIMS))}${word(poolWei)}`);
  console.log(`approved: ${EXPLORER}${tx}`);
}
const tx = await payer.send(CLAIMS, `${selector("openMonth(uint256,bytes32,uint128)")}${word(monthId)}${root.slice(2)}${word(poolWei)}`);
console.log(`opened ${month}: ${EXPLORER}${tx}`);
const after = await call(CLAIMS, "months(uint256)", monthId);
console.log(after.slice(2, 66) === root.slice(2).toLowerCase() ? "check: the contract holds the root; the first part is claimable now" : "WARNING: months() doesn't show the root yet, check the explorer");
