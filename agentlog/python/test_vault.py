"""python test_vault.py: the vault module against the contract's own vectors (../vault-vectors.json): one-time keys,
signatures, digests, keyContext and calldata exactly as QuantumVault (and the JavaScript package) compute them."""
import json
import os
import sys

from Crypto.Hash import keccak

from flyai_agent_log.vault import (LEN, TOKENS, cancel_digest, digits, key_context, key_hash, new_phrase, phrase_key,
                                   phrase_valid, seed_of, setup_tx, sign, verify_key_hash, withdraw_digest, withdraw_tx)

failed = 0


def check(name, ok, detail=""):
    global failed
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'  (' + detail + ')' if detail else ''}")
    failed += 0 if ok else 1


def of(s):
    return "0x" + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


V = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vault-vectors.json")))
w = V["wots"]
check("the vectors' phrase is valid", phrase_valid(w["phrase"]))
seed = seed_of(w["phrase"])
for c in w["cases"]:
    i = c["index"]
    ctx = key_context(w["owner"], i, w["chainId"], w["vault"])
    check(f"key #{i}: keyContext", ctx == c["ctx"])
    check(f"key #{i}: key hash", key_hash(seed, i, ctx) == c["key"])
    check(f"key #{i}: digits", digits(c["digest"]) == c["digits"])
    sig = sign(seed, i, ctx, c["digest"])
    check(f"key #{i}: signature equals the contract test's", sig == c["sig"])
    check(f"key #{i}: verifies to the key", verify_key_hash(ctx, c["digest"], sig) == c["key"])
    other = "0x" + ("1" if c["digest"][2] == "0" else "0") + c["digest"][3:]
    check(f"key #{i}: not for another message", verify_key_hash(ctx, other, sig) != c["key"])
    check(f"key #{i}: phrase_key", phrase_key(w["phrase"], w["owner"], i, w["chainId"], w["vault"]) == c["key"])

d = V["digests"]
key, index = of(d["key"]["of"]), int(d["index"])
for i, x in enumerate(d["withdraw"]):
    check(f"withdraw_digest #{i} equals the contract's", withdraw_digest(d["owner"], index, key, x["tokens"], [int(a) for a in x["amounts"]],
          x["to"], int(x["deadline"]), of(x["nextKey"]["of"]), d["chainId"], d["vault"]) == x["digest"])
for i, x in enumerate(d["cancel"]):
    check(f"cancel_digest #{i} equals the contract's", cancel_digest(d["owner"], index, key, int(x["deadline"]), of(x["nextKey"]["of"]),
          d["chainId"], d["vault"]) == x["digest"])
check("keyContext equals the contract's", key_context(d["owner"], int(d["keyContext"]["index"]), d["chainId"], d["vault"]) == d["keyContext"]["ctx"])

cd = V["calldata"]
s = setup_tx(w["phrase"], w["owner"], w["vault"], w["chainId"])
check("setup_tx calldata", s["data"] == cd["setup"] and s["to"] == w["vault"])
wt = withdraw_tx([TOKENS["FLYAI"], TOKENS["ETH"]], [5, 7], w["owner"], 99, [of(f"s{j}") for j in range(LEN)], of("next"), w["vault"])
check("withdraw_tx calldata", wt["data"] == cd["withdraw"])

p = new_phrase()
check("new_phrase makes 24 valid words", len(p.split()) == 24 and phrase_valid(p))
words = p.split()
words[0] = "ability" if words[0] == "abandon" else "abandon"
check("a changed word fails the checksum", not phrase_valid(" ".join(words)))
check("case and spaces don't matter", phrase_valid("  " + p.upper().replace(" ", "   ") + " "))
# a failed pending-file write must not take the signatures kept earlier with it
import tempfile
from flyai_agent_log import vault_cli
class StubVault:
    def __init__(self, **kw):
        pass
    def account(self, owner):
        return {"index": 1, "key": "0xkey1"}
    def now(self):
        return 0
    def prepare_withdraw(self, ph, owner, tokens, amounts, to):
        return {"index": 1, "kind": "withdraw", "next_key": "0xnext", "deadline": 9999999999, "tx": {"to": owner, "data": "0xbeef", "value": 0}}
with tempfile.TemporaryDirectory() as folder:
    owner = "0x" + "11" * 20
    phrase_path = os.path.join(folder, "vault-phrase.txt")
    with open(phrase_path, "w", encoding="utf-8") as fh:
        fh.write(p + "\n")
    pending_path = os.path.join(folder, "vault-pending.json")
    earlier = {f"{vault_cli.VAULT.lower()}:{owner.lower()}:0": {"index": 0, "kind": "withdraw", "key": "0xkey0", "deadline": 9999999999, "tx": {"to": owner, "data": "0xaaaa", "value": "0"}}}
    with open(pending_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(earlier, indent=2) + "\n")
    argv = ["withdraw", "--owner", owner, "--token", "FLYAI", "--amount", "1.5", "--phrase-file", phrase_path, "--pending", pending_path]
    real_vault, real_replace = vault_cli.Vault, os.replace
    vault_cli.Vault = StubVault
    try:
        def no_swap(src, dst):
            raise OSError("crash before the swap")
        os.replace = no_swap
        kept_after_failure = vault_cli.main(argv) == 2 and json.load(open(pending_path, encoding="utf-8")) == earlier
        check("a failed pending write keeps the signatures kept earlier", kept_after_failure)
        os.replace = real_replace
        check("a kept withdraw lands beside the earlier one, mode 600", vault_cli.main(argv) == 0 and len(json.load(open(pending_path, encoding="utf-8"))) == 2 and (os.name == "nt" or (os.stat(pending_path).st_mode & 0o777) == 0o600) and sorted(os.listdir(folder)) == ["vault-pending.json", "vault-phrase.txt"])
    finally:
        vault_cli.Vault, os.replace = real_vault, real_replace
print(f"{failed} FAILED" if failed else "all ok")
sys.exit(1 if failed else 0)

# appended by the withdraw/cancel array fix: run after the suite above
from flyai_agent_log.vault import LEN as _LEN, TOKENS as _TOKENS, cancel_recovery_tx as _cancel_tx, withdraw_tx as _withdraw_tx
_sig67 = ["0x" + "11" * 32] * _LEN
_owner = "0x" + "22" * 20
for _call in (lambda: _withdraw_tx([_TOKENS["FLYAI"]], [1, 2], _owner, 99, _sig67, "0x" + "33" * 32),
              lambda: _withdraw_tx([_TOKENS["FLYAI"]], [1], _owner, 99, _sig67[:1], "0x" + "33" * 32),
              lambda: _cancel_tx(_owner, 99, [], "0x" + "33" * 32)):
    try:
        _call()
        raise AssertionError("not refused")
    except ValueError:
        pass
assert _withdraw_tx([_TOKENS["FLYAI"]], [1], _owner, 99, _sig67, "0x" + "33" * 32)["to"]
print("withdraw/cancel mismatched arrays and short signatures refused")
