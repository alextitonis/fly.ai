"""flyai-agent-log vault <command>: fly.ai's Quantum Vault from the command line (same commands as the JavaScript package).

  phrase   [--phrase-file vault-phrase.txt]                 make a new 24-word quantum phrase into a file (keep it secret)
  check    --owner 0x... [--phrase-file ...]                is this phrase the vault's current key?
  status   --owner 0x...                                    key number, recovery, balances
  setup    --owner 0x... [--phrase-file ...]                the call that registers the phrase's first key
  approve  --token FLYAI|USDG|NVDA|0x... --amount 1.5 | --raw N   let the vault take a token (send before deposit)
  deposit  --token FLYAI|ETH|USDG|NVDA|0x... --amount 1.5 | --raw N
  withdraw --owner 0x... --token ... (--amount ... | --raw ... | --all) [--to 0x...] [--phrase-file ...]
  cancel   --owner 0x... [--phrase-file ...]                cancel a pending recovery (anyone may send it)
  recover  --owner 0x... --new-phrase-file new.txt          lost the phrase: install a new one after 30 days
  finish                                                    finish a recovery once its 30 days are over
Common: --rpc URL, --vault ADDRESS, --pending vault-pending.json.
Every command PRINTS a call {to, data, value} to send from the owner's wallet (cast, web3.py, a hardware wallet): this
tool never sees your wallet's private key. The phrase comes from a file or FLYAI_VAULT_PHRASE, never the command line.
withdraw and cancel sign with a ONE-TIME key: the signed call is kept in --pending and printed again (never re-signed)
until the vault's key moves on. A kept call past its deadline can't be mined: --resign-expired signs anew, only if it
was never seen by anyone.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone

from .vault import (CHAIN_ID, RPC, TOKENS, VAULT, Vault, approve_tx, deposit_eth_tx, deposit_tx, finish_recovery_tx,
                    new_phrase, phrase_valid, setup_tx)

_DECIMALS = {TOKENS["FLYAI"].lower(): 18, TOKENS["ETH"]: 18, TOKENS["USDG"].lower(): 6, TOKENS["NVDA"].lower(): 18}
_ADDR = re.compile(r"^0x[0-9a-fA-F]{40}$")


class Stop(Exception):
    pass


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="flyai-agent-log vault", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["phrase", "check", "status", "setup", "approve", "deposit", "withdraw", "cancel", "recover", "finish"])
    for o in ["owner", "token", "amount", "raw", "to", "phrase-file", "new-phrase-file", "rpc", "vault", "pending"]:
        p.add_argument("--" + o)
    p.add_argument("--all", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--resign-expired", action="store_true")
    a = p.parse_args(argv)
    vault_addr = a.vault or VAULT
    v = Vault(rpc=a.rpc or RPC, vault=vault_addr, chain_id=CHAIN_ID)
    pending_file = a.pending or "vault-pending.json"

    def need(name):
        val = getattr(a, name.replace("-", "_"))
        if val is None:
            raise Stop(f"--{name} is needed")
        return val

    def addr(name):
        val = need(name)
        if not _ADDR.match(val):
            raise Stop(f"--{name} is an address")
        return val

    def phrase(name="phrase-file"):
        if name == "phrase-file" and os.environ.get("FLYAI_VAULT_PHRASE"):
            return os.environ["FLYAI_VAULT_PHRASE"]
        f = (a.phrase_file or "vault-phrase.txt") if name == "phrase-file" else need(name)
        if not os.path.exists(f):
            raise Stop(f"no phrase file {f}" + (" (run `vault phrase`, or set FLYAI_VAULT_PHRASE)" if name == "phrase-file" else ""))
        with open(f, encoding="utf-8") as fh:
            words = fh.read()
        if not phrase_valid(words):
            raise Stop(f"{f} isn't a valid 24-word phrase (a word mistyped?)")
        return words

    def token():
        t = need("token")
        t = TOKENS.get(t.upper(), t)
        if not _ADDR.match(t):
            raise Stop("--token is FLYAI, ETH, USDG, NVDA or an address")
        return t

    def amount(tok):
        if a.raw is not None:
            return int(a.raw)
        d = _DECIMALS.get(tok.lower())
        if d is None:
            raise Stop("for this token give --raw (base units)")
        s = need("amount").replace(",", "").replace("_", "")
        w, _, f = s.partition(".")
        if not (w or f) or not (w or "0").isdigit() or (f and not f.isdigit()) or len(f) > d:
            raise Stop("--amount is a number")
        return int(w or "0") * 10 ** d + int((f + "0" * d)[:d] or "0")

    def show(what, tx, frm=None):
        print(f"{what}. Send this call{f' from {frm}' if frm else ''} on Robinhood Chain ({CHAIN_ID}):", file=sys.stderr)
        print(json.dumps({"to": tx["to"], "data": tx["data"], "value": str(tx["value"])}, indent=2))
        print(f"  e.g. cast send {tx['to']} {tx['data']}{(' --value ' + str(tx['value'])) if tx['value'] else ''} --rpc-url {RPC}", file=sys.stderr)

    def pkey(owner, index):
        return f"{vault_addr.lower()}:{owner.lower()}:{index}"

    def read_pending():
        if not os.path.exists(pending_file):
            return {}
        with open(pending_file, encoding="utf-8") as fh:
            return json.load(fh)

    def one_time(owner, prepare):
        acct = v.account(owner)
        # Single-writer assumption: each process reads the whole map, adds its entry and
        # swaps the file whole, so two processes writing at once would keep only the last
        # rename. Run one vault CLI process per pending file at a time.
        allp = read_pending()
        kept = allp.get(pkey(owner, acct["index"]))
        n = acct["index"] + 1
        if kept and kept["key"] == acct["key"] and int(kept["deadline"]) < v.now() + 60:
            if not a.resign_expired:
                raise Stop(f"key #{n} signed a {kept['kind']} that has expired (kept in {pending_file}). If that call was never sent "
                           "or estimated against any node, run again with --resign-expired. If it may have been seen, start a "
                           "recovery (vault recover) instead: two signatures from one key can let someone forge a third.")
            print(f"--resign-expired: signing key #{n} a second time, as asked.", file=sys.stderr)
        elif kept and kept["key"] == acct["key"]:
            print(f"key #{n} already signed a {kept['kind']} (kept in {pending_file}): showing that call again.", file=sys.stderr)
            print("Send it again. Signing something else with the same key is unsafe; to undo, withdraw or cancel with it first.", file=sys.stderr)
            show(f"Kept {kept['kind']}", {**kept["tx"], "value": int(kept["tx"]["value"])}, owner)
            return
        r = prepare()
        rec = {**r, "tx": {**r["tx"], "value": str(r["tx"]["value"])}}   # same shape as the JS file
        rec["nextKey"] = rec.pop("next_key")
        allp[pkey(owner, r["index"])] = rec
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(pending_file)), prefix=".vault-pending-", suffix=".tmp")
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:            # kept BEFORE it is shown, so it can't be lost
                fh.write(json.dumps(allp, indent=2) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, pending_file)
            try:   # best effort: make the rename itself durable where the platform allows a directory fsync
                dfd = os.open(os.path.dirname(os.path.abspath(pending_file)), os.O_RDONLY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except OSError:
                pass   # swap whole: a crash mid-write must not take the signatures kept earlier with it
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        show(f"Signed with key #{r['index'] + 1} (kept in {pending_file})", r["tx"], None if r["kind"] == "cancelRecovery" else owner)

    try:
        c = a.command
        if c == "phrase":
            f = a.phrase_file or "vault-phrase.txt"
            if os.path.exists(f) and not a.force:
                raise Stop(f"{f} exists (--force replaces it: a vault set up with it then needs recovery)")
            fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            if hasattr(os, "fchmod"):   # the mode above only applies to a new file; --force reuses the old one
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(new_phrase() + "\n")
            print(f"24 words saved to {f}. Keep a copy offline: with your wallet they are the only way to take tokens out.", file=sys.stderr)
            print("The same words work on the fly.ai vault page (Use a phrase I have).", file=sys.stderr)
        elif c == "check":
            ok = v.phrase_matches(phrase(), addr("owner"))
            print("matches the vault's current key" if ok else "does NOT match the vault's current key")
            return 0 if ok else 1
        elif c == "status":
            owner = addr("owner")
            acct, b, mn = v.account(owner), v.balances(owner), v.min_flyai_for_others()
            set_up = acct["key"] != "0x" + "00" * 32
            print(json.dumps({"setUp": set_up, "keyNumber": str(acct["index"] + 1) if set_up else None,
                              "recoveryAt": datetime.fromtimestamp(acct["recovery_at"], timezone.utc).isoformat() if acct["recovery_at"] else None,
                              "balances": {n: str(b[t]) for n, t in TOKENS.items()}, "minFlyaiForOtherTokens": str(mn)}, indent=2))
        elif c == "setup":
            owner = addr("owner")
            if v.account(owner)["key"] != "0x" + "00" * 32:
                raise Stop("this wallet already has a vault (check: `vault check`)")
            show("Registers your phrase's first key", setup_tx(phrase(), owner, vault_addr), owner)
        elif c == "approve":
            t = token()
            if t == TOKENS["ETH"]:
                raise Stop("ETH needs no approval")
            show("Approval", approve_tx(t, amount(t), vault_addr))
        elif c == "deposit":
            t = token()
            n = amount(t)
            show("Deposit", deposit_eth_tx(n, vault_addr) if t == TOKENS["ETH"] else deposit_tx(t, n, vault_addr))
            if t.lower() != TOKENS["FLYAI"].lower():
                print("  (tokens other than $FLYAI need 200,000 $FLYAI in the vault first)", file=sys.stderr)
        elif c == "withdraw":
            owner = addr("owner")
            to = addr("to") if a.to else owner
            ph = phrase()
            if a.all:
                b = v.balances(owner, [token()] if a.token else list(TOKENS.values()))
                held = [(t, n) for t, n in b.items() if n > 0]
                if not held:
                    raise Stop("nothing to withdraw")
                tokens, amounts = [t for t, _ in held], [n for _, n in held]
            else:
                t = token()
                tokens, amounts = [t], [amount(t)]
            one_time(owner, lambda: v.prepare_withdraw(ph, owner, tokens, amounts, to))
        elif c == "cancel":
            owner = addr("owner")
            ph = phrase()
            one_time(owner, lambda: v.prepare_cancel_recovery(ph, owner))
        elif c == "recover":
            owner = addr("owner")
            r = v.prepare_recovery(phrase("new-phrase-file"), owner)
            show(f"Starts a 30-day recovery to the new phrase (key #{r['index'] + 1}). Any signature with the old phrase cancels it", r["tx"], owner)
        elif c == "finish":
            show("Finishes the recovery (after its 30 days)", finish_recovery_tx(vault_addr), a.owner)
        return 0
    except Stop as e:
        print(str(e), file=sys.stderr)
        return 2
    except (ValueError, RuntimeError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
