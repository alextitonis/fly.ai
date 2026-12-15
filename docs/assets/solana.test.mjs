import assert from "node:assert/strict";
import test from "node:test";
import { b58decode, checkOrder, simulate } from "./solana.js";

// The checks a Solana payment goes through before the wallet signs (solana.js): the quote is bound to the
// token the buyer chose, and the simulation watches every token account the transaction can debit.
const USER = "HHTEVaETWsabcpHK7zcS7xzqqGhWKKTcfLd93boP4HjN";
const OTHER = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";   // USDC's mint, standing in for any second wallet
const DEP = "Depository11111111111111111111111111111111";
const USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
const SOL = "11111111111111111111111111111111";
const WSOL = "So11111111111111111111111111111111111111112";
const TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
const TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";
const FLYAI = "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C";
const RECIPIENT = "0x1111111111111111111111111111111111111111";

// A token account's bytes: mint (32) | owner (32) | amount u64 at 64 | delegate COption (tag u32 at 72, key at 76).
function tokenAccount(mint, owner, amount, delegate = null) {
  const raw = Buffer.alloc(165);
  raw.set(b58decode(mint), 0);
  raw.set(b58decode(owner), 32);
  raw.writeBigUInt64LE(BigInt(amount), 64);
  if (delegate) { raw.writeUInt32LE(1, 72); raw.set(b58decode(delegate), 76); }
  return raw.toString("base64");
}

// One stubbed world per test: Relay's chains answer, and the RPC answers the case sets in `rpc`.
let rpc = {};
globalThis.fetch = async (url, opts = {}) => {
  const reply = (body) => ({ ok: true, status: 200, json: async () => body });
  if (String(url).includes("api.relay.link/chains")) {
    return reply({ chains: [{ vmType: "svm", id: 792703809, protocol: { v2: { depository: DEP } } }] });
  }
  const body = JSON.parse(opts.body);
  const answer = rpc[body.method];
  if (answer === undefined) throw new Error(`unexpected RPC ${body.method}`);
  return reply({ result: typeof answer === "function" ? answer(body.params) : answer });
};

const quote = (inAddress, inAmount, chainId = 792703809) => ({
  details: {
    sender: USER, recipient: RECIPIENT,
    currencyIn: { currency: { address: inAddress, chainId }, amount: String(inAmount) },
    currencyOut: { currency: { address: FLYAI, chainId: 4663 }, amount: "1000" },
  },
  steps: [{ kind: "transaction", items: [{ data: {
    instructions: [{ programId: DEP, keys: [{ pubkey: USER, isSigner: true, isWritable: true }], data: "00" }],
    addressLookupTableAddresses: [],
  } }] }],
});
const want = (tokenIn, amount) => ({ user: USER, recipient: RECIPIENT, tokenIn, tokenOut: FLYAI, chainOut: 4663, amount: BigInt(amount) });

test("a quote paying 500 USDC no longer passes a 0.5 SOL buy at the same base units", async () => {
  rpc = {};
  await assert.rejects(checkOrder(quote(USDC, 500_000_000), want(SOL, 500_000_000)), /pays in another token/);
  await assert.rejects(checkOrder(quote(SOL, 500_000_000), want(USDC, 500_000_000)), /pays in another token/);
  await assert.rejects(checkOrder(quote(USDC, 500_000_000, 1), want(USDC, 500_000_000)), /pays in another token/);
});

test("the token asked for passes: SOL by either naming, USDC by its mint", async () => {
  rpc = {};
  assert.ok(await checkOrder(quote(SOL, 500_000_000), want(SOL, 500_000_000)));
  assert.ok(await checkOrder(quote(WSOL, 500_000_000), want(SOL, 500_000_000)));
  assert.ok(await checkOrder(quote(USDC, 500_000_000), want(USDC, 500_000_000)));
});

// A simulation whose world is one writable token account (the payer's USDC), its balance before and after.
function simWorld({ owner = TOKEN_PROGRAM, authority = USER, delegate = null, mint = USDC, before = 500_000_000, after = 0, lamportsAfter = 1_000_000_000 }) {
  const acct = "TokenAcct1111111111111111111111111111111111";
  rpc = {
    getMultipleAccountsInfo: { value: [{ owner, data: [tokenAccount(mint, authority, before, delegate), "base64"] }] },
    getBalance: { value: 1_000_000_000 },
    simulateTransaction: { value: { err: null, accounts: [
      { lamports: lamportsAfter, data: ["", "base64"] },
      after === null ? null : { lamports: 2_039_280, data: [tokenAccount(mint, authority, after, delegate), "base64"] },
    ] } },
  };
  return [{ programId: DEP, keys: [{ pubkey: USER, isSigner: true, isWritable: true }, { pubkey: acct, isSigner: false, isWritable: true }], data: "00" }];
}
const TX = new Uint8Array([1, 2, 3]);

test("simulate without the instructions refuses instead of watching nothing", async () => {
  rpc = {};
  await assert.rejects(simulate(TX, want(SOL, 500_000_000)), /needs the transaction's instructions/);
});

test("a SOL payment whose simulation also takes USDC is refused", async () => {
  const ix = simWorld({});
  await assert.rejects(simulate(TX, want(SOL, 500_000_000), ix), /took another token/);
});

test("the same take through a Token-2022 account, or one the payer only delegates, is refused too", async () => {
  await assert.rejects(simulate(TX, want(SOL, 500_000_000), simWorld({ owner: TOKEN_2022 })), /took another token/);
  await assert.rejects(simulate(TX, want(SOL, 500_000_000), simWorld({ authority: OTHER, delegate: USER })), /took another token/);
});

test("an account closed by the transaction counts as emptied, not as unchanged", async () => {
  const ix = simWorld({ after: null });
  await assert.rejects(simulate(TX, want(SOL, 500_000_000), ix), /took another token/);
});

test("paying the wanted token within the amount passes; over it fails", async () => {
  assert.ok(await simulate(TX, want(USDC, 500_000_000), simWorld({ after: 0 })));
  await assert.rejects(simulate(TX, want(USDC, 400_000_000), simWorld({ after: 0 })), /took too much$/);
});

test("pre-held wSOL spent on a SOL payment counts as SOL, one for one", async () => {
  const ix = simWorld({ mint: WSOL, before: 400_000_000, after: 0, lamportsAfter: 999_995_000 });
  assert.ok(await simulate(TX, want(SOL, 500_000_000), ix));
  const tooMuch = simWorld({ mint: WSOL, before: 600_000_000, after: 0, lamportsAfter: 999_995_000 });
  await assert.rejects(simulate(TX, want(SOL, 500_000_000), tooMuch), /took too much SOL/);
});
