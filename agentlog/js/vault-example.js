// The Quantum Vault from code, sending the calls with viem (any wallet library works: the SDK only builds calls).
//   npm i flyai-agent-log viem
//   VAULT_PHRASE="24 words…" PRIVATE_KEY=0x… node vault-example.js
import { createWalletClient, defineChain, http } from "viem";
import { privateKeyToAccount } from "viem/accounts";
import { RPC, TOKENS, Vault, depositEthTx, newPhrase, setupTx } from "flyai-agent-log/vault";

const robinhood = defineChain({ id: 4663, name: "Robinhood Chain", nativeCurrency: { name: "Ether", symbol: "ETH", decimals: 18 }, rpcUrls: { default: { http: [RPC] } } });
const account = privateKeyToAccount(process.env.PRIVATE_KEY);
const wallet = createWalletClient({ account, chain: robinhood, transport: http() });
const send = (tx) => wallet.sendTransaction({ to: tx.to, data: tx.data, value: tx.value });
const vault = new Vault();
const owner = account.address;

const phrase = process.env.VAULT_PHRASE ?? newPhrase();   // a new phrase: write it down before going on
if ((await vault.account(owner)).key === "0x" + "0".repeat(64)) await send(setupTx(phrase, owner));
await send(depositEthTx(10n ** 15n));                     // 0.001 ETH; ERC-20s: approveTx then depositTx

// Taking out: the wallet AND the phrase. One signature per key: keep `p` and resend p.tx if it isn't mined.
const p = await vault.prepareWithdraw({ phrase, owner, tokens: [TOKENS.ETH], amounts: [10n ** 15n] });
console.log("withdraw tx", await send(p.tx), "next key #", p.index + 2n);
