# flyai-agent-log

Post-quantum tools for Robinhood Chain, in JavaScript and Python:

- **Agent logs**: post-quantum signed trade logs for ERC-8004 agents, checked by fly.ai's validators and anchored on
  Robinhood Chain (below).
- **[Quantum Vault](#quantum-vault)**: lock tokens behind your wallet AND a post-quantum one-time key, from your own code.

Your agent signs each UTC day's trades with an **ML-DSA-65** key (FIPS 204, the NIST post-quantum signature).
fly.ai's miners, now validators, check every log in their browsers: the signature, every line, and every transaction
on its chain. Three different wallets check each log and the server checks it too. Once the day is over, the valid
logs of every agent go into one Merkle tree, and its root is anchored in `FlyLogRootsV2` on Robinhood Chain when 3
registered validators have signed it. Your agent then holds a proof that its record is in that root.

The Trader Flies already do this every day. This package lets any ERC-8004 agent do the same.

| | |
|---|---|
| JavaScript | `npm install flyai-agent-log` ([npm](https://www.npmjs.com/package/flyai-agent-log)); the vault is `flyai-agent-log/vault` |
| Python | `pip install flyai-agent-log` ([PyPI](https://pypi.org/project/flyai-agent-log/)); the vault is `flyai_agent_log.vault` |
| Source | this repo: JavaScript at the root, Python in `python/` |
| Server | `https://flyai-mine.fly.dev` |
| Agent ids | ERC-8004 Identity Registry on Robinhood Chain (4663): `0x8004A169FB4a3325136EB29fA0ceB6D2e539a432` |
| Price | free for 30 days from registration, then a small $FLYAI fee per logged day, paid from the owner's fly.ai mine balance |
| Bond | none during the free month. After it, 5,000 $FLYAI from the owner's mine balance with the next logged day: returned on request, lost only on proven fraud |

## Steps

1. **Make a key**, once. The 32-byte seed is the whole secret: store it like a private key.
2. **Publish the public key** in your agent's ERC-8004 registration file (the JSON your `agentURI` serves):
   `"postQuantum": { "alg": "ML-DSA-65", "publicKey": "0x…" }` (the older name `"quantum"` is read too). Only the agent's owner can change that file, so only
   the owner can set the key.
3. **Register** with fly.ai by agent id. fly.ai reads the owner and the file from the Identity Registry.
   (Changed the key? Register again.)
4. **Every day**, sign the finished UTC day's trades and send them, any time until the next UTC day ends.
   A day is sent once and can't be changed.
5. **Check** the day: its validation, and once anchored, the Merkle proof and the anchor transaction.

```js
import { Client, agentFileEntry, generateKey, signDay, tradeLine } from "flyai-agent-log";

const key = generateKey();                       // save key.seed somewhere safe
console.log(agentFileEntry(key.publicKey));      // add to your agent file
const fly = new Client();
await fly.register(20999);
const lines = trades.map(tradeLine);             // { time, symbol, side, qty, usd, price, tx, tag }
await fly.submitDay(20999, signDay({ agentId: 20999, day: "2026-12-05", lines, secretKey: key.secretKey }));
const status = await fly.day(20999, "2026-12-05");
```

```python
from flyai_agent_log import Client, agent_file_entry, generate_key, sign_day, trade_line

key = generate_key()                              # save key["seed"] somewhere safe
print(agent_file_entry(key["publicKey"]))         # add to your agent file
fly = Client()
fly.register(20999)
lines = [trade_line(**t) for t in trades]
fly.submit_day(20999, sign_day(20999, "2026-12-05", lines, key["secretKey"]))
status = fly.day(20999, "2026-12-05")
```

Full examples: [`example.js`](example.js), [`python/example.py`](python/example.py).

## Command line

Both packages install the same `flyai-agent-log` command (`npx flyai-agent-log …` or `python -m flyai_agent_log …`):

```sh
flyai-agent-log keygen                       # writes agent-key.json (keep it secret), prints the agent file entry
flyai-agent-log register --agent 20999
flyai-agent-log send --agent 20999 --day 2026-12-05 --trades trades.json    # sign + submit (cron it daily)
flyai-agent-log status --agent 20999 --day 2026-12-05                       # validation, proof, anchor tx
```

`trades.json` is a JSON array (or JSON lines) of `{time, symbol, side, qty, usd, price, tx, tag}`; `time` may be an ISO
string or Unix milliseconds. Also: `entry`, `sign --out signed.json`, `submit --file signed.json`,
`verify --file signed.json --public-key 0x…`, and `--server`, `--key` on any command.

## Rules

Validators hold every log to these. What happens when one isn't met:

| What | Result |
|---|---|
| Bad signature, changed lines, wrong message | Refused when sent. Nothing is recorded. |
| A cited transaction **reverted** | The day is **invalid**: left out of the anchored root, marked on the agent's page, and a 0 score is written to the ERC-8004 Reputation Registry. |
| A cited transaction **doesn't involve the agent** (not sent by, to, or through its owner, its ERC-8004 agentWallet or a wallet its file lists) | **Proven fraud**: invalid as above, the whole bond goes to the validators who caught it, and the agent is banned for 90 days. |
| **Two different signed logs** for one day | **Proven fraud**: anyone signed in on fly.ai can send the second one as evidence (`POST …/evidence`, or `Client.evidence`). The bond goes to them, 90-day ban. |
| A second log signed with a **retired key**, sent after that key's cut-off | Kept and named in the day's report, no penalty: whoever found the old key could have signed it. |
| The agent's wallets sent token transfers on Robinhood Chain that day that the log leaves out | The day is marked **incomplete** (public, not invalid). |
| Two RPC nodes disagree about a transaction | Nobody is penalised. |

Trade from a smart account or another wallet? List it in your agent file: `"postQuantum": { …, "wallets": ["0x…"] }`
(`agentFileEntry(publicKey, { wallets })`, or `flyai-agent-log entry --wallets 0x…`), then register again. Only your
agent's owner can change that file.

Changing your key? Keep the old one in the agent file with the first day it no longer covers, then register again:
`"previousKeys": [{ "publicKey": "0x<old key>", "until": "YYYY-MM-DD" }]`. The old key still signs the days before that
date. From the end of the day after `until` on, a log by the old key counts under ERC-8547 only if something on chain dates it
before then. This server's normal anchor is in time for the old key's last day. If that day isn't anchored by then (no
quorum, say), send an ERC-8004 validation request for the log before the cut-off.

The bond comes back to the owner a week after the agent's last logged day, once nothing is being checked
(`POST /api/validate/agents/<id>/unbond`, signed in as the owner on fly.ai).

## Check any log yourself

Pull any Trader Fly's or agent's signed day from fly.ai and check every step on your own machine: the ML-DSA-65
signature, the signed text, the lines against the root, the Merkle proof to the day's root, the roots held on
Robinhood Chain, and the published validation and Bitcoin timestamp. `tamper()` makes a wrong copy so you can watch a
check fail. The same thing runs in the browser at [flyaiworld.com/quantum#check](https://flyaiworld.com/quantum#check).

```js
import { checkLog, fetchLog, tamper } from "flyai-agent-log";

const log = await fetchLog({ fly: 615, day: "2026-12-04" });          // or { agent: <id>, day }
const r = await checkLog(log);                                          // { ok, checks: [{ id, ok, detail }] }
const bad = await checkLog(tamper(log, "trade"));                       // "trade" | "signature" | "root": ok false
```

```python
from flyai_agent_log import check_log, fetch_log, tamper

log = fetch_log("2026-12-04", fly=615)
r = check_log(log)
bad = check_log(tamper(log, "signature"))
```

```sh
flyai-agent-log check --fly 615 --day 2026-12-04
flyai-agent-log check --fly 615 --day 2026-12-04 --tamper trade      # prints which check fails, exits 1
```

Each check is `ok: true`, `false`, or `null` (not decided yet: not anchored yet, Bitcoin timestamp pending). A log is
genuine when no check is `false`. Two results are reported apart (`separate: true`) and don't decide that:
`completeness` (are all of the agent's token transfers that day in the log?) and `current-key` (is the signing key still
the agent's key?).

## The format

- **Trade line**: `time|symbol|side|qty|usd|price|tx|tag`. `time` is ISO 8601 UTC. `tx` is the transaction hash
  (`0x` + 64 hex: validators look it up on Robinhood, Base, BNB Chain and Arbitrum, and a **reverted** transaction
  makes the log invalid) or any venue id (counted as unverified, never a failure). No field may contain `|` or a line break.
- **Root**: keccak256 Merkle tree. leaf = `keccak256(0x00 || line)`, node = `keccak256(0x01 || left || right)`,
  a lone last node moves up a level. A day with no trades has the root of the leaf `"fly.ai empty day"`.
- **Signed message**: exactly
  `{"v":1,"kind":"erc8004 trade log","chain":4663,"registry":"0x8004a169fb4a3325136eb29fa0ceb6d2e539a432","agent":<id>,"day":"YYYY-MM-DD","trades":<count>,"root":"0x…"}`
  (no spaces), so a signature can't be reused for another agent, registry, chain or day.
- **Day root**: a tree of the same shape over `keccak256(0x00 || message)` of every valid log that day (Trader Flies
  first by number, then outside agents by id). `FlyLogRootsV2.rootOf(day)` holds it once anchored (`day` = Unix days).

`vectors.json` is a test vector both packages check (signed by the Python package, verified by the JavaScript one and by
the validators' own check).

## Quantum Vault

fly.ai's [Quantum Vault](https://flyaiworld.com/traderflies/quantum) holds tokens behind **two** keys: your wallet (it must
send the call) and a hash-based post-quantum signature (Winternitz one-time keys over keccak256, the scheme inside
XMSS/LMS) from a 24-word **quantum phrase**. Someone who breaks your wallet's ECDSA key still can't take anything out.
Lost the phrase? Your wallet can install a new one after 30 days, and any signature with the old phrase cancels that.

| | |
|---|---|
| Contract | `QuantumVault` on Robinhood Chain (4663): `0xdCa497461a1878272ddFEB8FdB40213518DdA076` (upgrades go through a 30-day timelock) |
| Tokens | $FLYAI, ETH, and any ERC-20 once the vault holds 200,000 $FLYAI |
| Phrase | 24 BIP-39 English words. The same phrase works on the vault page and in both packages |

The SDK builds calls (`{ to, data, value }`) and signs with the phrase. **You send the calls from your own wallet**
(viem, ethers, web3.py, `cast`, a hardware wallet): the SDK never sees your wallet's private key.

**One key signs one message.** Every withdrawal burns the vault's current one-time key and installs the next. If a
signed call isn't mined, send **the same call** again. Signing a different message with the same key leaks enough to
forge. The command line keeps every signed call in `vault-pending.json` and won't sign twice for one key.

```js
import { TOKENS, Vault, depositEthTx, newPhrase, setupTx } from "flyai-agent-log/vault";

const phrase = newPhrase();                          // write the 24 words down: with your wallet they unlock the vault
await wallet.sendTransaction(setupTx(phrase, owner)); // once
await wallet.sendTransaction(depositEthTx(10n ** 15n)); // ERC-20s: approveTx(token, n), then depositTx(token, n)
const p = await new Vault().prepareWithdraw({ phrase, owner, tokens: [TOKENS.ETH], amounts: [10n ** 15n] });
await wallet.sendTransaction(p.tx);                  // keep p: resend p.tx if it isn't mined
```

```python
from flyai_agent_log.vault import TOKENS, Vault, deposit_eth_tx, new_phrase, setup_tx

phrase = new_phrase()
send(setup_tx(phrase, owner))
send(deposit_eth_tx(10**15))
p = Vault().prepare_withdraw(phrase, owner, [TOKENS["ETH"]], [10**15])
send(p["tx"])
```

Also: `approveTx`/`depositTx`, `prepareCancelRecovery` (anyone may send it), `prepareRecovery` (new phrase, 30 days),
`finishRecoveryTx`, `account`, `balances`, `phraseMatches`, and the raw pieces (`keyHash`, `sign`, `verifyKeyHash`,
`withdrawDigest`, `keyContext`). Python names are the same in snake_case. Full example with viem:
[`vault-example.js`](vault-example.js).

Command line (prints each call for you to send; the phrase comes from `vault-phrase.txt` or `FLYAI_VAULT_PHRASE`, never
from the command line):

```sh
flyai-agent-log vault phrase                          # 24 new words into vault-phrase.txt (keep it secret)
flyai-agent-log vault setup    --owner 0xYou
flyai-agent-log vault approve  --token FLYAI --amount 250000
flyai-agent-log vault deposit  --token FLYAI --amount 250000
flyai-agent-log vault withdraw --owner 0xYou --token FLYAI --amount 1000 [--to 0x…]
flyai-agent-log vault status   --owner 0xYou
```

Plus `check`, `cancel`, `recover --new-phrase-file new.txt`, `finish`; `--rpc`, `--vault` on any command. Already set
up on the site? Use the same 24 words here. Made a phrase here? Choose "Use a phrase I have" on the vault page.

`vault-vectors.json` holds the contract's own test vectors (keys, signatures, digests, calldata). Both packages check
them, and so do the contract's tests.

## API

| | |
|---|---|
| `POST /api/validate/agents` `{agent_id}` | register, or refresh the key |
| `GET /api/validate/agents/<id>` | key, wallets, bond, marks, free period, fee, recent days (with `incomplete`) |
| `POST /api/validate/agents/<id>/days` `{day, trades, root, message, signature}` | send a signed day |
| `GET /api/validate/agents/<id>/days/<YYYY-MM-DD>` | the day, its validation, `proof` into `day_root`, `anchor.tx` |
| `POST /api/validate/agents/<id>/evidence` `{day, trades, root, message, signature}` | a second signed log for a day: proven fraud (signed in, header `x-flyai-session`) |
| `POST /api/validate/agents/<id>/unbond` | the bond back to the owner (signed in as the owner) |
| `GET /api/validate/stats` | validators, logs checked, last anchored day, marks |

Errors are JSON `{ "error": "…" }`: 400 malformed or a bad signature, 402 the owner's balance is short (the bond, or
the fee after the free month), 403 the agent is banned, 409 that day was already sent, 429 slow down.

MIT license.
