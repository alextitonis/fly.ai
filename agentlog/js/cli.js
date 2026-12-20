#!/usr/bin/env node
// flyai-agent-log command line: the same commands as `python -m flyai_agent_log`.
//   keygen   [--key agent-key.json]                         make a key file (the seed: keep it secret), print the agent file entry
//   entry    [--key agent-key.json] [--wallets 0x..,0x..]   print the "quantum" entry for your ERC-8004 agent file
//            (--wallets: other addresses your trades come from, e.g. a smart account)
//   register --agent <id>                                   register (or refresh) the agent with fly.ai
//   sign     --agent <id> --day YYYY-MM-DD --trades <file> [--key …] [--out signed.json]
//            trades: a JSON array of {time, symbol, side, qty, usd, price, tx, tag} (or of ready lines), or JSON lines
//   submit   --agent <id> --file signed.json                send a signed day
//   send     --agent <id> --day … --trades …                sign and submit in one go
//   status   --agent <id> [--day YYYY-MM-DD]                the agent, or one day with its proof
//   verify   --agent <id> --file signed.json --public-key 0x…   check a signed day offline
//   check    (--fly <n> | --agent <id>) --day YYYY-MM-DD [--tamper trade|signature|root]   pull a published day and check every step
// Common: --server <url> (default https://flyai-mine.fly.dev)
// Quantum Vault: `flyai-agent-log vault <command>` (see vault-cli.js)
import { closeSync, existsSync, fchmodSync, fsyncSync, openSync, readFileSync, renameSync, unlinkSync, writeFileSync, writeSync } from "node:fs";
import { dirname } from "node:path";
import { Client, SERVER, agentFileEntry, checkLog, fetchLog, generateKey, signDay, tamper, tradeLine, verifyDay } from "./index.js";

const [cmd, ...rest] = process.argv.slice(2);
if (cmd === "vault") {
  const { runVault } = await import("./vault-cli.js");
  process.exit(await runVault(rest));
}
const opt = {};
for (let i = 0; i < rest.length; i++) {
  if (!rest[i].startsWith("--")) throw new Error(`unexpected ${rest[i]}`);
  opt[rest[i].slice(2)] = rest[i + 1]?.startsWith("--") || rest[i + 1] === undefined ? true : rest[++i];
}
const need = (k) => { if (opt[k] === undefined || opt[k] === true) die(`--${k} is needed`); return opt[k]; };
const die = (m) => { console.error(m); process.exit(2); };
const out = (v) => console.log(typeof v === "string" ? v : JSON.stringify(v, null, 2));
const keyFile = () => opt.key ?? "agent-key.json";
const loadKey = () => {
  if (!existsSync(keyFile())) die(`no key file ${keyFile()}: run keygen first`);
  return generateKey(JSON.parse(readFileSync(keyFile(), "utf8")).seed);
};
const client = () => new Client(opt.server ?? SERVER);
const walletsOpt = () => ({ wallets: typeof opt.wallets === "string" ? opt.wallets.split(",").map((w) => w.trim()).filter(Boolean) : [] });
const agentId = () => { const n = Number(need("agent")); if (!Number.isInteger(n) || n < 0) die("--agent is the ERC-8004 agent id"); return n; };

/** A JSON array (trade objects or lines) or JSON lines. */
function readTrades(text) {
  const t = text.trim();
  const items = !t ? [] : t.startsWith("[") ? JSON.parse(t) : t.split(/\r?\n/).filter((l) => l.trim()).map((l) => JSON.parse(l));
  return items.map((x) => (typeof x === "string" ? x : tradeLine(x)));
}
const signFrom = () => signDay({ agentId: agentId(), day: need("day"), lines: readTrades(readFileSync(need("trades"), "utf8")), secretKey: loadKey().secretKey });

const commands = {
  keygen() {
    if (existsSync(keyFile()) && !opt.force) die(`${keyFile()} exists (use --force to replace it: the old key stops working)`);
    const k = generateKey();
    // Write the seed to a fresh temp file and rename it over the key file: truncating
    // the key file in place first would destroy the old seed if the write then fails
    // (disk full, kill), and the seed is the whole key. The temp is created 0600 with
    // "wx" under a random name, so the rename also lands the key file at 0600.
    // Keep the "wx" fd and write through it: closing and reopening by name
    // would let the temp path be swapped for a symlink in between, and the
    // rename would then move the link target's replacement over the key.
    let tmp, fd;
    for (let attempt = 0; attempt < 8 && tmp === undefined; attempt++) {
      const candidate = `${keyFile()}.${process.pid}-${Array.from(crypto.getRandomValues(new Uint8Array(6)), (x) => x.toString(16).padStart(2, "0")).join("")}.tmp`;
      try { fd = openSync(candidate, "wx", 0o600); tmp = candidate; } catch (e) { if (e.code !== "EEXIST") throw e; }
    }
    if (tmp === undefined) die("could not create a temp key file");
    try {
      try { fchmodSync(fd, 0o600); writeSync(fd, JSON.stringify({ seed: k.seed }) + "\n"); fsyncSync(fd); } finally { closeSync(fd); }
      renameSync(tmp, keyFile());
      // fsync the directory so the rename itself survives a crash, not just
      // the file contents; some platforms refuse directory fsync, and the
      // rename has already landed there.
      try { const dfd = openSync(dirname(keyFile()) || ".", "r"); try { fsyncSync(dfd); } finally { closeSync(dfd); } } catch {}
    } catch (e) { try { unlinkSync(tmp); } catch {} throw e; }
    console.error(`key saved to ${keyFile()} (keep it secret). Add this to your agent's registration file:`);
    out(agentFileEntry(k.publicKey, walletsOpt()));
  },
  entry() { out(agentFileEntry(loadKey().publicKey, walletsOpt())); },
  async register() { out(await client().register(agentId())); },
  sign() {
    const s = signFrom();
    if (opt.out) { writeFileSync(opt.out, JSON.stringify(s) + "\n"); console.error(`signed ${s.trades.length} trades for ${s.day}: ${opt.out}`); }
    else out(s);
  },
  async submit() { out(await client().submitDay(agentId(), JSON.parse(readFileSync(need("file"), "utf8")))); },
  async send() { out(await client().submitDay(agentId(), signFrom())); },
  async status() { out(opt.day ? await client().day(agentId(), opt.day) : await client().agent(agentId())); },
  async check() {
    const q = opt.fly !== undefined ? { fly: Number(need("fly")) } : { agent: agentId() };
    let log = await fetchLog({ ...q, day: need("day"), server: opt.server ?? SERVER });
    if (opt.tamper) { log = tamper(log, opt.tamper === true ? "trade" : opt.tamper); console.error(`checking a tampered copy (${opt.tamper === true ? "trade" : opt.tamper})`); }
    const r = await checkLog(log);
    for (const c of r.checks) console.log(`${c.ok === true ? "ok  " : c.ok === false ? "FAIL" : "... "} ${c.id.padEnd(16)} ${c.detail}`);
    console.log(r.ok ? "valid" : "INVALID");
    process.exit(r.ok ? 0 : 1);
  },
  verify() {
    const ok = verifyDay(JSON.parse(readFileSync(need("file"), "utf8")), agentId(), need("public-key"));
    out(ok ? "valid" : "INVALID");
    process.exit(ok ? 0 : 1);
  },
};

const run = commands[cmd];
if (!run) die("commands: keygen, entry, register, sign, submit, send, status, verify, check, vault (see the top of cli.js)");
Promise.resolve(run()).catch((e) => die(`error${e.status ? ` ${e.status}` : ""}: ${e.message}`));
