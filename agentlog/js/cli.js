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
import { closeSync, existsSync, fchmodSync, openSync, readFileSync, writeFileSync, writeSync } from "node:fs";
import { Client, SERVER, agentFileEntry, checkLog, fetchLog, generateKey, signDay, tamper, tradeLine, verifyDay } from "./index.js";

const die = (m) => { console.error(m); process.exit(2); };
// The same options the Python CLI defines (argparse): --key=value works, a mistyped
// option is refused instead of silently ignored (a typo'd --key used to fall back to
// the default key file and still exit 0), --force is a flag that takes no value,
// options may come before the command, unambiguous abbreviations (--ke) work as
// argparse's allow_abbrev does, --help works after a command too, and a value
// option with no value (or an empty one) is refused here instead of setting
// opt.key = true and dying later on existsSync(true). --tamper is argparse's
// nargs="?" option: valueless means "trade", a value must be a known choice.
const KNOWN = new Set(["key", "agent", "fly", "tamper", "day", "trades", "file", "out", "public-key", "server", "wallets", "force"]);
const FLAGS = new Set(["force"]);
const HELP = "commands: keygen, entry, register, sign, submit, send, status, verify, check, vault (see the top of cli.js)";
const argv = process.argv.slice(2);
let cmd;
const opt = {};
for (let i = 0; i < argv.length; i++) {
  const a = argv[i];
  if (a === "-h" || a === "help") { console.log(HELP); process.exit(0); }
  if (a === "--") {
    // argparse's separator: everything after it is positional
    for (const rest of argv.slice(i + 1)) {
      if (cmd !== undefined) die(`unexpected ${rest}`);
      cmd = rest;
      if (cmd === "vault") { const { runVault } = await import("./vault-cli.js"); process.exit(await runVault(argv.slice(i + 2))); }
    }
    break;
  }
  if (!a.startsWith("--")) {
    if (a.startsWith("-") || cmd !== undefined) die(`unexpected ${a}`);
    cmd = a;
    if (cmd === "vault") {
      const { runVault } = await import("./vault-cli.js");
      process.exit(await runVault(argv.slice(i + 1)));
    }
    continue;
  }
  const eq = a.indexOf("=");
  let k = eq >= 0 ? a.slice(2, eq) : a.slice(2);
  if (k && "help".startsWith(k)) { console.log(HELP); process.exit(0); }
  if (!KNOWN.has(k)) {
    const matches = [...KNOWN].filter((o) => o.startsWith(k));
    if (matches.length === 1) k = matches[0];
    else if (matches.length > 1) die(`ambiguous option --${k} could match ${matches.map((o) => "--" + o).join(", ")}`);
    else die(`unknown option --${k}`);
  }
  if (FLAGS.has(k)) {
    if (eq >= 0) die(`--${k} takes no value`);
    opt[k] = true;
    continue;
  }
  const v = eq >= 0 ? a.slice(eq + 1) : argv[i + 1]?.startsWith("--") || argv[i + 1] === undefined ? undefined : argv[++i];
  if (k === "tamper") {
    if (v !== undefined && !["trade", "signature", "root"].includes(v)) die("--tamper is trade, signature or root");
    opt[k] = v ?? true;
    continue;
  }
  if (v === undefined || v === "") die(`--${k} needs a value`);
  opt[k] = v;
}
const need = (k) => { if (opt[k] === undefined || opt[k] === true) die(`--${k} is needed`); return opt[k]; };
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
    // the mode only applies to a new file: --force reuses the old one, so tighten it before the seed goes in (from #401)
    const fd = openSync(keyFile(), "w", 0o600);
    try { fchmodSync(fd, 0o600); writeSync(fd, JSON.stringify({ seed: k.seed }) + "\n"); } finally { closeSync(fd); }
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
