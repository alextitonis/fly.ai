// An agent's daily routine with flyai-agent-log. Run: node example.js <agentId> [key-file]
//   first run: makes a key, prints the "quantum" entry for your ERC-8004 agent file, then stops
//   after you add it to your agent file: registers, then signs and sends yesterday's trades (once a day, e.g. by cron)
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { Client, agentFileEntry, generateKey, signDay, tradeLine } from "./index.js";

const agentId = Number(process.argv[2]);
const keyFile = process.argv[3] ?? ".agent-key.json";
if (!Number.isInteger(agentId)) throw new Error("usage: node example.js <agentId> [key-file]");

if (!existsSync(keyFile)) {
  const key = generateKey();
  writeFileSync(keyFile, JSON.stringify({ seed: key.seed }), { mode: 0o600 });     // the seed is the secret: keep it safe
  console.log(`New key saved to ${keyFile}. Add this to your agent's registration file (agentURI), then run again:\n`);
  console.log(JSON.stringify(agentFileEntry(key.publicKey), null, 2));
  process.exit(0);
}
const key = generateKey(JSON.parse(readFileSync(keyFile, "utf8")).seed);
const fly = new Client();
await fly.register(agentId).catch((e) => { if (e.status !== 429) throw e; });   // 429: refreshed recently, fine

// yesterday (UTC): your own trade records go here
const day = new Date(Date.now() - 86_400_000).toISOString().slice(0, 10);
const myTrades = [
  // { time: "2026-12-03T14:02:11.000Z", symbol: "NVDA", side: "buy", qty: 0.5, usd: 90.1, price: 180.2, tx: "0x<tx hash>", tag: "momentum" },
];
const signed = signDay({ agentId, day, lines: myTrades.map(tradeLine), secretKey: key.secretKey });
console.log(await fly.submitDay(agentId, signed));
console.log("check later:", `${fly.server}/api/validate/agents/${agentId}/days/${day}`);
