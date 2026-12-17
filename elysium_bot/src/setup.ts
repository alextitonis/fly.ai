/** npm run setup: makes .env (from .env.example) and a fresh wallet if there is none, then shows its address.
 *  npm run wallet: shows the address and its HYPE balance. The private key is only written to .env, never printed. */
import { copyFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { createPublicClient, formatEther, http, type Hex } from "viem";
import { generatePrivateKey, privateKeyToAccount } from "viem/accounts";

const ENV = ".env";
const cmd = process.argv[2] ?? "setup";

// .env spellings dotenv itself accepts: optional `export`, spaces around `=`, and a quoted value. Missing any of
// these here would read an existing key as absent and setup would generate a second wallet over it.
function readEnv(text: string, name: string): string {
  const m = text.match(new RegExp(`^[ \t]*(?:export[ \t]+)?${name}[ \t]*=[ \t]*(.*)$`, "m"));
  const raw = (m?.[1] ?? "").trim();
  const quoted = raw.match(/^"([^"]*)"|^'([^']*)'/);
  return quoted ? (quoted[1] ?? quoted[2] ?? "") : raw;
}

function readKey(text: string): string {
  return readEnv(text, "PRIVATE_KEY");
}

function readRpc(text: string): string {
  return readEnv(text, "RPC_URL") || "https://testnet-rpc.elysium.kinetiq.xyz";
}

async function main() {
  if (!existsSync(ENV)) {
    copyFileSync(".env.example", ENV);
    console.log("Created .env (your settings file).");
  }
  let text = readFileSync(ENV, "utf8");
  let key = readKey(text);

  if (!key) {
    if (cmd !== "setup") {
      console.log("No wallet yet. Run:  npm run setup");
      return;
    }
    key = generatePrivateKey();
    const keyLine = /^[ \t]*(?:export[ \t]+)?PRIVATE_KEY[ \t]*=.*$/m;
    text = keyLine.test(text) ? text.replace(keyLine, `PRIVATE_KEY=${key}`) : `${text}\nPRIVATE_KEY=${key}\n`;
    writeFileSync(ENV, text);
    console.log("Made a new wallet. Its private key is saved in .env. Back that file up and never share it.");
  }

  const account = privateKeyToAccount(key as Hex);
  const rpc = readRpc(text);
  console.log("\n  Your bot wallet address:\n");
  console.log(`    ${account.address}\n`);
  try {
    const client = createPublicClient({ transport: http(rpc, { timeout: 10_000 }) });
    const [bal, chain] = await Promise.all([client.getBalance({ address: account.address }), client.getChainId()]);
    console.log(`  Balance: ${Number(formatEther(bal)).toFixed(4)} HYPE  (chain ${chain}${chain === 99801 ? ", testnet" : ""})`);
  } catch {
    console.log(`  (could not reach ${rpc} to read the balance)`);
  }
  console.log("\n  Send HYPE on Elysium to this address to trade for real. Paper mode needs nothing:  npm run paper\n");
}

main().catch((e) => {
  console.error(String(e?.message ?? e));
  process.exit(1);
});
