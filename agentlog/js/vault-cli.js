// flyai-agent-log vault <command>: fly.ai's Quantum Vault from the command line (same commands in the Python package).
//   phrase   [--phrase-file vault-phrase.txt]                 make a new 24-word quantum phrase into a file (keep it secret)
//   check    --owner 0x… [--phrase-file …]                     is this phrase the vault's current key?
//   status   --owner 0x…                                       key number, recovery, balances
//   setup    --owner 0x… [--phrase-file …]                     the call that registers the phrase's first key
//   approve  --token FLYAI|USDG|NVDA|0x… --amount 1.5 | --raw N  let the vault take a token (send before deposit)
//   deposit  --token FLYAI|ETH|USDG|NVDA|0x… --amount 1.5 | --raw N
//   withdraw --owner 0x… --token … (--amount … | --raw … | --all) [--to 0x…] [--phrase-file …]
//   cancel   --owner 0x… [--phrase-file …]                     cancel a pending recovery (anyone may send it)
//   recover  --owner 0x… --new-phrase-file new.txt             lost the phrase: install a new one after 30 days
//   finish   [--owner 0x…]                                     finish a recovery once its 30 days are over
// Common: --rpc <url>, --vault <address>, --pending vault-pending.json.
// Every command PRINTS a call { to, data, value } for you to send from the owner's wallet (cast, viem, ethers, a
// hardware wallet): this tool never sees your wallet's private key. The phrase comes from a file or the
// FLYAI_VAULT_PHRASE environment variable, never from the command line (shell history).
// withdraw and cancel sign with a ONE-TIME key: the signed call is kept in --pending and printed again (never
// re-signed) until the vault's key moves on. Resend that call; signing a different one with the same key is unsafe.
// A kept call past its deadline (30 days) can't be mined: --resign-expired signs anew, only if it was never seen.
import { closeSync, existsSync, fchmodSync, openSync, readFileSync, writeFileSync, writeSync } from "node:fs";
import { CHAIN_ID, RPC, TOKENS, VAULT, Vault, approveTx, depositEthTx, depositTx, finishRecoveryTx, newPhrase, phraseValid, setupTx } from "./vault.js";

const DECIMALS = { [TOKENS.FLYAI.toLowerCase()]: 18, [TOKENS.ETH]: 18, [TOKENS.USDG.toLowerCase()]: 6, [TOKENS.NVDA.toLowerCase()]: 18 };
const json = (v) => JSON.stringify(v, (_, x) => (typeof x === "bigint" ? x.toString() : x), 2);

class Stop extends Error {}

export async function runVault(argv) {
  // The same options the Python CLI defines (argparse): --key=value works, and a
  // mistyped option is refused instead of silently ignored (a typo'd --phrase-file
  // used to sign with the default phrase, poisoning the one-time key's kept call).
  // Options may come before the command, unambiguous abbreviations work as
  // argparse's allow_abbrev does, --help works after a command too, and a value
  // option with no value (or an empty one) is refused here instead of setting
  // opt.raw = true and letting BigInt(true) read as 1.
  const KNOWN = new Set(["owner", "token", "amount", "raw", "to", "phrase-file", "new-phrase-file", "rpc", "vault", "pending", "all", "force", "resign-expired"]);
  const FLAGS = new Set(["all", "force", "resign-expired"]);
  const HELP = "vault commands: phrase, check, status, setup, approve, deposit, withdraw, cancel, recover, finish (see vault-cli.js)";
  let cmd;
  const opt = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "-h" || a === "help") { console.log(HELP); return 0; }
    if (a === "--") {
      for (const rest of argv.slice(i + 1)) {
        if (cmd !== undefined) { console.error(`unexpected ${rest}`); return 2; }
        cmd = rest;
      }
      break;
    }
    if (!a.startsWith("--")) {
      if (a.startsWith("-") || cmd !== undefined) { console.error(`unexpected ${a}`); return 2; }
      cmd = a;
      continue;
    }
    const eq = a.indexOf("=");
    let k = eq >= 0 ? a.slice(2, eq) : a.slice(2);
    if (k && "help".startsWith(k)) { console.log(HELP); return 0; }
    if (!KNOWN.has(k)) {
      const matches = [...KNOWN].filter((o) => o.startsWith(k));
      if (matches.length === 1) k = matches[0];
      else if (matches.length > 1) { console.error(`ambiguous option --${k} could match ${matches.map((o) => "--" + o).join(", ")}`); return 2; }
      else { console.error(`unknown option --${k}`); return 2; }
    }
    if (FLAGS.has(k)) {
      if (eq >= 0) { console.error(`--${k} takes no value`); return 2; }
      opt[k] = true;
      continue;
    }
    const val = eq >= 0 ? a.slice(eq + 1) : argv[i + 1]?.startsWith("--") || argv[i + 1] === undefined ? undefined : argv[++i];
    if (val === undefined || val === "") { console.error(`--${k} needs a value`); return 2; }
    opt[k] = val;
  }
  const die = (m) => { throw new Stop(m); };
  const need = (k) => (opt[k] === undefined || opt[k] === true ? die(`--${k} is needed`) : opt[k]);
  const addr = (k) => { const a = need(k); if (!/^0x[0-9a-fA-F]{40}$/.test(a)) die(`--${k} is an address`); return a; };
  const vaultAddr = opt.vault ?? VAULT;
  const v = new Vault({ rpc: opt.rpc ?? RPC, vault: vaultAddr, chainId: CHAIN_ID });
  const phraseFile = (k = "phrase-file", fallback = "vault-phrase.txt") => opt[k] ?? fallback;
  const phrase = (k = "phrase-file") => {
    if (k === "phrase-file" && process.env.FLYAI_VAULT_PHRASE) return process.env.FLYAI_VAULT_PHRASE;
    const f = k === "phrase-file" ? phraseFile() : need(k);
    if (!existsSync(f)) die(`no phrase file ${f}${k === "phrase-file" ? " (run `vault phrase`, or set FLYAI_VAULT_PHRASE)" : ""}`);
    const p = readFileSync(f, "utf8");
    if (!phraseValid(p)) die(`${f} isn't a valid 24-word phrase (a word mistyped?)`);
    return p;
  };
  const token = () => {
    const t = need("token");
    const a = TOKENS[String(t).toUpperCase()] ?? t;
    if (!/^0x[0-9a-fA-F]{40}$/.test(a)) die("--token is FLYAI, ETH, USDG, NVDA or an address");
    return a;
  };
  const amount = (tok) => {
    if (opt.raw !== undefined) return BigInt(need("raw"));   // a valueless --raw is true, and BigInt(true) is 1
    const d = DECIMALS[tok.toLowerCase()];
    if (d === undefined) die("for this token give --raw (base units)");
    const parts = String(need("amount")).replace(/[,_]/g, "").split(".");
    const [w, f = ""] = parts;   // 1.000.000 or "." isn't a number: refuse, don't read it as 1 or 0
    if (parts.length > 2 || !(w || f) || !/^\d*$/.test(w) || !/^\d*$/.test(f) || f.length > d) die("--amount is a number");
    return BigInt(w || "0") * 10n ** BigInt(d) + BigInt((f + "0".repeat(d)).slice(0, d) || "0");
  };
  const print = (what, tx, from) => {
    console.error(`${what}. Send this call${from ? ` from ${from}` : ""} on Robinhood Chain (${CHAIN_ID}):`);
    console.log(json({ to: tx.to, data: tx.data, value: tx.value }));
    console.error(`  e.g. cast send ${tx.to} ${tx.data}${tx.value ? ` --value ${tx.value}` : ""} --rpc-url ${RPC}`);
  };
  // one-time keys: a signed call is kept and shown again until the vault's key moves on
  const pendingFile = opt.pending ?? "vault-pending.json";
  const pendingKey = (owner, index) => `${vaultAddr.toLowerCase()}:${owner.toLowerCase()}:${index}`;
  const readPending = () => (existsSync(pendingFile) ? JSON.parse(readFileSync(pendingFile, "utf8")) : {});
  const oneTime = async (owner, prepare) => {
    const a = await v.account(owner);
    const all = readPending();
    const kept = all[pendingKey(owner, a.index)];
    if (kept && kept.key === a.key && BigInt(kept.deadline) < (await v.now()) + 60n) {   // the next blocks come after `now`
      // the kept call can never be mined now. Signing again gives this key a SECOND signature: safe only if the first
      // one was never seen by anyone (never sent, never shown to a node). If it was, a recovery is the safe way out.
      if (!opt["resign-expired"]) die(`key #${a.index + 1n} signed a ${kept.kind} that has expired (kept in ${pendingFile}). `
        + "If that call was never sent or estimated against any node, run again with --resign-expired. If it may have been "
        + "seen, start a recovery (vault recover) instead: two signatures from one key can let someone forge a third.");
      console.error(`--resign-expired: signing key #${a.index + 1n} a second time, as asked.`);
    } else if (kept && kept.key === a.key) {
      console.error(`key #${a.index + 1n} already signed a ${kept.kind} (kept in ${pendingFile}): showing that call again.`);
      console.error("Send it again. Signing something else with the same key is unsafe; to undo, withdraw or cancel with it first.");
      print(`Kept ${kept.kind}`, { ...kept.tx, value: BigInt(kept.tx.value) }, owner);
      return;
    }
    const p = await prepare();
    all[pendingKey(owner, p.index)] = JSON.parse(json(p));
    writeFileSync(pendingFile, json(all) + "\n", { mode: 0o600 });       // kept BEFORE it is shown, so it can't be lost
    print(`Signed with key #${p.index + 1n} (kept in ${pendingFile})`, p.tx, p.kind === "cancelRecovery" ? null : owner);
  };

  const commands = {
    phrase() {
      const f = phraseFile();
      if (existsSync(f) && !opt.force) die(`${f} exists (--force replaces it: a vault set up with it then needs recovery)`);
      const fd = openSync(f, "w", 0o600);   // the mode only applies to a new file: tighten an old one before the phrase goes in
      try { fchmodSync(fd, 0o600); writeSync(fd, newPhrase() + "\n"); } finally { closeSync(fd); }
      console.error(`24 words saved to ${f}. Keep a copy offline: with your wallet they are the only way to take tokens out.`);
      console.error("The same words work on the fly.ai vault page (Use a phrase I have).");
    },
    async check() {
      const ok = await v.phraseMatches(phrase(), addr("owner"));
      console.log(ok ? "matches the vault's current key" : "does NOT match the vault's current key");
      return ok ? 0 : 1;
    },
    async status() {
      const owner = addr("owner");
      const [a, b, min] = await Promise.all([v.account(owner), v.balances(owner), v.minFlyaiForOthers()]);
      const setUp = !/^0x0{64}$/.test(a.key);
      console.log(json({ setUp, keyNumber: setUp ? a.index + 1n : null, recoveryAt: a.recoveryAt ? new Date(a.recoveryAt * 1000).toISOString() : null,
        balances: Object.fromEntries(Object.entries(TOKENS).map(([n, t]) => [n, b[t]])), minFlyaiForOtherTokens: min }));
    },
    async setup() {
      const owner = addr("owner");
      const a = await v.account(owner);
      if (!/^0x0{64}$/.test(a.key)) die("this wallet already has a vault (check: `vault check`)");
      print("Registers your phrase's first key", setupTx(phrase(), owner, { vault: vaultAddr }), owner);
    },
    approve() { const t = token(); if (t === TOKENS.ETH) die("ETH needs no approval"); print("Approval", approveTx(t, amount(t), { vault: vaultAddr })); },
    deposit() {
      const t = token(), n = amount(t);
      print("Deposit", t === TOKENS.ETH ? depositEthTx(n, { vault: vaultAddr }) : depositTx(t, n, { vault: vaultAddr }));
      if (t.toLowerCase() !== TOKENS.FLYAI.toLowerCase()) console.error("  (tokens other than $FLYAI need 200,000 $FLYAI in the vault first)");
    },
    async withdraw() {
      const owner = addr("owner"), to = opt.to ? addr("to") : owner, p = phrase();
      let tokens, amounts;
      if (opt.all) {
        const b = await v.balances(owner, opt.token ? [token()] : Object.values(TOKENS));
        const held = Object.entries(b).filter(([, n]) => n > 0n);
        if (!held.length) die("nothing to withdraw");
        tokens = held.map(([t]) => t); amounts = held.map(([, n]) => n);
      } else { const t = token(); tokens = [t]; amounts = [amount(t)]; }
      await oneTime(owner, () => v.prepareWithdraw({ phrase: p, owner, tokens, amounts, to }));
    },
    async cancel() {
      const owner = addr("owner"), p = phrase();
      await oneTime(owner, () => v.prepareCancelRecovery({ phrase: p, owner }));
    },
    async recover() {
      const owner = addr("owner");
      const r = await v.prepareRecovery({ newPhrase: phrase("new-phrase-file"), owner });
      print(`Starts a 30-day recovery to the new phrase (key #${r.index + 1n}). Any signature with the old phrase cancels it`, r.tx, owner);
    },
    finish() { print("Finishes the recovery (after its 30 days)", finishRecoveryTx({ vault: vaultAddr }), opt.owner); },
  };
  const run = commands[cmd];
  if (!run) { console.error("vault commands: phrase, check, status, setup, approve, deposit, withdraw, cancel, recover, finish (see vault-cli.js)"); return 2; }
  try {
    return (await run()) ?? 0;
  } catch (e) {
    console.error(e instanceof Stop ? e.message : `error: ${e.message}`);
    return 2;
  }
}
